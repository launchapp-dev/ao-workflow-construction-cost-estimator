# Construction Cost Estimator

Automated construction cost estimation pipeline — reads project scope, performs quantity takeoffs, prices materials and labor, calculates equipment, assembles professional bid packages, and validates against historical benchmarks.

## Workflow Diagram

```
                    ┌─────────────────────────────────────────────────────────────────┐
                    │                    estimate-project                             │
                    └─────────────────────────────────────────────────────────────────┘

scope.json ──► read-project-scope ──► assess-scope-completeness
                                              │
                         ┌────────────────────┤
                         │ insufficient?      │ proceed
                         ▼                    ▼
                      (rework)        perform-quantity-takeoff
                                              │
                                    ┌─────────┴──────────┐
                                    ▼                    ▼
                           calculate-material-costs  calculate-labor-costs
                                    │                    │
                                    └─────────┬──────────┘
                                              ▼
                                    calculate-equipment-costs
                                              │
                                              ▼
                                       aggregate-costs
                                       (python3 script)
                                              │
                                              ▼
                                        assemble-bid
                                       (Opus agent)
                                              │
                                   assess-estimate-confidence
                                              │
                           ┌──────────────────┼────────────────────┐
                           │ low confidence   │ needs-review       │ ready/moderate
                           ▼                  ▼                    ▼
                      (rework to        manual-review-gate   compare-to-benchmarks
                      labor est.)             │                    │
                                             │◄───── approve ──────┘
                                             │         OR
                                        (rework)  export-bid-csv ──► bid-package.md


─── Scheduled Workflows ──────────────────────────────────────────────────────────

  Every Monday 6am:   update-prices
    update-material-prices (cost-analyst agent fetches current market data)

  1st of month 8am:   monthly-benchmark-analysis
    run-monthly-benchmark-analysis (benchmark-analyst produces $/SF market report)
```

## Quick Start

```bash
cd examples/construction-cost-estimator
ao daemon start

# Estimate a project (project ID must match a folder in data/projects/)
ao queue enqueue \
  --title "sample-office" \
  --description "3-story commercial office, Austin TX, 15000 sqft" \
  --workflow-ref estimate-project

# Watch progress
ao daemon stream --pretty

# View results
cat reports/sample-office-bid-package.md
```

## Agents

| Agent | Model | Role |
|---|---|---|
| **scope-reader** | claude-haiku-4-5 | Parses project scope JSON, extracts quantities by CSI division, assesses completeness |
| **quantity-estimator** | claude-sonnet-4-6 | Performs detailed quantity takeoffs using industry formulas (concrete CY, steel tons, framing LF) |
| **material-pricer** | claude-haiku-4-5 | Prices quantities from CSV database, applies regional cost indices, calculates extended costs |
| **labor-estimator** | claude-sonnet-4-6 | Estimates trade labor hours using production rates, calculates crew costs with prevailing wages |
| **equipment-planner** | claude-haiku-4-5 | Determines equipment needs by phase, calculates rental durations and costs |
| **bid-assembler** | claude-opus-4-6 | Synthesizes all costs into a professional bid package with overhead, profit, and contingency |
| **benchmark-analyst** | claude-sonnet-4-6 | Compares estimates to historical database, flags outliers, updates benchmark for future use |

## AO Features Demonstrated

| Feature | Where Used |
|---|---|
| **Multi-agent pipeline** | 7 specialized agents in sequence, each writing structured JSON handoffs |
| **Command phases** | `python3 scripts/aggregate_costs.py` and `compare_sub_bids.py` run deterministic math |
| **Decision contracts** | `assess-scope-completeness` and `assess-estimate-confidence` emit structured verdicts |
| **Output contracts** | Every agent phase has `required_fields` validated before next phase proceeds |
| **Rework loops** | Low-confidence bid routes back to `calculate-labor-costs` (max 2 attempts) |
| **Manual gate** | `needs-review` verdict pauses for human approval before delivery |
| **Scheduled workflows** | Weekly price refresh (Monday 6am) + monthly benchmark report (1st of month) |
| **Multi-model strategy** | Haiku for fast lookups, Sonnet for estimation reasoning, Opus for bid assembly |

## Workflows

| Workflow | Trigger | Description |
|---|---|---|
| `estimate-project` | On demand | Full scope-to-bid pipeline |
| `compare-sub-bids-workflow` | On demand | Rank subcontractor bids, flag scope misses |
| `update-prices` | Every Monday | Refresh material price database |
| `monthly-benchmark-analysis` | 1st of month | Market $/SF report by type and region |

## Directory Structure

```
construction-cost-estimator/
├── .ao/workflows/
│   ├── agents.yaml              # 7 agent profiles
│   ├── phases.yaml              # 15+ phases
│   ├── workflows.yaml           # 4 workflows
│   ├── mcp-servers.yaml         # filesystem, sequential-thinking, fetch
│   └── schedules.yaml           # weekly + monthly schedules
├── config/
│   ├── markup-config.yaml       # Overhead, profit, contingency rates
│   ├── price-update-rules.yaml  # Volatility parameters for price refresh
│   └── estimation-defaults.yaml # Waste factors, productivity, crew sizes
├── data/
│   ├── price-db/
│   │   ├── materials-current.csv    # 43 material unit prices
│   │   ├── regional-indices.json    # Cost index by state
│   │   └── equipment-rates.json     # Equipment weekly rental rates
│   ├── labor-rates/
│   │   ├── production-rates.json    # Hours-per-unit for 35+ operations
│   │   └── wage-rates.json          # Prevailing wages by state and trade
│   ├── benchmarks/
│   │   └── historical-projects.json # 12 completed project benchmarks
│   └── projects/
│       └── sample-office/
│           └── scope.json           # Example: 15k sqft Austin office
├── scripts/
│   ├── aggregate_costs.py       # Combine material+labor+equipment totals
│   └── compare_sub_bids.py      # Rank subcontractor bids by trade
├── reports/                     # Generated bid packages (created at runtime)
└── README.md
```

## Requirements

### MCP Servers (auto-installed via npx)
- `@modelcontextprotocol/server-filesystem` — file read/write
- `@modelcontextprotocol/server-sequential-thinking` — structured estimation reasoning
- `@modelcontextprotocol/server-fetch` — price data fetching (update-prices workflow)

### Tools
- `python3` (stdlib only — no pip installs required)
- `ao` CLI daemon

### No API Keys Required
All data is stored locally. The `update-prices` workflow uses `fetch` MCP to pull public pricing data.

## Adding a New Project

1. Create `data/projects/<your-project-id>/scope.json` using `data/projects/sample-office/scope.json` as a template
2. Run the estimation workflow:
   ```bash
   ao queue enqueue \
     --title "<your-project-id>" \
     --description "Brief description" \
     --workflow-ref estimate-project
   ```
3. Results appear in `reports/<your-project-id>-bid-package.md`
