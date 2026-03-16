# Order Troubleshooting Agent

An AI agent that diagnoses e-commerce order failures using LangGraph + GPT-4o.
Input an order ID → the agent calls tools, reasons with Chain-of-Thought, and outputs a structured Root Cause Analysis report.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                  Streamlit UI (app.py)               │
│  Sidebar: input  │  Report panel  │  Trace panel    │
└────────────────────────┬────────────────────────────┘
                         │ stream_analysis(order_id)
                         ▼
┌─────────────────────────────────────────────────────┐
│          LangGraph ReAct Agent (agent/core.py)       │
│  System Prompt (CoT)  +  Tool Loop                  │
└───────┬──────────────┬──────────────┬───────────────┘
        │              │              │
        ▼              ▼              ▼
get_order_state  get_workflow_  get_rule_eval
   (status,        history         (rule
   customer,      (pipeline        verdicts,
   items)          nodes,          failures)
                   errors)
        │              │              │
        └──────────────┴──────────────┘
                         │
               Mock Data Layer (data/mock_data.py)
               (simulates real OMS / Rule Engine APIs)
```

## Quick Start

```bash
# 1. Clone / open the project folder
cd Order_Troubleshooting_demo

# 2. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate        # macOS/Linux
# .venv\Scripts\activate         # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure API key
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY

# 5. Launch the Streamlit UI
streamlit run app.py

# — or — use the CLI
python cli.py ORD-1001           # analyze one order
python cli.py --demo             # run all 5 demo cases
python cli.py --list             # list available demo orders
```

## Demo Cases

| Order ID  | Scenario                        | Root Cause Category     | Severity |
|-----------|---------------------------------|-------------------------|----------|
| ORD-1001  | 5× RTX 4090, only 2 in stock   | Rule Block (Inventory)  | MEDIUM   |
| ORD-1002  | PayPal gateway hung 47 min      | Workflow Timeout        | HIGH     |
| ORD-1003  | Books order, all good           | None (healthy)          | —        |
| ORD-1004  | Galaxy S25 priced at $0.01      | Price Anomaly / Fraud   | CRITICAL |
| ORD-1005  | Stripe HTTP 503 after 3 retries | External Gateway Outage | HIGH     |

## Project Structure

```
Order_Troubleshooting_demo/
├── app.py                  # Streamlit UI (3-panel layout)
├── cli.py                  # Command-line interface
├── requirements.txt
├── .env.example
├── data/
│   └── mock_data.py        # 5 realistic order scenarios
├── tools/
│   └── order_tools.py      # 3 LangChain @tool functions
└── agent/
    ├── prompts.py          # System prompt + CoT instructions
    └── core.py             # LangGraph ReAct agent + event streaming
```

## Environment Variables

| Variable         | Default                      | Description                    |
|------------------|------------------------------|--------------------------------|
| OPENAI_API_KEY   | —                            | Required if using OpenAI       |
| OPENAI_MODEL     | gpt-4o                       | Model name                     |
| ANTHROPIC_API_KEY| —                            | Required if using Anthropic    |
| LLM_PROVIDER     | openai                       | `openai` or `anthropic`        |
| LLM_TEMPERATURE  | 0                            | LLM temperature (0 = focused)  |

## Extending to Real Data

To connect real APIs, replace the lookup dicts in `data/mock_data.py` with
actual HTTP/DB calls inside `tools/order_tools.py`. The agent and UI require
no changes.
