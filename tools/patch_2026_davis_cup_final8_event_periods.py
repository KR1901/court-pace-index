#!/usr/bin/env python3
"""One-time, idempotent repair for the 2026 Davis Cup Final 8 event-period mapping.

The verified ATP Results Archive period is 23–29 November 2026 in Bologna, Italy.
The Italy–Czechia Final 8 record already carries that window. This migration attaches
the two other ATP Final 8 tie source IDs to that same tournament period; it does not
fetch external data, infer dates, or change any calculation rule.

Remove this helper after the repaired registry has been committed. The regression
test remains permanently in test_atp_event_periods.py.
"""
from __future__ import annotations

import json
from pathlib import Path

from atp_event_periods import EventPeriodError, load_event_periods

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "atp_event_periods.json"
EXPECTED_EVENT = "atp-2026-2026-M-DC-2026-FLS-M-ITA-CZE-01"
EXPECTED_SOURCE = "2026-M-DC-2026-FLS-M-ITA-CZE-01"
MISSING_SOURCE_IDS = (
    "2026-M-DC-2026-FLS-M-GBR-ESP-01",
    "2026-M-DC-2026-FLS-M-ITA-ESP-01",
)


def main() -> None:
    payload = json.loads(REGISTRY.read_text(encoding="utf-8"))
    records = payload.get("records")
    if payload.get("schemaVersion") != 1 or not isinstance(records, list):
        raise EventPeriodError("unexpected ATP event-period registry schema")

    candidates = [
        row for row in records
        if row.get("season") == 2026
        and row.get("eventId") == EXPECTED_EVENT
        and row.get("tournamentId") == "daviscupfinal8"
        and row.get("startDate") == "2026-11-23"
        and row.get("endDate") == "2026-11-29"
        and row.get("timeZone") == "Europe/Rome"
        and row.get("sourceKind") == "results_archive"
        and row.get("dateStatus") == "actual"
        and row.get("sourceUrl") == "https://www.atptour.com/en/scores/results-archive?year=2026"
    ]
    if len(candidates) != 1:
        raise EventPeriodError(
            f"expected exactly one verified 2026 Davis Cup Final 8 period; found {len(candidates)}"
        )
    target = candidates[0]
    source_ids = target.get("sourceEventIds")
    if not isinstance(source_ids, list) or EXPECTED_SOURCE not in source_ids:
        raise EventPeriodError("verified Italy–Czechia Final 8 source ID is missing")

    mappings = {}
    for row in records:
        for source_id in row.get("sourceEventIds", []):
            key = (row.get("season"), source_id)
            if key in mappings:
                raise EventPeriodError(f"duplicate source ID mapping already exists: {key}")
            mappings[key] = row

    added = []
    for source_id in MISSING_SOURCE_IDS:
        existing = mappings.get((2026, source_id))
        if existing is not None and existing is not target:
            raise EventPeriodError(
                f"{source_id} is already mapped to a different ATP event period"
            )
        if source_id not in source_ids:
            source_ids.append(source_id)
            added.append(source_id)

    if not added:
        print("Davis Cup Final 8 event-period mapping already repaired; no change.")
        return

    temp = REGISTRY.with_suffix(REGISTRY.suffix + ".tmp")
    temp.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    try:
        validated = load_event_periods(temp, require_non_empty=True)
        for source_id in (EXPECTED_SOURCE, *MISSING_SOURCE_IDS):
            period = validated["by_source_id"].get((2026, source_id))
            if period is None or period["eventId"] != EXPECTED_EVENT:
                raise EventPeriodError(f"post-write validation failed for {source_id}")
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    temp.replace(REGISTRY)
    print(
        "Repaired 2026 Davis Cup Final 8 source IDs: "
        + ", ".join(added)
        + f"; registry editions={len(validated['records'])}."
    )


if __name__ == "__main__":
    main()
