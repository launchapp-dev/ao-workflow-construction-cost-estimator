# Construction Cost Estimator — Build Plan

## Overview

Construction cost estimation pipeline — ingests project scope documents (structured JSON
describing building specs, dimensions, materials), performs quantity takeoff calculations
for materials (concrete, steel, lumber, finishes), fetches current material pricing from
CSV price databases, estimates labor hours by trade, applies regional rate adjustments,
calculates equipment rental costs, adds overhead/profit/contingency, generates detailed
line-item bid packages, and compares estimates against historical project benchmarks.

All operations use real, existing tools: `python3` command phases for quantity math and
cost aggregation, `jq` for scope data extraction, filesystem MCP for data persistence,
sequential-thinking MCP for complex estimation reasoning, and `awk`/`sort` for bid formatting.

---

## Agents (5)

| Agent | Model | Role |
|---|---|---|
| **scope-reader** | claude-haiku-4-5 | Parses project scope JSON, extracts dimensions/specs, validates completeness, flags missing data |
| **quantity-estimator** | claude-sonnet-4-6 | Calculates material quantities from scope — concrete volume, steel tonnage, lumber board-feet, finish areas |
| **cost-analyst** | claude-sonnet-4-6 | Prices materials from CSV databases, estimates labor hours by trade, applies regional adjustments, adds overhead |
| **bid-assembler** | claude-opus-4-6 | Assembles final bid packages with line items, checks internal consistency, applies contingency, formats deliverables |
| **benchmark-analyst** | claude-sonnet-4-6 | Compares estimate against historical benchmarks, flags outliers, produces variance analysis reports |

### MCP Servers Used by Agents

- **filesystem** — all agents read/write JSON data, CSV price databases, and report files
- **sequential-thinking** — quantity-estimator uses for complex multi-trade estimation logic; cost-analyst uses for regional adjustment reasoning

---

## Workflows (3)

### 1. `estimate-project` (primary — triggered per project)

Full estimation pipeline from scope to bid package.

**Phases:**

1. **extract-scope** (agent: scope-reader)
   - Reads project scope from `data/projects/{project-id}/scope.json`
   - Validates required fields: building type, dimensions, floors, material specs, location
   - Extracts structured quantities needed for takeoff:
     - Foundation: footprint area, depth, soil type
     - Structure: floor area per level, wall linear feet, roof area
     - Systems: electrical circuits, plumbing fixtures, HVAC zones
     - Finishes: interior wall area, flooring area, ceiling area
   - Writes `data/projects/{project-id}/extracted-scope.json`
   - Decision contract: `{verdict: "complete" | "insufficient-data", missing_fields, reasoning}`
   - On "insufficient-data" → workflow ends, scope file flagged for manual review

2. **calculate-quantities** (command)
   - Script: `scripts/quantity-takeoff.py`
   - Reads `extracted-scope.json`
   - Calculates material quantities using industry-standard formulas:
     - Concrete: volume in cubic yards (foundation + slabs + walls) with 10% waste factor
     - Steel: rebar tonnage (based on concrete volume × reinforcement ratio), structural steel
     - Lumber: board-feet for framing (stud count × height, joists, rafters)
     - Drywall: sheet count from wall/ceiling area with 15% waste factor
     - Roofing: squares from roof area + ridge/valley adjustments
     - Electrical: wire footage, panel count, fixture count
     - Plumbing: pipe footage, fixture count
     - HVAC: tonnage from floor area, duct footage
   - Writes `data/projects/{project-id}/quantities.json`
   - Each line item: `{category, item, quantity, unit, calculation_notes}`

3. **price-materials** (command)
   - Script: `scripts/price-lookup.py`
   - Reads `quantities.json` and `data/price-db/materials.csv`
   - Looks up current unit price for each material item
   - Applies regional multiplier from `data/price-db/regional-factors.csv` based on project location
   - Calculates extended cost (quantity × unit price × regional factor)
   - Writes `data/projects/{project-id}/material-costs.json`
   - Each line: `{category, item, quantity, unit, unit_price, regional_factor, extended_cost}`

