"""
Fulfillment Tracking Tools

Three atomic tools mirroring the real BPP API endpoints:
  get_bo_detail    — POST /ff/app/bo/detail
  get_bo_wo_list   — POST /ff/app/wo/list
  get_bo_so_list   — POST /ff/app/so/list  (queried by boId, grouped by WO)

Data source controlled by USE_MOCK_DATA environment variable:
  USE_MOCK_DATA=true  (default)  — reads from data/mock_data.py
  USE_MOCK_DATA=false            — calls the Java service via services/bo_api_client.py

Note: The real SO API queries by boId (not woId). get_bo_so_list returns all SOs
for a BO, each record annotated with its woId, so the agent can analyse per-WO.
"""

import json
import os

from langchain_core.tools import tool

# ── Determine data source at import time ──────────────────────────────────────
_USE_MOCK = os.getenv("USE_MOCK_DATA", "true").strip().lower() != "false"

if _USE_MOCK:
    from data.mock_data import (
        MOCK_BO_DETAILS,
        MOCK_BO_WO_LISTS,
        MOCK_WO_SO_LISTS,
    )
else:
    from services.bo_api_client import (
        fetch_bo_detail as _fetch_bo,
        fetch_wo_list as _fetch_wo,
        fetch_so_list_by_bo as _fetch_so_by_bo,
    )


@tool
def get_bo_detail(bo_id: str) -> str:
    """
    Query the core information of a Business Order (BO).

    Returns BO header info: status, demand qty, demand date, business unit,
    config, split-to-WO progress, allocated qty, delivered qty, and a
    pre-computed delivery rate.

    Args:
        bo_id: The Business Order ID, e.g. "BO2023102500022"

    Returns:
        JSON string with BO detail, or an error message if not found.
    """
    if _USE_MOCK:
        bo = MOCK_BO_DETAILS.get(bo_id)
        if not bo:
            return json.dumps({
                "error": f"BO '{bo_id}' not found. Available IDs: {list(MOCK_BO_DETAILS.keys())}"
            }, ensure_ascii=False)
    else:
        try:
            bo = _fetch_bo(bo_id)
        except RuntimeError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        if not bo:
            return json.dumps({"error": f"BO '{bo_id}' not found."}, ensure_ascii=False)

    demand_qty   = bo.get("boDemandQty", 0) or 0
    delivered    = bo.get("deliveredQty", 0) or 0
    delivery_pct = round(delivered / demand_qty * 100, 1) if demand_qty > 0 else 0.0

    result = {
        "boId":               bo.get("boId"),
        "boStatus":           bo.get("boStatus"),
        "boStatusDesc":       bo.get("boStatusDesc"),
        "businessUnit":       bo.get("businessUnit"),
        "lobDesc":            bo.get("lobDesc"),
        "boConfig":           bo.get("boConfig"),
        "boConfigStatusDesc": bo.get("boConfigStatusDesc"),
        "boSourceDesc":       bo.get("boSourceDesc"),
        "priorityDesc":       bo.get("priorityDesc"),
        "budgetYear":         bo.get("budgetYear"),
        "boDataCenter":       bo.get("boDataCenter"),
        "boDemandQty":        bo.get("boDemandQty"),
        "boDemandDate":       bo.get("boDemandDate"),
        "firstCommitDate":    bo.get("firstCommitDate"),
        "splitedWoQty":       bo.get("splitedWoQty"),
        "toBeSplitedWoQty":   bo.get("toBeSplitedWoQty"),
        "allocatedQty":       bo.get("allocatedQty"),
        "deliveredQty":       bo.get("deliveredQty"),
        "toBeDeliveredQty":   bo.get("toBeDeliveredQty"),
        "delivery_rate_pct":  delivery_pct,
        "serviceTree":        bo.get("serviceTree"),
        "boComment":          bo.get("boComment"),
        "createTime":         bo.get("createTime"),
        "updateTime":         bo.get("updateTime"),
    }
    # Mock data includes pre-counted wo_count/so_count; real API doesn't
    if _USE_MOCK:
        result["wo_count"] = bo.get("wo_count")
        result["so_count"] = bo.get("so_count")

    return json.dumps(result, ensure_ascii=False, indent=2)


