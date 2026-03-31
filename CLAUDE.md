# Construction Cost Estimator — Agent Context

## What This Repo Does

Automated pipeline that takes a project scope JSON and produces a professional bid package:
1. Parses scope into CSI division quantities
2. Applies industry-standard quantity formulas (concrete CY, steel tons, framing LF/BF)
3. Prices materials from `data/price-db/materials-current.csv` with regional indices
4. Estimates labor hours by trade using `data/labor-rates/production-rates.json`
5. Calculates equipment rental based on project scale and duration
6. Assembles bid with overhead/profit/contingency via Opus agent
7. Validates against `data/benchmarks/historical-projects.json`

## Key File Conventions

- Each project lives under `data/projects/<project-id>/`
- Intermediate files: `parsed-scope.json` → `quantity-takeoff.json` → `material-costs.json` + `labor-costs.json` + `equipment-costs.json` → `aggregated-costs.json` → `final-bid.json`
- Final deliverables go to `reports/<project-id>-bid-package.md`
- All JSON files use consistent `project_id` field for traceability

## CSI Division Reference

| Division | Scope |
|---|---|
| 02 | Sitework, earthwork, excavation |
| 03 | Concrete — forming, placing, finishing, rebar |
| 05 | Metals — structural steel, decking, misc metals |
| 06 | Wood framing and rough carpentry |
| 07 | Thermal and moisture protection — roofing, insulation, waterproofing |
| 08 | Doors, frames, hardware, glazing |
| 09 | Finishes — drywall, ceilings, flooring, painting |
| 15 | Mechanical — HVAC, plumbing, fire protection |
| 16 | Electrical — service, distribution, lighting |

## Quantity Formulas (industry standard)

```
Concrete slab:   area_sf × thickness_ft / 27 = CY × 1.03 waste
Concrete wall:   perimeter_lf × height_ft × thickness_ft / 27 = CY × 1.05 waste
Rebar:           concrete_CY × reinforcement_ratio_tons_per_CY
Steel frame:     member_LF × weight_lbs_per_LF / 2000 = tons
Wall framing:    perimeter_lf × height_ft / 1.33 studs + plates
Floor framing:   area_sf / joist_spacing_ft × 1.15
Drywall:         (wall_sf + ceiling_sf) × 1.10 / 32 = sheets (4×8)
Roofing:         roof_sf / 100 = squares × 1.12 (cuts)
```

## Markup Structure (from config/markup-config.yaml)

```
Direct costs = materials + labor + equipment
General conditions: 10% of direct
Insurance:          2.5% of direct
Permits:            1.5% of direct
Bonding:            1.0% of direct
──────────────────────────────────────
Overhead subtotal: 15% of direct

Profit:             8% of (direct + overhead)  [default]
Contingency:        5-20% of total (based on scope complexity)
──────────────────────────────────────
TOTAL BID = direct + overhead + profit + contingency
```

## Data Files

| File | Format | Key Fields |
|---|---|---|
| `data/price-db/materials-current.csv` | CSV | material_code, unit, base_price_usd |
| `data/price-db/regional-indices.json` | JSON | by_state[state_code].index |
| `data/price-db/equipment-rates.json` | JSON | equipment[].weekly_rate, mobilization_cost |
| `data/labor-rates/production-rates.json` | JSON | operation, unit, hours_per_unit, crew_composition |
| `data/labor-rates/wage-rates.json` | JSON | by_state[state].trade.journeyman_rate + burden_rate |
| `data/benchmarks/historical-projects.json` | JSON | project_type, gross_sf, cost_per_sf, region |

## Confidence Levels

- **high**: scope_completeness ≥ 85%, ≤ 3 low-confidence takeoff items, all materials priced
- **moderate**: scope_completeness 75-84%, 4-8 low-confidence items, minor unpriced materials
- **low**: scope_completeness < 75%, > 8 low-confidence items, or major unpriced categories
- **insufficient-data**: fundamentally incomplete scope — stop and request more information

## Agent Handoff Protocol

Each agent phase reads the previous phase's JSON output and writes its own. Always write the
output file BEFORE returning the JSON result. If a file from a prior phase is missing, write a
warning to stderr and use an empty placeholder — do not crash the pipeline.

The `project_id` in the task title IS the directory name under `data/projects/`. Never hardcode
a project path — always derive it from the subject_title template variable passed by AO.