4. **estimate-labor** (agent: cost-analyst)
   - Reads `quantities.json` and `data/labor-rates/rates.csv`
   - Estimates labor hours per trade based on quantity-to-hours ratios:
     - Concrete: hours per cubic yard (forming, pouring, finishing)
     - Framing: hours per board-foot
     - Electrical: hours per circuit/fixture
     - Plumbing: hours per fixture/linear foot
     - HVAC: hours per ton/duct-foot
     - Drywall: hours per sheet (hang, tape, finish)
     - Roofing: hours per square
     - Painting: hours per square foot
   - Applies regional labor rate from `data/labor-rates/regional-rates.csv`
   - Accounts for crew size and productivity factors
   - Uses sequential-thinking for complex trade overlap and sequencing reasoning
   - Writes `data/projects/{project-id}/labor-costs.json`
   - Each line: `{trade, task, hours, crew_size, hourly_rate, regional_factor, extended_cost}`

5. **calculate-equipment** (command)
   - Script: `scripts/equipment-calc.py`
   - Reads `quantities.json` for project scale
   - Determines equipment needs from `data/price-db/equipment-rates.csv`:
     - Excavation: backhoe/excavator days based on foundation volume
     - Concrete: pump truck days, mixer days
     - Lifting: crane days based on building height and steel tonnage
     - General: scaffolding weeks, dumpster months, temporary power months
   - Writes `data/projects/{project-id}/equipment-costs.json`
   - Each line: `{equipment, duration, duration_unit, daily_rate, extended_cost}`

6. **assemble-bid** (agent: bid-assembler)
   - Reads material-costs.json, labor-costs.json, equipment-costs.json
   - Reads `config/markup-config.yaml` for overhead/profit/contingency percentages
   - Aggregates all costs into categories:
     - Direct costs: materials + labor + equipment
     - Overhead: general conditions, insurance, permits (% of direct)
     - Profit margin: (% of direct + overhead)
     - Contingency: (% of total, varies by project complexity)
   - Generates line-item bid package with:
     - Summary page: total bid, cost breakdown by category
     - Detail pages: every line item grouped by CSI division
     - Assumptions and exclusions list
     - Validity period and payment terms
   - Writes `data/projects/{project-id}/bid-package.json`
   - Writes `output/bids/{project-id}-bid.md` (formatted bid document)
   - Decision contract: `{verdict: "high" | "moderate" | "low", confidence_factors, reasoning}`

7. **benchmark-compare** (agent: benchmark-analyst)
   - Only runs when bid confidence is "high" or "moderate"
   - Reads `bid-package.json` and `data/benchmarks/historical.csv`
   - Compares estimate against benchmarks:
     - Cost per square foot vs similar building type
     - Material cost ratio vs historical average
     - Labor cost ratio vs historical average
     - Total cost percentile ranking among comparable projects
   - Flags any line item where cost deviates >20% from benchmark
   - Writes `output/reports/{project-id}-variance.md`
   - Decision contract: `{verdict: "within-range" | "needs-review" | "outlier", variance_pct, flagged_items, reasoning}`

**Routing:**
- `extract-scope` on "insufficient-data" → end workflow (manual review needed)
- `assemble-bid` on "low" confidence → rework to `estimate-labor` (max 2 rework attempts)
- `benchmark-compare` on "outlier" → rework to `assemble-bid` (max 1 rework attempt)
- `benchmark-compare` on "within-range" or "needs-review" → end (success)

### 2. `update-prices` (scheduled weekly)

Refreshes material and labor price databases.

**Phases:**

1. **refresh-material-prices** (command)
   - Script: `scripts/refresh-prices.sh`
   - Reads `data/price-db/materials.csv` and applies price adjustment factors from `config/price-update-rules.yaml`
   - Simulates market price movement: base materials ±2%, lumber ±5%, steel ±3%
   - Archives old prices to `data/price-db/archive/{date}-materials.csv`
   - Writes updated `data/price-db/materials.csv`

2. **refresh-labor-rates** (command)
   - Script: `scripts/refresh-labor-rates.sh`
   - Reads `data/labor-rates/rates.csv`
   - Applies annual adjustment (prorated weekly) from `config/price-update-rules.yaml`
   - Archives old rates to `data/labor-rates/archive/{date}-rates.csv`
   - Writes updated `data/labor-rates/rates.csv`