@tool
def get_bo_wo_list(bo_id: str) -> str:
    """
    Query all Work Orders (WOs) split from a given Business Order (BO).

    Returns a list of WOs with their status, demand qty, demand date,
    allocated qty, delivered qty, and SO open status summary.

    Args:
        bo_id: The Business Order ID, e.g. "BO2023102500022"

    Returns:
        JSON string with list of WO records.
    """
    if _USE_MOCK:
        if bo_id not in MOCK_BO_DETAILS:
            return json.dumps({"error": f"BO '{bo_id}' not found."}, ensure_ascii=False)
        wo_list = MOCK_BO_WO_LISTS.get(bo_id, [])
    else:
        try:
            wo_list = _fetch_wo(bo_id)
        except RuntimeError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        if wo_list is None:
            wo_list = []

    result = {
        "boId": bo_id,
        "total_wo_count": len(wo_list),
        "work_orders": [
            {
                "woId":                   wo.get("woId"),
                "woStatus":               wo.get("woStatus"),
                "woStatusDesc":           wo.get("woStatusDesc"),
                "woTypeDesc":             wo.get("woTypeDesc"),
                "woConfig":               wo.get("woConfig"),
                "woConfigStatusDesc":     wo.get("woConfigStatusDesc"),
                "woServerType":           wo.get("woServerType", ""),
                "woDataCenter":           wo.get("woDataCenter"),
                "woDataCenterDesc":       wo.get("woDataCenterDesc", ""),
                "woDemandQty":            wo.get("woDemandQty"),
                "woDemandDate":           wo.get("woDemandDate"),
                "woRequiredArrivalDate":  wo.get("woRequiredArrivalDate"),
                "firstCommitDate":        wo.get("firstCommitDate"),
                "allocatedQty":           wo.get("allocatedQty"),
                "deliveredQty":           wo.get("deliveredQty"),
                "toAllocatedQty":         wo.get("toAllocatedQty"),
                "toDeliveredQty":         wo.get("toDeliveredQty"),
                "soArrivedQty":           wo.get("soArrivedQty"),
                "soUnArrivedQty":         wo.get("soUnArrivedQty"),
                "soDeliveryQty":          wo.get("soDeliveryQty"),
                "soUndeliveryQty":        wo.get("soUndeliveryQty"),
                "woSoAllocatedQty":       wo.get("woSoAllocatedQty"),
                "woSoUnallocatedQty":     wo.get("woSoUnallocatedQty"),
                "woSoAllocatedStatusDesc": wo.get("woSoAllocatedStatusDesc"),
            }
            for wo in wo_list
        ],
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


@tool
def get_bo_so_list(bo_id: str) -> str:
    """
    Query all Supply Orders (SOs) under a given Business Order (BO).

    The real API returns all SOs for a BO in a single paginated query.
    Each SO record includes its woId so you can group them by WO.
    Placeholder rows (WOs with no SOs yet) are filtered out.

    Returns a grouped structure: per-WO SO list with a summary,
    plus an overall aggregate across the whole BO.

    Args:
        bo_id: The Business Order ID, e.g. "BO2023102500022"

    Returns:
        JSON string with SOs grouped by WO.
    """
    if _USE_MOCK:
        # Collect all SOs across all WOs for this BO, annotated with woId
        wo_list = MOCK_BO_WO_LISTS.get(bo_id, [])
        all_so_records = []
        for wo in wo_list:
            wo_id = wo["woId"]
            for so in MOCK_WO_SO_LISTS.get(wo_id, []):
                enriched = dict(so)
                enriched["woId"] = wo_id
                all_so_records.append(enriched)
    else:
        try:
            all_so_records = _fetch_so_by_bo(bo_id)
        except RuntimeError as e:
            return json.dumps({"error": str(e)}, ensure_ascii=False)
        if all_so_records is None:
            all_so_records = []

    # Group by woId
    wo_groups: dict = {}
    for so in all_so_records:
        wo_id = so.get("woId", "UNKNOWN")
        if wo_id not in wo_groups:
            wo_groups[wo_id] = []
        wo_groups[wo_id].append(so)

    def _so_summary(so_list):
        active = [s for s in so_list if s.get("status") != 10]
        return {
            "totalSoCount":      len(so_list),
            "activeSoCount":     len(active),
            "cancelledSoCount":  len(so_list) - len(active),
            "totalDemandQty":    sum(s.get("demandQty") or 0 for s in so_list),
            "totalArrivedQty":   sum(s.get("arrivedQty") or 0 for s in so_list),
            "totalDeliveredQty": sum(s.get("deliveryQty") or 0 for s in so_list),
        }

    def _so_record(so):
        return {
            "soId":                    so.get("soId"),
            "woId":                    so.get("woId"),
            "status":                  so.get("status"),
            "statusDesc":              so.get("statusDesc"),
            "soDeliveryStatusDesc":    so.get("soDeliveryStatusDesc"),
            "isReleased":              so.get("isReleased"),
            "demandQty":               so.get("demandQty"),
            "arrivedQty":              so.get("arrivedQty"),
            "deliveryQty":             so.get("deliveryQty"),
            "unarrivedQty":            so.get("unarrivedQty"),
            "undeliveryQty":           so.get("undeliveryQty"),
            "demandDate":              so.get("demandDate"),
            "soDeliveryDemandDate":    so.get("soDeliveryDemandDate"),
            "soEstimatedDeliveryDate": so.get("soEstimatedDeliveryDate"),
            "machineLatestDate":       so.get("machineLatestDate"),
            "serverLtDay":             so.get("serverLtDay"),
            "dataCenter":              so.get("dataCenter"),
            "deliveryDataCenter":      so.get("deliveryDataCenter"),
            "isSoFrozen":              so.get("isSoFrozen"),
            "isSoFrozenDesc":          so.get("isSoFrozenDesc"),
            "finalCommitEmptyReason":  so.get("finalCommitEmptyReason", ""),
            "soCreateDate":            so.get("soCreateDate"),
            "soConfig":                so.get("soConfig"),
            # WO context (from real API embedded fields)
            "woStatusDesc":            so.get("woStatusDesc"),
            "woSoAllocatedStatusDesc": so.get("woSoAllocatedStatusDesc"),
        }

    grouped = [
        {
            "woId":    wo_id,
            "summary": _so_summary(so_list),
            "supply_orders": [_so_record(s) for s in so_list],
        }
        for wo_id, so_list in wo_groups.items()
    ]

    overall = _so_summary(all_so_records)

    result = {
        "boId":             bo_id,
        "total_so_count":   len(all_so_records),
        "overall_summary":  overall,
        "by_wo":            grouped,
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


# Export for agent
FULFILLMENT_TOOLS = [get_bo_detail, get_bo_wo_list, get_bo_so_list]
