#!/usr/bin/env python3
"""Issue #38 category audit: strict chronological CALC vs retrospective LOEO sensitivities.

This research-only program never writes production ratings. It uses the checked-in ATP
event-period registry and the exact strict production helpers, then compares:
  1. chronological production CALC;
  2. retrospective full-season target-excluded LOEO (including later same-season events);
  3. cross-fitted anchor sensitivity (chronological target raw score divided by independently
     scored, source-verified earlier-event anchors).

Davis Cup and Next Gen remain target-only. Laver Cup is reported separately but retains
whatever production training/anchor eligibility its current policy gives it.
"""
import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

import compute_speed
from chronological_loeo_study import event_metrics, cross_fitted_normalisation


START_YEAR = 2016
HOLDOUT_YEAR = 2026
BOOTSTRAP_SEED = 3812026
CATEGORY_EVENT_IDS = {
    "ATP Finals": {"atpfinals"},
    "Grand Slams": {"ausopen", "rolandgarros", "wimbledon", "usopen"},
    "Masters 1000": {
        "indianwells", "miami", "montecarlo", "madrid", "rome",
        "canada", "cincinnati", "shanghai", "paris",
    },
    "Laver Cup": {"lavercup"},
    "Next Gen ATP Finals": {"nextgen"},
    "Davis Cup — earlier ties": {"daviscup"},
    "Davis Cup — Final 8": {"daviscupfinal8"},
}
LOW_SAMPLE_250_THRESHOLD = compute_speed.MIN_NORMALISER_SERVER_SIDES


def _is_doubles(row):
    names = (row.get("winner_name") or "", row.get("loser_name") or "")
    return any("/" in name or " & " in name or " and " in name.casefold() for name in names)


def grouped_target_rows(rows, year, source):
    """Group scoreable ATP and source-validated target-only events by app event ID."""
    groups = defaultdict(list)
    for row in compute_speed.valid_rows(rows):
        level = str(row.get("tourney_level") or "").strip()
        if level not in compute_speed.TARGET_LEVELS or (level == "D" and _is_doubles(row)):
            continue
        event_id = compute_speed._row_tournament_id(row)
        if not event_id:
            continue
        if event_id in {"daviscup", "daviscupfinal8"}:
            if not compute_speed.is_supported_davis_cup_calculation_year(event_id, year, source=source):
                continue
        if level == "D" and event_id not in {"daviscup", "daviscupfinal8"}:
            continue
        groups[event_id].append(row)
    return groups


def grouped_target_chronology_rows(rows, year, source):
    """Keep identified singles rows, including missing-stat rows, as date evidence."""
    groups = defaultdict(list)
    for row in rows:
        level = str(row.get("tourney_level") or "").strip()
        if level not in compute_speed.TARGET_LEVELS or (level == "D" and _is_doubles(row)):
            continue
        event_id = compute_speed._row_tournament_id(row)
        if not event_id:
            continue
        if event_id in {"daviscup", "daviscupfinal8"}:
            if not compute_speed.is_supported_davis_cup_calculation_year(event_id, year, source=source):
                continue
        if level == "D" and event_id not in {"daviscup", "daviscupfinal8"}:
            continue
        groups[event_id].append(row)
    return groups


def completed_standard_event_ids_before_target(chronology_groups, target_event_id, target_period, year, registry):
    """Admit only complete, official ATP standard editions before the target's start."""
    completed = set()
    by_source = registry.get("by_source_id", {})
    for event_id, event_rows in chronology_groups.items():
        # The official registry is edition- and season-specific. Let it exclude the
        # actual target edition in the current season, but keep a prior-year edition
        # of the same tournament eligible for the documented prior-season fallback.
        if event_id in compute_speed.CALC_TARGET_ONLY_EVENT_IDS:
            continue
        source_ids = {
            str(row.get("tourney_id") or "").strip()
            for row in event_rows
            if str(row.get("tourney_id") or "").strip()
        }
        if not source_ids:
            continue
        source_periods = [
            by_source.get((int(year), source_id))
            for source_id in source_ids
        ]
        if any(
            period is None or period.get("tournamentId") != event_id
            for period in source_periods
        ):
            continue
        if all(compute_speed.completed_before(period, target_period) for period in source_periods):
            completed.add(event_id)
    return completed


