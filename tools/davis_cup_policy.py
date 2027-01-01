"""Publication policy for source-validated Davis Cup Surface Speed calculations."""

from datetime import date

# Historical overall Davis Cup years have been validated against the licensed archive.
VALIDATED_HISTORICAL_DAVIS_CUP_YEARS = frozenset(range(2016, 2025))

# The 2026 season is now a validated historical TML snapshot. Keep its provenance
# requirement explicit when the policy rolls forward to later current seasons.
VALIDATED_TML_DAVIS_CUP_YEARS = frozenset({2026})

# Current-season phases require the annual TML ATP CSV and ongoing supplement.
TML_DAVIS_CUP_SOURCE = "TennisMyLife ATP Match Database + ongoing_tourneys.csv"
# The completed prior-year export is published as a standalone historical annual CSV.
TML_HISTORICAL_DAVIS_CUP_SOURCE = "TennisMyLife ATP Match Database (historical annual CSV)"


def is_supported_davis_cup_calculation_year(
    tournament_id: str,
    season: int | str,
    source: str | None = None,
    current_year: int | None = None,
) -> bool:
    """Return whether a tournament-phase/season may publish a source-supported CALC reading.

    Historical 2016–2024 overall Davis Cup snapshots retain their established policy.
    Completed TML seasons may use the validated historical annual CSV after rollover;
    the active season still requires the annual feed plus ongoing Davis Cup supplement.
    """
    event_id = str(tournament_id).casefold()
    if event_id not in {"daviscup", "daviscupfinal8"}:
        return True
    try:
        year = int(season)
        active_year = date.today().year if current_year is None else int(current_year)
    except (TypeError, ValueError):
        return False

    if event_id == "daviscup" and year in VALIDATED_HISTORICAL_DAVIS_CUP_YEARS:
        return True
    # A completed annual TML snapshot is a validated historical source. A live
    # season still requires the annual feed plus the current ongoing Davis Cup supplement.
    if min(VALIDATED_TML_DAVIS_CUP_YEARS) <= year <= active_year:
        if year == active_year:
            return source == TML_DAVIS_CUP_SOURCE
        return source in {TML_DAVIS_CUP_SOURCE, TML_HISTORICAL_DAVIS_CUP_SOURCE}
    return False


