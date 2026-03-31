#!/usr/bin/env python3
"""
aggregate_costs.py — Aggregates material, labor, and equipment costs into a
combined cost summary for a construction project.

Usage: python3 scripts/aggregate_costs.py <project-id>
"""

import json
import sys
from pathlib import Path


def load_json(path: Path) -> dict:
    if not path.exists():
        print(f"WARNING: {path} not found, using empty dict", file=sys.stderr)
        return {}
    with open(path) as f:
        return json.load(f)


def aggregate(project_id: str) -> dict:
    base = Path(f"data/projects/{project_id}")
    base.mkdir(parents=True, exist_ok=True)

    material = load_json(base / "material-costs.json")
    labor = load_json(base / "labor-costs.json")
    equipment = load_json(base / "equipment-costs.json")

    material_total = material.get("material_cost_total", 0)
    labor_total = labor.get("total_labor_cost", 0)
    equipment_total = equipment.get("total_equipment_cost", 0)
    direct_total = material_total + labor_total + equipment_total

    # Build CSI division rollup
    division_rollup = {}

    for item in material.get("line_items", []):
        div = item.get("csi_division", "00")
        if div not in division_rollup:
            division_rollup[div] = {"material": 0, "labor": 0, "equipment": 0}
        division_rollup[div]["material"] += item.get("extended_cost", 0)

    for item in labor.get("line_items", []):
        div = item.get("csi_division", "00")
        if div not in division_rollup:
            division_rollup[div] = {"material": 0, "labor": 0, "equipment": 0}
        division_rollup[div]["labor"] += item.get("extended_cost", 0)

    for item in equipment.get("equipment_items", []):
        div = "01"  # General conditions
        if div not in division_rollup:
            division_rollup[div] = {"material": 0, "labor": 0, "equipment": 0}
        division_rollup[div]["equipment"] += item.get("total_cost", 0)

    # Compute division totals
    for div in division_rollup:
        d = division_rollup[div]
        d["total"] = d["material"] + d["labor"] + d["equipment"]
        d["pct_of_direct"] = round(d["total"] / direct_total * 100, 1) if direct_total else 0

    result = {
        "project_id": project_id,
        "material_cost_total": material_total,
        "labor_cost_total": labor_total,
        "equipment_cost_total": equipment_total,
        "direct_cost_total": direct_total,
        "material_pct": round(material_total / direct_total * 100, 1) if direct_total else 0,
        "labor_pct": round(labor_total / direct_total * 100, 1) if direct_total else 0,
        "equipment_pct": round(equipment_total / direct_total * 100, 1) if direct_total else 0,
        "division_rollup": division_rollup,
        "pricing_confidence": material.get("pricing_confidence", 0),
        "total_crew_hours": labor.get("total_crew_hours", 0),
        "construction_duration_weeks": equipment.get("construction_duration_weeks", 0),
    }

    out_path = base / "aggregated-costs.json"
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)

    print(f"Aggregated costs for {project_id}:")
    print(f"  Materials:  ${material_total:>12,.0f}")
    print(f"  Labor:      ${labor_total:>12,.0f}")
    print(f"  Equipment:  ${equipment_total:>12,.0f}")
    print(f"  ─────────────────────────────")
    print(f"  Direct:     ${direct_total:>12,.0f}")
    print(f"Written to {out_path}")

    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/aggregate_costs.py <project-id>", file=sys.stderr)
        sys.exit(1)
    aggregate(sys.argv[1])