3. **price-change-summary** (agent: cost-analyst)
   - Reads current and previous material/labor CSVs
   - Produces `output/reports/price-update-{date}.md`:
     - Materials with largest price changes
     - Year-over-year trend summary
     - Impact assessment on active estimates

### 3. `monthly-benchmark` (scheduled monthly)

Updates benchmark database with completed project data.

**Phases:**

1. **collect-completed** (command)
   - Script: `scripts/collect-benchmarks.sh`
   - Scans `data/projects/*/bid-package.json` for completed estimates
   - Extracts key metrics: building type, square footage, total cost, cost/sqft, material ratio, labor ratio
   - Appends to `data/benchmarks/historical.csv`

2. **analyze-trends** (agent: benchmark-analyst)
   - Reads updated `data/benchmarks/historical.csv`
   - Produces `output/reports/benchmark-{date}.md`:
     - Average cost per sqft by building type
     - Material vs labor cost ratio trends
     - Regional cost index changes
     - Outlier analysis

---

## Decision Contracts

### extract-scope verdict
```json
{
  "verdict": "complete | insufficient-data",
  "missing_fields": ["hvac_zones", "roof_type"],
  "completeness_pct": 85,
  "reasoning": "Scope is missing HVAC zone count and roof type specification"
}
```

### assemble-bid confidence
```json
{
  "verdict": "high | moderate | low",
  "confidence_factors": {
    "scope_completeness": 0.95,
    "price_data_freshness": 0.90,
    "labor_rate_confidence": 0.85
  },
  "total_bid_amount": 2450000,
  "reasoning": "All major trades priced with current data, minor gaps in specialty finishes"
}
```

### benchmark-compare verdict
```json
{
  "verdict": "within-range | needs-review | outlier",
  "variance_pct": 12.5,
  "cost_per_sqft": 185,
  "benchmark_avg_per_sqft": 165,
  "flagged_items": ["structural-steel", "hvac-equipment"],
  "reasoning": "Overall 12.5% above benchmark — steel and HVAC costs are elevated due to project complexity"
}
```

---

## Directory Layout

```
config/
├── markup-config.yaml          # Overhead, profit, contingency percentages
├── price-update-rules.yaml     # Price adjustment factors for weekly updates
└── estimation-defaults.yaml    # Default waste factors, productivity rates

scripts/
├── quantity-takeoff.py         # Material quantity calculations from scope
├── price-lookup.py             # Material price lookup from CSV database
├── equipment-calc.py           # Equipment needs and rental cost calculation
├── refresh-prices.sh           # Weekly material price database refresh
├── refresh-labor-rates.sh      # Weekly labor rate refresh
└── collect-benchmarks.sh       # Monthly benchmark data collection

data/
├── price-db/
│   ├── materials.csv           # Current material prices (item, unit, price, category)
│   ├── regional-factors.csv    # Regional cost multipliers by location
│   ├── equipment-rates.csv     # Equipment daily rental rates
│   └── archive/                # Historical price snapshots
├── labor-rates/
│   ├── rates.csv               # Labor rates by trade (trade, task, hours_per_unit, unit)
│   ├── regional-rates.csv      # Regional hourly rate adjustments
│   └── archive/                # Historical rate snapshots
├── benchmarks/
│   └── historical.csv          # Historical project benchmarks (type, sqft, cost, cost_per_sqft, ...)
└── projects/
    └── {project-id}/
        ├── scope.json           # Input: project scope and specs
        ├── extracted-scope.json # Parsed/validated scope data
        ├── quantities.json      # Material quantity takeoffs
        ├── material-costs.json  # Priced materials
        ├── labor-costs.json     # Labor hour estimates and costs
        ├── equipment-costs.json # Equipment rental costs
        └── bid-package.json     # Complete assembled bid

output/
├── bids/
│   └── {project-id}-bid.md     # Formatted bid packages
└── reports/
    ├── {project-id}-variance.md    # Benchmark variance reports
    ├── price-update-{date}.md      # Weekly price change summaries
    └── benchmark-{date}.md         # Monthly benchmark trend reports
```

---

## Config Files