def classify_event(event_id, source_levels, adjusted_server_sides=None):
    """Deterministic category assignment; the low-sample threshold is fixed at 20 sides."""
    for label, event_ids in CATEGORY_EVENT_IDS.items():
        if event_id in event_ids:
            return label
    levels = set(source_levels)
    if "250" in levels:
        if adjusted_server_sides is None:
            return "ATP 250 — sample unavailable"
        if adjusted_server_sides < LOW_SAMPLE_250_THRESHOLD:
            return "ATP 250 — low sample (<20 adjusted sides)"
        return "ATP 250 — 20+ adjusted sides"
    if "500" in levels:
        return "ATP 500"
    if "A" in levels:
        return "ATP Tour — legacy level A (250/500 not separated)"
    return "Other standard ATP"


def _finite_values(values):
    return [float(value) for value in values if isinstance(value, (int, float)) and math.isfinite(value)]


def _distribution(values):
    values = _finite_values(values)
    if not values:
        return {"n": 0, "mean": None, "median": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
    }


def _midranks(values):
    ordered = sorted(values.items(), key=lambda item: (item[1], item[0]))
    ranks = {}
    i = 0
    while i < len(ordered):
        j = i + 1
        while j < len(ordered) and ordered[j][1] == ordered[i][1]:
            j += 1
        rank = ((i + 1) + j) / 2.0
        for key, _ in ordered[i:j]:
            ranks[key] = rank
        i = j
    return ranks


def spearman_correlation(left, right):
    keys = sorted(set(left) & set(right))
    if len(keys) < 2:
        return None
    x = _midranks({key: left[key] for key in keys})
    y = _midranks({key: right[key] for key in keys})
    mean_x = statistics.fmean(x.values())
    mean_y = statistics.fmean(y.values())
    numerator = sum((x[key] - mean_x) * (y[key] - mean_y) for key in keys)
    denom_x = math.sqrt(sum((x[key] - mean_x) ** 2 for key in keys))
    denom_y = math.sqrt(sum((y[key] - mean_y) ** 2 for key in keys))
    if denom_x == 0 or denom_y == 0:
        return None
    return numerator / (denom_x * denom_y)


def rank_diagnostics(items, left_method, right_method):
    by_year = defaultdict(list)
    for item in items:
        left = item[left_method]["rating"]
        right = item[right_method]["rating"]
        if left is not None and right is not None:
            by_year[item["year"]].append(item)
    correlations = []
    reversals = 0
    comparable_pairs = 0
    season_rows = []
    for year, year_items in sorted(by_year.items()):
        left = {item["event"]: item[left_method]["rating"] for item in year_items}
        right = {item["event"]: item[right_method]["rating"] for item in year_items}
        correlation = spearman_correlation(left, right)
        if correlation is not None:
            correlations.append(correlation)
        season_reversals = 0
        season_pairs = 0
        for index, first in enumerate(year_items):
            for second in year_items[index + 1:]:
                left_delta = first[left_method]["rating"] - second[left_method]["rating"]
                right_delta = first[right_method]["rating"] - second[right_method]["rating"]
                if abs(left_delta) < 1e-12 or abs(right_delta) < 1e-12:
                    continue
                season_pairs += 1
                if left_delta * right_delta < 0:
                    season_reversals += 1
        reversals += season_reversals
        comparable_pairs += season_pairs
        season_rows.append({
            "year": year,
            "events": len(year_items),
            "spearman": correlation,
            "reversals": season_reversals,
            "comparablePairs": season_pairs,
        })
    return {
        "meanSeasonSpearman": statistics.fmean(correlations) if correlations else None,
        "seasonsWithRankComparison": len(correlations),
        "pairwiseRankingReversals": reversals,
        "comparableEventPairs": comparable_pairs,
        "pairwiseReversalRate": reversals / comparable_pairs if comparable_pairs else None,
        "bySeason": season_rows,
        "note": "Within-season comparisons only; single-event cohorts have no within-cohort ranking pairs.",
    }


