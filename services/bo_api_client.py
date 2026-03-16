"""
Java BO/WO/SO HTTP Client

Optional debug: set BO_API_LOG_HEADERS=true in .env to log each request URL and
headers (x-jwt-token is masked) to stderr so you can verify what the Java app receives.

Wraps the three Java backend endpoints the Agent tools need:
  fetch_bo_detail(bo_id)     → dict   POST /ff/app/bo/list  (boIdList filter, take records[0])
  fetch_wo_list(bo_id)       → list   POST /ff/app/wo/list
  fetch_so_list_by_bo(bo_id) → list   POST /ff/app/so/list

Note: bo/detail has permission issues; bo/list with boIdList=[bo_id] returns the same
BO header fields plus embedded workOrderQueryRespDtos (WO list without SO summary fields).
fetch_bo_detail uses bo/list and returns records[0].

All three endpoints use POST with a JSON body, respond with:
  {"success": true, "code": 0, "data": {...}}

SO list queried by boId, not by woId. Each SO record embeds WO context.
SO records with soId=null are placeholder rows (未开单 WOs) and are filtered out.

Configuration (via environment variables / .env):
  BO_API_BASE_URL      Base URL, e.g. http://127.0.0.1:9999
  BO_API_JWT_TOKEN     x-jwt-token header value
  BO_API_LOB_CODE      x-lob-code header (e.g. LOB004)
  BO_API_BPP_BU        X-Bpp-Bu header (e.g. BU01) — required for all three endpoints
  BO_API_LOCALE        x-locale header (default: zh)
  BO_API_COUNTRY       x-country header (default: CN)
  BO_API_TIMEZONE      time-zone header (default: -7)
  BO_API_TIMEOUT       Request timeout in seconds (default: 15)
  BO_API_PAGE_SIZE     Page size for paginated requests (default: 200)
  Path overrides (optional): BO_API_PATH_BO_LIST, BO_API_PATH_WO_LIST, BO_API_PATH_SO_LIST
"""

import os
import sys
from typing import Any

import requests

_LOG_HEADERS = os.getenv("BO_API_LOG_HEADERS", "").strip().lower() in ("1", "true", "yes")


# ── Configuration ─────────────────────────────────────────────────────────────

def _cfg(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


BASE_URL          = _cfg("BO_API_BASE_URL", "http://127.0.0.1:9999")
JWT_TOKEN         = _cfg("BO_API_JWT_TOKEN")
COOKIE            = _cfg("BO_API_COOKIE")       # browser Cookie header (user_token=...; bd_sso_...=...)
ORIGIN            = _cfg("BO_API_ORIGIN", "https://ats-boe.bytedance.net")
LOB_CODE          = _cfg("BO_API_LOB_CODE", "LOB004")
BPP_BU            = _cfg("BO_API_BPP_BU", "BU01")
LOCALE            = _cfg("BO_API_LOCALE", "zh")
COUNTRY           = _cfg("BO_API_COUNTRY", "CN")
TIMEZONE          = _cfg("BO_API_TIMEZONE", "-7")
TIMEOUT           = int(_cfg("BO_API_TIMEOUT", "30"))
PAGE_SIZE         = int(_cfg("BO_API_PAGE_SIZE", "200"))

PATH_BO_LIST      = _cfg("BO_API_PATH_BO_LIST",   "/ff/app/bo/list")
PATH_WO_LIST      = _cfg("BO_API_PATH_WO_LIST",   "/ff/app/wo/list")
PATH_SO_LIST      = _cfg("BO_API_PATH_SO_LIST",   "/ff/app/so/list")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _base_headers() -> dict:
    """Headers common to all three endpoints."""
    h = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "x-jwt-token": JWT_TOKEN,
        "x-lob-code": LOB_CODE,
        "x-locale": LOCALE,
        "x-country": COUNTRY,
        "time-zone": TIMEZONE,
        "Origin": ORIGIN,
    }
    # Cookie is required for downstream OneService auth (user_token cookie).
    # Without it, Java calls OneService with an empty token → "api access denied".
    if COOKIE:
        h["Cookie"] = COOKIE
    return h


def _wo_so_headers() -> dict:
    """Extra header needed for WO list and SO list endpoints."""
    h = _base_headers()
    h["X-Bpp-Bu"] = BPP_BU
    return h


