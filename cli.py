#!/usr/bin/env python3
"""
Command-line interface for the BO Fulfillment Tracking Agent.

Usage:
    python cli.py BO2023102500022
    python cli.py BO2025010100033 --verbose
    python cli.py --demo          # run all 3 demo cases
    python cli.py --list          # list available BO IDs
"""

import argparse
import json
import sys
import time

from dotenv import load_dotenv

load_dotenv()

# ── ANSI colours ──────────────────────────────────────────────────────────────
RESET   = "\033[0m"
BOLD    = "\033[1m"
DIM     = "\033[2m"
CYAN    = "\033[36m"
GREEN   = "\033[32m"
YELLOW  = "\033[33m"
RED     = "\033[31m"
BLUE    = "\033[34m"
MAGENTA = "\033[35m"
WHITE   = "\033[37m"


def _hline(char="─", width=72, color=DIM):
    print(f"{color}{char * width}{RESET}")


def _header(text: str):
    _hline("═")
    print(f"{BOLD}{CYAN}  {text}{RESET}")
    _hline("═")


def _tool_call(name: str, args: dict):
    icon = {"get_bo_detail": "📋", "get_bo_wo_list": "🔧", "get_bo_so_list": "📦"}.get(name, "🔧")
    print(f"\n  {BLUE}▶ TOOL CALL{RESET}  {BOLD}{icon} {name}(){RESET}")
    print(f"    {DIM}args: {json.dumps(args, ensure_ascii=False)}{RESET}")


def _tool_result(name: str, content: str):
    try:
        parsed = json.loads(content)
        if "work_orders" in parsed:
            wo_count = parsed.get("total_wo_count", "?")
            statuses = [
                f"{w['woId']}({w['woStatusDesc']})"
                for w in parsed.get("work_orders", [])
            ]
            print(f"  {GREEN}✔ RESULT{RESET}  {wo_count} WOs: {DIM}{', '.join(statuses)}{RESET}")
        elif "by_wo" in parsed:
            so_count = parsed.get("total_so_count", "?")
            summary = parsed.get("overall_summary", {})
            wo_count = len(parsed.get("by_wo", []))
            print(
                f"  {GREEN}✔ RESULT{RESET}  {so_count} SOs 跨 {wo_count} WO  "
                f"arrived={summary.get('totalArrivedQty', '?')}  "
                f"cancelled={summary.get('cancelledSoCount', '?')}"
            )
        elif "boId" in parsed:
            print(
                f"  {GREEN}✔ RESULT{RESET}  "
                f"BO={parsed.get('boId')}  "
                f"status={parsed.get('boStatusDesc')}  "
                f"delivery={parsed.get('delivery_rate_pct')}%"
            )
        else:
            print(f"  {GREEN}✔ RESULT{RESET}  {DIM}(data received){RESET}")
    except (json.JSONDecodeError, TypeError):
        print(f"  {GREEN}✔ RESULT{RESET}  {DIM}{content[:80]}…{RESET}")


def run_bo(bo_id: str, verbose: bool = False):
    from agent.core import stream_analysis, ToolCallEvent, ToolResultEvent, FinalAnswerEvent

    _header(f"BO Fulfillment Analysis  ·  {bo_id}")
    t0 = time.time()
    call_count = 0
    final_text = ""

    for event in stream_analysis(bo_id):
        if isinstance(event, ToolCallEvent):
            call_count += 1
            _tool_call(event.tool_name, event.tool_args)
        elif isinstance(event, ToolResultEvent):
            if verbose:
                _tool_result(event.tool_name, event.content)
        elif isinstance(event, FinalAnswerEvent):
            final_text = event.content

    elapsed = time.time() - t0
    print()
    _hline()
    print(f"{BOLD}{WHITE}  FULFILLMENT REPORT{RESET}  {DIM}({elapsed:.1f}s · {call_count} tool calls){RESET}")
    _hline()
    print()

    # Render markdown as styled terminal output
    for line in final_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("### "):
            print(f"\n{BOLD}{YELLOW}{stripped[4:]}{RESET}")
        elif stripped.startswith("## "):
            print(f"\n{BOLD}{CYAN}{stripped[3:]}{RESET}")
        elif stripped.startswith("**") and stripped.endswith("**"):
            print(f"{BOLD}{stripped[2:-2]}{RESET}")
        elif stripped.startswith("- ") or stripped.startswith("* "):
            print(f"  {GREEN}•{RESET} {stripped[2:]}")
        elif stripped.startswith(tuple("0123456789")) and ". " in stripped[:4]:
            print(f"  {BLUE}{stripped}{RESET}")
        elif stripped.startswith("|"):
            print(f"  {DIM}{stripped}{RESET}")
        elif stripped == "---":
            _hline(color=DIM)
        else:
            print(stripped if stripped else "")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="BO Fulfillment Tracking Agent CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py BO2023102500022               # Analyze a specific BO
  python cli.py BO2025010100033 --verbose     # Show tool result details too
  python cli.py --demo                         # Run all 3 demo cases
  python cli.py --list                         # List available BO IDs
        """,
    )
    parser.add_argument("bo_id", nargs="?", help="Business Order ID (e.g. BO2023102500022)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show tool result summaries")
    parser.add_argument("--demo", action="store_true", help="Run all 3 demo cases")
    parser.add_argument("--list", action="store_true", help="List all available demo BO IDs")

    args = parser.parse_args()

    if args.demo:
        from data.mock_data import DEMO_CASES
        print(f"\n{BOLD}可用 Demo BO IDs:{RESET}\n")
        for oid, info in DEMO_CASES.items():
            risk = info.get("expected_risk", "")
            icon = {"CRITICAL": "🔴", "HIGH": "🟡", "LOW": "🟢"}.get(risk, "")
            print(f"  {CYAN}{oid}{RESET}  {icon}  {info['label']}")
            print(f"           {DIM}{info['description']}{RESET}")
        print()
        return

    if args.list:
        from data.mock_data import DEMO_CASES
        for oid in DEMO_CASES:
            run_bo(oid, verbose=args.verbose)
            print("\n")
        return

    if not args.bo_id:
        parser.print_help()
        sys.exit(1)

    run_bo(args.bo_id.strip(), verbose=args.verbose)


if __name__ == "__main__":
    main()