def _bootstrap_differences(items, left_method, right_method, iterations, seed):
    """Paired event-season bootstrap stratified by season, preserving each season's n."""
    paired = [
        item for item in items
        if item[left_method]["rating"] is not None and item[right_method]["rating"] is not None
    ]
    by_year = defaultdict(list)
    for item in paired:
        by_year[item["year"]].append(item)
    if len(paired) < 5 or len(by_year) < 3 or iterations < 1:
        return {
            "iterations": 0,
            "status": "not_estimated_small_cohort",
            "reason": "Requires at least 5 paired event-seasons across at least 3 seasons.",
        }

    differences = []
    absolute_differences = []
    for item in paired:
        delta = item[right_method]["rating"] - item[left_method]["rating"]
        differences.append(delta)
        absolute_differences.append(abs(delta))

    rng = random.Random(seed)
    signed_draws = []
    absolute_draws = []
    years = sorted(by_year)
    for _ in range(iterations):
        # Resample season clusters first, then paired event-seasons within each selected
        # season. This preserves the original season-stratum size while retaining
        # between-season variation for one-event cohorts such as ATP Finals and Next Gen.
        sampled_years = rng.choices(years, k=len(years))
        sampled = []
        for year in sampled_years:
            stratum = by_year[year]
            sampled.extend(rng.choices(stratum, k=len(stratum)))
        deltas = [
            item[right_method]["rating"] - item[left_method]["rating"]
            for item in sampled
        ]
        signed_draws.append(statistics.fmean(deltas))
        absolute_draws.append(statistics.fmean(abs(value) for value in deltas))

    def interval(draws):
        draws.sort()
        def percentile(q):
            position = q * (len(draws) - 1)
            lower = int(math.floor(position))
            upper = int(math.ceil(position))
            return draws[lower] + (draws[upper] - draws[lower]) * (position - lower)
        return [percentile(0.025), percentile(0.975)]

    return {
        "iterations": iterations,
        "status": "estimated",
        "pairedEventSeasons": len(paired),
        "seasons": len(by_year),
        "meanSignedDifferenceRightMinusLeft": statistics.fmean(differences),
        "meanSignedDifference95CI": interval(signed_draws),
        "meanAbsoluteDifference": statistics.fmean(absolute_differences),
        "meanAbsoluteDifference95CI": interval(absolute_draws),
        "method": "paired-season-cluster-bootstrap-within-season-event-resampling",
        "resampledSeasonClusters": len(years),
    }


def _method_coverage(items, method):
    methods = [item[method] for item in items]
    matches = sum(value["matches"] for value in methods)
    profile_training_matches = sum(
        item["profileTrainingMatches"].get(
            "retrospective" if method == "retrospective" else "chronological", 0,
        )
        for item in items
    )
    adjusted = sum(value["adjustedServerSides"] for value in methods)
    total_sides = sum(value["totalServerSides"] for value in methods)
    server_matched = sum(value["serverProfilesMatched"] for value in methods)
    returner_matched = sum(value["returnerProfilesMatched"] for value in methods)
    server_fallback = sum(value["serverProfilesFallback"] for value in methods)
    returner_fallback = sum(value["returnerProfilesFallback"] for value in methods)
    profile_opportunities = server_matched + returner_matched + server_fallback + returner_fallback
    profile_fallbacks = server_fallback + returner_fallback
    return {
        "matches": matches,
        "profileTrainingMatches": profile_training_matches,
        "totalServerSides": total_sides,
        "adjustedServerSides": adjusted,
        "adjustedSideCoverage": adjusted / total_sides if total_sides else None,
        "serverProfilesMatched": server_matched,
        "returnerProfilesMatched": returner_matched,
        "serverProfilesFallback": server_fallback,
        "returnerProfilesFallback": returner_fallback,
        "profileFallbackUses": profile_fallbacks,
        "profileFallbackRate": (
            profile_fallbacks / profile_opportunities if profile_opportunities else None
        ),
        "tourPriorServerSideUses": sum(value["tourPriorServerSideUses"] for value in methods),
        "tourPriorReturnerSideUses": sum(value["tourPriorReturnerSideUses"] for value in methods),
        "careerHistoryServerSides": sum(value["careerHistoryServerSides"] for value in methods),
        "careerHistoryReturnerSides": sum(value["careerHistoryReturnerSides"] for value in methods),
        "servicePoints": sum(value["totalServicePoints"] for value in methods),
        "weightedLogLossPerServicePoint": (
            sum(value["logLoss"] for value in methods) /
            sum(value["totalServicePoints"] for value in methods)
            if sum(value["totalServicePoints"] for value in methods) else None
        ),
    }