def _mask_token(token: str) -> str:
    if not token or len(token) < 12:
        return "(empty)" if not token else "***"
    return token[:8] + "…" + token[-4:] + f" (len={len(token)})"


def _post(path: str, body: dict, headers: dict) -> Any:
    """
    POST to BASE_URL+path with JSON body.
    Validates {"success": true, "code": 0} and returns the payload in "data".
    Raises RuntimeError on connection failure, timeout, HTTP error, or API error.
    """
    url = BASE_URL.rstrip("/") + path
    if _LOG_HEADERS:
        # Log request so you can verify what the Java app receives (token masked)
        logged = {k: _mask_token(v) if k.lower() in ("x-jwt-token", "authorization") else v for k, v in headers.items()}
        print("[BO_API] REQUEST", url, " headers=", logged, file=sys.stderr)
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.exceptions.ConnectionError as e:
        raise RuntimeError(
            f"无法连接到 Java 服务 {BASE_URL}，请确认 Java 项目已启动。错误: {e}"
        )
    except requests.exceptions.Timeout:
        raise RuntimeError(
            f"请求 {url} 超时（{TIMEOUT}s），请检查服务状态或增大 BO_API_TIMEOUT。"
        )
    except requests.exceptions.HTTPError as e:
        raise RuntimeError(
            f"HTTP {resp.status_code} from {url}: {resp.text[:300]}"
        )

    payload = resp.json()

    # Validate envelope
    if not payload.get("success") or payload.get("code") != 0:
        msg = payload.get("message") or payload.get("error") or str(payload)
        raise RuntimeError(f"API 返回错误 (code={payload.get('code')}): {msg}")

    return payload.get("data")


# ── Public API ────────────────────────────────────────────────────────────────

def fetch_bo_detail(bo_id: str) -> dict:
    """
    POST /ff/app/bo/list  {"pageNum":1,"pageSize":1,"data":{"boIdList":[bo_id]}}
    Uses bo/list instead of bo/detail (bo/detail requires elevated permissions).
    Extracts and returns records[0] — the BO header dict.
    Also includes embedded workOrderQueryRespDtos (WO list without SO summary fields).
    """
    body = {
        "pageNum": 1,
        "pageSize": 1,
        "data": {"boIdList": [bo_id]},
    }
    data = _post(PATH_BO_LIST, body, _wo_so_headers())
    records = data.get("records") or [] if data else []
    if not records:
        raise RuntimeError(f"BO '{bo_id}' 不存在或无数据返回。")
    return records[0]


def fetch_wo_list(bo_id: str) -> list:
    """
    POST /ff/app/wo/list  {"pageNum":1,"pageSize":N,"data":{"woId":[],"boId":[bo_id]}}
    Returns a flat list of WO records, auto-paginating until hasMore=False.
    """
    records = []
    page = 1
    while True:
        body = {
            "pageNum": page,
            "pageSize": PAGE_SIZE,
            "data": {
                "woId": [],
                "boId": [bo_id],
            },
        }
        data = _post(PATH_WO_LIST, body, _wo_so_headers())
        page_records = data.get("records") or []
        records.extend(page_records)

        has_more = data.get("hasMore", False)
        total = data.get("total", 0)
        if not has_more or len(records) >= total:
            break
        page += 1

    return records


def fetch_so_list_by_bo(bo_id: str) -> list:
    """
    POST /ff/app/so/list  {"pageNum":1,"pageSize":N,"data":{"soIdList":[],"filters":{},"boIdList":[bo_id]}}
    Returns a flat list of SO records, auto-paginating until hasMore=False.
    Filters out placeholder rows where soId is None
    (these represent WOs with no SOs yet — 未开单).
    """
    records = []
    page = 1
    while True:
        body = {
            "pageNum": page,
            "pageSize": PAGE_SIZE,
            "data": {
                "soIdList": [],
                "filters": {},
                "boIdList": [bo_id],
            },
        }
        data = _post(PATH_SO_LIST, body, _wo_so_headers())
        page_records = data.get("records") or []

        # Filter out placeholder rows (soId=None means the WO has no SOs)
        real_sos = [r for r in page_records if r.get("soId") is not None]
        records.extend(real_sos)

        has_more = data.get("hasMore", False)
        total = data.get("total", 0)
        if not has_more or len(records) >= total:
            break
        page += 1

    return records
