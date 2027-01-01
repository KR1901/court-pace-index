#!/usr/bin/env python3
"""Computes an ace-based surface speed rating per tournament per season.

Reimplements the published method (Tennis Abstract): for every match, compare the aces
actually hit with the aces the same server would have been expected to hit against that same
returner on a neutral surface, then average the ratios across the event and normalise so a
tour-average event for the season reads 1.00.

Data: Jeff Sackmann ATP archive for historical seasons; TennisMyLife ATP database for the
current and most recently completed seasons. Only tour-level main-draw matches with serve stats are used.

Run:  python3 tools/compute_speed.py            # compute and validate against the current season
      python3 tools/compute_speed.py --write    # write speed history + live player baseline
"""
import csv, hashlib, io, json, math, os, random, re, sys, time, urllib.request, unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError

from davis_cup_policy import (
    TML_DAVIS_CUP_SOURCE,
    TML_HISTORICAL_DAVIS_CUP_SOURCE,
    VALIDATED_TML_DAVIS_CUP_YEARS,
    is_supported_davis_cup_calculation_year,
)
from atp_event_periods import (
    EventPeriodError, audit_source_coverage, completed_before,
    load_event_periods, period_for_rows,
)

CACHE = os.path.join(os.path.dirname(__file__), "..", ".cache", "atp")
MIRROR = "https://raw.githubusercontent.com/Aneeshers/tennis-sackmann-archive/main/atp/atp_matches_{}.csv"
ARCHIVE_DOWNLOAD_ATTEMPTS = 4
ARCHIVE_RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}
TML_CURRENT_URL = "https://stats.tennismylife.org/data/{}.csv"
TML_ONGOING_URL = "https://stats.tennismylife.org/data/ongoing_tourneys.csv"
TML_CURRENT_DOWNLOAD_ATTEMPTS = 4
TML_RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}
PROFILE_HISTORY_START_YEAR = 1991
YEARS = range(PROFILE_HISTORY_START_YEAR, date.today().year + 1)
LEVELS = {"G", "M", "A", "F", "250", "500"}  # Standard ATP tour events
TARGET_LEVELS = LEVELS | {"D"}  # Davis Cup is a separate target, never ATP training
SOURCE_BY_YEAR = {}
SOURCE_METADATA_BY_YEAR = {}
# Reuse the validated prior-year TML annual snapshot within a single refresh run.
TML_HISTORICAL_ROWS_BY_YEAR = {}
MIN_MATCHES_PER_SURFACE = 3
MIN_EVENT_RATING_SERVER_SIDES = 1
MIN_NORMALISER_SERVER_SIDES = 20
# Legacy archives expose tournament start/week dates, not individual match days.
# Bound the latest possible source event day by a conservative maximum duration for
# its level, instead of pretending every event lasts exactly fourteen days.
LEGACY_MAX_EVENT_DAYS_BY_LEVEL = {
    "G": 15,   # Grand Slam main-draw window
    "M": 12,   # Extended Masters 1000 window
    "F": 8,    # ATP Finals / Next Gen week
    "A": 12,   # Historical ATP umbrella / multi-day team formats
    "500": 8,
    "250": 8,
}
LEGACY_UNKNOWN_MAX_EVENT_DAYS = 15
MIN_EVENT_CI_MATCH_CLUSTERS = 5
EVENT_CI_BOOTSTRAP_ITERATIONS = 1000
PROFILE_PRIOR_SERVICE_POINTS = 150.0
TML_CACHE_MAX_AGE_DAYS = 7
LIVE_EVENT_FEED_MAX_AGE_DAYS = 7
NEXTGEN_EXPECTED_MATCHES = 15  # Eight-player round robin plus two semifinals and a final.

# CSV event name -> tournament id used by the app
NAMES = {
    "Australian Open": "ausopen", "Roland Garros": "rolandgarros", "Wimbledon": "wimbledon",
    "Us Open": "usopen", "US Open": "usopen",
    "Indian Wells Masters": "indianwells", "Miami Masters": "miami",
    "Monte Carlo Masters": "montecarlo", "Madrid Masters": "madrid",
    "Rome Masters": "rome", "Canada Masters": "canada",
    "Cincinnati Masters": "cincinnati", "Shanghai Masters": "shanghai",
    "Paris Masters": "paris", "Tour Finals": "atpfinals", "ATP Finals": "atpfinals", "Nitto ATP Finals": "atpfinals",
    "Brisbane": "brisbane", "Hong Kong": "hongkong", "United Cup": "unitedcup", "Laver Cup": "lavercup", "Auckland": "auckland",
    # TennisMyLife uses these shorter/alternate event labels in its ATP CSV.
    "Monte Carlo": "montecarlo", "Cincinnati": "cincinnati", "Shanghai": "shanghai",
    "'s-Hertogenbosch": "shertogenbosch", "’s-Hertogenbosch": "shertogenbosch",
    "Adelaide": "adelaide", "Adelaide International": "adelaide",
    "Adelaide 1": "adelaide", "Adelaide 2": "adelaide",
    "Adelaide International 1": "adelaide", "Adelaide International 2": "adelaide",
    "Montpellier": "montpellier", "Dallas": "dallas",
    "Rotterdam": "rotterdam", "Delray Beach": "delraybeach",
    "Buenos Aires": "buenosaires", "Rio de Janeiro": "rio", "Rio De Janeiro": "rio",
    "ATP Rio de Janeiro": "rio", "Rio Open": "rio", "Doha": "doha",
    "Acapulco": "acapulco", "Dubai": "dubai", "Santiago": "santiago",
    "Marseille": "marseille", "Open 13 Provence": "marseille",
    "Stockholm": "stockholm", "Stockholm Open": "stockholm",
    "Next Gen Finals": "nextgen", "Next Gen ATP Finals": "nextgen",
    "Next Generation ATP Finals": "nextgen",
    "Marrakech": "marrakech", "Houston": "houston", "Bucharest": "bucharest",
    "Estoril": "estoril", "Barcelona": "barcelona", "Munich": "munich",
    "Hamburg": "hamburg", "Geneva": "geneva", "Lyon": "lyon",
    "Stuttgart": "stuttgart", "s Hertogenbosch": "shertogenbosch",
    "Halle": "halle", "Queen's Club": "queens", "Mallorca": "mallorca",
    "Eastbourne": "eastbourne", "Bastad": "bastad", "Gstaad": "gstaad",
    "Kitzbuhel": "kitzbuhel", "Umag": "umag", "Washington": "washington",
    "Los Cabos": "losCabos", "Winston-Salem": "winstonsalem",
    "Chengdu": "chengdu", "Hangzhou": "hangzhou", "Beijing": "beijing",
    "Tokyo": "tokyo", "Almaty": "almaty", "Brussels": "brussels",
    "Vienna": "vienna", "Basel": "basel", "Metz": "metz", "Athens": "athens",
}


def _normalise_event_name(value):
    """Normalise source-specific event labels without fuzzy or partial matching."""
    value = unicodedata.normalize("NFKD", str(value or "")).casefold()
    return "".join(character for character in value if character.isalnum())


_NORMALISED_EVENT_NAMES = {}
for _event_label, _event_id in NAMES.items():
    _event_key = _normalise_event_name(_event_label)
    _existing_event_id = _NORMALISED_EVENT_NAMES.get(_event_key)
    if _existing_event_id is not None and _existing_event_id != _event_id:
        raise ValueError(f"ambiguous normalised event alias: {_event_label}")
    _NORMALISED_EVENT_NAMES[_event_key] = _event_id


def tournament_id(event_name, source_event_id=None):
    """Resolve event labels, preserving the separately identified Davis Cup Final 8."""
    label = str(event_name or "").strip()
    normalised = _normalise_event_name(label)
    if normalised.startswith("daviscup"):
        source_tokens = re.split(r"[^A-Z0-9]+", str(source_event_id or "").upper())
        return "daviscupfinal8" if "FLS" in source_tokens else "daviscup"
    return NAMES.get(label) or _NORMALISED_EVENT_NAMES.get(normalised)


def _row_tournament_id(row):
    """Resolve a source row without collapsing the TML Final 8 into the annual Davis Cup target."""
    return tournament_id(row.get("tourney_name"), row.get("tourney_id"))


# TML accidentally reused the Rome ATP source ID for the 2026 Munich event.
# The official ATP Results Archive registry identifies Munich as 2026-308 and
# Rome as 2026-416. Correct the source identifier before match-keying/coverage.
TML_SOURCE_EVENT_ID_OVERRIDES = {
    ("2026-416", "munich"): "2026-308",
    ("2026-0416", "munich"): "2026-0308",
}


def normalize_tml_source_event_ids(rows):
    """Repair the documented TML 2026 Munich/Rome source-ID collision."""
    normalized_rows = []
    for source_row in rows:
        row = dict(source_row)
        source_key = (
            str(row.get("tourney_id") or "").strip(),
            _normalise_event_name(row.get("tourney_name")),
        )
        corrected_id = TML_SOURCE_EVENT_ID_OVERRIDES.get(source_key)
        if corrected_id:
            row["tourney_id"] = corrected_id
        normalized_rows.append(row)
    return normalized_rows


def tml_cache_is_fresh(metadata_path, now=None, max_age_days=TML_CACHE_MAX_AGE_DAYS):
    """A cached current-season CSV needs a recent manifest and a matching content hash."""
    try:
        with open(metadata_path, encoding="utf-8") as source:
            metadata = json.load(source)
        fetched = datetime.fromisoformat(metadata["fetchedAtUtc"].replace("Z", "+00:00"))
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        age = current - fetched
        if not timedelta(seconds=-900) <= age <= timedelta(days=max_age_days):
            return False

        metadata_name = os.fspath(metadata_path)
        suffix = ".meta.json"
        if not metadata_name.endswith(suffix):
            return False
        csv_path = metadata_name[:-len(suffix)]
        expected_bytes = int(metadata["bytes"])
        expected_sha256 = str(metadata["sha256"])
        if not os.path.isfile(csv_path) or os.path.getsize(csv_path) != expected_bytes:
            return False
        digest = hashlib.sha256()
        with open(csv_path, "rb") as cached:
            for chunk in iter(lambda: cached.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest() == expected_sha256
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False


def parse_tml_atp_csv(payload, required_fields, source_name, allow_empty=False):
    """Parse a TML ATP CSV from its decoded header rather than assuming byte/header order."""
    if not payload:
        raise ValueError(f"{source_name} returned an empty CSV")

    try:
        decoded = payload.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{source_name} is not valid UTF-8") from error

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        raise ValueError(f"{source_name} has no header row")

    headers = [str(name or "").strip() for name in reader.fieldnames]
    if not all(headers) or len(headers) != len(set(headers)):
        raise ValueError(f"{source_name} has empty or duplicate header fields")
    reader.fieldnames = headers

    missing = sorted(set(required_fields) - set(headers))
    if missing:
        raise ValueError(
            f"{source_name} is missing required header fields: " + ", ".join(missing)
        )

    rows = []
    for row in reader:
        normalized = {key: value for key, value in row.items() if key is not None}
        if any(value is not None and str(value).strip() for value in normalized.values()):
            rows.append(normalized)
    if not rows and not allow_empty:
        raise ValueError(f"{source_name} has a header but no match rows")
    return rows


def parse_tml_current_csv(payload):
    """Parse current-season TML ATP match rows with all fields needed for CALC."""
    required_fields = {
        "tourney_id", "tourney_name", "tourney_level", "tourney_date", "match_num",
        "winner_id", "winner_name", "loser_id", "loser_name", "score",
        "w_ace", "w_svpt", "l_ace", "l_svpt",
    }
    rows = parse_tml_atp_csv(payload, required_fields, "TennisMyLife ATP CSV")
    return normalize_tml_source_event_ids(rows)

def download_tml_current_csv(year, attempts=TML_CURRENT_DOWNLOAD_ATTEMPTS, timeout=90):
    """Fetch and validate an annual TML ATP CSV, retrying transient and malformed responses."""
    if attempts < 1:
        raise ValueError("TML download attempts must be at least one")

    url = TML_CURRENT_URL.format(year)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CourtPaceIndex/1.0", "Accept": "text/csv"},
    )
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
            rows = parse_tml_current_csv(payload)
            return payload, rows
        except HTTPError as error:
            if error.code not in TML_RETRYABLE_HTTP_CODES or attempt + 1 >= attempts:
                raise
            failure = error
            retry_after = error.headers.get("Retry-After") if error.headers else None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            if attempt + 1 >= attempts:
                raise
            failure = error
            retry_after = None

        fallback_delay = 2.0 ** attempt
        try:
            upstream_delay = float(retry_after) if retry_after is not None else fallback_delay
        except (TypeError, ValueError):
            upstream_delay = fallback_delay
        delay = min(60.0, max(fallback_delay, upstream_delay))
        print(
            f"warning: TML current-season CSV fetch failed for {year} ({failure}); "
            f"retrying in {delay:g}s (attempt {attempt + 2}/{attempts})",
            flush=True,
        )
        time.sleep(delay)

    raise RuntimeError(f"TennisMyLife annual ATP CSV download failed for {year}")


def load_tml_ongoing_matches(year):
    """Load current-year rows from TML's live supplement for separately validated targets.

    Raw CSVs stay in the temporary build cache; they are never bundled or committed.
    A header-only feed is valid when no supplementary matches are published yet.
    """
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, "tml_ongoing_tourneys.csv")
    metadata_path = path + ".meta.json"
    payload = None
    metadata = None
    try:
        request = urllib.request.Request(
            TML_ONGOING_URL,
            headers={"User-Agent": "CourtPaceIndex/1.0", "Accept": "text/csv"},
        )
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = response.read()
        required = {
            "tourney_id", "tourney_level", "tourney_name", "tourney_date", "match_num",
            "winner_id", "winner_name", "loser_id", "loser_name", "score",
            "w_ace", "l_ace", "w_svpt", "l_svpt",
        }
        parsed = parse_tml_atp_csv(
            payload,
            required,
            "TML ongoing feed",
            allow_empty=True,
        )
        with open(path, "wb") as cached:
            cached.write(payload)
        metadata = {
            "source": "TennisMyLife ATP Match Database ongoing tournament feed",
            "url": TML_ONGOING_URL,
            "fetchedAtUtc": datetime.now(timezone.utc).isoformat(),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "matchRows": len(parsed),
        }
        with open(metadata_path, "w", encoding="utf-8") as output:
            json.dump(metadata, output, indent=2)
    except (HTTPError, urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
        if not os.path.exists(path) or not tml_cache_is_fresh(metadata_path):
            print(f"warning: TML ongoing match supplement unavailable: {error}")
            return [], None
        with open(metadata_path, encoding="utf-8") as source:
            metadata = json.load(source)
        with open(path, "rb") as cached:
            payload = cached.read()
        print(f"warning: TML ongoing refresh failed ({error}); using a fresh cached supplement")

    parsed = list(csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))))
    current_year_rows = []
    for row in parsed:
        match_date = str(row.get("tourney_date") or "")
        if len(match_date) < 4 or not match_date[:4].isdigit() or int(match_date[:4]) != int(year):
            continue
        current_year_rows.append(row)
    metadata = dict(metadata or {})
    metadata["currentYearRows"] = len(current_year_rows)
    return normalize_tml_source_event_ids(current_year_rows), metadata


def source_match_key(row):
    """Stable source-match key across annual and ongoing TML snapshots."""
    tournament_id = str(row.get("tourney_id") or "").strip()
    match_date = str(row.get("tourney_date") or "").strip()
    match_number = str(row.get("match_num") or "").strip()
    if tournament_id and match_date and match_number:
        players = tuple(sorted((
            str(row.get("winner_id") or "").strip(),
            str(row.get("loser_id") or "").strip(),
        )))
        return ("match", tournament_id, match_date, match_number, *players)
    return (
        "fallback",
        tournament_id,
        match_date,
        str(row.get("winner_id") or "").strip(),
        str(row.get("loser_id") or "").strip(),
        str(row.get("winner_name") or "").strip(),
        str(row.get("loser_name") or "").strip(),
    )


def davis_cup_match_key(row):
    """Backwards-compatible alias for Davis Cup source reconciliation."""
    return source_match_key(row)


def merge_source_rows(annual_rows, supplement_rows):
    """Merge annual and ongoing TML rows, preferring the fresher supplement on overlap."""
    merged = {}
    order = []
    for row in annual_rows:
        key = source_match_key(row)
        if key not in merged:
            order.append(key)
        merged[key] = dict(row)
    added = 0
    for row in supplement_rows:
        key = source_match_key(row)
        if key not in merged:
            order.append(key)
            added += 1
        # The ongoing feed wins even when the annual row has the same match but older,
        # missing or partial statistics. A match must appear exactly once in the target.
        merged[key] = dict(row)
    return [merged[key] for key in order], added


def merge_davis_cup_rows(annual_rows, supplement_rows):
    """Backwards-compatible Davis Cup wrapper for generic TML source-row merging."""
    return merge_source_rows(annual_rows, supplement_rows)


