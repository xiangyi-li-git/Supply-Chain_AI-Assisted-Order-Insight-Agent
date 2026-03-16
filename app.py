"""
BO Fulfillment Tracking Agent — Streamlit Demo UI

Layout:
  • Left sidebar  : BO ID input, demo case buttons, settings
  • Center (2/3)  : Fulfillment report rendered as formatted markdown
  • Right  (1/3)  : Agent trace — live tool calls & results
"""

import json
import time
import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="BO Fulfillment Tracking Agent",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown(
    """
<style>
/* ---- global ---- */
[data-testid="stAppViewContainer"] { background: #0d1117; }
[data-testid="stSidebar"] { background: #161b22; border-right: 1px solid #30363d; }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3, [data-testid="stSidebar"] p,
[data-testid="stSidebar"] label { color: #e6edf3 !important; }
.main .block-container { padding: 1.5rem 2rem; }

/* ---- risk badges ---- */
.badge {
    display: inline-block; padding: 3px 10px;
    border-radius: 20px; font-size: 13px; font-weight: 600;
    letter-spacing: .4px; margin-left: 8px;
}
.badge-critical { background:#3d0000; color:#ff6b6b; border:1px solid #ff3333; }
.badge-high     { background:#3d2000; color:#ffb347; border:1px solid #ff8800; }
.badge-low      { background:#003d1a; color:#4dff91; border:1px solid #00c853; }
.badge-unknown  { background:#1e2130; color:#8b949e; border:1px solid #444c56; }

/* ---- cards ---- */
.report-card {
    background: #161b22; border: 1px solid #30363d;
    border-radius: 10px; padding: 1.4rem 1.6rem; margin-bottom: 1rem;
}
.trace-card {
    background: #0d1117; border: 1px solid #21262d;
    border-radius: 8px; padding: 0.9rem 1rem; margin-bottom: 0.7rem;
    font-family: 'JetBrains Mono', 'Courier New', monospace; font-size: 12px;
}
.trace-call   { border-left: 3px solid #58a6ff; }
.trace-result { border-left: 3px solid #3fb950; }
.trace-header { color: #58a6ff; font-weight: 700; margin-bottom: 4px; }
.trace-result-header { color: #3fb950; font-weight: 700; margin-bottom: 4px; }
.trace-meta   { color: #8b949e; font-size: 11px; }

/* ---- section labels ---- */
.section-label {
    color: #8b949e; font-size: 12px; font-weight: 600;
    letter-spacing: 1px; text-transform: uppercase; margin-bottom: 0.5rem;
}
.divider { border-top: 1px solid #21262d; margin: 1rem 0; }

/* ---- hide Streamlit chrome ---- */
#MainMenu, footer, header { visibility: hidden; }

/* ---- scrollable trace panel ---- */
.trace-scroll {
    max-height: 78vh; overflow-y: auto; padding-right: 4px;
}
</style>
""",
    unsafe_allow_html=True,
)

