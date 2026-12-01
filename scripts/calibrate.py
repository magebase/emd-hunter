#!/usr/bin/env python3
"""Update the hunter's assumptions from real per-domain results.

Input CSV (GSC export joined with Adsterra/affiliate revenue):
    domain,impressions,clicks,revenue_usd,months_since_launch,monetization

Output: ~/.seo_fleet/emd_hunter/calibration.json
    {"base_ctr": 0.041, "p_fail": 0.5, "rpm_tiers": {"adsense_finance": 30.0},
     "sample_size": 2, "measured_at": "..."}

Only keys with enough evidence are written; the hunter keeps defaults for the rest.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MIN_MATURITY_MONTHS = 6
FAIL_CLICK_FLOOR = 10
MIN_RPM_CLICKS = 200


def calibrate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    impressions = sum(float(row.get("impressions") or 0) for row in rows)
    clicks = sum(float(row.get("clicks") or 0) for row in rows)
    calibration: dict[str, Any] = {"sample_size": len(rows),
                                   "measured_at": datetime.now(UTC).isoformat()}
    if impressions > 0 and clicks > 0:
        calibration["base_ctr"] = round(clicks / impressions, 4)

    mature = [
        row for row in rows
        if row.get("months_since_launch") is not None
        and float(row["months_since_launch"]) >= MIN_MATURITY_MONTHS
    ]
    if mature:
        failures = sum(1 for row in mature if float(row.get("clicks") or 0) < FAIL_CLICK_FLOOR)
        calibration["p_fail"] = round(failures / len(mature), 2)

    rpm_tiers: dict[str, float] = {}
    by_tier: dict[str, list[float]] = {}
    for row in rows:
        tier = str(row.get("monetization") or "").strip()
        if not tier:
            continue
        by_tier.setdefault(tier, []).append(row)
    for tier, tier_rows in by_tier.items():
        tier_clicks = sum(float(row.get("clicks") or 0) for row in tier_rows)
        tier_revenue = sum(float(row.get("revenue_usd") or 0) for row in tier_rows)
        if tier_clicks >= MIN_RPM_CLICKS:
            rpm_tiers[tier] = round(tier_revenue / tier_clicks * 1000, 2)
    if rpm_tiers:
        calibration["rpm_tiers"] = rpm_tiers
    return calibration


def main() -> int:
    parser = argparse.ArgumentParser(description="Calibrate emd-hunter from real domain results.")
    parser.add_argument("--csv", required=True)
    parser.add_argument("--out", default="~/.seo_fleet/emd_hunter/calibration.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    with Path(args.csv).open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    calibration = calibrate(rows)
    print(json.dumps(calibration, indent=2))
    if not args.dry_run:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(calibration, indent=2), encoding="utf-8")
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