def _davis_cup_phase(row):
    """Return the separate 2026 Davis Cup phase encoded by the TML source event ID."""
    tokens = re.split(r"[^A-Z0-9]+", str(row.get("tourney_id") or "").upper())
    return "final8" if "FLS" in tokens else "restOfDavisCup"


def davis_cup_coverage_audit(rows, year):
    """Classify current-year TML singles and reconcile annual and Final 8 source populations."""
    davis_rows = [
        row for row in rows
        if row.get("tourney_level") == "D"
        and _normalise_event_name(row.get("tourney_name")).startswith("daviscup")
        and str(row.get("tourney_date") or "").strip()[:4] == str(year)
    ]

    def summarize(phase_rows):
        unique = {}
        excluded_doubles = 0
        rows_without_player_ids = 0
        for row in phase_rows:
            names = (str(row.get("winner_name") or ""), str(row.get("loser_name") or ""))
            if any("/" in name or " & " in name or " and " in name.casefold() for name in names):
                excluded_doubles += 1
                continue
            if not str(row.get("winner_id") or "").strip() or not str(row.get("loser_id") or "").strip():
                rows_without_player_ids += 1
                continue
            unique[davis_cup_match_key(row)] = row

        required = ("w_ace", "w_svpt", "l_ace", "l_svpt")
        unplayed = [row for row in unique.values() if not str(row.get("score") or "").strip()]
        no_play = [
            row for row in unique.values()
            if str(row.get("score") or "").strip() and _is_no_play_score(row.get("score"))
        ]
        completed = [
            row for row in unique.values()
            if str(row.get("score") or "").strip() and not _is_no_play_score(row.get("score"))
        ]
        valid_stats = 0
        missing_stats = 0
        malformed_stats = 0
        for row in completed:
            if any(not str(row.get(key) or "").strip() for key in required):
                missing_stats += 1
                continue
            try:
                winner_aces, winner_points, loser_aces, loser_points = (
                    int(str(row[key]).strip()) for key in required
                )
                valid = (
                    bool(str(row.get("winner_name") or "").strip())
                    and bool(str(row.get("loser_name") or "").strip())
                    and winner_aces >= 0 and loser_aces >= 0
                    and winner_points > 0 and loser_points > 0
                    and winner_aces <= winner_points and loser_aces <= loser_points
                )
            except (TypeError, ValueError):
                valid = False
            if valid:
                valid_stats += 1
            else:
                malformed_stats += 1

        return {
            "sourceRowsAfterMerge": len(phase_rows),
            "excludedDoubles": excluded_doubles,
            "rowsWithoutPlayerIds": rows_without_player_ids,
            "identifiedSingles": len(unique),
            "scorelessSingles": len(unplayed),
            "walkoverOrNoPlaySingles": len(no_play),
            "completedPlayedSingles": len(completed),
            "completedWithValidServeStats": valid_stats,
            "completedMissingServeStats": missing_stats,
            "completedMalformedStats": malformed_stats,
        }

    overall = summarize(davis_rows)
    overall["phases"] = {
        "restOfDavisCup": summarize([
            row for row in davis_rows if _davis_cup_phase(row) == "restOfDavisCup"
        ]),
        "final8": summarize([
            row for row in davis_rows if _davis_cup_phase(row) == "final8"
        ]),
    }
    return overall


def attach_davis_cup_source_coverage(ratings, audit):
    """Expose validated TML phase coverage alongside derived Davis Cup CALC diagnostics."""
    if not isinstance(audit, dict) or audit.get("validatedSource") is not True:
        return ratings
    phases = audit.get("phases", {})
    targets = (
        ("daviscup", "restOfDavisCup"),
        ("daviscupfinal8", "final8"),
    )
    for event_id, phase_id in targets:
        values = ratings.get(event_id)
        phase = phases.get(phase_id)
        if not isinstance(values, dict) or not isinstance(phase, dict):
            continue
        diagnostics = values.get("calculationDiagnostics")
        if not isinstance(diagnostics, dict):
            continue
        diagnostics.update({
            "sourceIdentifiedSingles": phase.get("identifiedSingles"),
            "sourceCompletedSingles": phase.get("completedPlayedSingles"),
            "sourceMatchesWithValidServeStats": phase.get("completedWithValidServeStats"),
            "sourceMatchesMissingServeStats": phase.get("completedMissingServeStats"),
            "sourceMatchesMalformedServeStats": phase.get("completedMalformedStats"),
        })
    return ratings

def _is_no_play_score(score):
    normalized = "".join(str(score or "").upper().split())
    return (
        "W/O" in normalized or normalized == "WO"
        or "WALKOVER" in normalized or "DEF" in normalized
    )


def _is_nextgen_source_row(row, year):
    match_date = str(row.get("tourney_date") or "").strip()
    return (
        str(row.get("tourney_id") or "").strip() == f"{int(year)}-7696"
        and match_date[:4] == str(int(year))
        and _row_tournament_id(row) == "nextgen"
    )


def completed_nextgen_source_rows(rows, year):
    """Return a complete, uniquely identified 15-match Next Gen edition or no rows.

    TML's current-year CSV can lag behind its ongoing feed. Do not publish a partial
    historical Next Gen target when the source has not yet supplied its full draw.
    Requiring every match and both valid serve-stat rows keeps the historical result final.
    """
    matches = {}
    for row in rows:
        if not _is_nextgen_source_row(row, year):
            continue
        matches[source_match_key(row)] = dict(row)

    expected_numbers = {str(value) for value in range(1, NEXTGEN_EXPECTED_MATCHES + 1)}
    actual_numbers = {
        str(row.get("match_num") or "").strip()
        for row in matches.values()
    }
    if len(matches) != NEXTGEN_EXPECTED_MATCHES or actual_numbers != expected_numbers:
        return []

    ordered = sorted(matches.values(), key=lambda row: int(row["match_num"]))
    if any(
        not str(row.get("score") or "").strip() or _is_no_play_score(row.get("score"))
        for row in ordered
    ):
        return []
    if len(valid_rows(ordered)) != NEXTGEN_EXPECTED_MATCHES:
        return []
    return ordered


def retain_complete_nextgen_source_rows(rows, year):
    """Keep all non-Next Gen rows, but include Next Gen only after its full draw is verified."""
    complete = completed_nextgen_source_rows(rows, year)
    return [
        row for row in rows
        if not _is_nextgen_source_row(row, year)
    ] + complete


def download_archive_csv(year, attempts=ARCHIVE_DOWNLOAD_ATTEMPTS, timeout=90):
    """Download a historical ATP CSV, retrying only transient upstream failures."""
    if attempts < 1:
        raise ValueError("archive download attempts must be at least one")

    url = MIRROR.format(year)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CourtPaceIndex/1.0", "Accept": "text/csv"},
    )
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
            if not payload:
                raise ValueError(f"historical ATP archive returned an empty CSV for {year}")
            return payload
        except HTTPError as error:
            if error.code not in ARCHIVE_RETRYABLE_HTTP_CODES or attempt + 1 >= attempts:
                raise
            failure = error
            retry_after = error.headers.get("Retry-After") if error.headers else None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt + 1 >= attempts:
                raise
            failure = error
            retry_after = None

        # Treat Retry-After as a minimum, not permission to retry immediately.
        # Some upstream overload responses send Retry-After: 0; retain exponential
        # backoff in that case so repeated 503s do not hammer the archive endpoint.
        fallback_delay = 2.0 ** attempt
        try:
            upstream_delay = float(retry_after) if retry_after is not None else fallback_delay
        except (TypeError, ValueError):
            upstream_delay = fallback_delay
        delay = min(60.0, max(fallback_delay, upstream_delay))
        print(
            f"warning: historical ATP archive download failed for {year} ({failure}); "
            f"retrying in {delay:g}s (attempt {attempt + 2}/{attempts})",
            flush=True,
        )
        time.sleep(delay)

    raise RuntimeError(f"historical ATP archive download failed for {year}")


def load_archive_rows(year):
    """Read a cached archive CSV or download and atomically cache a complete response."""
    path = os.path.join(CACHE, f"atp_matches_{year}.csv")
    if not os.path.exists(path):
        payload = download_archive_csv(year)
        temporary_path = path + ".tmp"
        try:
            with open(temporary_path, "wb") as output:
                output.write(payload)
            os.replace(temporary_path, path)
        finally:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)

    with open(path, newline="") as source:
        return list(csv.DictReader(source))