# ── Imports ───────────────────────────────────────────────────────────────────
from data.mock_data import DEMO_CASES, ALL_BO_IDS
from agent.core import (
    stream_analysis,
    ToolCallEvent,
    ToolResultEvent,
    FinalAnswerEvent,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

TOOL_ICONS = {
    "get_bo_detail":   "📋",
    "get_bo_wo_list":  "🔧",
    "get_bo_so_list":  "📦",
}

RISK_BADGE = {
    "CRITICAL": '<span class="badge badge-critical">🔴 CRITICAL</span>',
    "HIGH":     '<span class="badge badge-high">🟡 HIGH</span>',
    "LOW":      '<span class="badge badge-low">🟢 LOW</span>',
}


def render_trace_call(tool_name: str, args: dict, idx: int) -> str:
    icon = TOOL_ICONS.get(tool_name, "🔧")
    args_str = json.dumps(args, indent=2, ensure_ascii=False)
    return f"""
<div class="trace-card trace-call">
  <div class="trace-header">{icon} [{idx}] {tool_name}()</div>
  <div class="trace-meta">INPUT</div>
  <pre style="color:#cdd9e5;margin:4px 0 0;font-size:11px;white-space:pre-wrap;">{args_str}</pre>
</div>
"""


def render_trace_result(tool_name: str, content: str, idx: int) -> str:
    icon = TOOL_ICONS.get(tool_name, "🔧")
    try:
        parsed = json.loads(content)
        # Show a condensed summary to keep the trace readable
        if "work_orders" in parsed:
            summary = {
                "boId": parsed.get("boId"),
                "total_wo_count": parsed.get("total_wo_count"),
                "work_orders": [
                    {
                        "woId": w["woId"],
                        "woStatusDesc": w["woStatusDesc"],
                        "woDemandQty": w["woDemandQty"],
                        "woSoAllocatedStatusDesc": w["woSoAllocatedStatusDesc"],
                    }
                    for w in parsed.get("work_orders", [])
                ],
            }
            content_display = json.dumps(summary, indent=2, ensure_ascii=False)
        elif "by_wo" in parsed:
            # get_bo_so_list: grouped by WO
            summary = {
                "boId":            parsed.get("boId"),
                "total_so_count":  parsed.get("total_so_count"),
                "overall_summary": parsed.get("overall_summary"),
                "by_wo": [
                    {
                        "woId":    g.get("woId"),
                        "summary": g.get("summary"),
                        "supply_orders": [
                            {
                                "soId":                    s.get("soId"),
                                "statusDesc":              s.get("statusDesc"),
                                "demandQty":               s.get("demandQty"),
                                "arrivedQty":              s.get("arrivedQty"),
                                "soEstimatedDeliveryDate": s.get("soEstimatedDeliveryDate"),
                            }
                            for s in g.get("supply_orders", [])
                        ],
                    }
                    for g in parsed.get("by_wo", [])
                ],
            }
            content_display = json.dumps(summary, indent=2, ensure_ascii=False)
        else:
            content_display = json.dumps(parsed, indent=2, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        content_display = content[:800] + ("…" if len(content) > 800 else "")

    # Escape HTML special chars for safe display
    content_display = (
        content_display
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )

    return f"""
<div class="trace-card trace-result">
  <div class="trace-result-header">✅ [{idx}] {tool_name} → result</div>
  <pre style="color:#aff3c2;margin:4px 0 0;font-size:11px;white-space:pre-wrap;">{content_display}</pre>
</div>
"""


# ── Session state ─────────────────────────────────────────────────────────────
if "bo_id_input" not in st.session_state:
    st.session_state.bo_id_input = ""
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "running" not in st.session_state:
    st.session_state.running = False


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 📦 BO 履约追踪 Agent")
    st.markdown('<div class="section-label">输入 Business Order ID</div>', unsafe_allow_html=True)

    bo_id_input = st.text_input(
        label="BO ID",
        value=st.session_state.bo_id_input,
        placeholder="e.g. BO2023102500022",
        label_visibility="collapsed",
        key="bo_id_text",
    )

    run_clicked = st.button(
        "▶  开始分析",
        type="primary",
        use_container_width=True,
        disabled=st.session_state.running,
    )

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-label">Demo Cases</div>', unsafe_allow_html=True)

    for oid, info in DEMO_CASES.items():
        risk = info.get("expected_risk", "")
        risk_icon = {"CRITICAL": "🔴", "HIGH": "🟡", "LOW": "🟢"}.get(risk, "")
        if st.button(
            f"{risk_icon} {info['label']}",
            help=info["description"],
            use_container_width=True,
            key=f"demo_{oid}",
        ):
            st.session_state.bo_id_input = oid
            st.rerun()

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-label">可用 BO ID</div>', unsafe_allow_html=True)
    for bid in ALL_BO_IDS:
        st.code(bid, language=None)

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-label">Settings</div>', unsafe_allow_html=True)
    provider = os.getenv("LLM_PROVIDER", "openai")
    model = (
        os.getenv("OPENAI_MODEL", "gpt-4o")
        if provider == "openai"
        else os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")
    )
    st.markdown(
        f"<small style='color:#8b949e'>Provider: **{provider.upper()}**  \nModel: `{model}`</small>",
        unsafe_allow_html=True,
    )
    api_key_set = bool(os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY"))
    if api_key_set:
        st.success("API key loaded ✓", icon="🔑")
    else:
        st.warning("No API key found.\nAdd it to `.env` file.", icon="⚠️")


# Sync text input → session state
if bo_id_input != st.session_state.bo_id_input:
    st.session_state.bo_id_input = bo_id_input


# ── Main header ───────────────────────────────────────────────────────────────
st.markdown(
    """
<div style="display:flex;align-items:center;gap:12px;margin-bottom:0.5rem;">
  <span style="font-size:32px">📦</span>
  <div>
    <h1 style="margin:0;font-size:26px;color:#e6edf3">BO Fulfillment Tracking Agent</h1>
    <p style="margin:0;color:#8b949e;font-size:14px">
      BO → WO → SO 全链路履约追踪 · 风险识别 · 交付率分析 · powered by LangGraph
    </p>
  </div>
</div>
""",
    unsafe_allow_html=True,
)
st.markdown('<div class="divider"></div>', unsafe_allow_html=True)


# ── Main two-column layout ────────────────────────────────────────────────────
report_col, trace_col = st.columns([3, 2], gap="medium")

with report_col:
    st.markdown('<div class="section-label">履约分析报告</div>', unsafe_allow_html=True)
    report_placeholder = st.empty()

with trace_col:
    st.markdown('<div class="section-label">Agent 推理追踪</div>', unsafe_allow_html=True)
    trace_placeholder = st.empty()


# ── Show previous result if available ────────────────────────────────────────
def display_previous_result():
    if st.session_state.last_result is None:
        with report_placeholder.container():
            st.markdown(
                """
<div class="report-card" style="text-align:center;color:#8b949e;padding:3rem;">
  <div style="font-size:48px;margin-bottom:12px">📦</div>
  <p style="font-size:16px">输入 BO ID 或选择 Demo Case<br>开始履约追踪分析</p>
  <p style="font-size:13px;margin-top:8px">Agent 将自动调用工具：<br>
    <code>get_bo_detail</code> → <code>get_bo_wo_list</code> → <code>get_bo_so_list</code>
  </p>
</div>
""",
                unsafe_allow_html=True,
            )
        with trace_placeholder.container():
            st.markdown(
                """
<div class="trace-card" style="text-align:center;color:#8b949e;padding:2rem;">
  <div style="font-size:36px;margin-bottom:8px">🤖</div>
  <p style="font-size:13px">Agent 的工具调用和推理过程<br>将实时显示在这里</p>
</div>
""",
                unsafe_allow_html=True,
            )
        return

    res = st.session_state.last_result
    with report_placeholder.container():
        st.markdown(res["analysis"], unsafe_allow_html=False)

    with trace_placeholder.container():
        st.markdown('<div class="trace-scroll">', unsafe_allow_html=True)
        for item in res["trace"]:
            st.markdown(item, unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)
        st.caption(f"⏱ {res['elapsed_s']:.1f}s · {res['n_calls']} 次工具调用")


# ── Run analysis ──────────────────────────────────────────────────────────────
if run_clicked:
    bid = st.session_state.bo_id_input.strip()
    if not bid:
        st.warning("请先输入 BO ID")
    else:
        st.session_state.running = True

        trace_items: list[str] = []
        tool_call_idx = 0
        final_text = ""
        t0 = time.time()

        def _refresh_trace():
            with trace_placeholder.container():
                st.markdown('<div class="trace-scroll">', unsafe_allow_html=True)
                for item in trace_items:
                    st.markdown(item, unsafe_allow_html=True)
                st.markdown("</div>", unsafe_allow_html=True)

        with report_placeholder.container():
            st.status(f"🔍 正在分析 **{bid}** 的履约状态…", expanded=True)

        try:
            for event in stream_analysis(bid):
                if isinstance(event, ToolCallEvent):
                    tool_call_idx += 1
                    trace_items.append(
                        render_trace_call(event.tool_name, event.tool_args, tool_call_idx)
                    )
                    _refresh_trace()

                elif isinstance(event, ToolResultEvent):
                    trace_items.append(
                        render_trace_result(event.tool_name, event.content, tool_call_idx)
                    )
                    _refresh_trace()

                elif isinstance(event, FinalAnswerEvent):
                    final_text = event.content

            elapsed = time.time() - t0

            # Render full markdown report
            with report_placeholder.container():
                st.markdown(final_text)

            # Finalize trace
            with trace_placeholder.container():
                st.markdown('<div class="trace-scroll">', unsafe_allow_html=True)
                for item in trace_items:
                    st.markdown(item, unsafe_allow_html=True)
                st.markdown("</div>", unsafe_allow_html=True)
                st.caption(f"⏱ {elapsed:.1f}s · {tool_call_idx} 次工具调用")

            # Cache result
            st.session_state.last_result = {
                "bo_id": bid,
                "analysis": final_text,
                "trace": trace_items,
                "elapsed_s": elapsed,
                "n_calls": tool_call_idx,
            }

        except Exception as exc:
            with report_placeholder.container():
                st.error(f"**Agent 运行出错:** {exc}")
                st.info(
                    "请确认 `.env` 中已设置 API Key，并已安装依赖：\n"
                    "```\npip install -r requirements.txt\n```"
                )

        finally:
            st.session_state.running = False
else:
    display_previous_result()