def summarize_category(items, bootstrap_iterations=2000, seed=BOOTSTRAP_SEED):
    comparisons = {
        "retrospective_vs_chronological": ("retrospective", "chronological"),
        "chronological_vs_cross_fitted_anchor": ("chronological", "crossFitted"),
    }
    result = {
        "eventSeasons": len(items),
        "seasons": len({item["year"] for item in items}),
        "tournaments": sorted({item["event"] for item in items}),
        "matchSample": sum(item["matches"] for item in items),
        "coverage": {
            method: _method_coverage(items, method)
            for method in ("retrospective", "chronological", "crossFitted")
        },
        "normalisationAnchorDistribution": {
            method: {
                "normalisation": _distribution(item[method]["normalisation"] for item in items),
                "anchorEvents": _distribution(item[method]["normalisationAnchorEvents"] for item in items),
                "anchorMatches": _distribution(item[method]["normalisationAnchorMatches"] for item in items),
                "anchorAdjustedServerSides": _distribution(
                    item[method]["normalisationAnchorAdjustedServerSides"] for item in items
                ),
            }
            for method in ("retrospective", "chronological", "crossFitted")
        },
        "comparisons": {},
    }
    for index, (label, (left, right)) in enumerate(comparisons.items()):
        paired = [
            item for item in items
            if item[left]["rating"] is not None and item[right]["rating"] is not None
        ]
        deltas = [item[right]["rating"] - item[left]["rating"] for item in paired]
        abs_deltas = [abs(value) for value in deltas]
        result["comparisons"][label] = {
            "pairedEventSeasons": len(paired),
            "meanSignedDeltaRightMinusLeft": (
                statistics.fmean(deltas) if deltas else None
            ),
            "medianSignedDeltaRightMinusLeft": (
                statistics.median(deltas) if deltas else None
            ),
            "meanAbsoluteRatingDelta": (
                statistics.fmean(abs_deltas) if abs_deltas else None
            ),
            "medianAbsoluteRatingDelta": (
                statistics.median(abs_deltas) if abs_deltas else None
            ),
            "rankDiagnostics": rank_diagnostics(paired, left, right),
            "pairedBootstrap95": _bootstrap_differences(
                items, left, right, bootstrap_iterations,
                seed + index * 1009,
            ),
        }
    return result


def _method_record(metrics, rating, normalisation, anchor_events, anchor_matches, anchor_sides, mode):
    return {
        "rating": float(rating),
        "raw": float(metrics["raw"]),
        "normalisation": float(normalisation),
        "matches": int(metrics["matches"]),
        "adjustedServerSides": int(metrics["adjustedServerSides"]),
        "totalServerSides": int(metrics["totalServerSides"]),
        "totalServicePoints": float(metrics["totalServicePoints"]),
        "logLoss": float(metrics["logLoss"]),
        "serverProfilesMatched": int(metrics["serverProfilesMatched"]),
        "returnerProfilesMatched": int(metrics["returnerProfilesMatched"]),
        "serverProfilesFallback": int(metrics["serverProfilesFallback"]),
        "returnerProfilesFallback": int(metrics["returnerProfilesFallback"]),
        "tourPriorServerSideUses": int(metrics["tourPriorServerSideUses"]),
        "tourPriorReturnerSideUses": int(metrics["tourPriorReturnerSideUses"]),
        "careerHistoryServerSides": int(metrics["careerHistoryServerSides"]),
        "careerHistoryReturnerSides": int(metrics["careerHistoryReturnerSides"]),
        "normalisationAnchorEvents": int(anchor_events),
        "normalisationAnchorMatches": int(anchor_matches),
        "normalisationAnchorAdjustedServerSides": int(anchor_sides),
        "normalisationAnchorMode": mode,
    }


def _anchor_totals(anchor_scores):
    return (
        len(anchor_scores),
        sum(value["matches"] for value in anchor_scores.values()),
        sum(value["adjustedServerSides"] for value in anchor_scores.values()),
    )


def _event_period(year, event_id, chronology_rows, registry):
    period = compute_speed._official_period_for_event_rows(year, chronology_rows, registry)
    if period is None:
        return None
    if period.get("sourceKind") != "results_archive" or period.get("dateStatus") != "actual":
        return None
    return period