### config/markup-config.yaml
```yaml
overhead:
  general_conditions_pct: 10      # Site supervision, temporary facilities
  insurance_pct: 2.5              # Builder's risk, general liability
  permits_pct: 1.5                # Building permits, inspections
  bonding_pct: 1.0                # Performance/payment bonds

profit:
  default_pct: 8                  # Standard profit margin
  competitive_pct: 5              # Competitive bid situations
  negotiated_pct: 12              # Negotiated/sole-source

contingency:
  simple_pct: 5                   # Well-defined scope, familiar building type
  moderate_pct: 10                # Some unknowns, standard complexity
  complex_pct: 15                 # Significant unknowns, unusual building type
  renovation_pct: 20              # Renovation/remodel (hidden conditions)
```

### config/price-update-rules.yaml
```yaml
adjustments:
  concrete:
    weekly_variance_pct: 1        # Max ±1% per week
    annual_trend_pct: 3           # ~3% annual increase
  steel:
    weekly_variance_pct: 3        # More volatile
    annual_trend_pct: 2
  lumber:
    weekly_variance_pct: 5        # Most volatile
    annual_trend_pct: 4
  general:
    weekly_variance_pct: 1
    annual_trend_pct: 2.5

labor:
  annual_increase_pct: 3.5        # Average annual labor rate increase
  weekly_prorate: true            # Apply 1/52 of annual increase each week
```

### config/estimation-defaults.yaml
```yaml
waste_factors:
  concrete: 0.10                  # 10% waste
  lumber: 0.12                    # 12% waste (cuts, defects)
  drywall: 0.15                   # 15% waste (cuts, damage)
  roofing: 0.10
  electrical_wire: 0.15
  plumbing_pipe: 0.10
  paint: 0.08

productivity_factors:
  winter: 0.85                    # 15% productivity loss in winter
  summer: 1.0
  urban: 0.90                     # 10% productivity loss in dense urban areas
  rural: 1.0
  overtime: 0.75                  # Diminished returns on overtime hours

crew_sizes:
  concrete: 4
  framing: 3
  electrical: 2
  plumbing: 2
  hvac: 3
  drywall: 3
  roofing: 4
  painting: 2
```

---

## Sample Data

### data/projects/sample-office/scope.json
```json
{
  "project_id": "sample-office",
  "project_name": "Downtown Office Building",
  "building_type": "commercial_office",
  "location": {
    "city": "Austin",
    "state": "TX",
    "region": "south_central"
  },
  "dimensions": {
    "floors": 3,
    "floor_area_sqft": 5000,
    "total_sqft": 15000,
    "floor_height_ft": 12,
    "footprint_length_ft": 100,
    "footprint_width_ft": 50
  },
  "foundation": {
    "type": "slab_on_grade",
    "depth_ft": 1.5,
    "soil_type": "clay"
  },
  "structure": {
    "type": "steel_frame",
    "exterior_wall": "curtain_wall_glass",
    "interior_walls_lf": 800
  },
  "roof": {
    "type": "flat_membrane",
    "area_sqft": 5200
  },
  "systems": {
    "electrical": {
      "circuits": 120,
      "panels": 4,
      "fixtures": 300
    },
    "plumbing": {
      "fixtures": 30,
      "pipe_lf": 2000
    },
    "hvac": {
      "type": "central_air",
      "zones": 12,
      "tonnage": 45,
      "duct_lf": 3000
    }
  },
  "finishes": {
    "interior_wall_sqft": 19200,
    "flooring_sqft": 15000,
    "flooring_type": "mixed_carpet_tile",
    "ceiling_sqft": 15000,
    "ceiling_type": "suspended_acoustic"
  }
}
```