def load_tml_historical_rows(year):
    """Load the completed prior-season TML annual CSV with a verified cache fallback."""
    year = int(year)
    if year in TML_HISTORICAL_ROWS_BY_YEAR:
        SOURCE_BY_YEAR[year] = TML_HISTORICAL_DAVIS_CUP_SOURCE
        return [dict(row) for row in TML_HISTORICAL_ROWS_BY_YEAR[year]]

    path = os.path.join(CACHE, f"tml_atp_matches_{year}.csv")
    metadata_path = path + ".meta.json"
    try:
        payload, rows = download_tml_current_csv(year)
        metadata = {
            "source": TML_HISTORICAL_DAVIS_CUP_SOURCE,
            "url": TML_CURRENT_URL.format(year),
            "fetchedAtUtc": datetime.now(timezone.utc).isoformat(),
            "latestMatchDate": max(
                (row.get("tourney_date", "") for row in rows
                 if (row.get("tourney_date") or "").isdigit()),
                default=None,
            ),
            "matchRows": len(rows),
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        temporary_path = path + ".tmp"
        try:
            with open(temporary_path, "wb") as output:
                output.write(payload)
            os.replace(temporary_path, path)
        finally:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)
    except (HTTPError, urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
        if not os.path.exists(path) or not tml_cache_is_fresh(metadata_path):
            raise
        with open(metadata_path, encoding="utf-8") as source:
            metadata = json.load(source)
        with open(path, "rb") as cached:
            payload = cached.read()
        rows = parse_tml_current_csv(payload)
        print(
            f"warning: TML historical refresh failed for {year} ({error}); "
            f"using verified cache fetched {metadata['fetchedAtUtc']}"
        )
        metadata = dict(metadata)
        metadata.update({
            "source": TML_HISTORICAL_DAVIS_CUP_SOURCE,
            "url": TML_CURRENT_URL.format(year),
        })

    if not metadata.get("latestMatchDate"):
        raise ValueError(f"TML historical ATP CSV for {year} has no dated match observations")
    metadata["source"] = TML_HISTORICAL_DAVIS_CUP_SOURCE
    metadata["url"] = TML_CURRENT_URL.format(year)
    metadata["matchRows"] = len(rows)
    metadata["bytes"] = len(payload)
    metadata["sha256"] = hashlib.sha256(payload).hexdigest()
    with open(metadata_path, "w", encoding="utf-8") as output:
        json.dump(metadata, output, indent=2)

    SOURCE_BY_YEAR[year] = TML_HISTORICAL_DAVIS_CUP_SOURCE
    SOURCE_METADATA_BY_YEAR[year] = metadata
    TML_HISTORICAL_ROWS_BY_YEAR[year] = [dict(row) for row in rows]
    return [dict(row) for row in rows]


def load(year):
    os.makedirs(CACHE, exist_ok=True)

    # Prefer a fresh TML current-season download. After an outage, reuse a cached TML file
    # only if its sidecar proves it was fetched in the prior seven days.
    if year == date.today().year:
        SOURCE_BY_YEAR.pop(year, None)
        SOURCE_METADATA_BY_YEAR.pop(year, None)
        tml_path = os.path.join(CACHE, f"tml_atp_matches_{year}.csv")
        metadata_path = tml_path + ".meta.json"
        try:
            payload, parsed_rows = download_tml_current_csv(year)
            match_dates = [
                row.get("tourney_date", "")
                for row in parsed_rows
                if (row.get("tourney_date") or "").isdigit()
            ]
            latest_match_date = max(match_dates) if match_dates else None
            with open(tml_path, "wb") as f:
                f.write(payload)
            metadata = {
                "source": "TennisMyLife ATP Match Database",
                "url": TML_CURRENT_URL.format(year),
                "fetchedAtUtc": datetime.now(timezone.utc).isoformat(),
                "latestMatchDate": latest_match_date,
                "matchRows": len(parsed_rows),
                "bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
            with open(metadata_path, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2)
            SOURCE_BY_YEAR[year] = "TennisMyLife ATP Match Database"
            SOURCE_METADATA_BY_YEAR[year] = metadata
        except (HTTPError, urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
            if os.path.exists(tml_path) and tml_cache_is_fresh(metadata_path):
                with open(metadata_path, encoding="utf-8") as f:
                    metadata = json.load(f)
                print(
                    f"warning: TML refresh failed ({error}); using cached snapshot "
                    f"fetched {metadata['fetchedAtUtc']}"
                )
                # Parse the cached raw bytes through the same UTF-8-SIG/header-normalizing
                # path as a fresh download. Do not reopen with a plain DictReader: a BOM
                # would become part of the first field name and erase every tourney_id.
                with open(tml_path, "rb") as cached:
                    parsed_rows = parse_tml_current_csv(cached.read())
                SOURCE_BY_YEAR[year] = "TennisMyLife ATP Match Database (fresh cache)"
                SOURCE_METADATA_BY_YEAR[year] = metadata
            else:
                if os.path.exists(tml_path):
                    print(
                        f"warning: TML refresh failed ({error}); cached snapshot has no "
                        f"valid fetch manifest or is older than {TML_CACHE_MAX_AGE_DAYS} days"
                    )
                else:
                    print(f"warning: TML unavailable ({error}); no cached current-season snapshot")
                SOURCE_BY_YEAR[year] = "Jeff Sackmann ATP archive (current-year fallback)"
                fallback_rows = load_archive_rows(year)
                return retain_complete_nextgen_source_rows(fallback_rows, year)
        # parsed_rows are already normalized by parse_tml_current_csv. Reusing them
        # avoids reintroducing a UTF-8 BOM into the tourney_id header on a second parse.
        annual_rows = parsed_rows
        ongoing_rows, ongoing_metadata = load_tml_ongoing_matches(year)
        if ongoing_metadata is not None:
            ongoing_davis_rows = [
                row for row in ongoing_rows
                if row.get("tourney_level") == "D"
                and _normalise_event_name(row.get("tourney_name")).startswith("daviscup")
            ]
            ongoing_nextgen_rows = [
                row for row in ongoing_rows
                if _is_nextgen_source_row(row, year)
            ]
            merged_rows, davis_added = merge_davis_cup_rows(annual_rows, ongoing_davis_rows)
            merged_rows, nextgen_added = merge_source_rows(merged_rows, ongoing_nextgen_rows)
            complete_nextgen = completed_nextgen_source_rows(merged_rows, year)
            merged_rows = [
                row for row in merged_rows
                if not _is_nextgen_source_row(row, year)
            ] + complete_nextgen

            metadata = dict(SOURCE_METADATA_BY_YEAR[year])
            metadata["ongoingDavisCup"] = {
                **ongoing_metadata,
                "davisCupRows": len(ongoing_davis_rows),
                "rowsAdded": davis_added,
            }
            metadata["ongoingNextGen"] = {
                "source": ongoing_metadata["source"],
                "url": ongoing_metadata["url"],
                "fetchedAtUtc": ongoing_metadata["fetchedAtUtc"],
                "sourceRows": len(ongoing_nextgen_rows),
                "completedMatches": len(complete_nextgen),
                "expectedMatches": NEXTGEN_EXPECTED_MATCHES,
                "rowsAdded": nextgen_added,
                "complete": len(complete_nextgen) == NEXTGEN_EXPECTED_MATCHES,
            }
            SOURCE_METADATA_BY_YEAR[year] = metadata
            SOURCE_BY_YEAR[year] = TML_DAVIS_CUP_SOURCE
            print(
                f"{year}: TML Davis Cup supplement validated · "
                f"{len(ongoing_davis_rows)} source rows · {davis_added} new annual rows"
            )
            print(
                f"{year}: TML Next Gen supplement "
                f"{len(complete_nextgen)}/{NEXTGEN_EXPECTED_MATCHES} complete matches · "
                f"{nextgen_added} new annual rows"
            )
            return merged_rows
        # Without a fresh ongoing supplement, keep Next Gen only when the annual
        # snapshot itself contains the complete 15-match draw. The Davis Cup target
        # remains withheld as before because its live source validation was unavailable.
        SOURCE_BY_YEAR[year] = "TennisMyLife ATP Match Database (Davis Cup supplement unavailable)"
        return retain_complete_nextgen_source_rows(annual_rows, year)

    if year == date.today().year - 1 or year in VALIDATED_TML_DAVIS_CUP_YEARS:
        SOURCE_BY_YEAR.pop(year, None)
        try:
            historical_rows = load_tml_historical_rows(year)
        except (HTTPError, urllib.error.URLError, TimeoutError, ValueError, OSError) as error:
            SOURCE_METADATA_BY_YEAR.pop(year, None)
            print(
                f"warning: TML historical annual CSV unavailable for {year} ({error}); "
                "using Jeff Sackmann ATP archive fallback"
            )
            SOURCE_BY_YEAR[year] = "Jeff Sackmann ATP archive (historical TML fallback)"
            return load_archive_rows(year)
        return retain_complete_nextgen_source_rows(historical_rows, year)

    SOURCE_BY_YEAR[year] = "Jeff Sackmann ATP archive"
    return load_archive_rows(year)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def valid_rows(rows):
    """Tour-level main-draw rows with internally consistent ace/service-point counts."""
    usable = []
    for r in rows:
        if r.get("tourney_level") not in TARGET_LEVELS:
            continue
        # Davis Cup ratings are singles-only. Exclude doubles before both target scoring
        # and profile/normaliser decisions, even if a source provides ace/service-point counts.
        if r.get("tourney_level") == "D":
            names = (r.get("winner_name") or "", r.get("loser_name") or "")
            if any(
                "/" in name or " & " in name or " and " in name.lower()
                for name in names
            ):
                continue
        values = [num(r.get(k)) for k in ("w_svpt", "l_svpt", "w_ace", "l_ace")]
        if any(value is None or not math.isfinite(value) for value in values):
            continue
        w_sv, l_sv, w_ac, l_ac = values
        if w_sv <= 0 or l_sv <= 0 or w_ac < 0 or l_ac < 0:
            continue
        if w_ac > w_sv or l_ac > l_sv:
            continue
        if not r.get("winner_id") or not r.get("loser_id") or r["winner_id"] == r["loser_id"]:
            continue
        usable.append(r)
    return usable

# Next Gen uses short sets and no-ad scoring. We now calculate it as a target event,
# following Tennis Abstract's decision to publish an adjusted ace-rate rating for it.
# Its matches must still stay out of standard ATP player profiles and the ATP-wide
# normaliser; otherwise its different match format would contaminate every other event.
PROFILE_TRAINING_EXCLUDED_EVENT_KEYS = frozenset({
    "nextgenfinals",
    "nextgenatpfinals",
    "nextgenerationatpfinals",
})
CALC_EXCLUDED_EVENT_KEYS = PROFILE_TRAINING_EXCLUDED_EVENT_KEYS  # Backwards-compatible name.
CALC_TARGET_ONLY_EVENT_IDS = frozenset({"nextgen", "daviscup", "daviscupfinal8"})


def calculation_eligible_rows(rows):
    """Rows eligible to train standard ATP player profiles and tour-average priors."""
    return [
        row for row in rows
        if row.get("tourney_level") != "D"
        and not _normalise_event_name(row.get("tourney_name")).startswith("daviscup")
        and _normalise_event_name(row.get("tourney_name")) not in PROFILE_TRAINING_EXCLUDED_EVENT_KEYS
    ]


def player_rates(usable, prior_points=PROFILE_PRIOR_SERVICE_POINTS):
    """Surface-specific, 150-service-point-shrunk player profiles."""
    if not math.isfinite(float(prior_points)) or prior_points < 0:
        raise ValueError("prior_points must be finite and non-negative")
    clay_ace = defaultdict(float); clay_sv = defaultdict(float); clay_n = defaultdict(int)
    hg_ace = defaultdict(float); hg_sv = defaultdict(float); hg_n = defaultdict(int)
    ret_ace = defaultdict(float); ret_pts = defaultdict(float); ret_n = defaultdict(int)
    ret_clay_ace = defaultdict(float); ret_clay_pts = defaultdict(float); ret_clay_n = defaultdict(int)
    ret_hg_ace = defaultdict(float); ret_hg_pts = defaultdict(float); ret_hg_n = defaultdict(int)
    all_serve_ace = defaultdict(float); all_serve_sv = defaultdict(float); all_serve_n = defaultdict(int)
    names = {}
    tour_aces = tour_points = clay_tour_aces = clay_tour_points = hg_tour_aces = hg_tour_points = 0.0

    for r in usable:
        w_sv, l_sv = num(r["w_svpt"]), num(r["l_svpt"])
        w_ac, l_ac = num(r["w_ace"]), num(r["l_ace"])
        wid, lid = r["winner_id"], r["loser_id"]
        names[wid] = r.get("winner_name") or ""
        names[lid] = r.get("loser_name") or ""
        all_serve_ace[wid] += w_ac; all_serve_sv[wid] += w_sv; all_serve_n[wid] += 1
        all_serve_ace[lid] += l_ac; all_serve_sv[lid] += l_sv; all_serve_n[lid] += 1
        surface = (r.get("surface") or "").strip()
        tour_aces += w_ac + l_ac
        tour_points += w_sv + l_sv
        if surface == "Clay":
            clay_tour_aces += w_ac + l_ac; clay_tour_points += w_sv + l_sv
            clay_ace[wid] += w_ac; clay_sv[wid] += w_sv; clay_n[wid] += 1
            clay_ace[lid] += l_ac; clay_sv[lid] += l_sv; clay_n[lid] += 1
            ret_clay_ace[wid] += l_ac; ret_clay_pts[wid] += l_sv; ret_clay_n[wid] += 1
            ret_clay_ace[lid] += w_ac; ret_clay_pts[lid] += w_sv; ret_clay_n[lid] += 1
        elif surface in ("Hard", "Grass"):
            hg_tour_aces += w_ac + l_ac; hg_tour_points += w_sv + l_sv
            hg_ace[wid] += w_ac; hg_sv[wid] += w_sv; hg_n[wid] += 1
            hg_ace[lid] += l_ac; hg_sv[lid] += l_sv; hg_n[lid] += 1
            ret_hg_ace[wid] += l_ac; ret_hg_pts[wid] += l_sv; ret_hg_n[wid] += 1
            ret_hg_ace[lid] += w_ac; ret_hg_pts[lid] += w_sv; ret_hg_n[lid] += 1
        ret_ace[wid] += l_ac; ret_pts[wid] += l_sv; ret_n[wid] += 1
        ret_ace[lid] += w_ac; ret_pts[lid] += w_sv; ret_n[lid] += 1

    tour_rate = tour_aces / tour_points if tour_points else None
    clay_tour_rate = clay_tour_aces / clay_tour_points if clay_tour_points else None
    hg_tour_rate = hg_tour_aces / hg_tour_points if hg_tour_points else None

    def posterior(aces, points, prior):
        if points <= 0:
            return None
        raw = aces / points
        return (aces + prior_points * prior) / (points + prior_points) if prior_points and prior is not None else raw

    serve_rate, serve_samples = {}, {}
    for player_id in set(clay_sv) | set(hg_sv):
        cq = clay_sv[player_id] > 0 and clay_n[player_id] >= MIN_MATCHES_PER_SURFACE
        hq = hg_sv[player_id] > 0 and hg_n[player_id] >= MIN_MATCHES_PER_SURFACE
        clay = posterior(clay_ace[player_id], clay_sv[player_id], clay_tour_rate) if cq else None
        hard = posterior(hg_ace[player_id], hg_sv[player_id], hg_tour_rate) if hq else None
        if clay is not None and hard is not None:
            serve_rate[player_id] = clay / 3 + 2 * hard / 3
        elif clay is not None:
            serve_rate[player_id] = clay
        elif hard is not None:
            serve_rate[player_id] = hard
        if player_id in serve_rate:
            serve_samples[player_id] = {
                "clayMatches": clay_n[player_id] if cq else 0,
                "hardGrassMatches": hg_n[player_id] if hq else 0,
                "servicePoints": (clay_sv[player_id] if cq else 0.0) + (hg_sv[player_id] if hq else 0.0),
            }

    pooled_concede = {p: ret_ace[p] / ret_pts[p] for p in ret_pts if ret_pts[p] > 0}
    concede_rate, concede_samples = {}, {}
    for player_id in ret_pts:
        cq = ret_clay_pts[player_id] > 0 and ret_clay_n[player_id] >= MIN_MATCHES_PER_SURFACE
        hq = ret_hg_pts[player_id] > 0 and ret_hg_n[player_id] >= MIN_MATCHES_PER_SURFACE
        clay = posterior(ret_clay_ace[player_id], ret_clay_pts[player_id], clay_tour_rate) if cq else None
        hard = posterior(ret_hg_ace[player_id], ret_hg_pts[player_id], hg_tour_rate) if hq else None
        if clay is not None and hard is not None:
            concede_rate[player_id] = clay / 3 + 2 * hard / 3
        elif clay is not None:
            concede_rate[player_id] = clay
        elif hard is not None:
            concede_rate[player_id] = hard
        elif player_id in pooled_concede:
            concede_rate[player_id] = posterior(ret_ace[player_id], ret_pts[player_id], tour_rate)

        surface_qualified = cq or hq
        concede_samples[player_id] = {
            "clayMatches": ret_clay_n[player_id] if cq else 0,
            "hardGrassMatches": ret_hg_n[player_id] if hq else 0,
            "matches": ((ret_clay_n[player_id] if cq else 0) + (ret_hg_n[player_id] if hq else 0))
                       if surface_qualified else ret_n[player_id],
            "servicePoints": ((ret_clay_pts[player_id] if cq else 0.0) + (ret_hg_pts[player_id] if hq else 0.0))
                             if surface_qualified else ret_pts[player_id],
        }

    return {
        p: {
            "id": p, "name": names.get(p, ""), "serve_rate": serve_rate.get(p),
            "concede_rate": concede_rate.get(p), "pooled_concede_rate": pooled_concede.get(p),
            "concede_rate_source": "surface-qualified" if (concede_samples.get(p, {}).get("clayMatches", 0)
                + concede_samples.get(p, {}).get("hardGrassMatches", 0)) > 0 else "pooled-fallback",
            "concede_matches": concede_samples.get(p, {}).get("matches", 0),
            "concede_service_points": concede_samples.get(p, {}).get("servicePoints", 0.0),
            "serve_matches": serve_samples.get(p, {}).get("clayMatches", 0)
                + serve_samples.get(p, {}).get("hardGrassMatches", 0),
            "serve_service_points": serve_samples.get(p, {}).get("servicePoints", 0.0),
            "serve_rate_prior_points": prior_points if serve_rate.get(p) is not None else 0.0,
            "concede_rate_prior_points": prior_points if concede_rate.get(p) is not None else 0.0,
            "clay_matches": clay_n[p], "hard_grass_matches": hg_n[p],
            "return_points": ret_pts.get(p, 0.0),
            "pooled_serve_aces": all_serve_ace.get(p, 0.0),
            "pooled_serve_points": all_serve_sv.get(p, 0.0),
            "pooled_serve_matches": all_serve_n.get(p, 0),
            "pooled_return_aces": ret_ace.get(p, 0.0),
            "pooled_return_points": ret_pts.get(p, 0.0),
            "pooled_return_matches": ret_n.get(p, 0),
            "clay_return_aces": ret_clay_ace.get(p, 0.0),
            "clay_return_points": ret_clay_pts.get(p, 0.0),
            "clay_return_matches": ret_clay_n.get(p, 0),
            "hard_grass_return_aces": ret_hg_ace.get(p, 0.0),
            "hard_grass_return_points": ret_hg_pts.get(p, 0.0),
            "hard_grass_return_matches": ret_hg_n.get(p, 0),
            "clay_aces": clay_ace[p], "clay_service_points": clay_sv[p],
            "hard_grass_aces": hg_ace[p], "hard_grass_service_points": hg_sv[p],
        }
        for p in set(names)
    }


# Live and historical profile coverage share one long-window, recency-weighted player history.
LIVE_PROFILE_FALLBACK_SEASONS = 35
LIVE_PROFILE_HISTORY_DECAY = 0.90
LIVE_PROFILE_PRIOR_SERVICE_POINTS = 150.0
MIN_EXPECTED_ACES = 0.0
EXPECTED_ACES_FLOOR = 0.5
_PROFILE_YEAR_CACHE = {}
_STRICT_SEASON_ROWS_CACHE = {}
_STRICT_PROFILE_MATCH_COUNTS = {}


def _surface_priors(profiles):
    clay_aces = sum(p.get("clay_aces", 0.0) for p in profiles.values())
    clay_points = sum(p.get("clay_service_points", 0.0) for p in profiles.values())
    hard_grass_aces = sum(p.get("hard_grass_aces", 0.0) for p in profiles.values())
    hard_grass_points = sum(p.get("hard_grass_service_points", 0.0) for p in profiles.values())
    pooled_aces = sum(p.get("pooled_serve_aces", 0.0) for p in profiles.values())
    pooled_points = sum(p.get("pooled_serve_points", 0.0) for p in profiles.values())
    return {
        "clay": clay_aces / clay_points if clay_points > 0 else None,
        "hard_grass": hard_grass_aces / hard_grass_points if hard_grass_points > 0 else None,
        "pooled": pooled_aces / pooled_points if pooled_points > 0 else None,
    }


def _shrunk_serve_rate(profile, priors):
    """Low-sample serve estimate; surface-qualified samples take precedence."""
    clay_points = profile.get("clay_service_points", 0.0)
    hard_grass_points = profile.get("hard_grass_service_points", 0.0)
    clay_estimate = None
    hard_grass_estimate = None

    if profile.get("clay_matches", 0) >= MIN_MATCHES_PER_SURFACE and clay_points > 0 and priors["clay"] is not None:
        clay_estimate = (
            profile["clay_aces"] + LIVE_PROFILE_PRIOR_SERVICE_POINTS * priors["clay"]
        ) / (clay_points + LIVE_PROFILE_PRIOR_SERVICE_POINTS)
    if profile.get("hard_grass_matches", 0) >= MIN_MATCHES_PER_SURFACE and hard_grass_points > 0 and priors["hard_grass"] is not None:
        hard_grass_estimate = (
            profile["hard_grass_aces"] + LIVE_PROFILE_PRIOR_SERVICE_POINTS * priors["hard_grass"]
        ) / (hard_grass_points + LIVE_PROFILE_PRIOR_SERVICE_POINTS)

    if clay_estimate is not None and hard_grass_estimate is not None:
        return (1 / 3) * clay_estimate + (2 / 3) * hard_grass_estimate
    if clay_estimate is not None:
        return clay_estimate
    if hard_grass_estimate is not None:
        return hard_grass_estimate

    pooled_points = profile.get("pooled_serve_points", 0.0)
    pooled_aces = profile.get("pooled_serve_aces", 0.0)
    pooled_prior = priors.get("pooled")
    if pooled_points > 0 and pooled_prior is not None:
        return (
            pooled_aces + LIVE_PROFILE_PRIOR_SERVICE_POINTS * pooled_prior
        ) / (pooled_points + LIVE_PROFILE_PRIOR_SERVICE_POINTS)
    return None


def _shrunk_return_rate(profile, priors):
    """Returner concession estimate using the same long-window surface hierarchy."""
    clay_points = profile.get("clay_return_points", 0.0)
    hard_grass_points = profile.get("hard_grass_return_points", 0.0)
    clay_estimate = None
    hard_grass_estimate = None
    if profile.get("clay_return_matches", 0) >= MIN_MATCHES_PER_SURFACE and clay_points > 0 and priors["clay"] is not None:
        clay_estimate = (
            profile["clay_return_aces"] + LIVE_PROFILE_PRIOR_SERVICE_POINTS * priors["clay"]
        ) / (clay_points + LIVE_PROFILE_PRIOR_SERVICE_POINTS)
    if profile.get("hard_grass_return_matches", 0) >= MIN_MATCHES_PER_SURFACE and hard_grass_points > 0 and priors["hard_grass"] is not None:
        hard_grass_estimate = (
            profile["hard_grass_return_aces"] + LIVE_PROFILE_PRIOR_SERVICE_POINTS * priors["hard_grass"]
        ) / (hard_grass_points + LIVE_PROFILE_PRIOR_SERVICE_POINTS)

    if clay_estimate is not None and hard_grass_estimate is not None:
        return (1 / 3) * clay_estimate + (2 / 3) * hard_grass_estimate
    if clay_estimate is not None:
        return clay_estimate
    if hard_grass_estimate is not None:
        return hard_grass_estimate

    points = profile.get("pooled_return_points", 0.0)
    aces = profile.get("pooled_return_aces", 0.0)
    pooled_prior = priors.get("pooled")
    if points > 0 and pooled_prior is not None:
        return (
            aces + LIVE_PROFILE_PRIOR_SERVICE_POINTS * pooled_prior
        ) / (points + LIVE_PROFILE_PRIOR_SERVICE_POINTS)
    return None


def _profile_year_rates(year):
    """Cache prior-season profile estimates so a long backfill is parsed only once."""
    if year not in _PROFILE_YEAR_CACHE:
        _PROFILE_YEAR_CACHE[year] = player_rates(calculation_eligible_rows(valid_rows(load(year))))
    return _PROFILE_YEAR_CACHE[year]


def _match_date(row):
    """Parse a source YYYYMMDD match/tournament date, returning None for malformed dates."""
    raw = str(row.get("tourney_date") or "").strip()
    if len(raw) != 8 or not raw.isdigit():
        return None
    try:
        return datetime.strptime(raw, "%Y%m%d").date()
    except ValueError:
        return None


def _parse_utc_datetime(value):
    """Parse ISO-8601 timestamps only when the source supplies an explicit UTC offset."""
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _match_start_timestamp(row):
    """Return an actual match start only when its field is explicit or tagged as actual."""
    # Unambiguous source-normalized actual timestamp fields. Every value must carry
    # an explicit UTC offset; scheduled and not-before order-of-play fields are absent.
    for key in (
        "actual_match_start_utc", "match_started_at_utc", "actual_start_at_utc",
        "actual_started_at_utc", "actual_started_at", "actual_start_utc",
    ):
        parsed = _parse_utc_datetime(row.get(key))
        if parsed is not None:
            return parsed

    # A source adapter may normalize a generic timestamp only while explicitly
    # marking its semantic type. Never infer that a field named "match_start" or
    # "start_time" is actual merely from its name.
    if str(row.get("start_time_kind") or "").casefold() == "actual":
        for key in ("started_at", "start_time_utc", "match_start_utc",
                    "match_start_at", "match_datetime_utc"):
            parsed = _parse_utc_datetime(row.get(key))
            if parsed is not None:
                return parsed
    return None


def _match_end_timestamp(row):
    """Return a confirmed UTC finish, or actual start + recorded duration + safety minute."""
    for key in (
        "match_finished_at_utc", "actual_end_at_utc", "completed_at_utc",
        "match_completed_at_utc", "finished_at_utc",
    ):
        parsed = _parse_utc_datetime(row.get(key))
        if parsed is not None:
            return parsed
    started = _match_start_timestamp(row)
    duration = num(row.get("duration_minutes", row.get("minutes")))
    if started is not None and duration is not None and math.isfinite(duration) and duration > 0:
        return started + timedelta(minutes=duration + 1)
    return None


def _source_event_end_date(row):
    """Return a confirmed UTC event completion day; local or provisional end dates are ignored."""
    for key in (
        "actual_event_end_date_utc", "event_actual_end_date_utc",
        "tournament_actual_end_date_utc",
    ):
        raw = str(row.get(key) or "").strip()
        if raw:
            try:
                return date.fromisoformat(raw[:10])
            except ValueError:
                pass
    completed = (
        str(row.get("event_status") or "").casefold() in {"completed", "complete", "finished"}
        or str(row.get("event_completed") or "").casefold() in {"true", "1", "yes"}
    )
    if not completed or str(row.get("end_date_provisional") or "").casefold() in {"true", "1", "yes"}:
        return None
    raw_utc = str(row.get("event_end_date_utc") or "").strip()
    if raw_utc:
        try:
            return date.fromisoformat(raw_utc[:10])
        except ValueError:
            return None
    is_utc = (
        str(row.get("event_end_date_timezone") or "").upper() in {"UTC", "Z", "ETC/UTC"}
        or str(row.get("event_end_date_is_utc") or "").casefold() in {"true", "1", "yes"}
    )
    if not is_utc:
        return None
    for key in ("event_end_date", "tournament_end_date", "end_date"):
        raw = str(row.get(key) or "").strip()
        if raw:
            try:
                return date.fromisoformat(raw[:10])
            except ValueError:
                pass
    return None


def _source_event_key(row):
    """Stable source-edition key for date-precision detection, with alias fallback for fixtures."""
    raw_id = str(row.get("tourney_id") or "").strip()
    if raw_id:
        return f"id:{raw_id}"
    resolved = _row_tournament_id(row)
    if resolved:
        return f"event:{resolved}"
    return f"name:{_normalise_event_name(row.get('tourney_name'))}"


def _source_event_date_granularity(rows, source=None):
    """
    Determine date precision per source tournament edition.

    A TML 2026 feed is not automatically assumed to be daily for every row. An edition
    is considered match-day precise only when that edition itself has multiple distinct
    date values. This keeps a one-date/incomplete edition on the legacy fallback even if
    other tournaments in the same annual file already show daily dates.
    """
    if "TennisMyLife ATP Match Database" not in str(source or ""):
        return {}

    dates_by_event = defaultdict(set)
    for row in rows:
        if row.get("tourney_level") not in TARGET_LEVELS:
            continue
        names = (row.get("winner_name") or "", row.get("loser_name") or "")
        if any("/" in name or " & " in name or " and " in name.casefold() for name in names):
            continue
        event_key = _source_event_key(row)
        match_date = _match_date(row)
        if event_key and match_date is not None:
            dates_by_event[event_key].add(match_date)
    return {
        event_key: ("match_day" if len(values) > 1 else "tournament_start")
        for event_key, values in dates_by_event.items()
    }


def _event_date_granularity(event_rows, source_precision_by_event):
    """Use daily precision for a grouped app event only if each source edition proves it."""
    keys = {_source_event_key(row) for row in event_rows}
    return (
        "match_day"
        if keys and all(source_precision_by_event.get(key) == "match_day" for key in keys)
        else "tournament_start"
    )


def _source_match_date_granularity(rows, source=None):
    """Backward-compatible summary of the finest precision observed in a source."""
    precisions = set(_source_event_date_granularity(rows, source).values())
    if not precisions:
        return "tournament_start"
    if precisions == {"match_day"}:
        return "match_day"
    if precisions == {"tournament_start"}:
        return "tournament_start"
    return "mixed"


def _event_first_match_timestamp(event_rows):
    """Return the first event match instant only when every target row has a real timestamp."""
    timestamps = [_match_start_timestamp(row) for row in event_rows]
    if not timestamps or any(value is None for value in timestamps):
        return None
    return min(timestamps)


def _match_day_definitely_precedes_target(source_day, target_day):
    """
    Compare local calendar days without guessing their time zones.

    A local day may span UTC from 14 hours before its date (UTC+14) to 12 hours
    after the following midnight (UTC-12). Include the source day only when its
    latest possible UTC instant is no later than the target day's earliest possible
    UTC instant. This protects overlapping events in different time zones without
    inventing a local clock time.
    """
    source_latest_utc = (
        datetime.combine(source_day + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        + timedelta(hours=12)
    )
    target_earliest_utc = (
        datetime.combine(target_day, datetime.min.time(), tzinfo=timezone.utc)
        - timedelta(hours=14)
    )
    return source_latest_utc <= target_earliest_utc


def _legacy_max_event_days(row):
    """Conservative maximum main-draw duration for a legacy source event level."""
    level = str(row.get("tourney_level") or "").strip()
    return LEGACY_MAX_EVENT_DAYS_BY_LEVEL.get(level, LEGACY_UNKNOWN_MAX_EVENT_DAYS)


def _legacy_event_window_end_date(row):
    """Latest possible event day for a legacy row, based on its source-level duration bound."""
    match_date = _match_date(row)
    if match_date is None:
        return None
    return match_date + timedelta(days=_legacy_max_event_days(row) - 1)


def _legacy_event_window_precedes_target(row, target_start_date, target_start_timestamp=None):
    """
    Whether the complete maximum possible source-event window precedes the target.

    This is an explicitly conservative duration bound, not a recovered actual event-end
    date. Historical annual sources do not contain individual match dates or end dates.
    """
    last_possible_day = _legacy_event_window_end_date(row)
    if last_possible_day is None:
        return False
    if target_start_timestamp is not None:
        source_latest_utc = (
            datetime.combine(last_possible_day + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
            + timedelta(hours=12)
        )
        return source_latest_utc <= target_start_timestamp
    return _match_day_definitely_precedes_target(last_possible_day, target_start_date)


def _target_day_earliest_utc(target_day):
    """Earliest possible UTC instant of a venue-local calendar day (UTC+14 bound)."""
    return (
        datetime.combine(target_day, datetime.min.time(), tzinfo=timezone.utc)
        - timedelta(hours=14)
    )


def _utc_day_end_exclusive(day_value):
    """Exclusive UTC end boundary for a UTC calendar day."""
    return datetime.combine(day_value + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)


def _row_precedes_target(
    row, target_start_date, date_precision, target_start_timestamp=None,
):
    """Whether a completed training match is provably earlier than the target's first match."""
    match_date = _match_date(row)
    if match_date is None:
        return False
    match_end = _match_end_timestamp(row)
    if match_end is not None:
        if target_start_timestamp is not None:
            return match_end < target_start_timestamp
        return match_end < _target_day_earliest_utc(target_start_date)
    if date_precision in {"match_day", "match_timestamp"}:
        return _match_day_definitely_precedes_target(match_date, target_start_date)
    event_end = _source_event_end_date(row)
    if event_end is not None:
        event_end_exclusive = _utc_day_end_exclusive(event_end)
        target_boundary = (
            target_start_timestamp if target_start_timestamp is not None
            else _target_day_earliest_utc(target_start_date)
        )
        return event_end_exclusive <= target_boundary
    return _legacy_event_window_precedes_target(row, target_start_date, target_start_timestamp)

def _prior_year_rows(year):
    """Return eligible ATP training rows from a completed prior season."""
    return calculation_eligible_rows(valid_rows(load(year)))


def _latest_possible_utc_finish_of_venue_day(venue_day):
    """Latest UTC instant of a venue-local day, assuming the global civil TZ bound UTC-12."""
    return (
        datetime.combine(venue_day + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        + timedelta(hours=12)
    )


def _event_completion_precedes_target(
    event_rows, target_start_date, target_start_timestamp=None, match_day_precision=False,
):
    """Prove that every match in an earlier event edition finished before the target."""
    if not event_rows:
        return False
    target_boundary = (
        target_start_timestamp
        if target_start_timestamp is not None
        else _target_day_earliest_utc(target_start_date)
    )
    match_ends = [_match_end_timestamp(row) for row in event_rows]
    if match_ends and all(value is not None for value in match_ends):
        return max(match_ends) < target_boundary
    event_ends = [_source_event_end_date(row) for row in event_rows]
    if event_ends and all(value is not None for value in event_ends) and len(set(event_ends)) == 1:
        return _utc_day_end_exclusive(event_ends[0]) <= target_boundary

    # The TML ATP feed includes the actual played date and round for every singles result.
    # A scored Final row proves the event edition reached its final rubber; its match day
    # therefore establishes the event's latest completed match day. Use timezone bounds,
    # not an invented time-of-day or a level-based event window, for these daily editions.
    if match_day_precision:
        final_rows = [
            row for row in event_rows
            if str(row.get("round") or "").strip().upper() in {"F", "FINAL"}
            and str(row.get("score") or "").strip()
        ]
        final_days = [_match_date(row) for row in final_rows]
        final_days = [value for value in final_days if value is not None]
        if final_days:
            final_day = max(final_days)
            if target_start_timestamp is not None:
                return _latest_possible_utc_finish_of_venue_day(final_day) < target_start_timestamp
            return _match_day_definitely_precedes_target(final_day, target_start_date)

    starts = [_match_date(row) for row in event_rows]
    starts = [value for value in starts if value is not None]
    if not starts:
        return False
    event_start = min(starts)
    max_days = max(_legacy_max_event_days(row) for row in event_rows)
    latest_day = event_start + timedelta(days=max_days - 1)
    if target_start_timestamp is not None:
        return _latest_possible_utc_finish_of_venue_day(latest_day) <= target_start_timestamp
    return _match_day_definitely_precedes_target(latest_day, target_start_date)


def _normalisation_anchor_event_scores(rows, profiles, tour_rate):
    """
    Score each completed standard event and apply the production normaliser cohort rule.

    Prefer events with >= MIN_NORMALISER_SERVER_SIDES. If none clear the stable cohort,
    use all rateable completed events. Next Gen and Davis Cup are never anchor events.
    """
    by_event = defaultdict(list)
    for row in calculation_eligible_rows(valid_rows(rows)):
        event_id = _row_tournament_id(row)
        if event_id is None or event_id in CALC_TARGET_ONLY_EVENT_IDS:
            continue
        by_event[event_id].append(row)

    scored = {}
    for event_id, event_rows in by_event.items():
        clusters = event_match_ratio_clusters(event_rows, profiles, tour_rate)
        ratios = [ratio for cluster in clusters for ratio in cluster]
        if ratios:
            scored[event_id] = {
                "raw": sum(ratios) / len(ratios),
                "adjustedServerSides": len(ratios),
                "matches": len(event_rows),
            }
    stable = {
        event_id: value for event_id, value in scored.items()
        if value["adjustedServerSides"] >= MIN_NORMALISER_SERVER_SIDES
    }
    return stable or scored


def _normalisation_rows_for_scored_events(rows, event_scores):
    """Return only rows belonging to the event cohort actually used by the anchor."""
    event_ids = set(event_scores)
    return [
        row for row in rows
        if _row_tournament_id(row) in event_ids
    ]


def _chronological_normalisation_anchor_rows(
    year, rows, target_event_id, target_start_date, profiles, tour_rate,
    target_start_timestamp=None, source_precision_by_event=None,
):
    """
    Select full completed earlier events for the normalisation anchor, separately from
    profile training. Partial concurrent events may train profiles but never define 1.00.
    Chronology checks inspect all identified singles, including missing-stat matches;
    only valid-stat rows enter the resulting normalisation sample.
    """
    chronology_by_source_event = defaultdict(list)
    for row in rows:
        if row.get("tourney_level") not in LEVELS:
            continue
        names = (row.get("winner_name") or "", row.get("loser_name") or "")
        if any("/" in name or " & " in name or " and " in name.casefold() for name in names):
            continue
        event_id = _row_tournament_id(row)
        if event_id is None or event_id == target_event_id:
            continue
        if _match_date(row) is None:
            continue
        chronology_by_source_event[_source_event_key(row)].append(row)

    valid_by_source_event = defaultdict(list)
    for row in calculation_eligible_rows(valid_rows(rows)):
        event_id = _row_tournament_id(row)
        if event_id is None or event_id == target_event_id:
            continue
        valid_by_source_event[_source_event_key(row)].append(row)

    completed_valid_rows = []
    for source_event_key, chronology_rows in chronology_by_source_event.items():
        if _event_completion_precedes_target(
            chronology_rows, target_start_date, target_start_timestamp,
            match_day_precision=(
                (source_precision_by_event or {}).get(source_event_key) == "match_day"
            ),
        ):
            completed_valid_rows.extend(valid_by_source_event.get(source_event_key, []))

    anchor_scores = _normalisation_anchor_event_scores(
        completed_valid_rows, profiles, tour_rate,
    )
    if anchor_scores:
        used_rows = _normalisation_rows_for_scored_events(completed_valid_rows, anchor_scores)
        return used_rows, "completed_same_season_events", anchor_scores

    if year > PROFILE_HISTORY_START_YEAR:
        prior = _prior_year_rows(year - 1)
        prior_scores = _normalisation_anchor_event_scores(prior, profiles, tour_rate)
        if prior_scores:
            used_prior_rows = _normalisation_rows_for_scored_events(prior, prior_scores)
            return used_prior_rows, "prior_season_fallback", prior_scores

    return [], "no_completed_event_anchor", {}


def _chronological_profiles_and_anchor(
    year, rows, target_start_date, training_precision_by_event, target_start_timestamp=None,
):
    """Fit profiles using each source edition's own verified date precision."""
    before = [
        row for row in calculation_eligible_rows(valid_rows(rows))
        if _row_precedes_target(
            row,
            target_start_date,
            training_precision_by_event.get(_source_event_key(row), "tournament_start"),
            target_start_timestamp,
        )
    ]
    if before:
        profiles_current = player_rates(before, prior_points=PROFILE_PRIOR_SERVICE_POINTS)
        profiles = build_live_profiles(year, profiles_current)
        tour_rate = tour_average_ace_rate(before)
    else:
        # Opening-event anchor: the completed preceding season is the only permissible
        # calibration sample. Its profiles are fitted on that prior season's ATP rows and
        # historical player history, never on any match from the target season.
        if year <= PROFILE_HISTORY_START_YEAR:
            return None, None, []
        prior = _prior_year_rows(year - 1)
        if not prior:
            return None, None, []
        profiles_current = player_rates(prior, prior_points=PROFILE_PRIOR_SERVICE_POINTS)
        profiles = build_live_profiles(year - 1, profiles_current)
        tour_rate = tour_average_ace_rate(prior)
        before = prior
    if tour_rate is None or not 0.0 < tour_rate < 1.0:
        return None, None, []
    return profiles, tour_rate, before

def _strict_season_rows(year):
    """Load and cache raw season rows for repeated event-by-event strict chronology fits."""
    year = int(year)
    if year not in _STRICT_SEASON_ROWS_CACHE:
        _STRICT_SEASON_ROWS_CACHE[year] = load(year)
    return _STRICT_SEASON_ROWS_CACHE[year]


def _official_period_for_event_rows(year, event_rows, event_period_registry):
    """Resolve the target to one or more mapped source editions of the same app event."""
    tournament_ids = {_row_tournament_id(row) for row in event_rows}
    if len(tournament_ids) != 1 or None in tournament_ids:
        return None
    return period_for_rows(
        event_rows, year, event_period_registry,
        expected_tournament_id=next(iter(tournament_ids)),
    )


def _strict_completed_event_rows(year, rows, target_period, event_period_registry):
    """Use whole source editions only when an actual ATP Results Archive period has ended."""
    by_source_id = defaultdict(list)
    for row in rows:
        if row.get("tourney_level") not in LEVELS:
            continue
        names = (row.get("winner_name") or "", row.get("loser_name") or "")
        if any("/" in name or " & " in name or " and " in name.casefold() for name in names):
            continue
        source_id = str(row.get("tourney_id") or "").strip()
        if source_id:
            by_source_id[source_id].append(row)

    selected = []
    by_period = event_period_registry.get("by_source_id", {})
    for source_id, source_rows in by_source_id.items():
        period = by_period.get((int(year), source_id))
        if completed_before(period, target_period):
            selected.extend(source_rows)
    # Only complete, valid ATP singles enter player profiles or normalisation scores.
    return calculation_eligible_rows(valid_rows(selected))


def _strict_chronological_profiles_and_anchor(year, rows, target_period, event_period_registry):
    """Fit player profiles only from source editions fully completed before the target period."""
    training_rows = _strict_completed_event_rows(year, rows, target_period, event_period_registry)
    profile_year = int(year)
    if not training_rows:
        if int(year) <= PROFILE_HISTORY_START_YEAR:
            return None, None, []
        profile_year = int(year) - 1
        prior_rows = _strict_completed_event_rows(
            profile_year, _strict_season_rows(profile_year), target_period, event_period_registry,
        )
        if not prior_rows:
            return None, None, []
        training_rows = prior_rows

    current_profiles = player_rates(training_rows, prior_points=PROFILE_PRIOR_SERVICE_POINTS)
    profiles = build_live_profiles(
        profile_year,
        current_profiles,
        strict_target_period=target_period,
        event_period_registry=event_period_registry,
    )
    tour_rate = tour_average_ace_rate(training_rows)
    if tour_rate is None or not 0.0 < tour_rate < 1.0:
        return None, None, []
    return profiles, tour_rate, training_rows


def _strict_normalisation_anchor_rows(year, rows, target_period, profiles, tour_rate, event_period_registry):
    """Normalise only against complete official ATP event periods earlier than the target."""
    completed_rows = _strict_completed_event_rows(year, rows, target_period, event_period_registry)
    anchor_scores = _normalisation_anchor_event_scores(completed_rows, profiles, tour_rate)
    if anchor_scores:
        used_rows = _normalisation_rows_for_scored_events(completed_rows, anchor_scores)
        return used_rows, "completed_same_season_official_events", anchor_scores

    if int(year) > PROFILE_HISTORY_START_YEAR:
        prior_year = int(year) - 1
        prior_rows = _strict_completed_event_rows(
            prior_year, _strict_season_rows(prior_year), target_period, event_period_registry,
        )
        prior_scores = _normalisation_anchor_event_scores(prior_rows, profiles, tour_rate)
        if prior_scores:
            used_prior_rows = _normalisation_rows_for_scored_events(prior_rows, prior_scores)
            return used_prior_rows, "prior_season_official_events", prior_scores

    return [], "no_completed_official_event_anchor", {}


def build_live_profiles(profile_year, current_profiles, strict_target_period=None, event_period_registry=None):
    """
    Build a broad live profile database from current-season plus prior ATP seasons.

    Current-season TML IDs are alphanumeric, while older Sackmann IDs are numeric.
    Cross-source backfill therefore uses a unique normalised full-name identity key,
    not raw IDs. Ambiguous same-name collisions are never merged. Historical samples
    are decayed by 0.90 per year and aggregated, rather than selecting a single prior
    season. Surface-qualified estimates take precedence; sparse profiles are shrunk
    toward the recency-weighted tour/surface prior. Each profile records its source,
    sample and profile year.

    This policy is also reused by historical leave-one-tournament-out ratings.
    """
    live = {player_id: dict(profile) for player_id, profile in current_profiles.items()}
    current_by_name = defaultdict(list)
    raw_by_name = defaultdict(lambda: {
        "clay_aces": 0.0, "clay_service_points": 0.0, "clay_matches": 0.0,
        "hard_grass_aces": 0.0, "hard_grass_service_points": 0.0, "hard_grass_matches": 0.0,
        "pooled_serve_aces": 0.0, "pooled_serve_points": 0.0, "pooled_serve_matches": 0.0,
        "clay_return_aces": 0.0, "clay_return_points": 0.0, "clay_return_matches": 0.0,
        "hard_grass_return_aces": 0.0, "hard_grass_return_points": 0.0, "hard_grass_return_matches": 0.0,
        "pooled_return_aces": 0.0, "pooled_return_points": 0.0, "pooled_return_matches": 0.0,
    })
    most_recent_year_by_name = {}
    most_recent_id_by_name = {}

    def name_key(profile):
        return _normalise_profile_name(profile.get("name") or "")

    def add_raw(target, source, weight):
        for field in target:
            if field.endswith("_matches"):
                target[field] += float(source.get(field, 0) or 0)
            else:
                target[field] += float(source.get(field, 0.0) or 0.0) * weight

    # Current-season records are the freshest identity/name and sample layer.
    for player_id, profile in live.items():
        key = name_key(profile)
        if key:
            current_by_name[key].append(player_id)
            add_raw(raw_by_name[key], profile, 1.0)
            most_recent_year_by_name[key] = profile_year
            most_recent_id_by_name[key] = player_id
        profile["serve_rate_season"] = profile_year if profile.get("serve_rate") is not None else None
        profile["serve_rate_source"] = (
            "current-season-qualified" if profile.get("serve_rate") is not None else None
        )
        profile["serve_rate_sample_matches"] = profile.get("serve_matches", 0)
        profile["serve_rate_sample_points"] = profile.get(
            "serve_service_points", profile.get("clay_service_points", 0.0)
            + profile.get("hard_grass_service_points", 0.0)
        )
        profile["concede_rate_season"] = (
            profile_year if profile.get("concede_rate") is not None else None
        )
        profile["concede_rate_source"] = profile.get("concede_rate_source")
        profile["concede_matches"] = profile.get("concede_matches", 0)
        profile["concede_service_points"] = profile.get("concede_service_points", 0.0)

    # Detect duplicate full-name keys within the current source before crosswalking.
    ambiguous_names = {
        key for key, player_ids in current_by_name.items() if len(player_ids) != 1
    }

    # Merge all available prior-year ATP tour histories using a stable name crosswalk.
    lower_year = max(PROFILE_HISTORY_START_YEAR, profile_year - LIVE_PROFILE_FALLBACK_SEASONS)
    historical_profiles_by_name = defaultdict(list)
    for historical_year in range(profile_year - 1, lower_year - 1, -1):
        if strict_target_period is None:
            historical = _profile_year_rates(historical_year)
        else:
            if event_period_registry is None:
                raise RuntimeError("strict profile history requires the official ATP event-period registry")
            historical_rows = _strict_completed_event_rows(
                historical_year,
                _strict_season_rows(historical_year),
                strict_target_period,
                event_period_registry,
            )
            _STRICT_PROFILE_MATCH_COUNTS[historical_year] = len(historical_rows)
            historical = player_rates(historical_rows)
        by_name = defaultdict(list)
        for player_id, previous in historical.items():
            key = name_key(previous)
            if key:
                by_name[key].append((player_id, previous))
        for key, candidates in by_name.items():
            if len(candidates) != 1:
                ambiguous_names.add(key)
                continue
            player_id, previous = candidates[0]
            if key in ambiguous_names:
                continue

            decay = LIVE_PROFILE_HISTORY_DECAY ** (profile_year - historical_year)
            add_raw(raw_by_name[key], previous, decay)
            historical_profiles_by_name[key].append((historical_year, player_id, previous))

            # Attach the prior history to the current ATP ID if the unique name matches.
            current_ids = current_by_name.get(key, [])
            target_id = (
                current_ids[0] if len(current_ids) == 1
                else most_recent_id_by_name.get(key, player_id)
            )
            if target_id not in live:
                live[target_id] = dict(previous)
                live[target_id]["id"] = target_id
                live[target_id]["serve_rate_season"] = None
                live[target_id]["serve_rate_source"] = None
                live[target_id]["serve_rate_sample_matches"] = 0
                live[target_id]["serve_rate_sample_points"] = 0
                live[target_id]["concede_rate_season"] = None
            most_recent_year_by_name.setdefault(key, historical_year)
            most_recent_id_by_name.setdefault(key, target_id)

    # Recency-weighted population priors from the same profile evidence window.
    prior_profiles = {
        key: values for key, values in raw_by_name.items()
        if key not in ambiguous_names
    }
    surface_priors = _surface_priors(prior_profiles)

    # Fill sparse/current profiles from the multi-season player sample. A qualified
    # current-season profile remains authoritative; otherwise use the weighted career
    # window, with a low-sample pooled estimate as the final player-specific fallback.
    for key, source in raw_by_name.items():
        if not key or key in ambiguous_names:
            continue
        target_ids = current_by_name.get(key, [])
        target_id = target_ids[0] if len(target_ids) == 1 else most_recent_id_by_name.get(key)
        if target_id is None or target_id not in live:
            continue
        profile = live[target_id]
        current_serve_qualified = (
            profile_year == profile.get("serve_rate_season")
            and profile.get("serve_rate") is not None
            and profile.get("serve_matches", 0) >= MIN_MATCHES_PER_SURFACE
            and (
                profile.get("clay_matches", 0) >= MIN_MATCHES_PER_SURFACE
                or profile.get("hard_grass_matches", 0) >= MIN_MATCHES_PER_SURFACE
            )
        )
        current_return_qualified = (
            profile_year == profile.get("concede_rate_season")
            and profile.get("concede_rate") is not None
            and profile.get("concede_rate_source") == "surface-qualified"
        )
        serve_rate = _shrunk_serve_rate(source, surface_priors)
        if not current_serve_qualified and serve_rate is not None:
            profile["serve_rate"] = serve_rate
            profile["serve_rate_season"] = most_recent_year_by_name.get(key, profile_year)
            has_surface = (
                source["clay_matches"] >= MIN_MATCHES_PER_SURFACE
                or source["hard_grass_matches"] >= MIN_MATCHES_PER_SURFACE
            )
            profile["serve_rate_source"] = (
                "career-history-surface-shrunk" if has_surface else "career-history-pooled-shrunk"
            )
            profile["serve_rate_sample_matches"] = int(
                source["clay_matches"] + source["hard_grass_matches"]
                or source["pooled_serve_matches"]
            )
            profile["serve_rate_sample_points"] = int(round(
                source["clay_service_points"] + source["hard_grass_service_points"]
                or source["pooled_serve_points"]
            ))
            profile["serve_rate_prior_points"] = LIVE_PROFILE_PRIOR_SERVICE_POINTS

        concede_rate = _shrunk_return_rate(source, surface_priors)
        if not current_return_qualified and concede_rate is not None:
            profile["concede_rate"] = concede_rate
            profile["concede_rate_season"] = most_recent_year_by_name.get(key, profile_year)
            has_surface = (
                source["clay_return_matches"] >= MIN_MATCHES_PER_SURFACE
                or source["hard_grass_return_matches"] >= MIN_MATCHES_PER_SURFACE
            )
            profile["concede_rate_source"] = (
                "career-history-surface-shrunk" if has_surface else "career-history-pooled-shrunk"
            )
            profile["concede_matches"] = int(
                source["clay_return_matches"] + source["hard_grass_return_matches"]
                or source["pooled_return_matches"]
            )
            profile["concede_service_points"] = int(round(
                source["clay_return_points"] + source["hard_grass_return_points"]
                or source["pooled_return_points"]
            ))
            profile["concede_rate_prior_points"] = LIVE_PROFILE_PRIOR_SERVICE_POINTS

    return live



def _normalise_profile_name(name):
    return "".join(
        char for char in unicodedata.normalize("NFKD", name).casefold()
        if char.isalnum()
    )


def ensure_event_profiles(event_rows, profiles, tour_rate):
    """Crosswalk names and count every side that uses a neutral tour-average prior.

    A unique normalized full name may bridge TML alphanumeric IDs to Sackmann numeric IDs.
    If no trustworthy player-specific rate exists, use an explicit tour-average prior and
    count that use. Ambiguous identities are never assigned another player's profile.

    Profile-assignment diagnostics are unique per player/role. Side-use diagnostics are
    counted for every server side, including later matches by a player whose profile was
    already assigned the neutral prior earlier in this event.
    """
    candidates = defaultdict(list)
    for profile in profiles.values():
        key = _normalise_profile_name(profile.get("name") or "")
        if key:
            candidates[key].append(profile)
    unique_by_name = {
        key: values[0] for key, values in candidates.items() if len(values) == 1
    }

    coverage = {
        "tour_prior_server_profiles": 0,
        "tour_prior_returner_profiles": 0,
        "tour_prior_server_side_uses": 0,
        "tour_prior_returner_side_uses": 0,
        "career_history_server_sides": 0,
        "career_history_returner_sides": 0,
        "missing_server_profile_before_fallback": 0,
        "missing_returner_profile_before_fallback": 0,
        "missing_both_profiles_before_fallback": 0,
        "tour_prior_sides": 0,
        "rateable_server_sides": 0,
        "tour_prior_fallback_details": [],
    }
    fallback_profile_roles = set()

    def record_fallback(role, identity):
        key = (str(identity.get("player_id") or ""), role)
        if key in fallback_profile_roles:
            return
        fallback_profile_roles.add(key)
        if role == "server":
            coverage["missing_server_profile_before_fallback"] += 1
            coverage["tour_prior_server_profiles"] += 1
        else:
            coverage["missing_returner_profile_before_fallback"] += 1
            coverage["tour_prior_returner_profiles"] += 1
        coverage["tour_prior_fallback_details"].append({
            **identity,
            "role": role,
            "reason": (
                "ambiguous_name_match"
                if (
                    not identity["had_exact_player_profile"]
                    and identity["name_candidate_count"] > 1
                )
                else (
                    "player_profile_exists_without_rate"
                    if identity["had_player_profile"] else "no_player_profile_in_history"
                )
            ),
        })

    for row in event_rows:
        profiles_by_role = {}
        profile_identity = {}
        for player_id_key, player_name_key in (
            ("winner_id", "winner_name"),
            ("loser_id", "loser_name"),
        ):
            player_id = row.get(player_id_key)
            player_name = row.get(player_name_key) or ""
            profile = profiles.get(player_id)
            had_exact_player_profile = profile is not None
            normalized_name = _normalise_profile_name(player_name)
            name_candidates = candidates.get(normalized_name, []) if normalized_name else []
            candidate = unique_by_name.get(normalized_name)
            had_player_profile = profile is not None or bool(name_candidates)

            # Crosswalk current TML IDs to historical archive IDs by unique full name.
            if candidate is not None and profile is None:
                profile = dict(candidate)
                profile["id"] = player_id
                profile["name"] = player_name or profile.get("name", "")
                profiles[player_id] = profile
            if profile is None:
                profile = {
                    "id": player_id,
                    "name": player_name,
                    "serve_rate": None,
                    "concede_rate": None,
                    "serve_rate_source": None,
                    "concede_rate_source": None,
                }
                profiles[player_id] = profile

            # Fill only missing roles from a unique alias profile; current-source values win.
            if candidate is not None and candidate is not profile:
                for field in (
                    "serve_rate", "serve_rate_source", "concede_rate",
                    "concede_rate_source", "serve_rate_season", "concede_rate_season",
                    "serve_rate_sample_matches", "serve_rate_sample_points",
                    "concede_matches", "concede_service_points",
                    "serve_rate_prior_points", "concede_rate_prior_points",
                ):
                    if profile.get(field) is None and candidate.get(field) is not None:
                        profile[field] = candidate[field]

            profiles_by_role[player_id_key] = profile
            profile_identity[player_id_key] = {
                "player_id": player_id,
                "player_name": player_name,
                "had_player_profile": had_player_profile,
                "had_exact_player_profile": had_exact_player_profile,
                "name_candidate_count": len(name_candidates),
            }

        sides = (
            ("winner_id", "loser_id", "w_svpt"),
            ("loser_id", "winner_id", "l_svpt"),
        )
        for server_id_key, returner_id_key, service_points_key in sides:
            server_profile = profiles_by_role[server_id_key]
            returner_profile = profiles_by_role[returner_id_key]
            serve_rate = server_profile.get("serve_rate")
            concede_rate = returner_profile.get("concede_rate")
            server_fallback = (
                serve_rate is None
                or server_profile.get("serve_rate_source") == "tour-average-prior-only"
            )
            returner_fallback = (
                concede_rate is None
                or returner_profile.get("concede_rate_source") == "tour-average-prior-only"
            )

            if server_fallback:
                coverage["tour_prior_server_side_uses"] += 1
                record_fallback("server", profile_identity[server_id_key])
                server_profile["serve_rate"] = tour_rate
                server_profile["serve_rate_source"] = "tour-average-prior-only"
                serve_rate = tour_rate

            if returner_fallback:
                coverage["tour_prior_returner_side_uses"] += 1
                record_fallback("returner", profile_identity[returner_id_key])
                returner_profile["concede_rate"] = tour_rate
                returner_profile["concede_rate_source"] = "tour-average-prior-only"
                concede_rate = tour_rate

            if server_fallback and returner_fallback:
                coverage["missing_both_profiles_before_fallback"] += 1
            if server_fallback or returner_fallback:
                coverage["tour_prior_sides"] += 1
            if str(server_profile.get("serve_rate_source") or "").startswith("career-history"):
                coverage["career_history_server_sides"] += 1
            if str(returner_profile.get("concede_rate_source") or "").startswith("career-history"):
                coverage["career_history_returner_sides"] += 1

            service_points = num(row.get(service_points_key))
            if (
                serve_rate is None or concede_rate is None
                or not math.isfinite(serve_rate) or not math.isfinite(concede_rate)
                or not 0.0 < serve_rate < 1.0 or not 0.0 < concede_rate < 1.0
                or tour_rate is None or not 0.0 < tour_rate < 1.0
                or service_points is None or service_points <= 0
            ):
                continue
            expected = expected_calibrated_aces(
                serve_rate, concede_rate, tour_rate, service_points
            )
            if math.isfinite(expected) and expected > MIN_EXPECTED_ACES:
                coverage["rateable_server_sides"] += 1

    return coverage


def dedupe_live_profiles_with_diagnostics(profiles):
    """
    Build the name-keyed Android index without silently merging conflicting same-name players.

    Different archive IDs with the same normalized name are collapsed only when same-season
    rates agree. Conflicting same-season identities are omitted because ATP live stats arrive
    as display names, not stable player IDs. Across seasons, the newest/strongest record wins.
    """
    source_priority = {
        "current-season-qualified": 5,
        "career-history-surface-shrunk": 4,
        "prior-season-qualified": 3,
        "career-history-pooled-shrunk": 2,
        "current-season-shrunk": 2,
        "prior-season-shrunk": 1,
    }
    groups = defaultdict(list)
    for profile in profiles:
        key = _normalise_profile_name((profile.get("name") or "").strip())
        if key:
            groups[key].append(dict(profile))

    result = []
    ambiguous = 0
    collapsed = 0
    concede_priority = {
        "surface-qualified": 4,
        "career-history-surface-shrunk": 3,
        "pooled-fallback": 2,
        "career-history-pooled-shrunk": 1,
        "tour-average-prior-only": 0,
    }

    for key, group in groups.items():
        collapsed += max(0, len(group) - 1)
        seasons = {
            profile.get("serve_rate_season") or profile.get("concede_rate_season")
            for profile in group
            if profile.get("serve_rate_season") or profile.get("concede_rate_season")
        }
        if len(group) > 1 and len(seasons) == 1:
            # Similar rates do not prove distinct archive IDs are the same athlete.
            ambiguous += 1
            continue

        def serve_rank(profile):
            return (
                source_priority.get(profile.get("serve_rate_source"), 0),
                profile.get("serve_rate_season") or 0,
                profile.get("serve_rate_sample_points") or 0,
                profile.get("serve_rate_sample_matches") or 0,
            )

        candidate = dict(max(group, key=serve_rank))
        best_return = max(
            group,
            key=lambda p: (
                concede_priority.get(p.get("concede_rate_source"), 0),
                p.get("concede_rate_season") or 0,
                p.get("concede_service_points") or 0,
            ),
        )
        if best_return.get("concede_rate") is not None:
            for field in (
                "concede_rate", "concede_rate_season", "concede_rate_source",
                "concede_matches", "concede_service_points", "concede_rate_prior_points",
            ):
                candidate[field] = best_return.get(field)
        result.append(candidate)

    return result, {
        "duplicateNameRecordsCollapsed": collapsed,
        "ambiguousNameCollisionsExcluded": ambiguous,
    }


def dedupe_live_profiles(profiles):
    """Compatibility wrapper returning only safely name-resolvable profiles."""
    return dedupe_live_profiles_with_diagnostics(profiles)[0]


def tour_average_ace_rate(usable):
    """Season-wide ace probability per service point across usable tour-level matches."""
    total_aces = sum(num(r["w_ace"]) + num(r["l_ace"]) for r in usable)
    total_points = sum(num(r["w_svpt"]) + num(r["l_svpt"]) for r in usable)
    return total_aces / total_points if total_points > 0 else None


def expected_calibrated_aces(serve_rate, concede_rate, tour_rate, service_points):
    """Log5/odds-ratio expected aces calibrated to the season tour-average ace rate."""
    if not all(0.0 < rate < 1.0 for rate in (serve_rate, concede_rate, tour_rate)):
        return 0.0
    server_odds = serve_rate / (1.0 - serve_rate)
    returner_odds = concede_rate / (1.0 - concede_rate)
    tour_odds = tour_rate / (1.0 - tour_rate)
    matchup_odds = (server_odds * returner_odds) / tour_odds
    if not math.isfinite(matchup_odds) or matchup_odds <= 0.0:
        return 0.0
    expected_ace_rate = matchup_odds / (1.0 + matchup_odds)
    return expected_ace_rate * service_points


def event_raw_scores(usable, profiles, exclude_event_ids=None, tour_rate=None):
    """
    Apply the calibrated match-level expected-aces formula to each event.

    Expected ace odds multiply the server's odds by the returner's concession odds and
    divide by the season tour-average ace odds. Returns raw event means before the
    season-wide normalisation.
    """
    usable = calculation_eligible_rows(usable)
    excluded = exclude_event_ids or set()
    if tour_rate is None:
        tour_rate = tour_average_ace_rate(usable)
    if tour_rate is None or not 0.0 < tour_rate < 1.0:
        return {}, defaultdict(float), defaultdict(float), defaultdict(int)
    per_event = defaultdict(list)
    event_aces = defaultdict(float); event_sv = defaultdict(float)
    event_matches = defaultdict(int)

    for r in usable:
        tid = _row_tournament_id(r)
        if tid is None or tid in excluded:
            continue
        w_sv, l_sv = num(r["w_svpt"]), num(r["l_svpt"])
        w_ac, l_ac = num(r["w_ace"]), num(r["l_ace"])
        wid, lid = r["winner_id"], r["loser_id"]
        event_aces[tid] += w_ac + l_ac
        event_sv[tid] += w_sv + l_sv
        event_matches[tid] += 1

        for server, returner, sv, ac in ((wid, lid, w_sv, w_ac), (lid, wid, l_sv, l_ac)):
            ps = profiles.get(server, {}).get("serve_rate")
            qr = profiles.get(returner, {}).get("concede_rate")
            if ps is None or qr is None:
                continue
            expected = expected_calibrated_aces(ps, qr, tour_rate, sv)
            # Keep every mathematically valid player-server side. Calibrated expected-ace
            # counts below 0.5 are floored at 0.5 rather than dropping valid observations.
            if expected <= MIN_EXPECTED_ACES:
                continue
            expected = max(expected, EXPECTED_ACES_FLOOR)
            per_event[tid].append(ac / expected)

    raw = {
        t: sum(v) / len(v)
        for t, v in per_event.items()
        if len(v) >= MIN_NORMALISER_SERVER_SIDES
    }
    return raw, event_aces, event_sv, event_matches


def event_match_ratio_clusters(event_rows, profiles, tour_rate):
    """Keep both server sides together as one independent match-level bootstrap cluster."""
    clusters = []
    for row in event_rows:
        winner, loser = row["winner_id"], row["loser_id"]
        sides = []
        for server, returner, service_points, aces in (
            (winner, loser, num(row["w_svpt"]), num(row["w_ace"])),
            (loser, winner, num(row["l_svpt"]), num(row["l_ace"])),
        ):
            serve_rate = profiles.get(server, {}).get("serve_rate")
            concede_rate = profiles.get(returner, {}).get("concede_rate")
            if serve_rate is None or concede_rate is None:
                continue
            expected = expected_calibrated_aces(serve_rate, concede_rate, tour_rate, service_points)
            if not math.isfinite(expected) or expected <= MIN_EXPECTED_ACES:
                continue
            sides.append(aces / max(expected, EXPECTED_ACES_FLOOR))
        if sides:
            clusters.append(sides)
    return clusters


def bootstrap_event_interval(clusters, normaliser, iterations=EVENT_CI_BOOTSTRAP_ITERATIONS, seed=1):
    """Conditional 95% interval; resample whole matches, holding profiles and normaliser fixed."""
    if not clusters or normaliser <= 0 or not math.isfinite(normaliser):
        return None
    rng = random.Random(seed)
    values = []
    for _ in range(iterations):
        ratios = []
        for _ in range(len(clusters)):
            ratios.extend(rng.choice(clusters))
        if ratios:
            values.append((sum(ratios) / len(ratios)) / normaliser)
    if len(values) < max(100, int(iterations * 0.9)):
        return None
    values.sort()
    def percentile(q):
        position = (len(values) - 1) * q
        low, high = int(math.floor(position)), int(math.ceil(position))
        return values[low] + (values[high] - values[low]) * (position - low)
    return {"low": percentile(0.025), "high": percentile(0.975)}



def event_side_diagnostics(event_rows, profiles, tour_rate, retain_per_tail=10):
    """Compact archive diagnostic matching the Live Now highest/lowest side detail."""
    total_aces = 0
    total_points = 0
    server_profiles_matched = 0
    returner_profiles_matched = 0
    server_fallbacks = 0
    returner_fallbacks = 0
    sides = []
    for match_index, row in enumerate(event_rows, start=1):
        match_num = str(row.get("match_num") or "").strip()
        # Davis Cup tie labels are combined into one season event, but their local
        # match numbers can repeat. Use the event-wide row index to keep diagnostics unique.
        is_davis_cup = (
            row.get("tourney_level") == "D"
            or _normalise_event_name(row.get("tourney_name")).startswith("daviscup")
        )
        match_id = (
            f"dc{match_index:03d}" if is_davis_cup
            else (f"m{int(match_num):03d}" if match_num.isdigit() else f"m{match_index:03d}")
        )
        total_aces += int(num(row.get("w_ace")) + num(row.get("l_ace")))
        total_points += int(num(row.get("w_svpt")) + num(row.get("l_svpt")))
        for server_id, returner_id, server_name, returner_name, aces_key, points_key in (
            ("winner_id", "loser_id", "winner_name", "loser_name", "w_ace", "w_svpt"),
            ("loser_id", "winner_id", "loser_name", "winner_name", "l_ace", "l_svpt"),
        ):
            server_id_value = row.get(server_id)
            returner_id_value = row.get(returner_id)
            server_profile = profiles.get(server_id_value, {})
            returner_profile = profiles.get(returner_id_value, {})
            serve_rate = server_profile.get("serve_rate")
            concede_rate = returner_profile.get("concede_rate")
            server_source = server_profile.get("serve_rate_source") or "player-profile"
            returner_source = returner_profile.get("concede_rate_source") or "player-profile"
            server_fallback = serve_rate is None or server_source == "tour-average-prior-only"
            returner_fallback = concede_rate is None or returner_source == "tour-average-prior-only"
            if server_fallback:
                serve_rate = tour_rate
                server_source = "tour-average-prior-only"
                server_fallbacks += 1
            else:
                server_profiles_matched += 1
            if returner_fallback:
                concede_rate = tour_rate
                returner_source = "tour-average-prior-only"
                returner_fallbacks += 1
            else:
                returner_profiles_matched += 1
            service_points = int(num(row.get(points_key)))
            aces = int(num(row.get(aces_key)))
            if (
                service_points <= 0 or aces < 0 or aces > service_points
                or serve_rate is None or concede_rate is None
                or not 0.0 < serve_rate < 1.0 or not 0.0 < concede_rate < 1.0
                or tour_rate is None or not 0.0 < tour_rate < 1.0
            ):
                continue
            expected = expected_calibrated_aces(serve_rate, concede_rate, tour_rate, service_points)
            if not math.isfinite(expected) or expected <= MIN_EXPECTED_ACES:
                continue
            adjusted_expected = max(expected, EXPECTED_ACES_FLOOR)
            sides.append({
                "matchId": match_id,
                "server": row.get(server_name) or str(server_id_value or "Unknown"),
                "returner": row.get(returner_name) or str(returner_id_value or "Unknown"),
                "actualAces": aces,
                "servicePoints": service_points,
                "serveRate": serve_rate,
                "returnerConcedeRate": concede_rate,
                "expectedAces": adjusted_expected,
                "actualExpectedRatio": aces / adjusted_expected,
                "serverProfileSource": server_source,
                "returnerProfileSource": returner_source,
            })
    highest = sorted(sides, key=lambda side: side["actualExpectedRatio"], reverse=True)[:retain_per_tail]
    lowest = sorted(sides, key=lambda side: side["actualExpectedRatio"])[:retain_per_tail]
    retained = {}
    for side in highest + lowest:
        retained[(side["matchId"], side["server"])] = side
    return {
        "totalServerSides": len(event_rows) * 2,
        "aces": total_aces,
        "totalServicePoints": total_points,
        "tourAverageAceRate": tour_rate,
        "serverProfilesMatched": server_profiles_matched,
        "returnerProfilesMatched": returner_profiles_matched,
        "serverProfilesFallback": server_fallbacks,
        "returnerProfilesFallback": returner_fallbacks,
        "sideDiagnostics": list(retained.values()),
    }



def season_ratings(year, rows, source=None, event_period_registry=None, require_official_periods=False):
    """
    Chronological LOEO ratings using the finest trustworthy source chronology available.

    Per-match timestamp sources are ordered by UTC instant; daily sources use strict
    timezone-safe calendar-day precedence when no clock is supplied. Legacy week/start-date
    archives use a conservative maximum event-window bound by source level, not a fixed
    quarantine shared by Grand Slams, Masters, ATP 500s and ATP 250s.
    """
    if require_official_periods and event_period_registry is None:
        raise EventPeriodError("strict CALC requires the official ATP event-period registry")
    source_precision_by_event = _source_event_date_granularity(rows, source)
    source_precision_summary = _source_match_date_granularity(rows, source)
    target_rows = valid_rows(rows)
    rows_by_event = defaultdict(list)
    chronology_rows_by_event = defaultdict(list)
    for row in rows:
        if row.get("tourney_level") not in TARGET_LEVELS:
            continue
        # Chronology evidence must describe the same singles population as the rating.
        # Preserve singles with missing serve stats, but do not let doubles or unrelated
        # draw levels set an earlier target start date.
        if row.get("tourney_level") == "D":
            names = (row.get("winner_name") or "", row.get("loser_name") or "")
            if any("/" in name or " & " in name or " and " in name.lower() for name in names):
                continue
        tid = _row_tournament_id(row)
        if tid is not None and is_supported_davis_cup_calculation_year(tid, year, source=source):
            chronology_rows_by_event[tid].append(row)
    for row in target_rows:
        tid = _row_tournament_id(row)
        if tid is not None and is_supported_davis_cup_calculation_year(tid, year, source=source):
            rows_by_event[tid].append(row)

    details = {}
    for tid, event_rows in rows_by_event.items():
        # Establish the target's true first observed day from every identified source row,
        # including matches whose serve statistics are missing/invalid. Only the target's
        # score sample is restricted to valid rows; missing-stat matches still set chronology.
        chronology_rows = chronology_rows_by_event.get(tid) or event_rows
        dates = [_match_date(row) for row in chronology_rows]
        dates = [value for value in dates if value is not None]
        if not dates:
            continue
        event_last_observed_match_date = max(dates)
        target_period = None
        if require_official_periods:
            target_period = _official_period_for_event_rows(year, chronology_rows, event_period_registry)
            if target_period is None:
                # Coverage is audited independently in main(); fail closed here too.
                continue
            if int(year) < date.today().year and (
                target_period["sourceKind"] != "results_archive"
                or target_period["dateStatus"] != "actual"
            ):
                continue
            if (
                int(year) == date.today().year
                and target_period["dateStatus"] == "scheduled"
                and date.fromisoformat(target_period["endDate"]) < date.today()
            ):
                # A stale calendar-only period cannot substitute for the completed archive.
                continue
            event_start = date.fromisoformat(target_period["startDate"])
            event_end = date.fromisoformat(target_period["endDate"])
            event_last_observed_match_date = None
            target_start_timestamp = target_period["_start_utc"]
            target_date_granularity = "official_event_period"
            chronology_precision = "official_atp_event_period"
            chronology_rule = "strictly_before_target_full_official_event_period"
            quarantine_days = 0
            profiles, tour_rate, training_rows = _strict_chronological_profiles_and_anchor(
                year, rows, target_period, event_period_registry,
            )
        else:
            event_start = min(dates)
            event_end = None
            target_start_timestamp = _event_first_match_timestamp(chronology_rows)
            target_date_granularity = _event_date_granularity(chronology_rows, source_precision_by_event)
            if target_date_granularity != "match_day":
                event_last_observed_match_date = None
            if target_start_timestamp is not None:
                chronology_precision = "match_timestamp"
                chronology_rule = "strictly_before_target_match_timestamp_utc"
                quarantine_days = 0
            elif target_date_granularity == "match_day":
                chronology_precision = "match_day"
                chronology_rule = "strictly_before_target_local_match_day"
                quarantine_days = 0
            else:
                chronology_precision = "tournament_start"
                chronology_rule = "legacy_max_event_window_by_source_level"
                quarantine_days = 0

            # Legacy rows remain available only to non-production research/test calls.
            training_precision_by_event = source_precision_by_event
            profiles, tour_rate, training_rows = _chronological_profiles_and_anchor(
                year, rows, event_start, training_precision_by_event, target_start_timestamp,
            )
        if profiles is None or tour_rate is None:
            continue
        if tour_rate is None or not 0.0 < tour_rate < 1.0:
            continue
        profile_coverage = ensure_event_profiles(event_rows, profiles, tour_rate)
        clusters = event_match_ratio_clusters(event_rows, profiles, tour_rate)
        side_diagnostics = event_side_diagnostics(event_rows, profiles, tour_rate)
        ratios = [ratio for cluster in clusters for ratio in cluster]
        sides = len(ratios)
        if sides < MIN_EVENT_RATING_SERVER_SIDES:
            continue
        aces = sum(num(row["w_ace"]) + num(row["l_ace"]) for row in event_rows)
        points = sum(num(row["w_svpt"]) + num(row["l_svpt"]) for row in event_rows)
        event_raw = sum(ratios) / sides
        if require_official_periods:
            # In strict mode, profile fitting and normalisation share the same whole-event
            # completed-before-target rule. The target never supplies its own baseline.
            anchor_rows, normalisation_anchor_mode, eligible_anchor = _strict_normalisation_anchor_rows(
                year, rows, target_period, profiles, tour_rate, event_period_registry,
            )
        else:
            # Research/test compatibility path for comparing the legacy date heuristics.
            anchor_rows, normalisation_anchor_mode, eligible_anchor = _chronological_normalisation_anchor_rows(
                year, rows, tid, event_start, profiles, tour_rate, target_start_timestamp,
                source_precision_by_event=source_precision_by_event,
            )
        if eligible_anchor:
            mean_raw = sum(value["raw"] for value in eligible_anchor.values()) / len(eligible_anchor)
        elif require_official_periods:
            # No preceding official-event baseline means no defensible CALC rating.
            continue
        else:
            mean_raw = event_raw
            normalisation_anchor_mode = "target_self_fallback_no_prior_anchor"
        training_dates = [_match_date(row) for row in training_rows]
        training_dates = [value for value in training_dates if value is not None]
        same_day_excluded = 0
        date_interval_excluded = 0
        legacy_fallback_buffer_excluded = 0
        if require_official_periods:
            # The strict sample is event-level: no individual early-round matches from a
            # concurrent tournament enter training, and no level-duration fallback exists.
            legacy_fallback_training_matches = 0
        else:
            eligible_training_population = calculation_eligible_rows(valid_rows(rows))
            for row in eligible_training_population:
                if _row_tournament_id(row) == tid:
                    continue
                row_date = _match_date(row)
                if row_date is None:
                    continue
                row_precision = training_precision_by_event.get(
                    _source_event_key(row), "tournament_start",
                )
                row_end_timestamp = _match_end_timestamp(row)
                timestamp_comparable = target_start_timestamp is not None and row_end_timestamp is not None
                if timestamp_comparable and row_end_timestamp < target_start_timestamp:
                    continue
                if row_precision == "match_day":
                    if row_date == event_start:
                        same_day_excluded += 1
                    elif (
                        row_date < event_start
                        and not _row_precedes_target(
                            row, event_start, row_precision, target_start_timestamp,
                        )
                    ):
                        date_interval_excluded += 1
                elif not _legacy_event_window_precedes_target(
                    row, event_start, target_start_timestamp,
                ):
                    legacy_fallback_buffer_excluded += 1
            legacy_fallback_training_matches = sum(
                1 for row in training_rows
                if training_precision_by_event.get(_source_event_key(row), "tournament_start")
                != "match_day"
            )

        details[tid] = {
            "raw": event_raw,
            "normalisation": mean_raw,
            "normalisation_anchor_mode": normalisation_anchor_mode,
            "normalisation_anchor_event_count": len(eligible_anchor),
            "normalisation_anchor_matches": len(anchor_rows),
            "clusters": clusters,
            "sides": sides,
            "matches": len(event_rows),
            "ace": 100.0 * aces / points if points else None,
            "profile_coverage": profile_coverage,
            "calculation_diagnostics": side_diagnostics,
            "chronology_cutoff": (
                target_start_timestamp.isoformat().replace("+00:00", "Z")
                if target_start_timestamp is not None else event_start.isoformat()
            ),
            "event_start_date": event_start.isoformat(),
            "event_end_date": event_end.isoformat() if event_end is not None else None,
            "event_period_timezone": target_period.get("timeZone") if target_period else None,
            "event_period_source_url": target_period.get("sourceUrl") if target_period else None,
            "event_period_source_kind": target_period.get("sourceKind") if target_period else None,
            "event_period_date_status": target_period.get("dateStatus") if target_period else None,
            "event_last_observed_match_date": (
                event_last_observed_match_date.isoformat()
                if event_last_observed_match_date is not None else None
            ),
            "chronology_precision": chronology_precision,
            "target_date_granularity": target_date_granularity,
            "source_date_granularity": (
                "official_event_period_registry" if require_official_periods
                else source_precision_summary
            ),
            "chronology_rule": chronology_rule,
            "quarantine_days": quarantine_days,
            "training_match_date_max": (
                None if require_official_periods
                else (max(training_dates).isoformat() if training_dates else None)
            ),
            "training_source_event_count": len({
                str(row.get("tourney_id") or "").strip()
                for row in training_rows
                if str(row.get("tourney_id") or "").strip()
            }),
            "same_day_excluded_matches": same_day_excluded,
            "date_interval_excluded_matches": date_interval_excluded,
            "legacy_fallback_buffer_excluded_matches": legacy_fallback_buffer_excluded,
            "legacy_fallback_training_matches": legacy_fallback_training_matches,
        }

    # Small events receive a CALC rating too, but do not move the season anchor. Prefer
    # events with at least twenty adjusted sides for the normaliser. If an entire season has
    # no such event, fall back to all rateable events rather than suppressing the season.
    # Next Gen receives its own rating, but never defines the standard ATP season anchor.
    standard_format_details = {
        tid: item for tid, item in details.items()
        if tid not in CALC_TARGET_ONLY_EVENT_IDS
    }
    output = {}
    for tid, item in details.items():
        mean_raw = item["normalisation"]
        seed = int(hashlib.sha256(f"{year}:{tid}:match-cluster-ci-v1".encode()).hexdigest()[:8], 16)
        # A match-cluster interval is not meaningful for fewer than five independent matches.
        interval = (
            bootstrap_event_interval(item["clusters"], mean_raw, seed=seed)
            if len(item["clusters"]) >= MIN_EVENT_CI_MATCH_CLUSTERS
            else None
        )
        ci = {
            "low": round(interval["low"], 3), "high": round(interval["high"], 3),
            "method": "match-cluster-conditional-v1",
        } if interval else {}
        common = {
            "ace": round(item["ace"], 1) if item["ace"] is not None else None,
            "matches": item["matches"],
            "tourPriorSides": item["profile_coverage"]["tour_prior_sides"],
            "careerHistoryServerSides": item["profile_coverage"]["career_history_server_sides"],
            "careerHistoryReturnerSides": item["profile_coverage"]["career_history_returner_sides"],
            "tourPriorSides": item["profile_coverage"]["tour_prior_sides"],
            "tourPriorServerSides": item["profile_coverage"]["tour_prior_server_profiles"],
            "tourPriorReturnerSides": item["profile_coverage"]["tour_prior_returner_profiles"],
        }
        output[tid] = {
            **common,
            "speed": item["raw"] / mean_raw,
            "adjustedServerSides": item["sides"],
            "speedCiLow": ci.get("low"),
            "speedCiHigh": ci.get("high"),
            "speedCiMethod": ci.get("method"),
            "calculationDiagnostics": {
                "chronologicalCutoff": item["chronology_cutoff"],
                "eventStartDate": item["event_start_date"],
                "eventEndDate": item["event_end_date"],
                "eventTimeZone": item["event_period_timezone"],
                "eventPeriodSourceUrl": item["event_period_source_url"],
                "eventPeriodSourceKind": item["event_period_source_kind"],
                "eventPeriodDateStatus": item["event_period_date_status"],
                "eventLastObservedMatchDate": item["event_last_observed_match_date"],
                "chronologyPrecision": item["chronology_precision"],
                "targetDateGranularity": item["target_date_granularity"],
                "sourceDateGranularity": item["source_date_granularity"],
                "chronologyRule": item["chronology_rule"],
                "normalisationAnchorMode": item["normalisation_anchor_mode"],
                "normalisationAnchorEvents": item["normalisation_anchor_event_count"],
                "normalisationAnchorMatches": item["normalisation_anchor_matches"],
                "trainingMatchDateMax": item["training_match_date_max"],
                "trainingSourceEvents": item["training_source_event_count"],
                "sameDayExcludedMatches": item["same_day_excluded_matches"],
                "dateIntervalExcludedMatches": item["date_interval_excluded_matches"],
                "legacyFallbackEventWindowExcludedMatches": item["legacy_fallback_buffer_excluded_matches"],
                "legacyFallbackTrainingMatches": item["legacy_fallback_training_matches"],
                "legacyMaxEventDaysByLevel": (
                    None if item["chronology_precision"] == "official_atp_event_period"
                    else LEGACY_MAX_EVENT_DAYS_BY_LEVEL
                ),
                "legacyUnknownMaxEventDays": (
                    None if item["chronology_precision"] == "official_atp_event_period"
                    else LEGACY_UNKNOWN_MAX_EVENT_DAYS
                ),
                "quarantineDays": 0,
                "completedMatches": item["matches"],
                "adjustedServerSides": item["sides"],
                "totalServerSides": item["calculation_diagnostics"]["totalServerSides"],
                "aces": item["calculation_diagnostics"]["aces"],
                "totalServicePoints": item["calculation_diagnostics"]["totalServicePoints"],
                "tourAverageAceRate": item["calculation_diagnostics"]["tourAverageAceRate"],
                "rawAdjustedEventScore": item["raw"],
                "seasonNormalisation": mean_raw,
                "serverProfilesMatched": item["calculation_diagnostics"]["serverProfilesMatched"],
                "returnerProfilesMatched": item["calculation_diagnostics"]["returnerProfilesMatched"],
                "serverProfilesFallback": item["calculation_diagnostics"]["serverProfilesFallback"],
                "returnerProfilesFallback": item["calculation_diagnostics"]["returnerProfilesFallback"],
                "sideDiagnostics": item["calculation_diagnostics"]["sideDiagnostics"],
            },
        }
    return output


def live_event_exclusion(live_path=None, today=None, now=None):
    """Return active tournament IDs from current in-progress or date-active scheduled rows."""
    live_path = live_path or os.path.join(os.path.dirname(__file__), "..", "data", "live.json")
    today = today or date.today()
    now = now or datetime.now(timezone.utc)
    try:
        with open(live_path, encoding="utf-8") as source:
            payload = json.load(source)
        generated = datetime.fromisoformat(payload["generated"].replace("Z", "+00:00"))
        if generated.tzinfo is None:
            generated = generated.replace(tzinfo=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        age = now - generated
        if age < timedelta(seconds=-900) or age > timedelta(days=LIVE_EVENT_FEED_MAX_AGE_DAYS):
            return {"fresh": False, "generated": generated.isoformat(), "eventIds": [], "reason": f"manifest age {age} outside freshness window"}
        active = set()
        for event in payload.get("events", []):
            status = str(event.get("status", "")).strip().lower()
            if status not in {"in_progress", "scheduled"} or int(event.get("s", 0)) != today.year:
                continue
            try:
                start = date.fromisoformat(event["start"])
                end = date.fromisoformat(event["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if start <= today <= end and event.get("t"):
                active.add(str(event["t"]))
        return {"fresh": True, "generated": generated.isoformat(), "eventIds": sorted(active), "reason": None}
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        return {"fresh": False, "generated": None, "eventIds": [], "reason": f"manifest unavailable or invalid: {error}"}


def exclude_live_event_rows(rows, event_ids):
    """Remove active tournament rows from live player profiles and baseline fitting."""
    excluded = set(event_ids or ())
    if not excluded:
        return list(rows)
    return [row for row in rows if _row_tournament_id(row) not in excluded]


def load_previous_history(path, required=False):
    """Load prior generated CALC records, failing closed when a write would lose provenance."""
    try:
        with open(path, encoding="utf-8") as history_file:
            payload = json.load(history_file)
    except (OSError, json.JSONDecodeError, TypeError) as error:
        if required:
            raise RuntimeError(
                f"previous generated history is unavailable at {path}; "
                "restore tools/generated_data_snapshot.py before a production --write"
            ) from error
        return {}

    if not isinstance(payload, dict) or not isinstance(payload.get("seasons"), dict):
        if required:
            raise RuntimeError(
                f"previous generated history at {path} is malformed; "
                "restore a verified generated-data snapshot before a production --write"
            )
        return {}
    return payload


def preserve_validated_davis_cup_history(
    year,
    ratings,
    current_source,
    previous_history,
    current_year=None,
):
    """Preserve only source-validated historical Davis Cup target snapshots.

    The current-season TML feed identifies the separate Davis Cup Final 8 phase.
    When a season later becomes historical, its validated TML overall/Final 8
    readings take precedence over any reconstruction from the ATP archive.

    The 2016–2024 overall Davis Cup series is different: historical archive IDs
    do not preserve tie-level chronology. Those seasons must therefore use the
    compact, previously published legacy snapshots, marked legacy_frozen, rather
    than accepting a fresh-looking but chronologically unsupported archive rebuild.
    These target-only values never train standard ATP profiles or the normaliser.
    """
    current_year = date.today().year if current_year is None else int(current_year)
    year = int(year)
    retained_ids = []

    if year >= current_year or current_source == TML_DAVIS_CUP_SOURCE:
        return dict(ratings), current_source, retained_ids

    previous_history = previous_history if isinstance(previous_history, dict) else {}
    season_key = str(year)
    previous_source = previous_history.get("season_sources", {}).get(season_key)
    previous_events = previous_history.get("seasons", {}).get(season_key, {})
    merged = dict(ratings)

    def valid_archived_rating(value):
        if not isinstance(value, dict):
            return False
        speed = value.get("speed")
        matches = value.get("matches")
        adjusted_sides = value.get("adjustedServerSides")
        return (
            isinstance(speed, (int, float))
            and math.isfinite(float(speed))
            and speed >= 0
            and isinstance(matches, int)
            and matches > 0
            and isinstance(adjusted_sides, int)
            and adjusted_sides > 0
        )

    # A validated TML season is authoritative for its two Davis Cup phases.
    # Replace archive-derived rows so they cannot silently supersede that source.
    coverage = previous_history.get("davis_cup_coverage", {}).get(season_key)
    tml_snapshot_valid = (
        previous_source == TML_DAVIS_CUP_SOURCE
        and isinstance(coverage, dict)
        and coverage.get("validatedSource") is True
        and coverage.get("source") == TML_DAVIS_CUP_SOURCE
    )
    if tml_snapshot_valid:
        for event_id in ("daviscup", "daviscupfinal8"):
            if not is_supported_davis_cup_calculation_year(
                event_id, year, source=previous_source,
            ):
                continue
            archived = previous_events.get(event_id) if isinstance(previous_events, dict) else None
            if valid_archived_rating(archived):
                merged[event_id] = archived
                retained_ids.append(event_id)
        if retained_ids:
            return merged, previous_source, retained_ids

    # The 2016–2024 Davis Cup target IDs in the old archive do not encode
    # tie-level dates. Always restore the known published snapshot, even when a
    # new archive pass emits a daviscup row. The seed is authoritative; current
    # speed_history.json may already contain an unsupported reconstruction.
    if (
        current_source == "Jeff Sackmann ATP archive"
        and is_supported_davis_cup_calculation_year("daviscup", year)
    ):
        snapshot_path = os.path.normpath(os.path.join(
            os.path.dirname(__file__), "..", "data", "legacy_davis_cup_snapshots.json"
        ))
        try:
            with open(snapshot_path, encoding="utf-8") as snapshot_file:
                snapshot_registry = json.load(snapshot_file)
            snapshot = snapshot_registry.get("years", {}).get(season_key, {})
            archived = (
                snapshot.get("rating")
                if snapshot.get("source") == current_source
                else None
            )
        except (OSError, json.JSONDecodeError, AttributeError):
            archived = None

        if valid_archived_rating(archived):
            frozen = dict(archived)
            diagnostics = dict(frozen.get("calculationDiagnostics") or {})
            diagnostics.pop("sideDiagnostics", None)
            diagnostics["chronologySnapshotStatus"] = "legacy_frozen"
            diagnostics["chronologySnapshotNote"] = (
                "Retained from the previously published historical Davis Cup series. "
                "Older archive records do not preserve tie-level chronology, so this "
                "value was not recomputed under strict whole-event dates. Davis Cup is "
                "target-only and this snapshot is never used for standard ATP player "
                "profile training or season normalisation."
            )
            frozen["calculationDiagnostics"] = diagnostics
            merged["daviscup"] = frozen
            retained_ids.append("daviscup")

    return merged, current_source, retained_ids


def main():
    write_mode = "--write" in sys.argv
    event_period_registry = None
    if write_mode:
        # A production history write is blocked until the complete permissioned official
        # event-period registry is supplied. Research/test calls remain available separately.
        event_period_registry = load_event_periods(require_non_empty=True)
        print(
            f"strict official ATP event periods loaded · "
            f"{len(event_period_registry['records'])} unique editions"
        )

    published_path = os.path.join(os.path.dirname(__file__), "..", "data", "latest.json")
    published = json.load(open(published_path))
    published_speed = {r["t"]: r["speed"] for r in published["readings"]
                       if r.get("speed") is not None and r["s"] == date.today().year}

    history = {}
    season_sources = {}
    season_source_notes = {}
    davis_cup_coverage = {}
    event_period_coverage = {}
    prior_history_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "speed_history.json",
    )
    previous_history = load_previous_history(prior_history_path, required=write_mode)
    previous_source_metadata = previous_history.get("source_metadata", {})
    retained_source_metadata = {}
    for year in YEARS:
        try:
            rows = load(year)
        except HTTPError as error:
            if year == date.today().year and error.code == 404:
                print(f"{year}: archive not published yet; skipping current-year history")
                continue
            raise
        if write_mode:
            _STRICT_SEASON_ROWS_CACHE[year] = rows
            coverage = audit_source_coverage(
                rows, year, event_period_registry,
                tournament_id_resolver=_row_tournament_id,
                require_actual=(year < date.today().year),
                include_davis_cup=(year == date.today().year),
            )
            event_period_coverage[str(year)] = coverage
            print(
                f"{year}: official event-period coverage "
                f"{coverage['coveredSourceEvents']}/{coverage['identifiedSourceEvents']} · "
                f"{coverage['actualResultsArchivePeriods']} actual · "
                f"{coverage['scheduledCalendarPeriods']} scheduled"
            )
            if not coverage["dateCoverageComplete"]:
                missing_preview = ", ".join(coverage["missingSourceEventIds"][:12])
                raise EventPeriodError(
                    f"{year}: official ATP date coverage is not 100%; "
                    f"{len(coverage['missingSourceEventIds'])} missing/mismapped source event IDs"
                    + (f" ({missing_preview})" if missing_preview else "")
                )
        if year == date.today().year:
            audit = davis_cup_coverage_audit(rows, year)
            audit["source"] = SOURCE_BY_YEAR.get(year, "unknown")
            audit["validatedSource"] = SOURCE_BY_YEAR.get(year) == TML_DAVIS_CUP_SOURCE
            davis_cup_coverage[str(year)] = audit
            print(
                "Davis Cup source reconciliation: "
                f"{audit['identifiedSingles']} identified singles · "
                f"{audit['completedPlayedSingles']} played · "
                f"{audit['scorelessSingles']} scoreless/pending-result · "
                f"{audit['walkoverOrNoPlaySingles']} walkovers/no-play · "
                f"{audit['completedWithValidServeStats']} valid stats · "
                f"{audit['completedMissingServeStats']} missing stats · "
                f"{audit['completedMalformedStats']} malformed stats"
            )
        current_source = SOURCE_BY_YEAR.get(year, "Jeff Sackmann ATP archive")
        ratings = season_ratings(
            year, rows, source=current_source,
            event_period_registry=event_period_registry,
            require_official_periods=write_mode,
        )
        if year == date.today().year:
            ratings = attach_davis_cup_source_coverage(
                ratings, davis_cup_coverage.get(str(year), {})
            )
        published_source = current_source
        source_note = current_source
        if year < date.today().year:
            # A full write recomputes every ATP event, but it must not erase already
            # validated historical TML Davis Cup readings merely because the older
            # match archive lacks tie-level source identifiers/dates.
            ratings, published_source, retained_ids = preserve_validated_davis_cup_history(
                year,
                ratings,
                current_source,
                previous_history,
            )
            if retained_ids:
                frozen_legacy_ids = [
                    event_id for event_id in retained_ids
                    if (
                        isinstance(ratings.get(event_id), dict)
                        and (ratings[event_id].get("calculationDiagnostics") or {}).get(
                            "chronologySnapshotStatus"
                        ) == "legacy_frozen"
                    )
                ]
                tml_validated_ids = [
                    event_id for event_id in retained_ids
                    if event_id not in frozen_legacy_ids
                ]
                if frozen_legacy_ids:
                    source_note = (
                        f"Standard ATP target rows strictly recalculated from {current_source}; "
                        f"previously published Davis Cup values retained as frozen legacy "
                        f"target snapshots because historic archive records lack tie-level "
                        f"chronology: {', '.join(frozen_legacy_ids)}. These snapshots are not "
                        f"strict-date recalculations and are excluded from ATP profile training "
                        f"and season normalisation."
                    )
                    print(
                        f"{year}: retained frozen legacy Davis Cup target snapshots · "
                        f"{', '.join(frozen_legacy_ids)}"
                    )
                if tml_validated_ids:
                    source_note = (
                        f"Standard ATP target rows recalculated from {current_source}; "
                        f"validated Davis Cup phase CALC records retained from the prior "
                        f"{TML_DAVIS_CUP_SOURCE} snapshot: {', '.join(tml_validated_ids)}."
                    )
                    previous_coverage = previous_history.get("davis_cup_coverage", {}).get(str(year))
                    if isinstance(previous_coverage, dict):
                        davis_cup_coverage[str(year)] = previous_coverage
                    previous_metadata = previous_source_metadata.get(str(year))
                    if isinstance(previous_metadata, dict):
                        retained_source_metadata[str(year)] = previous_metadata
                    print(
                        f"{year}: retained validated historical Davis Cup phases · "
                        f"{', '.join(tml_validated_ids)}"
                    )
        history[year] = ratings
        season_sources[year] = published_source
        season_source_notes[str(year)] = source_note
        print(f"{year}: {len(rows):5d} matches, {len(ratings):3d} events rated")

    current_season = date.today().year
    ours = history.get(current_season, {})
    common = sorted(t for t in set(ours) & set(published_speed) if ours[t].get("speed") is not None)
    if len(common) >= 5:
        pairs = [(ours[t]["speed"], published_speed[t]) for t in common]
        n = len(pairs)
        mx = sum(p[0] for p in pairs) / n; my = sum(p[1] for p in pairs) / n
        cov = sum((p[0] - mx) * (p[1] - my) for p in pairs)
        sx = sum((p[0] - mx) ** 2 for p in pairs) ** 0.5
        sy = sum((p[1] - my) ** 2 for p in pairs) ** 0.5
        r = cov / (sx * sy) if sx and sy else float("nan")
        mae = sum(abs(p[0] - p[1]) for p in pairs) / n
        print(f"\nvalidation on {n} events in {current_season}: correlation r = {r:.3f}, mean |diff| = {mae:.3f}")

    if "--write" in sys.argv:
        # Active events must not train their own live profiles, tour anchor or normaliser.
        current_year = date.today().year
        live_manifest = live_event_exclusion()
        profile_year = current_year
        excluded_live_event_ids = []
        excluded_live_event_matches = 0
        live_cutoff = {
            "season": current_year,
            "eventId": "__live_as_of__",
            "_start_utc": datetime.now(timezone.utc),
            "_event_keys": set(),
        }
        if live_manifest["fresh"]:
            try:
                live_rows = _strict_season_rows(profile_year)
                all_profile_rows = _strict_completed_event_rows(
                    profile_year, live_rows, live_cutoff, event_period_registry,
                )
            except HTTPError:
                all_profile_rows = []
            excluded_live_event_ids = live_manifest["eventIds"]
            profile_rows = exclude_live_event_rows(all_profile_rows, excluded_live_event_ids)
            excluded_live_event_matches = len(all_profile_rows) - len(profile_rows)
        else:
            profile_year = current_year - 1
            print(f"live manifest stale; using completed season {profile_year}: {live_manifest['reason']}")
            prior_rows = _strict_season_rows(profile_year)
            profile_rows = _strict_completed_event_rows(
                profile_year, prior_rows, live_cutoff, event_period_registry,
            )
        current_profiles = player_rates(profile_rows, prior_points=PROFILE_PRIOR_SERVICE_POINTS)
        profiles = build_live_profiles(
            profile_year, current_profiles,
            strict_target_period=live_cutoff,
            event_period_registry=event_period_registry,
        )
        tour_rate = tour_average_ace_rate(profile_rows)
        profile_fit_coverage = ensure_event_profiles(profile_rows, profiles, tour_rate)
        raw_events, _, _, _ = event_raw_scores(profile_rows, profiles, tour_rate=tour_rate)
        if len(raw_events) < 5 and profile_year == current_year:
            profile_year = current_year - 1
            excluded_live_event_ids = []
            excluded_live_event_matches = 0
            prior_rows = _strict_season_rows(profile_year)
            profile_rows = _strict_completed_event_rows(
                profile_year, prior_rows, live_cutoff, event_period_registry,
            )
            current_profiles = player_rates(profile_rows, prior_points=PROFILE_PRIOR_SERVICE_POINTS)
            profiles = build_live_profiles(
                profile_year, current_profiles,
                strict_target_period=live_cutoff,
                event_period_registry=event_period_registry,
            )
            tour_rate = tour_average_ace_rate(profile_rows)
            profile_fit_coverage = ensure_event_profiles(profile_rows, profiles, tour_rate)
            raw_events, _, _, _ = event_raw_scores(profile_rows, profiles, tour_rate=tour_rate)
        if not raw_events:
            raise RuntimeError(f"cannot build live opponent-adjustment baseline for {current_year}: no rated events in current or previous season")
        normalisation = sum(raw_events.values()) / len(raw_events)

        # Historical and live ratings share the same multi-season profile backfill;
        # only their target-match population and normalisation policies differ.
        live_profiles = profiles
        unique_live_profiles, identity_diagnostics = dedupe_live_profiles_with_diagnostics(
            live_profiles.values()
        )
        live_profile_rows = [
            {
                "name": profile["name"],
                "serveRate": profile["serve_rate"],
                "concedeRate": profile["concede_rate"],
                "serveRateSeason": profile["serve_rate_season"],
                "serveRateSource": profile["serve_rate_source"],
                "serveRateSampleMatches": int(profile["serve_rate_sample_matches"]),
                # Service-point totals are integer counts. The archive parser uses float
                # arithmetic for rates, so explicitly cast before serialising for Kotlin Int?.
                "serveRateSampleServicePoints": int(round(profile["serve_rate_sample_points"])),
                "serveRatePriorServicePoints": profile.get("serve_rate_prior_points"),
                "concedeRateSeason": profile["concede_rate_season"],
                "concedeRateSource": profile.get("concede_rate_source"),
                "concedeRateSampleMatches": int(profile.get("concede_matches", 0)),
                "concedeRateSampleServicePoints": int(round(profile.get("concede_service_points", 0.0))),
                "concedeRatePriorServicePoints": profile.get("concede_rate_prior_points"),
            }
            for profile in unique_live_profiles
            if profile["name"] and (
                profile["serve_rate"] is not None or profile["concede_rate"] is not None
            )
        ]
        source_counts = {
            "currentSeasonQualifiedServeProfiles": sum(
                p["serveRateSource"] == "current-season-qualified" for p in live_profile_rows
            ),
            "careerHistorySurfaceShrunkServeProfiles": sum(
                p["serveRateSource"] == "career-history-surface-shrunk" for p in live_profile_rows
            ),
            "careerHistoryPooledShrunkServeProfiles": sum(
                p["serveRateSource"] == "career-history-pooled-shrunk" for p in live_profile_rows
            ),
            "tourAveragePriorOnlyProfiles": sum(
                p["serveRateSource"] == "tour-average-prior-only" for p in live_profile_rows
            ),
            "withoutServeRate": sum(p["serveRate"] is None for p in live_profile_rows),
            "withoutConcedeRate": sum(p["concedeRate"] is None for p in live_profile_rows),
        }
        if tour_rate is None or not 0.0 < tour_rate < 1.0:
            raise RuntimeError(f"cannot build calibrated live baseline for {current_year}: invalid tour-average ace rate")
        history_years_loaded = sorted(
            year for year in _STRICT_PROFILE_MATCH_COUNTS
            if PROFILE_HISTORY_START_YEAR <= year < profile_year
        )
        history_player_matches = sum(
            _STRICT_PROFILE_MATCH_COUNTS[year] for year in history_years_loaded
        )
        baseline = {
            "season": current_year,
            "profileSeason": profile_year,
            "profileHistoryStartYear": PROFILE_HISTORY_START_YEAR,
            "profileHistoryEndYear": profile_year - 1,
            "profileHistoryYearsLoaded": len(history_years_loaded),
            "profileHistoryMatches": history_player_matches,
            "profileHistoryDecayPerYear": LIVE_PROFILE_HISTORY_DECAY,
            "tourAceRate": tour_rate,
            "normalisation": normalisation,
            "generated": datetime.now(timezone.utc).isoformat(),
            "sourceMetadata": SOURCE_METADATA_BY_YEAR.get(profile_year),
            "eventPeriodRegistryRecords": len(event_period_registry["records"]),
            "eventPeriodStrict": True,
            "liveFeedGenerated": live_manifest.get("generated"),
            "liveFeedFresh": bool(live_manifest.get("fresh")),
            "excludedEventIds": excluded_live_event_ids,
            "excludedEventMatches": excluded_live_event_matches,
            "profileTrainingMatches": len(profile_rows),
            "profilePriorServicePoints": PROFILE_PRIOR_SERVICE_POINTS,
            "liveProfilePriorServicePoints": LIVE_PROFILE_PRIOR_SERVICE_POINTS,
            "profiles": live_profile_rows,
            "profileCoverage": {
                "playerProfiles": len(live_profile_rows),
                "currentSeasonMatchRows": len(profile_rows),
                "historicalProfileYears": len(history_years_loaded),
                "historicalProfileMatches": history_player_matches,
                "historicalServerSidesRateableAfterFallback": profile_fit_coverage["rateable_server_sides"],
                "tourPriorServerSides": profile_fit_coverage["tour_prior_server_profiles"],
                "tourPriorReturnerSides": profile_fit_coverage["tour_prior_returner_profiles"],
                "tourPriorSides": profile_fit_coverage["tour_prior_sides"],
                "careerHistoryServerSides": profile_fit_coverage["career_history_server_sides"],
                "careerHistoryReturnerSides": profile_fit_coverage["career_history_returner_sides"],
                **identity_diagnostics,
                **source_counts,
            },
            "ratedEvents": len(raw_events),
        }
        print(
            "live profile coverage: "
            f"{source_counts['currentSeasonQualifiedServeProfiles']} current-season qualified, "
            f"{source_counts['careerHistorySurfaceShrunkServeProfiles']} career-history surface-shrunk, "
            f"{source_counts['careerHistoryPooledShrunkServeProfiles']} career-history pooled-shrunk, "
            f"{source_counts['withoutServeRate']} without serve rate"
        )
        baseline_path = os.path.join(os.path.dirname(__file__), "..", "data", "live_speed_baseline.json")
        os.makedirs(os.path.dirname(baseline_path), exist_ok=True)
        json.dump(baseline, open(baseline_path, "w"), indent=1, ensure_ascii=False)
        print(f"wrote {baseline_path}: {len(baseline['profiles'])} player profiles, normalisation {normalisation:.6f}")

        out_path = os.path.join(os.path.dirname(__file__), "..", "data", "speed_history.json")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        payload = {
            "generated": date.today().isoformat(),
            "method": "strict chronological leave-one-tournament-out calibrated server/returner expected-aces odds ratio using permissioned official ATP event start/end periods; only complete source event periods ending before the target period start may train player profiles or define normalisation; same-week, overlapping, scheduled-only source periods, missing dates and incomparable periods are excluded; no level-duration estimate or target-self normalisation fallback; player profiles aggregate up to 35 prior ATP seasons from 1991 with 0.90 per-year recency decay and a 150-service-point prior; qualified clay and hard/grass rates use the 1/3–2/3 neutral blend, pooled profiles are shrunk toward the tour rate, current TML alphanumeric IDs are crosswalked to historical Sackmann IDs only by unique normalised full name, and players with no defensible personal rate receive an explicit tour-average prior; valid-side actual/expected ratios use the 0.5 expected-aces floor and are season-normalised",
            "source": "Jeff Sackmann ATP and TennisMyLife match-stat archives; official ATP Results Archive/calendar event-period registry imported only from an ATP-authorised export or other authorised delivery.",
            "season_sources": {str(y): source for y, source in season_sources.items()},
            "season_source_notes": season_source_notes,
            "event_period_coverage": event_period_coverage,
            "event_period_registry": {
                "recordCount": len(event_period_registry["records"]) if event_period_registry else 0,
                "strictProductionMode": bool(write_mode),
            },
            "source_metadata": {
                **{str(y): SOURCE_METADATA_BY_YEAR[y] for y in SOURCE_METADATA_BY_YEAR},
                **retained_source_metadata,
            },
            "davis_cup_coverage": davis_cup_coverage,
            "seasons": {str(y): {t: {k: round(v, 3) if isinstance(v, float) else v
                                     for k, v in d.items()} for t, d in ratings.items()}
                        for y, ratings in history.items()},
        }
        json.dump(payload, open(out_path, "w"), indent=1)
        print("wrote", out_path)


if __name__ == "__main__":
    main()