def _strict_chronological_record(
    year, rows, event_id, event_rows, chronology_rows, period, registry, production_ratings,
):
    profiles, tour_rate, training_rows = compute_speed._strict_chronological_profiles_and_anchor(
        year, rows, period, registry,
    )
    if profiles is None or tour_rate is None:
        return None, "no_strict_pre_event_profile_or_tour_rate"
    metrics = event_metrics(event_rows, profiles, tour_rate)
    if metrics is None:
        return None, "no_adjustable_target_sides"

    anchor_rows, anchor_mode, anchor_scores = compute_speed._strict_normalisation_anchor_rows(
        year, rows, period, profiles, tour_rate, registry,
    )
    if not anchor_scores:
        return None, "no_completed_official_normalisation_anchor"
    normalisation = statistics.fmean(value["raw"] for value in anchor_scores.values())
    if not math.isfinite(normalisation) or normalisation <= 0:
        return None, "invalid_strict_normalisation_anchor"
    rating = metrics["raw"] / normalisation
    anchor_events, anchor_matches, anchor_sides = _anchor_totals(anchor_scores)

    # Compare the independently recomputed research score with the production output.
    production_item = production_ratings.get(event_id)
    if production_item is None:
        return None, "strict_production_rating_missing"
    diagnostics = production_item.get("calculationDiagnostics") or {}
    production_raw = diagnostics.get("rawAdjustedEventScore")
    production_normalisation = diagnostics.get("seasonNormalisation")
    production_rating = production_item.get("speed")
    if not all(isinstance(value, (int, float)) for value in (
        production_raw, production_normalisation, production_rating,
    )):
        return None, "strict_production_diagnostics_missing"
    parity = {
        "rawScoreMatches": math.isclose(production_raw, metrics["raw"], rel_tol=0.0, abs_tol=1e-9),
        "normalisationMatches": math.isclose(
            production_normalisation, normalisation, rel_tol=0.0, abs_tol=1e-9,
        ),
        "ratingMatches": math.isclose(production_rating, rating, rel_tol=0.0, abs_tol=1e-9),
    }
    if not all(parity.values()):
        raise RuntimeError(
            f"Research strict chronology does not reproduce production for {year} {event_id}: {parity}"
        )
    return {
        "metrics": metrics,
        "record": _method_record(
            metrics, rating, normalisation, anchor_events, anchor_matches, anchor_sides, anchor_mode,
        ),
        "trainingMatches": len(training_rows),
        "parity": parity,
    }, None


def _strict_production_ratings(year, rows, registry):
    # The category bootstrap below estimates paired rating deltas. Per-event conditional
    # CIs are not part of the comparison, so skip their nested 1,000-draw calculation.
    original_bootstrap = compute_speed.bootstrap_event_interval
    try:
        compute_speed.bootstrap_event_interval = lambda *args, **kwargs: None
        return compute_speed.season_ratings(
            year,
            rows,
            source=compute_speed.SOURCE_BY_YEAR.get(year),
            event_period_registry=registry,
            require_official_periods=True,
        )
    finally:
        compute_speed.bootstrap_event_interval = original_bootstrap


def _retrospective_record(year, event_id, event_rows, standard_rows):
    training_rows = [
        row for row in standard_rows
        if compute_speed._row_tournament_id(row) != event_id
    ]
    if not training_rows:
        return None, "no_retrospective_training_rows"
    current_profiles = compute_speed.player_rates(
        training_rows,
        prior_points=compute_speed.PROFILE_PRIOR_SERVICE_POINTS,
    )
    profiles = compute_speed.build_live_profiles(year, current_profiles)
    tour_rate = compute_speed.tour_average_ace_rate(training_rows)
    if tour_rate is None or not 0.0 < tour_rate < 1.0:
        return None, "no_retrospective_tour_rate"
    metrics = event_metrics(event_rows, profiles, tour_rate)
    if metrics is None:
        return None, "no_adjustable_target_sides"
    # The retrospective anchor is refit with the same target-excluded player profiles.
    anchor_scores = compute_speed._normalisation_anchor_event_scores(
        training_rows, profiles, tour_rate,
    )
    if not anchor_scores:
        return None, "no_retrospective_target_excluded_anchor"
    normalisation = statistics.fmean(value["raw"] for value in anchor_scores.values())
    if not math.isfinite(normalisation) or normalisation <= 0:
        return None, "invalid_retrospective_anchor"
    anchor_events, anchor_matches, anchor_sides = _anchor_totals(anchor_scores)
    rating = metrics["raw"] / normalisation
    return {
        "metrics": metrics,
        "record": _method_record(
            metrics, rating, normalisation, anchor_events, anchor_matches, anchor_sides,
            "retrospective_full_season_target_excluded",
        ),
        "trainingMatches": len(training_rows),
    }, None


