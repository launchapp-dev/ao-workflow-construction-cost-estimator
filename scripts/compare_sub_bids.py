#!/usr/bin/env python3
"""
compare_sub_bids.py — Ranks subcontractor bids by trade and flags outliers.

Usage: python3 scripts/compare_sub_bids.py <project-id>
Reads:  data/projects/<project-id>/sub-bids.json
Writes: data/projects/<project-id>/sub-bid-analysis.json
"""

import json
import sys
from pathlib import Path


def compare(project_id: str):
    base = Path(f"data/projects/{project_id}")
    sub_bids_path = base / "sub-bids.json"

    if not sub_bids_path.exists():
        print(f"No sub-bids.json found at {sub_bids_path}", file=sys.stderr)
        sys.exit(1)

    with open(sub_bids_path) as f:
        sub_bids = json.load(f)

    # Load internal estimate for comparison
    labor_path = base / "labor-costs.json"
    material_path = base / "material-costs.json"
    internal = {}
    if labor_path.exists():
        with open(labor_path) as f:
            labor = json.load(f)
            for trade, data in labor.get("by_trade", {}).items():
                internal[trade] = data.get("total_cost", 0)

    # Group by trade
    by_trade = {}
    for bid in sub_bids:
        trade = bid["trade"]
        if trade not in by_trade:
            by_trade[trade] = []
        by_trade[trade].append(bid)

    analysis = {"project_id": project_id, "trades": {}, "scope_miss_flags": [], "total_sub_cost": 0}

    for trade, bids in by_trade.items():
        bids_sorted = sorted(bids, key=lambda x: x["bid_amount"])
        amounts = [b["bid_amount"] for b in bids_sorted]
        low = amounts[0]
        high = amounts[-1]
        spread_pct = round((high - low) / low * 100, 1) if low else 0
        internal_cost = internal.get(trade, 0)

        flags = []
        if spread_pct > 20:
            flags.append(f"Wide spread {spread_pct}% — likely scope misalignment")
        if internal_cost and low < internal_cost * 0.75:
            flags.append(f"Low bid ${low:,.0f} is < 75% of internal estimate ${internal_cost:,.0f} — possible scope miss")
            analysis["scope_miss_flags"].append({"trade": trade, "low_bid": low, "internal": internal_cost})

        analysis["trades"][trade] = {
            "bid_count": len(bids),
            "apparent_low": bids_sorted[0]["sub_name"],
            "low_bid": low,
            "high_bid": high,
            "spread_pct": spread_pct,
            "internal_estimate": internal_cost,
            "variance_from_internal_pct": round((low - internal_cost) / internal_cost * 100, 1) if internal_cost else None,
            "flags": flags,
            "ranked_bids": bids_sorted,
        }
        analysis["total_sub_cost"] += low

    out_path = base / "sub-bid-analysis.json"
    with open(out_path, "w") as f:
        json.dump(analysis, f, indent=2)

    print(f"Sub-bid analysis for {project_id}:")
    for trade, data in analysis["trades"].items():
        flag_str = " ⚠" if data["flags"] else ""
        print(f"  {trade:<25} Low: ${data['low_bid']:>10,.0f}  ({data['bid_count']} bids){flag_str}")
    print(f"\n  Total apparent low bid: ${analysis['total_sub_cost']:,.0f}")
    print(f"  Scope miss flags:       {len(analysis['scope_miss_flags'])}")
    print(f"Written to {out_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/compare_sub_bids.py <project-id>", file=sys.stderr)
        sys.exit(1)
    compare(sys.argv[1])