### data/price-db/materials.csv
```csv
category,item,unit,unit_price,last_updated
concrete,ready_mix_3000psi,cubic_yard,145.00,2026-03-24
concrete,rebar_#4,linear_foot,1.25,2026-03-24
concrete,rebar_#5,linear_foot,1.85,2026-03-24
concrete,wire_mesh,sqft,0.45,2026-03-24
steel,structural_w_beam,pound,0.95,2026-03-24
steel,structural_tube,pound,1.10,2026-03-24
steel,deck_corrugated,sqft,3.50,2026-03-24
lumber,2x4_spf_8ft,each,4.50,2026-03-24
lumber,2x6_spf_8ft,each,6.75,2026-03-24
lumber,plywood_3/4_4x8,sheet,52.00,2026-03-24
lumber,osb_7/16_4x8,sheet,18.50,2026-03-24
drywall,gypsum_1/2_4x8,sheet,12.50,2026-03-24
drywall,gypsum_5/8_fire_4x8,sheet,16.75,2026-03-24
drywall,joint_compound,bucket_5gal,18.00,2026-03-24
drywall,tape_500ft,roll,5.50,2026-03-24
roofing,tpo_membrane_60mil,sqft,1.85,2026-03-24
roofing,insulation_r30,sqft,2.10,2026-03-24
roofing,flashing_aluminum,linear_foot,3.25,2026-03-24
electrical,wire_12_2_romex,linear_foot,0.65,2026-03-24
electrical,wire_10_3,linear_foot,1.15,2026-03-24
electrical,conduit_3/4_emt,linear_foot,1.40,2026-03-24
electrical,panel_200a,each,450.00,2026-03-24
electrical,fixture_led_2x4,each,85.00,2026-03-24
electrical,fixture_recessed_6in,each,35.00,2026-03-24
plumbing,pipe_copper_3/4,linear_foot,4.50,2026-03-24
plumbing,pipe_pvc_4in,linear_foot,2.75,2026-03-24
plumbing,fixture_toilet,each,350.00,2026-03-24
plumbing,fixture_sink,each,275.00,2026-03-24
plumbing,fixture_urinal,each,425.00,2026-03-24
hvac,duct_galvanized_12in,linear_foot,8.50,2026-03-24
hvac,duct_flex_8in,linear_foot,3.75,2026-03-24
hvac,unit_5ton,each,8500.00,2026-03-24
hvac,thermostat_smart,each,225.00,2026-03-24
finishes,carpet_tile_commercial,sqft,3.50,2026-03-24
finishes,porcelain_tile_12x12,sqft,5.25,2026-03-24
finishes,paint_interior_gallon,gallon,38.00,2026-03-24
finishes,suspended_ceiling_2x4,sqft,2.75,2026-03-24
```

### data/price-db/regional-factors.csv
```csv
region,material_factor,notes
northeast,1.15,Higher shipping and material costs
southeast,0.95,Lower material costs
south_central,1.00,Baseline region
midwest,1.05,Moderate adjustment
mountain_west,1.10,Shipping premiums
pacific_west,1.20,High material and shipping costs
pacific_northwest,1.12,Moderate premium
```

### data/labor-rates/rates.csv
```csv
trade,task,hours_per_unit,unit,base_hourly_rate
concrete,forming,0.08,sqft,42.00
concrete,pouring,0.25,cubic_yard,45.00
concrete,finishing,0.06,sqft,48.00
framing,wall_stud,0.15,linear_foot,38.00
framing,joist,0.12,linear_foot,38.00
framing,rafter,0.18,linear_foot,40.00
electrical,rough_in,1.5,circuit,55.00
electrical,fixture_install,0.5,each,55.00
electrical,panel_install,8.0,each,60.00
plumbing,rough_in,2.0,fixture,52.00
plumbing,fixture_install,1.5,each,52.00
plumbing,pipe_run,0.15,linear_foot,50.00
hvac,duct_install,0.25,linear_foot,48.00
hvac,unit_install,16.0,each,55.00
hvac,controls,2.0,zone,50.00
drywall,hang,0.04,sqft,35.00
drywall,tape_finish,0.06,sqft,38.00
roofing,membrane,0.03,sqft,42.00
roofing,insulation,0.02,sqft,38.00
roofing,flashing,0.08,linear_foot,45.00
painting,interior,0.015,sqft,32.00
painting,exterior,0.02,sqft,35.00
```

### data/labor-rates/regional-rates.csv
```csv
region,labor_factor,notes
northeast,1.25,Strong unions higher rates
southeast,0.90,Lower labor costs
south_central,1.00,Baseline region
midwest,1.10,Moderate union presence
mountain_west,1.05,Growing market
pacific_west,1.35,High cost of living premium
pacific_northwest,1.15,Moderate premium
```

### data/price-db/equipment-rates.csv
```csv
equipment,daily_rate,mobilization_fee,notes
backhoe_medium,450,500,Standard excavation
excavator_large,800,1200,Deep foundation work
concrete_pump,1200,800,Multi-story pours
concrete_mixer,350,200,On-site mixing
crane_25ton,1500,2500,Steel erection and heavy lifts
crane_50ton,2800,4000,Multi-story steel
scissor_lift,175,100,Interior finishing
boom_lift,350,200,Exterior work
scaffolding,50,300,Per section per day
dumpster_30yd,25,150,Per day construction waste
generator_temp,85,100,Temporary power
```