def _cross_fitted_record(
    year, event_id, period, production_ratings, chronology_groups, registry, prior_cache,
    chronological_record,
):
    production_item = production_ratings.get(event_id)
    diagnostics = (production_item or {}).get("calculationDiagnostics") or {}
    raw = diagnostics.get("rawAdjustedEventScore")
    if not isinstance(raw, (int, float)) or not math.isfinite(raw):
        return None, "no_production_target_raw_score"
    anchor_ids = completed_standard_event_ids_before_target(
        chronology_groups, event_id, period, year, registry,
    )
    anchor = cross_fitted_normalisation(anchor_ids, production_ratings)
    if anchor["normalisation"] is None and year > compute_speed.PROFILE_HISTORY_START_YEAR:
        prior_year = year - 1
        try:
            if prior_year not in prior_cache:
                prior_rows = compute_speed.load(prior_year)
                prior_cache[prior_year] = {
                    "rows": prior_rows,
                    "ratings": _strict_production_ratings(prior_year, prior_rows, registry),
                    "chronology": grouped_target_chronology_rows(
                        prior_rows, prior_year, compute_speed.SOURCE_BY_YEAR.get(prior_year),
                    ),
                }
            prior = prior_cache[prior_year]
            prior_anchor_ids = completed_standard_event_ids_before_target(
                prior["chronology"], event_id, period, prior_year, registry,
            )
            anchor = cross_fitted_normalisation(prior_anchor_ids, prior["ratings"])
            if anchor["normalisation"] is not None:
                anchor["mode"] = "cross_fitted_prior_season"
        except Exception as error:
            return None, f"prior_season_cross_fitted_anchor_error: {error}"
    if anchor["normalisation"] is None:
        return None, "no_independent_completed_event_anchor"
    rating = raw / anchor["normalisation"]
    if not math.isfinite(rating):
        return None, "invalid_cross_fitted_rating"
    return {
        **chronological_record,
        "rating": float(rating),
        "raw": float(raw),
        "normalisation": float(anchor["normalisation"]),
        "normalisationAnchorEvents": len(anchor["eventIds"]),
        "normalisationAnchorMatches": anchor["matches"],
        "normalisationAnchorAdjustedServerSides": anchor["adjustedServerSides"],
        "normalisationAnchorMode": anchor["mode"],
    }, None