def validate_current_season_davis_cup(
    history: dict,
    audit: dict | None,
    current_year: int,
) -> dict[str, str | int]:
    """Validate current-season Davis Cup only when a validated current source exists.

    Early-season runs may legitimately have no current-year archive file or no
    TML Davis Cup supplement yet. They must not fail merely because no ties have
    been played. Once a validated source is present, the overall and phase counts
    must reconcile, and a CALC rating is required exactly when a phase has valid
    completed match statistics.
    """
    season = str(int(current_year))
    season_sources = history.get("season_sources") or {}
    season_source = season_sources.get(season)
    if audit is None:
        if season_source == TML_DAVIS_CUP_SOURCE:
            raise RuntimeError(
                f"{season} uses the validated TML Davis Cup source but has no coverage audit"
            )
        return {
            "status": "not_available",
            "season": int(current_year),
            "message": "No current-season Davis Cup audit is available yet; no rating is required.",
        }
    if not isinstance(audit, dict):
        raise RuntimeError(f"{season} Davis Cup coverage audit is not an object")

    source = audit.get("source")
    validated = audit.get("validatedSource") is True
    events = (history.get("seasons") or {}).get(season) or {}
    if not validated:
        if source == TML_DAVIS_CUP_SOURCE or season_source == TML_DAVIS_CUP_SOURCE:
            raise RuntimeError(f"{season} TML Davis Cup source provenance is inconsistent")
        for event_id in ("daviscup", "daviscupfinal8"):
            values = events.get(event_id)
            if isinstance(values, dict) and values.get("speed") is not None:
                raise RuntimeError(
                    f"{season}/{event_id} has a Davis Cup rating without a validated TML source"
                )
        return {
            "status": "source_not_validated",
            "season": int(current_year),
            "message": f"Current Davis Cup source is not the validated TML annual + ongoing feed ({source or 'unknown'}); no phase rating is expected.",
        }

    if source != TML_DAVIS_CUP_SOURCE or season_source != TML_DAVIS_CUP_SOURCE:
        raise RuntimeError(f"{season} validated Davis Cup audit does not match the season source")

    count_keys = (
        "sourceRowsAfterMerge",
        "excludedDoubles",
        "rowsWithoutPlayerIds",
        "identifiedSingles",
        "scorelessSingles",
        "walkoverOrNoPlaySingles",
        "completedPlayedSingles",
        "completedWithValidServeStats",
        "completedMissingServeStats",
        "completedMalformedStats",
    )

    def check_counts(label: str, values: dict) -> None:
        for key in count_keys:
            count = values.get(key, 0)
            if not isinstance(count, int) or count < 0:
                raise RuntimeError(f"{season} {label} has invalid {key}={count!r}")
        if values.get("sourceRowsAfterMerge", 0) != (
            values.get("excludedDoubles", 0)
            + values.get("rowsWithoutPlayerIds", 0)
            + values.get("identifiedSingles", 0)
        ):
            raise RuntimeError(f"{season} {label} source rows do not reconcile")
        if values.get("identifiedSingles", 0) != (
            values.get("completedPlayedSingles", 0)
            + values.get("scorelessSingles", 0)
            + values.get("walkoverOrNoPlaySingles", 0)
        ):
            raise RuntimeError(f"{season} {label} identified singles do not reconcile")
        if values.get("completedPlayedSingles", 0) != (
            values.get("completedWithValidServeStats", 0)
            + values.get("completedMissingServeStats", 0)
            + values.get("completedMalformedStats", 0)
        ):
            raise RuntimeError(f"{season} {label} played singles do not reconcile")

    check_counts("Davis Cup overall", audit)
    phases = audit.get("phases") or {}
    phase_specs = (
        ("restOfDavisCup", "daviscup", "earlier Davis Cup"),
        ("final8", "daviscupfinal8", "Final 8"),
    )
    phase_summaries = []
    for phase_key, event_id, label in phase_specs:
        phase = phases.get(phase_key)
        if not isinstance(phase, dict):
            raise RuntimeError(f"{season} Davis Cup audit is missing the {label} phase")
        check_counts(label, phase)
        for key in count_keys:
            if audit.get(key, 0) != (
                phases.get("restOfDavisCup", {}).get(key, 0)
                + phases.get("final8", {}).get(key, 0)
            ):
                raise RuntimeError(f"{season} Davis Cup phase totals do not reconcile for {key}")

        valid_matches = phase.get("completedWithValidServeStats", 0)
        rating = events.get(event_id)
        if valid_matches > 0:
            if not isinstance(rating, dict) or rating.get("speed") is None:
                raise RuntimeError(
                    f"{season}/{event_id} has {valid_matches} valid source matches but no CALC rating"
                )
            if rating.get("matches") != valid_matches:
                raise RuntimeError(
                    f"{season}/{event_id} CALC match count differs from its valid source population"
                )
            if rating.get("adjustedServerSides") != valid_matches * 2:
                raise RuntimeError(
                    f"{season}/{event_id} adjusted-side coverage is incomplete"
                )
        elif isinstance(rating, dict) and rating.get("speed") is not None:
            raise RuntimeError(
                f"{season}/{event_id} has a CALC rating but no valid completed source matches"
            )
        phase_summaries.append(f"{label}: {valid_matches} valid-stat matches")

    return {
        "status": "validated",
        "season": int(current_year),
        "message": "; ".join(phase_summaries),
    }

def public_davis_cup_provenance(history: dict | None) -> dict:
    """Return the per-season Davis Cup source and audit carried by the app dataset.

    The current-season source description is not sufficient to verify a completed
    season after rollover. Preserve the exact season-level source and its coverage
    audit so downstream release checks can validate historical phase readings.
    """
    history = history if isinstance(history, dict) else {}
    season_sources = history.get("season_sources")
    coverage = history.get("davis_cup_coverage")
    return {
        "seasonSources": {
            str(season): source
            for season, source in (season_sources.items() if isinstance(season_sources, dict) else [])
            if isinstance(source, str) and source
        },
        "coverage": {
            str(season): audit
            for season, audit in (coverage.items() if isinstance(coverage, dict) else [])
            if isinstance(audit, dict)
        },
    }