### data/benchmarks/historical.csv
```csv
project_type,sqft,total_cost,cost_per_sqft,material_pct,labor_pct,equipment_pct,overhead_pct,region,year
commercial_office,12000,2100000,175,42,38,5,15,south_central,2025
commercial_office,20000,3400000,170,44,36,5,15,south_central,2025
commercial_office,8000,1520000,190,40,40,5,15,northeast,2025
commercial_retail,5000,750000,150,45,35,4,16,southeast,2025
commercial_retail,15000,2475000,165,43,37,5,15,midwest,2025
industrial_warehouse,30000,3600000,120,50,30,8,12,south_central,2025
industrial_warehouse,50000,5500000,110,52,28,8,12,pacific_west,2025
residential_multi,10000,2200000,220,38,42,4,16,pacific_west,2025
residential_multi,25000,4750000,190,40,40,5,15,south_central,2025
medical_clinic,6000,1380000,230,35,45,4,16,northeast,2026
education_k12,20000,3800000,190,40,40,5,15,midwest,2025
hospitality_hotel,40000,8400000,210,38,42,5,15,southeast,2026
```

---

## Scripts

| Script | Language | Purpose |
|---|---|---|
| `scripts/quantity-takeoff.py` | Python | Calculate material quantities from extracted scope using industry formulas |
| `scripts/price-lookup.py` | Python | Look up unit prices from CSV, apply regional factors, calculate extended costs |
| `scripts/equipment-calc.py` | Python | Determine equipment needs and rental durations from project scale |
| `scripts/refresh-prices.sh` | Bash | Weekly price database refresh with simulated market movement |
| `scripts/refresh-labor-rates.sh` | Bash | Weekly labor rate refresh with prorated annual increases |
| `scripts/collect-benchmarks.sh` | Bash | Monthly collection of completed estimates into benchmark database |

---

## Schedules

```yaml
schedules:
  - id: weekly-price-update
    cron: "0 6 * * 1"
    workflow_ref: update-prices
    enabled: true

  - id: monthly-benchmark
    cron: "0 8 1 * *"
    workflow_ref: monthly-benchmark
    enabled: true
```

---

## Key Design Decisions

1. **Command phases for math, agents for reasoning** — quantity calculations, price
   lookups, and equipment sizing are deterministic math best done in Python scripts.
   Agents handle the judgment calls: scope completeness, labor estimation with trade
   overlap reasoning, bid assembly with contingency decisions, and benchmark analysis.

2. **Opus for bid assembly** — the bid-assembler uses Opus because it must synthesize
   all cost data into a coherent, professional bid package while making judgment calls
   about contingency levels, formatting, and internal consistency. This is the highest-stakes
   phase where quality matters most.

3. **CSV price databases** — materials, labor rates, and equipment rates are stored as
   CSVs for simplicity and because they closely mirror how estimators work in practice.
   CSVs are easy to inspect, edit manually, and version-control.

4. **Regional adjustment layers** — material costs and labor rates have separate regional
   factor CSVs applied multiplicatively. This lets the same base database serve projects
   across different regions without duplicating data.

5. **Three-tier confidence routing** — the bid-assembler emits a confidence verdict.
   High/moderate confidence proceeds to benchmark comparison. Low confidence reworks
   back to labor estimation (the most judgment-dependent phase). This prevents submitting
   bids the system isn't confident about.

6. **Benchmark comparison as quality gate** — comparing against historical data catches
   systematic errors (e.g., a price lookup returning the wrong unit) that individual
   phases might miss. An "outlier" verdict reworks to bid assembly for review.

7. **Weekly price refresh cycle** — construction material prices (especially lumber and steel)
   are volatile. Weekly updates with simulated market movement keep the price database
   realistic. Old prices are archived for trend analysis.

8. **Sequential-thinking for labor estimation** — labor estimation involves reasoning about
   trade sequencing, crew efficiency, and overlap between trades. Sequential-thinking MCP
   helps the cost-analyst work through these complex interdependencies systematically.