def run_category_audit(start_year=START_YEAR, end_year=None, bootstrap_iterations=2000):
    end_year = int(end_year or date.today().year)
    registry = compute_speed.load_event_periods(require_non_empty=True)
    report_items = []
    unrated = []
    yearly_summaries = []
    prior_cache = {}

    for year in range(int(start_year), end_year + 1):
        print(f"Category audit: loading {year}", flush=True)
        rows = compute_speed.load(year)
        source = compute_speed.SOURCE_BY_YEAR.get(year)
        standard_rows = compute_speed.calculation_eligible_rows(compute_speed.valid_rows(rows))
        target_groups = grouped_target_rows(rows, year, source)
        chronology_groups = grouped_target_chronology_rows(rows, year, source)
        production_ratings = _strict_production_ratings(year, rows, registry)
        prior_cache[year] = {
            "rows": rows,
            "ratings": production_ratings,
            "chronology": chronology_groups,
        }
        year_items = []

        for event_id, event_rows in sorted(target_groups.items()):
            chronology_rows = chronology_groups.get(event_id) or event_rows
            period = _event_period(year, event_id, chronology_rows, registry)
            if period is None:
                unrated.append({
                    "year": year, "event": event_id,
                    "reason": "missing_or_non_actual_official_event_period",
                })
                continue

            retrospective, retrospective_error = _retrospective_record(
                year, event_id, event_rows, standard_rows,
            )
            if retrospective is None:
                unrated.append({"year": year, "event": event_id, "reason": retrospective_error})
                continue

            chronological, chronological_error = _strict_chronological_record(
                year, rows, event_id, event_rows, chronology_rows, period, registry,
                production_ratings,
            )
            if chronological is None:
                unrated.append({"year": year, "event": event_id, "reason": chronological_error})
                continue

            cross_fitted, crossfit_error = _cross_fitted_record(
                year, event_id, period, production_ratings,
                chronology_groups, registry, prior_cache, chronological["record"],
            )
            if cross_fitted is None:
                unrated.append({"year": year, "event": event_id, "reason": crossfit_error})
                # Retain the paired retrospective/chronological comparison; mark cross-fit as unavailable.
                cross_fitted = {
                    **chronological["record"],
                    "rating": None,
                    "normalisation": None,
                    "normalisationAnchorEvents": 0,
                    "normalisationAnchorMatches": 0,
                    "normalisationAnchorAdjustedServerSides": 0,
                    "normalisationAnchorMode": "unavailable",
                }

            source_levels = sorted({
                str(row.get("tourney_level") or "").strip()
                for row in chronology_rows
                if str(row.get("tourney_level") or "").strip()
            })
            category = classify_event(
                event_id, source_levels, chronological["record"]["adjustedServerSides"],
            )
            item = {
                "year": year,
                "event": event_id,
                "category": category,
                "sourceLevels": source_levels,
                "sourceEventIds": sorted({
                    str(row.get("tourney_id") or "").strip()
                    for row in chronology_rows if str(row.get("tourney_id") or "").strip()
                }),
                "officialStartDate": period["startDate"],
                "officialEndDate": period["endDate"],
                "matches": chronological["record"]["matches"],
                "retrospective": retrospective["record"],
                "chronological": chronological["record"],
                "crossFitted": cross_fitted,
                "productionParity": chronological["parity"],
                "profileTrainingMatches": {
                    "retrospective": retrospective["trainingMatches"],
                    "chronological": chronological["trainingMatches"],
                },
            }
            report_items.append(item)
            year_items.append(item)

        yearly_summaries.append({
            "year": year,
            "scoreableTargets": len(target_groups),
            "comparedTargets": len(year_items),
            "unratedTargets": sum(1 for value in unrated if value["year"] == year),
            "strictProductionRatings": len(production_ratings),
            "productionParityChecks": sum(
                1 for item in year_items
                if all(item["productionParity"].values())
            ),
        })
        print(
            f"{year}: {len(year_items)}/{len(target_groups)} event targets compared "
            f"· strict production ratings={len(production_ratings)}",
            flush=True,
        )

    categories = list(CATEGORY_EVENT_IDS) + [
        "ATP 250 — low sample (<20 adjusted sides)",
        "ATP 250 — 20+ adjusted sides",
        "ATP 500",
        "ATP Tour — legacy level A (250/500 not separated)",
        "Other standard ATP",
    ]
    category_reports = {}
    for category_index, category in enumerate(categories):
        items = [item for item in report_items if item["category"] == category]
        category_reports[category] = {
            "allYears": summarize_category(
                items, bootstrap_iterations, BOOTSTRAP_SEED + category_index * 10007,
            ),
            "development2016to2025": summarize_category(
                [item for item in items if 2016 <= item["year"] <= 2025],
                bootstrap_iterations, BOOTSTRAP_SEED + category_index * 10007 + 1,
            ),
            "holdout2026": summarize_category(
                [item for item in items if item["year"] == HOLDOUT_YEAR],
                bootstrap_iterations, BOOTSTRAP_SEED + category_index * 10007 + 2,
            ),
        }

    report = {
        "study": "Court Pace Index issue #38 category-level chronology audit",
        "startYear": int(start_year),
        "endYear": end_year,
        "registryRecords": len(registry["records"]),
        "registryYears": [
            min(record["season"] for record in registry["records"]),
            max(record["season"] for record in registry["records"]),
        ],
        "methodology": {
            "production": (
                "Strict chronological CALC: only source editions with verified actual ATP "
                "Results Archive periods ending before the target start can train profiles "
                "or normalisation. The target event is scored from its own valid completed matches."
            ),
            "retrospectiveLOEO": (
                "Research comparator only: target event excluded from full-season standard ATP "
                "profile training and its target-specific anchor; later same-season events may train."
            ),
            "crossFittedAnchor": (
                "Target raw score from strict production chronology divided by the mean independent "
                "strict production raw score of source-verified standard ATP events completed before "
                "the target. If none exist in the same season, a source-verified prior-season anchor "
                "is attempted. No target-self fallback."
            ),
            "lowSampleATP250Threshold": {
                "adjustedServerSidesLessThan": LOW_SAMPLE_250_THRESHOLD,
                "definition": (
                    "ATP 250 targets with fewer than 20 adjusted server sides; the threshold is "
                    "predefined from the production stable-normaliser cohort."
                ),
            },
            "specialEvents": (
                "Laver Cup is reported separately but retains current production eligibility. "
                "Next Gen and Davis Cup remain target-only and never enter standard ATP profiles "
                "or the standard ATP normalisation cohort. Davis Cup is included only for source-"
                "validated year/phase populations."
            ),
            "holdout": "2016–2025 is the development-period summary; 2026 is reported separately as a later-season holdout.",
            "bootstrap": (
                "Paired season-cluster bootstrap: resample seasons with replacement, then paired "
                "event-seasons within each selected season while preserving its event count. "
                "95% percentile intervals are reported for mean signed and absolute rating deltas "
                "where at least five paired event-seasons across three seasons exist."
            ),
            "productionChanges": "None. This study is research-only and does not write production data or ratings.",
        },
        "yearSummaries": yearly_summaries,
        "categorySummaries": category_reports,
        "sourceCategoryCoverage": {
            "explicit250EventSeasons": sum(
                1 for item in report_items if "250" in item["sourceLevels"]
            ),
            "explicit500EventSeasons": sum(
                1 for item in report_items if "500" in item["sourceLevels"]
            ),
            "legacyLevelAEventSeasons": sum(
                1 for item in report_items
                if "A" in item["sourceLevels"]
                and item["category"] == "ATP Tour — legacy level A (250/500 not separated)"
            ),
            "byYear": [
                {
                    "year": year,
                    "explicit250": sum(
                        1 for item in report_items
                        if item["year"] == year and "250" in item["sourceLevels"]
                    ),
                    "explicit500": sum(
                        1 for item in report_items
                        if item["year"] == year and "500" in item["sourceLevels"]
                    ),
                    "legacyLevelAUnclassified": sum(
                        1 for item in report_items
                        if item["year"] == year
                        and item["category"] == "ATP Tour — legacy level A (250/500 not separated)"
                    ),
                }
                for year in sorted({item["year"] for item in report_items})
            ],
            "historicalATP250500Limitation": (
                "The 2016–2025 Sackmann archive labels these ATP Tour events as level A and "
                "does not distinguish ATP 250 from ATP 500. They are reported in a separate "
                "unclassified cohort rather than guessed into either tier. Explicit 250/500 "
                "levels are available in the 2026 TML feed only."
            ),
            "lowSampleATP250Interpretation": (
                "An empty low-sample ATP 250 cohort does not prove there were no low-sample "
                "250 events in 2016–2025; those historical rows have no explicit 250/500 tier."
            ),
        },
        "unratedTargets": unrated,
        "unratedReasonCounts": {
            reason: sum(1 for item in unrated if item["reason"] == reason)
            for reason in sorted({item["reason"] for item in unrated})
        },
        "events": report_items,
    }
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-year", type=int, default=START_YEAR)
    parser.add_argument("--end-year", type=int, default=date.today().year)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--output", default="build/category-loeo-audit.json")
    args = parser.parse_args()
    if args.start_year < compute_speed.PROFILE_HISTORY_START_YEAR:
        parser.error("start year is before the supported profile archive")
    if args.end_year < args.start_year:
        parser.error("end year must be >= start year")
    if args.bootstrap < 0:
        parser.error("--bootstrap must be non-negative")
    report = run_category_audit(args.start_year, args.end_year, args.bootstrap)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Category audit report written to {output}")
    for category, values in report["categorySummaries"].items():
        summary = values["allYears"]
        chrono_retro = summary["comparisons"]["retrospective_vs_chronological"]
        crossfit = summary["comparisons"]["chronological_vs_cross_fitted_anchor"]
        print(
            f"{category}: n={summary['eventSeasons']} "
            f"chrono-retro mean |delta|={chrono_retro['meanAbsoluteRatingDelta']} "
            f"crossfit-chrono mean |delta|={crossfit['meanAbsoluteRatingDelta']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
