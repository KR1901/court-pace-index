#!/usr/bin/env python3
"""Build derived ATP Tour and Davis Cup player-season statistics from TML annual ATP files.

Raw CSVs are downloaded to .cache/player_stats and are never added to the repository.
The source terms restrict use to personal/non-commercial research; public repository
visibility does not grant onward publication or redistribution rights for derived data.
"""
from __future__ import annotations

import csv
import copy
import hashlib
import io
import json
import math
import re
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "player_stats"
ROSTER_URL = "https://stats.tennismylife.org/data/ATP_Database.csv"
MANIFEST_URL = "https://stats.tennismylife.org/api/data-files"
MATCH_URL = "https://stats.tennismylife.org/data/{year}.csv"
RANKING_DATES_URL = "https://stats.tennismylife.org/api/ranking/dates"
RANKING_URL = "https://stats.tennismylife.org/api/ranking"
TML_RANKINGS_ARCHIVE_URL = (
    "https://raw.githubusercontent.com/Tennismylife/TML-Rankings-Database/main/"
    "TML%20Rankings/{year}.csv"
)
KICKSERVE_LIVE_RANKINGS_URL = "https://kick-serve.com/data/ratings_atp.csv"
KICKSERVE_ATTRIBUTION_URL = "https://kick-serve.com/data/"
SACKMANN_ATP_PLAYERS_REVISION = "712be0c5ade693cdab9e69c23a71a0edf5a23c44"
SACKMANN_ATP_PLAYERS_URL = (
    "https://raw.githubusercontent.com/Kadantte/tennis_atp/"
    + SACKMANN_ATP_PLAYERS_REVISION + "/atp_players.csv"
)
OFFICIAL_ATP_ID_OVERRIDES_PATH = ROOT / "tools" / "player_identity_overrides.json"
OFFICIAL_ATP_PROFILE_BASE_URL = "https://www.atptour.com/en/players/-/"
VERIFIED_PLAYER_HEIGHT_OVERRIDES_PATH = ROOT / "tools" / "player_height_overrides.json"
OUTPUTS = (
    ROOT / "data" / "player_stats.json",
    ROOT / "app" / "src" / "main" / "assets" / "player_stats.json",
)
DATA_SOURCE = "TennisMyLife ATP Match Database"
DATA_SOURCE_URL = "https://stats.tennismylife.org/tennis-match-database"
USER_AGENT = "CourtPaceIndex-PrivatePlayerStats/1.0 (personal research)"
TOUR_LEVELS = {"G", "M", "A", "F", "250", "500"}
DAVIS_CUP_LEVEL = "D"
BUCKETS = ("all", "clay", "grass", "hardAll", "hardOutdoor", "hardIndoor", "hardUnknown", "carpet")
BASE_FIELDS = ("mp", "w", "l", "sp", "sw", "rp", "rw", "sm")


def normalize_name(value: str | None) -> str:
    value = unicodedata.normalize("NFKD", str(value or "")).casefold()
    return "".join(ch for ch in value if ch.isalnum())


# Legacy ATP/IOC abbreviations seen in older tennis archives are mapped to
# their modern equivalents before joining ranking identities across providers.
COUNTRY_CODE_CANONICAL = {
    "GB": "GBR",  # United Kingdom (ISO alpha-2)
    "UK": "GBR",  # United Kingdom (common alias)
    "GREAT BRITAIN": "GBR",  # Full country name
    "UNITED KINGDOM": "GBR",  # Full country name
    "CHI": "CHL",  # Chile
    "POR": "PRT",  # Portugal
    "SLO": "SVN",  # Slovenia
    "GRE": "GRC",  # Greece
    "INA": "IDN",  # Indonesia
    "TPE": "TWN",  # Chinese Taipei
    "IRI": "IRN",  # Iran
    "ALG": "DZA",  # Algeria
    "RSA": "ZAF",  # South Africa
    "SUI": "CHE",  # Switzerland
    "GER": "DEU",  # Germany
    "NED": "NLD",  # Netherlands
    "CRO": "HRV",  # Croatia
    "BUL": "BGR",  # Bulgaria
}


def normalize_country_code(value: str | None) -> str:
    code = (value or "").strip().upper()
    return COUNTRY_CODE_CANONICAL.get(code, code)


def parse_official_atp_profile_id_overrides(
    payload: dict[str, object],
) -> dict[str, dict[str, str]]:
    """Parse exact name/country -> ATP Tour profile-ID overrides.

    These are manually audited ATP Tour profile URLs, not KickServe IDs. The
    name and country key must match the live ranking row exactly after the
    same conservative normalization used by the cross-provider resolver.
    """
    if payload.get("version") != 1:
        raise RuntimeError("Unsupported official ATP identity override version")
    if payload.get("source") != "ATP Tour official player profile URLs":
        raise RuntimeError("Unexpected source for official ATP identity overrides")
    rows = payload.get("players")
    if not isinstance(rows, list):
        raise RuntimeError("Official ATP identity override file has no players array")

    result: dict[str, dict[str, str]] = {}
    ids_seen: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("Official ATP identity override contains a non-object row")
        name = str(row.get("name") or "").strip()
        country = normalize_country_code(str(row.get("country") or ""))
        atp_id = str(row.get("atpId") or "").strip().upper()
        profile_url = str(row.get("profileUrl") or "").strip()
        if not normalize_name(name) or not country:
            raise RuntimeError("Official ATP identity override requires a name and country")
        if not re.fullmatch(r"[A-Z0-9]{4}", atp_id):
            raise RuntimeError(f"Invalid ATP Tour profile ID for {name}: {atp_id!r}")
        expected_url = OFFICIAL_ATP_PROFILE_BASE_URL + atp_id.lower() + "/overview"
        if profile_url.rstrip("/") != expected_url.rstrip("/"):
            raise RuntimeError(
                f"Official ATP profile URL does not match {name}'s profile ID {atp_id}"
            )
        key = f"{normalize_name(name)}|{country}"
        if key in result:
            raise RuntimeError(f"Duplicate official ATP identity override key: {name}/{country}")
        if atp_id in ids_seen:
            raise RuntimeError(
                f"Official ATP profile ID {atp_id} is assigned to both "
                f"{ids_seen[atp_id]} and {name}/{country}"
            )
        result[key] = {
            "name": name,
            "country": country,
            "atpId": atp_id,
            "profileUrl": profile_url,
        }
        ids_seen[atp_id] = f"{name}/{country}"

    return result


def load_official_atp_profile_id_overrides(
    path: Path = OFFICIAL_ATP_ID_OVERRIDES_PATH,
) -> dict[str, dict[str, str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Unable to load official ATP identity overrides: {error}") from error
    if not isinstance(payload, dict):
        raise RuntimeError("Official ATP identity override file must contain a JSON object")
    return parse_official_atp_profile_id_overrides(payload)


def parse_verified_player_height_overrides(
    payload: dict[str, object],
) -> dict[str, dict[str, object]]:
    """Parse sourced height facts keyed by the exact ATP/TML profile ID."""
    if payload.get("version") != 1:
        raise RuntimeError("Unsupported verified player height override version")
    if payload.get("source") != "Curated player-profile height records":
        raise RuntimeError("Unexpected source for verified player height overrides")
    rows = payload.get("players")
    if not isinstance(rows, list):
        raise RuntimeError("Verified player height override file has no players array")

    result: dict[str, dict[str, object]] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("Verified player height override contains a non-object row")
        atp_id = str(row.get("atpId") or "").strip().upper()
        name = str(row.get("name") or "").strip()
        country = normalize_country_code(str(row.get("country") or ""))
        height = valid_height(row.get("heightCm"))
        urls = row.get("sourceUrls")
        if not re.fullmatch(r"[A-Z0-9]{4}", atp_id):
            raise RuntimeError(f"Invalid ATP profile ID in height override: {atp_id!r}")
        if not normalize_name(name) or not country or height is None:
            raise RuntimeError(f"Invalid identity or height for height override {atp_id}")
        if not isinstance(urls, list) or not urls or any(
            not str(url).startswith("https://") for url in urls
        ):
            raise RuntimeError(f"Height override {atp_id} requires HTTPS source URLs")
        if atp_id in result:
            raise RuntimeError(f"Duplicate ATP profile ID in height overrides: {atp_id}")
        result[atp_id] = {
            "name": name,
            "country": country,
            "heightCm": height,
            "sourceUrls": [str(url) for url in urls],
        }
    return result


def load_verified_player_height_overrides(
    path: Path = VERIFIED_PLAYER_HEIGHT_OVERRIDES_PATH,
) -> dict[str, dict[str, object]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Unable to load verified player height overrides: {error}") from error
    if not isinstance(payload, dict):
        raise RuntimeError("Verified player height override file must contain a JSON object")
    return parse_verified_player_height_overrides(payload)


def apply_verified_player_height_overrides(
    overrides: dict[str, dict[str, object]],
    players: dict[str, dict],
) -> int:
    """Apply sourced heights only to exact ATP IDs whose height is still unknown."""
    applied = 0
    for atp_id, override in overrides.items():
        record = players.get(atp_id)
        if record is None or record.get("heightCm") is not None:
            continue
        height = valid_height(override.get("heightCm"))
        if height is None:
            raise RuntimeError(f"Invalid verified height override for ATP profile {atp_id}")
        record["heightCm"] = height
        record["heightSource"] = "verified-player-profile"
        record["_heightSeason"] = 9998
        applied += 1
    return applied


def integer(value: object) -> int | None:
    try:
        if value is None or str(value).strip() == "":
            return None
        number = float(str(value).strip())
        if not math.isfinite(number) or number < 0 or not number.is_integer():
            return None
        return int(number)
    except (TypeError, ValueError):
        return None


def valid_height(value: object) -> int | None:
    height = integer(value)
    return height if height is not None and 140 <= height <= 220 else None


def match_has_result(score: str | None, winner_id: str | None, loser_id: str | None) -> bool:
    """Official played-match result; retirements count, walkovers/no-play do not."""
    if not winner_id or not loser_id or winner_id == loser_id or not (score or "").strip():
        return False
    upper = (score or "").upper()
    return not bool(re.search(r"\b(?:W/O|W\.O\.|WO|WALKOVER|DEF|ABD|ABN|ABANDONED)\b", upper))


def match_is_retirement(score: str | None) -> bool:
    return bool(re.search(r"\bRET(?:IRED)?\b", (score or "").upper()))


def service_return_contribution(row: dict[str, str]) -> tuple[int, int, int, int] | None:
    """Return (winner serve games played/won, loser serve games played/won).

    Winner/loser BP faced and saved fields refer to the break points faced while
    that player was serving. Breaks conceded are therefore BP faced minus saved.
    """
    keys = ("w_SvGms", "w_bpFaced", "w_bpSaved", "l_SvGms", "l_bpFaced", "l_bpSaved")
    values = [integer(row.get(key)) for key in keys]
    if any(value is None for value in values):
        return None
    w_sg, w_faced, w_saved, l_sg, l_faced, l_saved = values
    assert w_sg is not None and w_faced is not None and w_saved is not None
    assert l_sg is not None and l_faced is not None and l_saved is not None
    if w_saved > w_faced or l_saved > l_faced:
        return None
    w_broken = w_faced - w_saved
    l_broken = l_faced - l_saved
    if w_broken > w_sg or l_broken > l_sg:
        return None
    return w_sg, w_sg - w_broken, l_sg, l_sg - l_broken


def match_identity_key(tournament_id: str, match_num: str, winner_id: str, loser_id: str) -> str:
    """Stable cross-feed match identity; the same key is used by Android live sync."""
    if not all((tournament_id, match_num, winner_id, loser_id)):
        raise ValueError("match identity requires tournament, match number and both player IDs")
    return "|".join((tournament_id, match_num, *sorted((winner_id, loser_id))))


def height_band_id(height_cm: int | None) -> str | None:
    if height_cm is None or height_cm < 140 or height_cm > 220:
        return None
    if height_cm < 183:
        return "under183"
    if height_cm <= 185:
        return "183to185"
    if height_cm <= 188:
        return "186to188"
    if height_cm <= 191:
        return "189to191"
    if height_cm <= 194:
        return "192to194"
    return "195plus"


def indoor_setting(value: str | None) -> str | None:
    """Normalize TML's documented Yes/No flag and equivalent encodings."""
    token = (value or "").strip().casefold()
    if token in {"i", "indoor", "yes", "y", "true", "1"}:
        return "indoor"
    if token in {"o", "outdoor", "no", "n", "false", "0"}:
        return "outdoor"
    return None


def add_tournament_indoor_setting(
    settings_by_tournament: dict[str, set[str]],
    tournament_id: str | None,
    surface: str | None,
    indoor: str | None,
) -> None:
    """Collect explicit venue flags per hard-court tournament; never infer missing values."""
    tournament_id = (tournament_id or "").strip()
    if not tournament_id or (surface or "").strip().casefold() != "hard":
        return
    setting = indoor_setting(indoor)
    if setting is not None:
        settings_by_tournament.setdefault(tournament_id, set()).add(setting)


def compact_tournament_indoor_settings(
    settings_by_tournament: dict[str, set[str]],
) -> dict[str, str]:
    """Keep a venue only when every observed explicit flag agrees for that tournament."""
    return {
        tournament_id: next(iter(settings)) if len(settings) == 1 else "unknown"
        for tournament_id, settings in sorted(settings_by_tournament.items())
        if settings
    }


def match_buckets(surface: str | None, indoor: str | None) -> tuple[str, ...]:
    surface = (surface or "").strip().casefold()
    if surface == "hard":
        setting = indoor_setting(indoor)
        bucket = {"indoor": "hardIndoor", "outdoor": "hardOutdoor", None: "hardUnknown"}[setting]
        return ("all", "hardAll", bucket)
    mapping = {"clay": "clay", "grass": "grass", "carpet": "carpet"}
    bucket = mapping.get(surface)
    return ("all", bucket) if bucket else ("all",)


def empty_counter() -> dict[str, int]:
    return {key: 0 for key in BASE_FIELDS}


def load_json_url(url: str) -> dict:
    """Fetch a small JSON endpoint with bounded retry for transient source failures."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                payload = response.read()
            result = json.loads(payload.decode("utf-8-sig"))
            if not isinstance(result, dict):
                raise ValueError(f"{url} did not return a JSON object")
            return result
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Unable to load JSON from {url}: {last_error}")


def download_cached(url: str, name: str, expected_size: int | None, modified: str | None) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / name
    sidecar = target.with_suffix(target.suffix + ".meta.json")
    if target.is_file() and sidecar.is_file():
        try:
            cached_meta = json.loads(sidecar.read_text(encoding="utf-8"))
            if (
                cached_meta.get("modified") == modified
                and (expected_size is None or target.stat().st_size == expected_size)
            ):
                return target.read_bytes()
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "text/csv,application/json,*/*"},
            )
            with urlopen(request, timeout=90) as response:
                payload = response.read()
            if expected_size is not None and len(payload) != expected_size:
                raise ValueError(
                    f"{name}: downloaded {len(payload)} bytes, manifest reports {expected_size}"
                )
            target.write_bytes(payload)
            sidecar.write_text(
                json.dumps(
                    {
                        "url": url,
                        "modified": modified,
                        "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            return payload
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Unable to download {url}: {last_error}")


def csv_rows(payload: bytes) -> list[dict[str, str]]:
    text = payload.decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text, newline="")))


def valid_manifest_files(manifest: dict) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for item in manifest.get("files", []):
        if isinstance(item, dict) and item.get("name") and item.get("url"):
            result[str(item["name"])] = item
    return result


def load_roster(files: dict[str, dict]) -> tuple[dict[str, dict], dict[str, set[str]]]:
    item = files.get("ATP_Database.csv")
    if not item:
        raise RuntimeError("TML manifest does not contain ATP_Database.csv")
    payload = download_cached(
        str(item["url"]),
        "ATP_Database.csv",
        integer(item.get("size")),
        str(item.get("mtime") or ""),
    )
    roster: dict[str, dict] = {}
    aliases: dict[str, set[str]] = defaultdict(set)
    for row in csv_rows(payload):
        player_id = (row.get("id") or "").strip()
        if not player_id:
            continue
        canonical = (row.get("atpname") or row.get("player") or "").strip()
        name = (row.get("player") or canonical).strip()
        if not canonical:
            canonical = name
        height = valid_height(row.get("height"))
        roster[player_id] = {
            "id": player_id,
            "name": canonical or name or player_id,
            "country": (row.get("ioc") or "").strip() or None,
            "heightCm": height,
            "heightSource": "tml-player-database" if height is not None else None,
            "_heightSeason": 9999 if height is not None else 0,
        }
        for label in (canonical, name):
            _add_player_alias(aliases, label, (row.get("ioc") or "").strip(), player_id)
    if len(roster) < 100:
        raise RuntimeError(f"ATP_Database.csv returned only {len(roster)} player records")
    return roster, aliases


def select_ranking_snapshot_date(payload: dict, today: date | None = None) -> str:
    """Choose the latest real TML ranking date, never a future or guessed date."""
    current = today or date.today()
    raw_dates = payload.get("dates")
    if not isinstance(raw_dates, list):
        raise RuntimeError("TML ranking-date endpoint did not return a dates array")
    valid_dates: list[date] = []
    for raw in raw_dates:
        try:
            parsed = date.fromisoformat(str(raw))
        except (TypeError, ValueError):
            continue
        if parsed <= current:
            valid_dates.append(parsed)
    if not valid_dates:
        raise RuntimeError("TML ranking archive contains no valid snapshot on or before today")
    return max(valid_dates).isoformat()


def unresolved_ranking_count(payload: dict, rank_limit: int) -> int:
    """Count ranked rows without stable IDs through a cutoff; never treat 'NA' as a person."""
    rows = payload.get("rankings")
    if not isinstance(rows, list):
        raise RuntimeError("TML ranking endpoint did not return a rankings array")
    placeholders = {"", "NA", "N/A", "NONE", "NULL", "UNKNOWN", "0", "-"}
    return sum(
        1
        for row in rows
        if isinstance(row, dict)
        and (rank := integer(row.get("rank"))) is not None
        and 1 <= rank <= rank_limit
        and str(row.get("id") or "").strip().upper() in placeholders
    )


def unresolved_top100_count(payload: dict) -> int:
    """Backward-compatible count of unresolved rows in the Top 100."""
    return unresolved_ranking_count(payload, 100)


def max_published_rank(payload: dict) -> int:
    """Return the highest valid position present in a dated ranking snapshot."""
    rows = payload.get("rankings")
    if not isinstance(rows, list):
        raise RuntimeError("TML ranking endpoint did not return a rankings array")
    ranks = [
        rank
        for row in rows
        if isinstance(row, dict)
        and (rank := integer(row.get("rank"))) is not None
        and rank > 0
    ]
    return max(ranks, default=0)


def parse_current_top_n(
    payload: dict,
    rank_limit: int,
    snapshot_label: str = "",
) -> list[dict[str, object]]:
    """Parse ranks through the requested cutoff, preserving ties and skipping unresolved IDs.

    A snapshot may contain more than the nominal cutoff when multiple players share the
    boundary rank. Missing/placeholder IDs are counted separately and never merged into a
    fabricated player. Duplicate real player IDs are rejected.
    """
    rows = payload.get("rankings")
    context = f" ({snapshot_label})" if snapshot_label else ""
    if not isinstance(rows, list):
        raise RuntimeError("TML ranking endpoint did not return a rankings array" + context)
    unresolved = unresolved_ranking_count(payload, rank_limit)
    placeholders = {"", "NA", "N/A", "NONE", "NULL", "UNKNOWN", "0", "-"}
    ranked: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        rank = integer(row.get("rank"))
        if rank is None or not 1 <= rank <= rank_limit:
            continue
        player_id = str(row.get("id") or "").strip()
        name = str(row.get("name") or "").strip()
        country = str(row.get("ioc") or row.get("country") or "").strip().upper()
        points = integer(row.get("points"))
        if player_id.upper() in placeholders:
            continue
        if not name:
            name = player_id
        if player_id in seen_ids:
            raise RuntimeError(f"Duplicate TML player ID {player_id} in rank-{rank_limit} cohort" + context)
        seen_ids.add(player_id)
        ranked.append({"id": player_id, "rank": rank, "name": name, "country": country, "points": points})
    minimum_entries = min(rank_limit, 100)
    if len(ranked) + unresolved < minimum_entries:
        raise RuntimeError(
            f"TML rank-{rank_limit} cohort must contain at least {minimum_entries} identified or unresolved entries; "
            f"found {len(ranked)} identified and {unresolved} unresolved" + context
        )
    return sorted(ranked, key=lambda item: int(item["rank"]))


def parse_current_top100(payload: dict, snapshot_label: str = "") -> list[dict[str, object]]:
    """Backward-compatible Top 100 parser."""
    return parse_current_top_n(payload, 100, snapshot_label)


def parse_current_top1000(payload: dict, snapshot_label: str = "") -> list[dict[str, object]]:
    """Parse the dated ranking snapshot through rank 1000, preserving co-ranked positions."""
    return parse_current_top_n(payload, 1000, snapshot_label)


def _parse_csv_rank_rows(
    rows: list[dict[str, str]],
    snapshot_label: str,
    *,
    rank_field: str,
    id_field: str,
    name_field: str,
    country_field: str,
    points_field: str,
    date_field: str | None = None,
    target_date: str | None = None,
    tour_field: str | None = None,
) -> dict[str, object]:
    """Parse a complete dated/current CSV rank list through position 1000."""
    placeholders = {"", "NA", "N/A", "NONE", "NULL", "UNKNOWN", "0", "-"}
    target_compact = (target_date or "").replace("-", "")
    ranked: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    unresolved_top100 = 0
    unresolved_top500 = 0
    unresolved_top1000 = 0
    max_rank = 0
    matching_rows = 0

    for row in rows:
        if date_field is not None and str(row.get(date_field) or "").strip() != target_compact:
            continue
        if tour_field is not None and str(row.get(tour_field) or "").strip().casefold() not in {"atp", "men"}:
            continue
        rank = integer(row.get(rank_field))
        if rank is None or rank < 1:
            continue
        matching_rows += 1
        max_rank = max(max_rank, rank)
        if rank <= 100:
            unresolved_top100 += 1 if str(row.get(id_field) or "").strip().upper() in placeholders else 0
        if rank <= 500 and str(row.get(id_field) or "").strip().upper() in placeholders:
            unresolved_top500 += 1
        if rank <= 1000 and str(row.get(id_field) or "").strip().upper() in placeholders:
            unresolved_top1000 += 1
        if rank > 1000:
            continue

        player_id = str(row.get(id_field) or "").strip()
        if player_id.upper() in placeholders:
            continue
        name = str(row.get(name_field) or "").strip() or player_id
        country = str(row.get(country_field) or "").strip().upper()
        points = integer(row.get(points_field))
        if player_id in seen_ids:
            raise RuntimeError(
                f"Duplicate player ID {player_id} in rank archive {snapshot_label}"
            )
        seen_ids.add(player_id)
        ranked.append(
            {
                "id": player_id,
                "rank": rank,
                "name": name,
                "country": country,
                "points": points,
            }
        )

    if matching_rows == 0:
        raise RuntimeError(f"No ranking rows found for {snapshot_label}")
    return {
        "players": sorted(ranked, key=lambda item: (int(item["rank"]), str(item["id"]))),
        "unresolvedTop100": unresolved_top100,
        "unresolvedTop500": unresolved_top500,
        "unresolvedPlayers": unresolved_top1000,
        "rankedEntries": len(ranked) + unresolved_top1000,
        "maxRank": max_rank,
        "sourceRows": matching_rows,
    }


def parse_tml_ranking_archive_snapshot(
    payload: bytes,
    target_date: str,
    snapshot_label: str = "",
) -> dict[str, object]:
    """Read one year-end snapshot from TML's full historical ranking CSV."""
    label = snapshot_label or target_date
    return _parse_csv_rank_rows(
        csv_rows(payload),
        label,
        rank_field="rank",
        id_field="id",
        name_field="name",
        country_field="ioc",
        points_field="points",
        date_field="date",
        target_date=target_date,
    )


def parse_kickserve_live_rankings(
    payload: bytes,
    snapshot_label: str = "",
) -> dict[str, object]:
    """Read KickServe's daily CSV, using only its published official ATP rank column."""
    return _parse_csv_rank_rows(
        csv_rows(payload),
        snapshot_label or "KickServe current ATP rankings",
        rank_field="official_rank",
        id_field="id",
        name_field="player",
        country_field="country",
        points_field="points",
        tour_field="tour",
    )


def select_ranking_snapshot_dates(
    payload: dict,
    first_year: int,
    last_year: int,
    today: date | None = None,
) -> dict[int, str]:
    """Choose each season's final dated ranking; current season uses its latest live snapshot.

    Historical cohorts use the last TML ranking date published inside that calendar year.
    The live season uses the latest dated snapshot on or before today. Missing seasons fail
    closed instead of silently substituting a different year's cohort.
    """
    current = today or date.today()
    raw_dates = payload.get("dates")
    if not isinstance(raw_dates, list):
        raise RuntimeError("TML ranking-date endpoint did not return a dates array")

    latest_by_year: dict[int, date] = {}
    for raw in raw_dates:
        try:
            parsed = date.fromisoformat(str(raw))
        except (TypeError, ValueError):
            continue
        if parsed > current or not first_year <= parsed.year <= last_year:
            continue
        previous = latest_by_year.get(parsed.year)
        if previous is None or parsed > previous:
            latest_by_year[parsed.year] = parsed

    missing = [year for year in range(first_year, last_year + 1) if year not in latest_by_year]
    if missing:
        raise RuntimeError(
            "TML ranking archive has no dated Top-100 snapshot for calendar year(s): "
            + ", ".join(str(year) for year in missing)
        )
    return {year: latest_by_year[year].isoformat() for year in range(first_year, last_year + 1)}


def load_top100_season_snapshots(
    first_year: int,
    current_year: int,
    today: date | None = None,
) -> dict[int, dict[str, object]]:
    """Keep the existing dated TML Top-100 source and semantics unchanged."""
    dates_payload = load_json_url(RANKING_DATES_URL)
    ranking_dates = select_ranking_snapshot_dates(
        dates_payload, first_year, current_year, today=today,
    )

    def load_one(item: tuple[int, str]) -> tuple[int, dict[str, object]]:
        year, ranking_date = item
        source_url = f"{RANKING_URL}?date={ranking_date}"
        snapshot = load_json_url(source_url)
        return year, {
            "year": year,
            "asOf": ranking_date,
            "source": source_url,
            "players": parse_current_top100(snapshot, f"{year} snapshot {ranking_date}"),
            "unresolvedPlayers": unresolved_top100_count(snapshot),
        }

    # This endpoint intentionally supplies the original Top 100 cohort only.
    with ThreadPoolExecutor(max_workers=4) as executor:
        loaded = dict(executor.map(load_one, ranking_dates.items()))
    return {year: loaded[year] for year in sorted(loaded)}


def _validate_top100_subset(
    top100_snapshot: dict[str, object],
    expanded_snapshot: dict[str, object],
) -> None:
    """Ensure the expanded source can represent every player in the original Top 100."""
    expanded_by_id = {
        str(entry["id"]): int(entry["rank"])
        for entry in expanded_snapshot["players"]
        if int(entry["rank"]) <= 100
    }
    expected_by_id = {
        str(entry["id"]): int(entry["rank"])
        for entry in top100_snapshot["players"]
    }
    if expanded_by_id != expected_by_id:
        missing = sorted(set(expected_by_id) - set(expanded_by_id))
        extra = sorted(set(expanded_by_id) - set(expected_by_id))
        changed = sorted(
            player_id
            for player_id in set(expected_by_id) & set(expanded_by_id)
            if expected_by_id[player_id] != expanded_by_id[player_id]
        )
        raise RuntimeError(
            f"{expanded_snapshot['year']} Top-100 cross-check failed: "
            f"missing={missing[:5]}, extra={extra[:5]}, changedRanks={changed[:5]}"
        )


def map_live_rankings_to_tml_ids(
    snapshot: dict[str, object],
    roster_aliases: dict[str, set[str]],
    canonical_player_ids: set[str] | frozenset[str] | None = None,
    official_id_overrides: dict[str, dict[str, str]] | None = None,
) -> dict[str, object]:
    """Crosswalk KickServe IDs using unique country-qualified full-name or initial aliases.

    The feed's player IDs are internal to KickServe, not ATP/TML IDs. Names are normalized
    only for accents and punctuation. If a country is provided, a match from another country
    is never used as a fallback; ambiguous/missing matches stay unresolved.
    """
    mapped: list[dict[str, object]] = []
    seen_ids: set[str] = set()
    unresolved_top100 = int(snapshot.get("unresolvedTop100", 0))
    unresolved_top500 = int(snapshot.get("unresolvedTop500", 0))
    unresolved_top1000 = int(snapshot.get("unresolvedPlayers", 0))
    unresolved_ranks = list(snapshot.get("unresolvedRanks", []))
    official_id_overrides = official_id_overrides or {}
    overrides_applied = 0
    matched_override_keys: set[str] = set()

    for entry in snapshot["players"]:
        rank = int(entry["rank"])
        name = str(entry.get("name") or "").strip()
        country_key = normalize_country_code(str(entry.get("country") or ""))
        override_key = f"{normalize_name(name)}|{country_key}"
        official_override = official_id_overrides.get(override_key)
        if official_override is not None:
            # The ATP Tour profile ID is the canonical identity for this exact
            # country-qualified ranking row. Never use KickServe's own feed ID.
            candidate_ids = {official_override["atpId"]}
            overrides_applied += 1
            matched_override_keys.add(override_key)
        else:
            candidate_ids, _ = _player_alias_candidates(
                name, country_key, roster_aliases, canonical_player_ids,
            )

        if len(candidate_ids) != 1:
            if rank <= 100:
                unresolved_top100 += 1
            if rank <= 500:
                unresolved_top500 += 1
            unresolved_top1000 += 1
            unresolved_ranks.append(rank)
            reason = "ambiguous exact name/country match" if len(candidate_ids) > 1 else "no exact name/country match"
            unresolved_entries = list(snapshot.get("unresolvedEntries", []))
            unresolved_entries.append({
                "rank": rank,
                "name": str(entry.get("name") or "").strip(),
                "country": country_key,
                "reason": reason,
            })
            snapshot["unresolvedEntries"] = unresolved_entries
            continue
        player_id = next(iter(candidate_ids))
        if player_id in seen_ids:
            raise RuntimeError(
                f"KickServe names map to duplicate TML player ID {player_id}"
            )
        seen_ids.add(player_id)
        mapped_entry = dict(entry)
        mapped_entry["id"] = player_id
        mapped.append(mapped_entry)

    return {
        **snapshot,
        "players": mapped,
        "unresolvedTop100": unresolved_top100,
        "unresolvedTop500": unresolved_top500,
        "unresolvedPlayers": unresolved_top1000,
        "unresolvedRanks": unresolved_ranks,
        "unresolvedEntries": list(snapshot.get("unresolvedEntries", [])),
        "rankedEntries": len(mapped) + unresolved_top1000,
        "identityOverridesApplied": overrides_applied,
        "identityOverridesNotApplied": [
            {
                "name": row["name"],
                "country": row["country"],
                "atpId": row["atpId"],
                "candidateRankingRows": [
                    {
                        "rank": int(entry["rank"]),
                        "name": str(entry.get("name") or ""),
                        "rawCountry": str(entry.get("country") or ""),
                        "normalizedName": normalize_name(str(entry.get("name") or "")),
                        "normalizedCountry": normalize_country_code(str(entry.get("country") or "")),
                    }
                    for entry in snapshot["players"]
                    if (
                        normalize_name(str(entry.get("name") or "")) == key.split("|", 1)[0]
                        or (
                            normalize_country_code(str(entry.get("country") or "")) == row["country"]
                            and normalize_name(str(entry.get("name") or "")).endswith(
                                normalize_name(row["name"].split()[-1])
                            )
                        )
                    )
                ],
            }
            for key, row in sorted(official_id_overrides.items())
            if key not in matched_override_keys
        ],
    }


def supplement_top100_from_tml(
    expanded_snapshot: dict[str, object],
    top100_snapshot: dict[str, object],
) -> dict[str, object]:
    """Preserve every player/rank from the established TML Top 100 in the live full list.

    The external full-list feed can omit a small number of rated players. Those are restored
    from the exact same dated TML Top-100 snapshot; existing conflicts still fail validation.
    """
    expanded_by_id = {
        str(entry["id"]): dict(entry)
        for entry in expanded_snapshot["players"]
    }
    unresolved_ranks = list(expanded_snapshot.get("unresolvedRanks", []))
    unresolved_entries = list(expanded_snapshot.get("unresolvedEntries", []))
    unresolved_counts = {
        "unresolvedTop500": int(expanded_snapshot.get("unresolvedTop500", 0)),
        "unresolvedPlayers": int(expanded_snapshot.get("unresolvedPlayers", 0)),
    }
    for entry in top100_snapshot["players"]:
        player_id = str(entry["id"])
        expected_rank = int(entry["rank"])
        existing = expanded_by_id.get(player_id)
        if existing is not None:
            if int(existing["rank"]) != expected_rank:
                raise RuntimeError(
                    f"Live full ranking feed rank conflict for Top-100 player {player_id}: "
                    f"feed={existing['rank']}, TML={expected_rank}"
                )
            continue
        expanded_by_id[player_id] = dict(entry)
        try:
            unresolved_ranks.remove(expected_rank)
        except ValueError:
            pass
        else:
            if expected_rank <= 500:
                unresolved_counts["unresolvedTop500"] = max(0, unresolved_counts["unresolvedTop500"] - 1)
            unresolved_counts["unresolvedPlayers"] = max(0, unresolved_counts["unresolvedPlayers"] - 1)

    players = sorted(
        expanded_by_id.values(),
        key=lambda item: (int(item["rank"]), str(item["id"])),
    )

    # The source can restore unresolved Top-100 entries by their stable TML IDs.
    # Remove the matching stale audit rows too, preserving duplicate-rank counts.
    remaining_by_rank: dict[int, int] = {}
    for rank in unresolved_ranks:
        rank_value = int(rank)
        remaining_by_rank[rank_value] = remaining_by_rank.get(rank_value, 0) + 1
    filtered_unresolved_entries = []
    for row in unresolved_entries:
        rank_value = int(row.get("rank", 0))
        if remaining_by_rank.get(rank_value, 0) > 0:
            filtered_unresolved_entries.append(row)
            remaining_by_rank[rank_value] -= 1

    return {
        **expanded_snapshot,
        "players": players,
        "unresolvedTop100": int(top100_snapshot.get("unresolvedPlayers", 0)),
        **unresolved_counts,
        "unresolvedRanks": unresolved_ranks,
        "unresolvedEntries": filtered_unresolved_entries,
        "rankedEntries": len(players) + unresolved_counts["unresolvedPlayers"],
    }


def load_top1000_season_snapshots(
    first_year: int,
    current_year: int,
    top100_snapshots: dict[int, dict[str, object]],
    roster_aliases: dict[str, set[str]],
    today: date | None = None,
    canonical_player_ids: set[str] | frozenset[str] | None = None,
    official_id_overrides: dict[str, dict[str, str]] | None = None,
) -> dict[int, dict[str, object]]:
    """Load full year-specific ranking lists; never infer larger cohorts from a Top-200 API."""
    current = today or date.today()
    historical_items = [
        (year, snapshot)
        for year, snapshot in sorted(top100_snapshots.items())
        if year != current_year
    ]

    def load_historical(item: tuple[int, dict[str, object]]) -> tuple[int, dict[str, object]]:
        year, top100 = item
        archive_url = TML_RANKINGS_ARCHIVE_URL.format(year=year)
        # Ranking archive files are refreshed daily so source corrections are not cached forever.
        payload = download_cached(
            archive_url,
            f"tml_rankings_{year}.csv",
            None,
            current.isoformat(),
        )
        parsed = parse_tml_ranking_archive_snapshot(
            payload,
            str(top100["asOf"]),
            f"TML {year} year-end snapshot {top100['asOf']}",
        )
        snapshot = {
            "year": year,
            "asOf": str(top100["asOf"]),
            "source": archive_url,
            "provider": "TML archive",
            **parsed,
        }
        snapshot = supplement_top100_from_tml(snapshot, top100)
        _validate_top100_subset(top100, snapshot)
        return year, snapshot

    # The live official_rank feed is a full ATP list; TML's dated API remains authoritative for Top 100.
    live_url = KICKSERVE_LIVE_RANKINGS_URL
    live_payload = download_cached(
        live_url,
        "kickserve_live_atp_rankings.csv",
        None,
        current.isoformat(),
    )
    live_top = parse_kickserve_live_rankings(
        live_payload,
        f"KickServe live ATP ranking list ({current.isoformat()})",
    )
    live_top = map_live_rankings_to_tml_ids(
        live_top,
        roster_aliases,
        canonical_player_ids,
        official_id_overrides,
    )
    live_snapshot = {
        "year": current_year,
        "asOf": str(top100_snapshots[current_year]["asOf"]),
        "source": live_url,
        "provider": "KickServe/TML",
        **live_top,
    }
    live_snapshot = supplement_top100_from_tml(
        live_snapshot,
        top100_snapshots[current_year],
    )
    _validate_top100_subset(top100_snapshots[current_year], live_snapshot)

    with ThreadPoolExecutor(max_workers=4) as executor:
        historical = dict(executor.map(load_historical, historical_items))
    historical[current_year] = live_snapshot

    expected_years = list(range(first_year, current_year + 1))
    missing_years = sorted(set(expected_years) - set(historical))
    if missing_years:
        raise RuntimeError(f"Missing expanded ranking snapshots for years: {missing_years}")
    return {year: historical[year] for year in expected_years}


def ensure_player(
    players: dict[str, dict],
    player_id: str,
    name: str | None,
    country: str | None,
    height: object,
    season: int,
) -> None:
    if not player_id:
        return
    record = players.get(player_id)
    if record is None:
        record = {
            "id": player_id,
            "name": (name or "").strip() or player_id,
            "country": (country or "").strip() or None,
            "heightCm": None,
            "heightSource": None,
            "_heightSeason": 0,
        }
        players[player_id] = record
    if not record.get("name") or record["name"] == player_id:
        record["name"] = (name or "").strip() or player_id
    if not record.get("country") and country:
        record["country"] = country.strip() or None
    candidate = valid_height(height)
    if candidate is not None and record.get("heightSource") != "tml-player-database":
        if record.get("heightCm") is None or season >= int(record.get("_heightSeason", 0)):
            record["heightCm"] = candidate
            record["heightSource"] = "tml-match-record-fallback"
            record["_heightSeason"] = season


def add_player_match(
    aggregate: dict[str, dict[int, dict[str, dict[str, int]]]],
    player_id: str,
    season: int,
    buckets: tuple[str, ...],
    won: bool,
    serve_played: int,
    serve_won: int,
    return_played: int,
    return_won: int,
    has_stats: bool,
) -> None:
    years = aggregate.setdefault(player_id, {})
    for bucket in buckets:
        counter = years.setdefault(season, {}).setdefault(bucket, empty_counter())
        counter["mp"] += 1
        counter["w" if won else "l"] += 1
        if has_stats:
            counter["sp"] += serve_played
            counter["sw"] += serve_won
            counter["rp"] += return_played
            counter["rw"] += return_won
            counter["sm"] += 1


def resolve_current_top100(
    top100: list[dict[str, object]],
    players: dict[str, dict],
    current_year: int,
) -> dict[str, int]:
    """Join the current cohort by stable TML player ID, never by fuzzy name."""
    result: dict[str, int] = {}
    for entry in top100:
        player_id = str(entry["id"])
        ensure_player(players, player_id, str(entry["name"]), str(entry.get("country") or ""), None, current_year)
        rank = int(entry["rank"])
        if player_id in result or rank in result.values():
            raise RuntimeError(f"Duplicate TML current-cohort ID/rank: {player_id}/{rank}")
        result[player_id] = rank
    if len(result) != 100 or sorted(result.values()) != list(range(1, 101)):
        raise RuntimeError("Current TML cohort must map exactly 100 unique IDs at ranks 1–100")
    return result


def _coverage_totals() -> dict[str, int]:
    return {
        "sourceRows": 0,
        "matchResults": 0,
        "matchesWithValidStats": 0,
        "retiredMatchResults": 0,
        "excludedNoPlay": 0,
        "excludedIneligibleLevel": 0,
        "matchesWithoutValidStats": 0,
        "duplicateMatchRowsSkipped": 0,
        "hardRowsWithUnknownEnvironment": 0,
    }


def _manifest_item(files: dict[str, dict], filename: str) -> dict | None:
    """Find a manifest file by its exact basename, even when the manifest includes folders."""
    direct = files.get(filename)
    if direct:
        return direct
    for key, item in files.items():
        name = str(item.get("name") or key).replace("\\", "/")
        url = str(item.get("url") or "").replace("\\", "/")
        if name.rsplit("/", 1)[-1] == filename or url.rsplit("/", 1)[-1] == filename:
            return item
    return None


def _name_alias_keys(value: str) -> set[str]:
    """Generate conservative exact-token aliases for common ATP display-name variants.

    Examples: "Taylor Harry Fritz" can match "Taylor Fritz"; "J. Tsitsipas"
    can match "Stefanos Tsitsipas". Only complete tokens are combined; candidate
    IDs are unioned and accepted only when the country-qualified result is unique.
    """
    suffixes = {"jr", "sr", "ii", "iii", "iv"}
    parts = [
        token
        for raw in str(value or "").split()
        if (token := normalize_name(raw)) and token not in suffixes
    ]
    if not parts:
        return set()

    keys = {"".join(parts)}
    if len(parts) == 1:
        return keys

    first = parts[0]
    for token in parts[1:]:
        keys.add(first + token)
        keys.add(first[0] + token)

    for left, right in zip(parts, parts[1:]):
        keys.add(left + right)
    return keys


def _player_alias_candidates(
    name: str,
    country: str | None,
    roster_aliases: dict[str, set[str]],
    canonical_player_ids: set[str] | frozenset[str] | None = None,
) -> tuple[set[str], str]:
    """Prefer a unique exact name before considering weaker display-name aliases.

    Initial/surname and partial-token aliases are useful for provider formatting
    differences, but they can collide with an otherwise exact full-name match.
    Country-qualified keys are mandatory whenever a source country is available.
    """
    country_key = normalize_country_code(country)

    def lookup(key: str) -> set[str]:
        if not key:
            return set()
        lookup_key = f"{key}|{country_key}" if country_key else key
        return set(roster_aliases.get(lookup_key, set()))

    exact_key = normalize_name(name)
    if not exact_key:
        return set(), "missing"

    def prefer_roster_ids(candidates: set[str]) -> set[str]:
        if canonical_player_ids is None:
            return candidates
        canonical = candidates.intersection(canonical_player_ids)
        return canonical if canonical else candidates

    exact_candidates = prefer_roster_ids(lookup(exact_key))
    if exact_candidates:
        return exact_candidates, "exact"

    # Only use generated aliases after an exact full-name lookup has failed.
    candidates: set[str] = set()
    for alias_key in _name_alias_keys(name):
        candidates.update(lookup(alias_key))
    candidates = prefer_roster_ids(candidates)
    return candidates, "alias" if candidates else "missing"


def _add_player_alias(
    aliases: dict[str, set[str]],
    name: str,
    country: str | None,
    player_id: str,
) -> None:
    country_key = normalize_country_code(country)
    for key in _name_alias_keys(name):
        aliases[key].add(player_id)
        if country_key:
            aliases[f"{key}|{country_key}"].add(player_id)


def supplement_missing_heights_from_sackmann(
    rows: list[dict[str, str]],
    players: dict[str, dict],
    roster_aliases: dict[str, set[str]],
    canonical_player_ids: set[str] | frozenset[str] | None = None,
) -> int:
    """Fill blank heights only from a uniquely matched Tennis Abstract/Sackmann player row.

    The source's numeric IDs are not treated as TML/ATP IDs. A row is joined to the
    existing player directory only by a unique exact-name or conservative name-alias
    match, country-qualified whenever possible. Existing heights are never overwritten.
    """
    filled = 0
    for row in rows:
        first = (row.get("name_first") or row.get("first_name") or "").strip()
        last = (row.get("name_last") or row.get("last_name") or "").strip()
        name = " ".join(part for part in (first, last) if part).strip()
        if not normalize_name(name):
            continue
        country = normalize_country_code(row.get("ioc") or row.get("country_code"))
        candidates, _ = _player_alias_candidates(
            name, country, roster_aliases, canonical_player_ids,
        )
        if len(candidates) != 1:
            continue

        player_id = next(iter(candidates))
        record = players.get(player_id)
        if record is None or record.get("heightCm") is not None:
            continue

        height = valid_height(row.get("height") or row.get("height_cm"))
        if height is None:
            continue
        record["heightCm"] = height
        record["heightSource"] = "jeff-sackmann-tennis-abstract-player-table"
        record["_heightSeason"] = 9998
        filled += 1
    return filled


def aggregate_match_rows(
    rows: list[dict[str, str]],
    filename: str,
    source_kind: str,
    aggregate: dict[str, dict[int, dict[str, dict[str, int]]]],
    players: dict[str, dict],
    match_aliases: dict[str, set[str]],
    totals: dict[str, int],
    seen_matches: set[tuple[str, str, str, str, str]],
    *,
    current_year: int | None = None,
    current_match_keys: set[str] | None = None,
    current_stat_match_keys: set[str] | None = None,
    tournament_indoor_by_id: dict[str, set[str]] | None = None,
    davis_cup_aggregate: dict[str, dict[int, dict[str, dict[str, int]]]] | None = None,
    davis_cup_coverage_by_season: dict[int, dict[str, int]] | None = None,
) -> None:
    """Aggregate a source file whose provenance determines its competition scope.

    Main-tour files include ATP Tour events and Davis Cup singles (level D). Davis Cup
    results are stored in a separate per-player season ledger and included in the expanded
    all-levels ledger. Challenger and qualifying files are source-scoped by their manifest path.
    """
    required = {
        "tourney_id", "tourney_name", "surface", "indoor", "tourney_date",
        "tourney_level", "match_num", "winner_id", "winner_name", "winner_ht", "winner_ioc",
        "loser_id", "loser_name", "loser_ht", "loser_ioc", "score",
        "w_SvGms", "w_bpFaced", "w_bpSaved", "l_SvGms", "l_bpFaced", "l_bpSaved",
    }
    if rows:
        missing = required - set(rows[0])
        if missing:
            raise RuntimeError(f"{filename} is missing required columns: {sorted(missing)}")
    totals["sourceRows"] += len(rows)

    for row in rows:
        level = (row.get("tourney_level") or "").strip().upper()
        is_davis_cup = source_kind == "tour" and level == DAVIS_CUP_LEVEL
        if source_kind == "tour" and level not in TOUR_LEVELS and not is_davis_cup:
            totals["excludedIneligibleLevel"] += 1
            continue
        if is_davis_cup and davis_cup_aggregate is None:
            raise RuntimeError("Davis Cup rows require a dedicated Davis Cup aggregate")

        tournament_id = (row.get("tourney_id") or "").strip()
        season_text = tournament_id[:4] if len(tournament_id) >= 4 else ""
        if not season_text.isdigit():
            season_text = (row.get("tourney_date") or "")[:4]
        if not season_text.isdigit():
            continue
        season = int(season_text)
        dc_coverage = None
        if is_davis_cup and davis_cup_coverage_by_season is not None:
            dc_coverage = davis_cup_coverage_by_season.setdefault(season, _davis_cup_season_totals())
            dc_coverage["sourceRows"] += 1

        if source_kind == "tour" and not is_davis_cup and tournament_indoor_by_id is not None:
            add_tournament_indoor_setting(
                tournament_indoor_by_id,
                tournament_id,
                row.get("surface"),
                row.get("indoor"),
            )

        winner_id = (row.get("winner_id") or "").strip()
        loser_id = (row.get("loser_id") or "").strip()
        winner_name = (row.get("winner_name") or "").strip()
        loser_name = (row.get("loser_name") or "").strip()
        winner_country = (row.get("winner_ioc") or "").strip()
        loser_country = (row.get("loser_ioc") or "").strip()

        # Keep identity and height enrichment even for walkovers/no-play rows. Those rows
        # do not contribute a result, but still provide safe ATP ID/name/country/height links.
        if winner_id:
            ensure_player(players, winner_id, winner_name, winner_country, row.get("winner_ht"), season)
            _add_player_alias(match_aliases, winner_name, winner_country, winner_id)
        if loser_id:
            ensure_player(players, loser_id, loser_name, loser_country, row.get("loser_ht"), season)
            _add_player_alias(match_aliases, loser_name, loser_country, loser_id)

        if not match_has_result(row.get("score"), winner_id, loser_id):
            totals["excludedNoPlay"] += 1
            if dc_coverage is not None:
                dc_coverage["excludedNoPlay"] += 1
            continue

        match_num = (row.get("match_num") or "").strip()
        if not match_num:
            continue
        identity = (
            source_kind,
            tournament_id,
            match_num,
            min(winner_id, loser_id),
            max(winner_id, loser_id),
        )
        if identity in seen_matches:
            totals["duplicateMatchRowsSkipped"] += 1
            if dc_coverage is not None:
                dc_coverage["duplicateMatchRowsSkipped"] += 1
            continue
        seen_matches.add(identity)
        if dc_coverage is not None:
            dc_coverage["matchResults"] += 1

        stable_key = match_identity_key(tournament_id, match_num, winner_id, loser_id)
        if current_match_keys is not None and season == current_year:
            current_match_keys.add(stable_key if source_kind == "tour" else stable_key + "|" + source_kind)

        retirement = match_is_retirement(row.get("score"))
        if retirement:
            totals["retiredMatchResults"] += 1
            if dc_coverage is not None:
                dc_coverage["retiredMatchResults"] += 1

        buckets = match_buckets(row.get("surface"), row.get("indoor"))
        if (row.get("surface") or "").strip().casefold() == "hard" and "hardUnknown" in buckets:
            totals["hardRowsWithUnknownEnvironment"] += 1

        # Retirements count in W-L results, but their partial-match game totals do not
        # contribute to Hold/Break rates.
        stats = None if retirement else service_return_contribution(row)
        if (
            current_stat_match_keys is not None
            and season == current_year
            and stats is not None
        ):
            current_stat_match_keys.add(stable_key if source_kind == "tour" else stable_key + "|" + source_kind)

        target_aggregate = davis_cup_aggregate if is_davis_cup else aggregate
        if is_davis_cup:
            assert target_aggregate is not None
        if stats is None:
            totals["matchesWithoutValidStats"] += 1
            if dc_coverage is not None:
                dc_coverage["matchesWithoutValidStats"] += 1
            add_player_match(target_aggregate, winner_id, season, buckets, True, 0, 0, 0, 0, False)
            add_player_match(target_aggregate, loser_id, season, buckets, False, 0, 0, 0, 0, False)
            totals["matchResults"] += 1
            continue

        if dc_coverage is not None:
            dc_coverage["matchesWithValidStats"] += 1
        winner_sg, winner_sw, loser_sg, loser_sw = stats
        winner_return_won = loser_sg - loser_sw
        loser_return_won = winner_sg - winner_sw
        add_player_match(
            target_aggregate, winner_id, season, buckets, True,
            winner_sg, winner_sw, loser_sg, winner_return_won, True,
        )
        add_player_match(
            target_aggregate, loser_id, season, buckets, False,
            loser_sg, loser_sw, winner_sg, loser_return_won, True,
        )
        totals["matchResults"] += 1
        totals["matchesWithValidStats"] += 1


def _davis_cup_season_totals() -> dict[str, int]:
    return {
        "sourceRows": 0,
        "matchResults": 0,
        "matchesWithValidStats": 0,
        "matchesWithoutValidStats": 0,
        "retiredMatchResults": 0,
        "excludedNoPlay": 0,
        "duplicateMatchRowsSkipped": 0,
    }


def merge_aggregates(*sources: dict[str, dict[int, dict[str, dict[str, int]]]]) -> dict:
    """Return a fresh aggregate containing the summed counters from every source."""
    merged: dict[str, dict[int, dict[str, dict[str, int]]]] = defaultdict(dict)
    for source in sources:
        for player_id, years in source.items():
            target_years = merged.setdefault(player_id, {})
            for year, buckets in years.items():
                target_buckets = target_years.setdefault(year, {})
                for bucket_name, counters in buckets.items():
                    target = target_buckets.setdefault(bucket_name, empty_counter())
                    for field in BASE_FIELDS:
                        target[field] += int(counters.get(field, 0))
    return merged


def aggregate_files(
    files: dict[str, dict],
    years: range,
    players: dict[str, dict],
    current_year: int | None = None,
    current_season_match_keys: set[str] | None = None,
    current_season_stat_match_keys: set[str] | None = None,
) -> tuple[
    dict[str, dict[int, dict[str, dict[str, int]]]],
    dict[str, dict[int, dict[str, dict[str, int]]]],
    dict[str, set[str]],
    dict,
    set[tuple[str, str, str, str, str]],
    dict[str, set[str]],
    dict[int, dict[str, int]],
]:
    aggregate: dict[str, dict[int, dict[str, dict[str, int]]]] = defaultdict(dict)
    davis_cup_aggregate: dict[str, dict[int, dict[str, dict[str, int]]]] = defaultdict(dict)
    davis_cup_coverage_by_season: dict[int, dict[str, int]] = {}
    match_aliases: dict[str, set[str]] = defaultdict(set)
    totals = _coverage_totals()
    seen_matches: set[tuple[str, str, str, str, str]] = set()
    tournament_indoor_by_id: dict[str, set[str]] = defaultdict(set)

    for year in years:
        filename = f"{year}.csv"
        item = _manifest_item(files, filename)
        if not item:
            raise RuntimeError(f"TML data-files manifest is missing {filename}")
        payload = download_cached(
            str(item["url"]),
            filename,
            integer(item.get("size")),
            str(item.get("mtime") or ""),
        )
        rows = csv_rows(payload)
        if not rows:
            raise RuntimeError(f"TML {filename} is empty")
        aggregate_match_rows(
            rows, filename, "tour", aggregate, players, match_aliases, totals, seen_matches,
            current_year=current_year,
            current_match_keys=current_season_match_keys,
            current_stat_match_keys=current_season_stat_match_keys,
            tournament_indoor_by_id=tournament_indoor_by_id,
            davis_cup_aggregate=davis_cup_aggregate,
            davis_cup_coverage_by_season=davis_cup_coverage_by_season,
        )
        print(
            f"{filename}: {len(rows)} source rows processed; "
            f"{totals['matchResults']} ATP Tour + Davis Cup match results so far"
        )
    return (
        aggregate, davis_cup_aggregate, match_aliases, totals,
        seen_matches, tournament_indoor_by_id, davis_cup_coverage_by_season,
    )


def aggregate_height_group_extra_files(
    files: dict[str, dict],
    years: range,
    players: dict[str, dict],
    aggregate: dict[str, dict[int, dict[str, dict[str, int]]]],
    match_aliases: dict[str, set[str]],
    seen_matches: set[tuple[str, str, str, str, str]],
    current_year: int,
    current_match_keys: set[str],
    current_stat_match_keys: set[str],
) -> tuple[dict, dict[str, int], dict[str, str]]:
    """Add ATP Challenger and ATP Tour qualifying results without changing Ranking stats."""
    totals = _coverage_totals()
    source_mtimes: dict[str, str] = {}
    for year in years:
        for source_kind, filename in (
            ("challenger", f"{year}_challenger.csv"),
            ("qualifying", f"{year}_atp_quali.csv"),
        ):
            item = _manifest_item(files, filename)
            if not item:
                continue
            payload = download_cached(
                str(item["url"]),
                f"height-groups-{filename}",
                integer(item.get("size")),
                str(item.get("mtime") or ""),
            )
            rows = csv_rows(payload)
            if rows:
                aggregate_match_rows(
                    rows, filename, source_kind, aggregate, players, match_aliases, totals, seen_matches,
                    current_year=current_year,
                    current_match_keys=current_match_keys,
                    current_stat_match_keys=current_stat_match_keys,
                )
            if year == current_year:
                source_mtimes[source_kind] = str(item.get("mtime") or "")
            print(
                f"{filename}: {len(rows)} source rows processed; "
                f"{totals['matchResults']} additional ATP results so far"
            )

    return aggregate, totals, source_mtimes


def compact_player_seasons(
    aggregate: dict[str, dict[int, dict[str, dict[str, int]]]]
) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for player_id, years in aggregate.items():
        seasons = []
        for year, buckets in sorted(years.items()):
            compact = {
                key: value
                for key, value in sorted(buckets.items())
                if value["mp"] > 0
            }
            if compact:
                seasons.append({"y": year, "b": compact})
        result[player_id] = seasons
    return result


def build() -> dict:
    manifest = load_json_url(MANIFEST_URL)
    files = valid_manifest_files(manifest)
    current_year = date.today().year
    years = range(1968, current_year + 1)
    roster, roster_aliases = load_roster(files)
    canonical_player_ids = frozenset(roster)
    official_id_overrides = load_official_atp_profile_id_overrides()
    verified_player_height_overrides = load_verified_player_height_overrides()
    players = roster
    top100_snapshots = load_top100_season_snapshots(1973, current_year)
    current_season_match_keys: set[str] = set()
    current_season_stat_match_keys: set[str] = set()
    (
        aggregate, davis_cup_aggregate, match_aliases, totals,
        seen_matches, tournament_indoor_by_id, davis_cup_coverage_by_season,
    ) = aggregate_files(
        files, years, players, current_year,
        current_season_match_keys, current_season_stat_match_keys,
    )
    height_group_current_match_keys = set(current_season_match_keys)
    height_group_current_stat_match_keys = set(current_season_stat_match_keys)
    height_group_aggregate = merge_aggregates(aggregate, davis_cup_aggregate)
    height_group_aggregate, extra_coverage, extra_source_mtimes = aggregate_height_group_extra_files(
        files, years, players, height_group_aggregate, match_aliases, seen_matches,
        current_year, height_group_current_match_keys, height_group_current_stat_match_keys,
    )
    # Use stable ATP IDs exposed by the ATP Tour, Challenger and qualifying feeds to crosswalk
    # KickServe names. Country-qualified aliases disambiguate players who share a normalized name.
    for alias, player_ids in match_aliases.items():
        roster_aliases.setdefault(alias, set()).update(player_ids)
    sackmann_height_fills = 0
    sackmann_height_source_status = "unavailable"
    try:
        sackmann_payload = download_cached(
            SACKMANN_ATP_PLAYERS_URL,
            "sackmann_atp_players.csv",
            None,
            date.today().isoformat(),
        )
        sackmann_rows = csv_rows(sackmann_payload)
        if sackmann_rows:
            sackmann_header = set(sackmann_rows[0])
            missing_groups = [
                names for names in (
                    {"name_first", "first_name"},
                    {"name_last", "last_name"},
                    {"ioc", "country_code"},
                    {"height"},
                ) if not (names & sackmann_header)
            ]
            if missing_groups:
                missing_labels = ["/".join(sorted(group)) for group in missing_groups]
                raise RuntimeError(
                    "Tennis Abstract player table is missing required column groups: "
                    + ", ".join(missing_labels)
                )
        sackmann_height_fills = supplement_missing_heights_from_sackmann(
            sackmann_rows, players, roster_aliases, canonical_player_ids,
        )
        sackmann_height_source_status = "loaded"
    except Exception as error:
        # TML remains the primary source; optional fallback failure must not erase valid TML data.
        print(f"optional Tennis Abstract height fallback unavailable: {error}")

    top1000_snapshots = load_top1000_season_snapshots(
        1973, current_year, top100_snapshots, roster_aliases,
        canonical_player_ids=canonical_player_ids,
        official_id_overrides=official_id_overrides,
    )
    current_expanded_snapshot = top1000_snapshots[current_year]
    identity_overrides_not_applied = current_expanded_snapshot.get("identityOverridesNotApplied") or []
    if identity_overrides_not_applied:
        print(
            "official ATP profile-ID overrides not present in the live ranking feed: "
            + "; ".join(
                f"{row['name']} ({row['country']}) [{row['atpId']}] candidates="
                + repr(row.get("candidateRankingRows", []))
                for row in identity_overrides_not_applied
            )
        )
    if int(current_expanded_snapshot.get("maxRank", 0)) < 1000:
        raise RuntimeError(
            "The live official ATP rank feed only publishes positions through rank "
            f"{current_expanded_snapshot.get('maxRank', 0)}; Top 500/Top 1000 data cannot be built safely"
        )
    # A Top-N cohort is defined by the published rank cutoff, not by an exact
    # number of rows. Tied ranks and skipped/empty official-rank positions mean a
    # complete source list can legitimately contain fewer or more than N players.
    # maxRank above confirms the live feed extends through the requested cutoff;
    # only actual source rows with rank <= N are included in each cohort.

    top100_ranks_by_player: dict[str, dict[int, int]] = defaultdict(dict)
    top1000_ranks_by_player: dict[str, dict[int, int]] = defaultdict(dict)
    for year, snapshot in top100_snapshots.items():
        seen_ids: set[str] = set()
        for entry in snapshot["players"]:
            player_id = str(entry["id"])
            rank = int(entry["rank"])
            if not 1 <= rank <= 100:
                raise RuntimeError(f"TML {year} rank outside the Top 100: {player_id}/{rank}")
            if player_id in seen_ids:
                raise RuntimeError(f"Duplicate TML player ID in {year} Top-100 cohort: {player_id}")
            seen_ids.add(player_id)
            ensure_player(
                players, player_id, str(entry["name"]),
                str(entry.get("country") or ""), None, year,
            )
            top100_ranks_by_player[player_id][year] = rank

    for year, snapshot in top1000_snapshots.items():
        seen_ids: set[str] = set()
        for entry in snapshot["players"]:
            player_id = str(entry["id"])
            rank = int(entry["rank"])
            if not 1 <= rank <= 1000:
                raise RuntimeError(f"{year} rank outside the Top 1000: {player_id}/{rank}")
            if player_id in seen_ids:
                raise RuntimeError(f"Duplicate player ID in {year} expanded rank list: {player_id}")
            seen_ids.add(player_id)
            ensure_player(
                players, player_id, str(entry["name"]),
                str(entry.get("country") or ""), None, year,
            )
            top1000_ranks_by_player[player_id][year] = rank
        unresolved = int(snapshot.get("unresolvedPlayers", 0))
        if len(seen_ids) + unresolved < 100:
            raise RuntimeError(
                f"{year} expanded ranking snapshot has fewer than 100 ranked entries"
            )
        _validate_top100_subset(top100_snapshots[year], snapshot)

    verified_profile_height_fills = apply_verified_player_height_overrides(
        verified_player_height_overrides, players,
    )
    current_top100_count = len(top100_snapshots[current_year]["players"])
    current_top500_count = sum(
        1 for entry in top1000_snapshots[current_year]["players"] if int(entry["rank"]) <= 500
    )
    current_top1000_count = len(top1000_snapshots[current_year]["players"])
    current_top100_as_of = str(top100_snapshots[current_year]["asOf"])
    current_top100_source = str(top100_snapshots[current_year]["source"])
    season_rows = compact_player_seasons(aggregate)
    davis_cup_season_rows = compact_player_seasons(davis_cup_aggregate)
    height_group_season_rows = compact_player_seasons(height_group_aggregate)
    player_rows = []
    # Include every ATP Tour or Davis Cup player, plus all Top-1000 members.
    archive_player_ids = (
        set(season_rows) | set(davis_cup_season_rows)
        | set(height_group_season_rows) | set(top1000_ranks_by_player)
    )
    for player_id in archive_player_ids:
        record = players[player_id]
        height = record.get("heightCm")
        player_rows.append(
            {
                "id": player_id,
                "name": record.get("name") or player_id,
                "country": record.get("country"),
                "heightCm": height,
                "heightSource": record.get("heightSource"),
                "currentRank": top100_ranks_by_player.get(player_id, {}).get(current_year),
                "top100RanksBySeason": [
                    {"y": year, "rank": rank}
                    for year, rank in sorted(top100_ranks_by_player.get(player_id, {}).items())
                ],
                "top1000RanksBySeason": [
                    {"y": year, "rank": rank}
                    for year, rank in sorted(top1000_ranks_by_player.get(player_id, {}).items())
                ],
                "seasons": season_rows.get(player_id, []),
                "davisCupSeasons": davis_cup_season_rows.get(player_id, []),
                "heightGroupSeasons": height_group_season_rows.get(player_id, []),
            }
        )
    player_rows.sort(key=lambda item: (item["name"].casefold(), item["id"]))

    height_count = sum(1 for player in player_rows if player["heightCm"] is not None)
    atp_tour_stat_seasons = sorted({
        season["y"]
        for player in player_rows
        for season in player["seasons"]
        if season["b"].get("all", {}).get("sm", 0) > 0
    })
    stat_seasons = sorted({
        season["y"]
        for player in player_rows
        for season in (player["seasons"] + player["davisCupSeasons"])
        if season["b"].get("all", {}).get("sm", 0) > 0
    })
    davis_cup_result_seasons = sorted(
        year for year, counts in davis_cup_coverage_by_season.items()
        if counts["matchResults"] > 0
    )
    payload = {
        "meta": {
            "generated": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "firstSeason": 1968,
            "lastSeason": current_year,
            "currentSeasonSourceMtime": str(files.get(f"{current_year}.csv", {}).get("mtime") or ""),
            "tournamentIndoorById": compact_tournament_indoor_settings(tournament_indoor_by_id),
            "currentSeasonMatchKeys": sorted(current_season_match_keys),
            "currentSeasonStatMatchKeys": sorted(current_season_stat_match_keys),
            "heightGroupCurrentSeasonMatchKeys": sorted(height_group_current_match_keys),
            "heightGroupCurrentSeasonStatMatchKeys": sorted(height_group_current_stat_match_keys),
            "currentSeasonChallengerSourceMtime": extra_source_mtimes.get("challenger", ""),
            "currentSeasonQualifyingSourceMtime": extra_source_mtimes.get("qualifying", ""),
            "heightGroupCoverage": {
                "tour": totals,
                "challengerAndQualifying": extra_coverage,
            },
            "players": len(player_rows),
            "playersWithHeight": height_count,
            "heightEnrichment": {
                "provider": "Jeff Sackmann / Tennis Abstract ATP player table",
                "source": SACKMANN_ATP_PLAYERS_URL,
                "revision": SACKMANN_ATP_PLAYERS_REVISION,
                "license": "CC BY-NC-SA 4.0",
                "status": sackmann_height_source_status,
                "filledMissingHeights": sackmann_height_fills,
                "curatedProfileSource": "ATP/ITF/tournament/college and verified tennis player profiles",
                "curatedProfileOverrideFile": "tools/player_height_overrides.json",
                "curatedProfileHeightsApplied": verified_profile_height_fills,
            },
            "playersInCurrentTop100": current_top100_count,
            "playersInCurrentTop500": current_top500_count,
            "playersInCurrentTop1000": current_top1000_count,
            "currentTop100AsOf": current_top100_as_of,
            "currentTop100Source": current_top100_source,
            "currentTop100Policy": "Latest dated TML ATP Top-100 snapshot on or before today for the live current season; stable player IDs.",
            "firstTop100Season": 1973,
            "top100SeasonSnapshots": [
                {
                    "year": year,
                    "asOf": snapshot["asOf"],
                    "source": snapshot["source"],
                    "players": len(snapshot["players"]),
                    "unresolvedPlayers": int(snapshot.get("unresolvedPlayers", 0)),
                    "rankedEntries": len(snapshot["players"]) + int(snapshot.get("unresolvedPlayers", 0)),
                }
                for year, snapshot in sorted(top100_snapshots.items())
            ],
            "top100SeasonPolicy": "For completed seasons, use the final TML ATP ranking snapshot published within that calendar year. For the live current season, use the latest available dated snapshot on or before today. Preserve co-ranked players; count rows without stable player IDs separately and exclude them from player-level height calculations. Each cohort is analyzed against match statistics from the same calendar year.",
            "firstTop1000Season": 1973,
            "top1000SeasonSnapshots": [
                {
                    "year": year,
                    "asOf": snapshot["asOf"],
                    "source": snapshot["source"],
                    "players": len(snapshot["players"]),
                    "unresolvedPlayers": int(snapshot.get("unresolvedPlayers", 0)),
                    "rankedEntries": len(snapshot["players"]) + int(snapshot.get("unresolvedPlayers", 0)),
                    "maxRank": int(snapshot.get("maxRank", 0)),
                    "unresolvedTop500": int(snapshot.get("unresolvedTop500", 0)),
                    "provider": str(snapshot.get("provider") or "TML rankings archive"),
                    "identityOverridesApplied": int(snapshot.get("identityOverridesApplied", 0)),
                    "unresolvedEntries": [
                        {
                            "rank": int(entry.get("rank", 0)),
                            "name": str(entry.get("name") or ""),
                            "country": str(entry.get("country") or ""),
                            "reason": str(entry.get("reason") or ""),
                        }
                        for entry in snapshot.get("unresolvedEntries", [])
                    ],
                }
                for year, snapshot in sorted(top1000_snapshots.items())
            ],
            "top1000SeasonPolicy": "For completed seasons, the full TML Rankings archive CSV is filtered to the exact final-in-year date already used by the Top 100 snapshot. For the live year, the full KickServe ATP CSV official_rank column is used and its Top 100 membership is cross-checked against the unchanged TML Top 100 snapshot. KickServe's daily CSV is free to use with attribution to https://kick-serve.com/data/. Ties are preserved and unresolved IDs are counted separately. Snapshots that do not extend through a selected cutoff are marked unavailable. Group performance always uses match statistics from that same calendar year.",
            "rankingIdentityResolution": {
                "provider": "ATP Tour official player profiles",
                "overrideFile": "tools/player_identity_overrides.json",
                "liveOverridesApplied": int(current_expanded_snapshot.get("identityOverridesApplied", 0)),
                "policy": "Exact normalized live ranking name plus country must match an audited ATP Tour profile ID override. KickServe provider IDs are never treated as ATP/TML IDs.",
            },
            "source": DATA_SOURCE,
            "sourceUrl": DATA_SOURCE_URL,
            "seasonDefinition": "Calendar year in the TML tournament ID; not a rolling 52-week window.",
            "statistics": "Hold% = service games won / service games played. Break% = return games won / return games played. Combined = Hold% + Break%.",
            "sampleNote": "Player Rankings combine ATP Tour-level singles main draws and Davis Cup singles. Height-group statistics use the separate heightGroupSeasons scope: ATP Tour main draws, Davis Cup singles, ATP Challenger main draws and ATP Tour qualifying where the source is available. The explicit ATP Tour-only Height Groups scope excludes Davis Cup, Challenger and qualifying. Davis Cup W-L uses every eligible archived result; Hold/Break uses only matches with valid service-game and break-point counters. Results include retirements in W-L; walkovers and no-play defaults are excluded. Retirement match statistics are not used for Hold/Break because the match sample is partial. Missing or inconsistent stat lines contribute results but no service/return games.",
            "environmentNote": "TML indoor Yes/No values and equivalent I/O, Boolean and 1/0 encodings are normalized. Unknown hard-court settings stay in All hard but not in Indoor hard or Outdoor hard.",
            "statsAvailableSeasons": stat_seasons,
            "atpTourStatsAvailableSeasons": atp_tour_stat_seasons,
            "heightGroupStatsAvailableSeasons": sorted({
                season["y"]
                for player in player_rows
                for season in player["heightGroupSeasons"]
                if season["b"].get("all", {}).get("sm", 0) > 0
            }),
            "tourLevels": sorted(TOUR_LEVELS),
            "davisCupLevel": DAVIS_CUP_LEVEL,
            "coverage": totals,
            "davisCupCoverage": {
                "level": DAVIS_CUP_LEVEL,
                "scope": "Davis Cup singles results in the TML ATP annual match files",
                "matchResults": sum(row["matchResults"] for row in davis_cup_coverage_by_season.values()),
                "matchesWithValidStats": sum(row["matchesWithValidStats"] for row in davis_cup_coverage_by_season.values()),
                "matchesWithoutValidStats": sum(row["matchesWithoutValidStats"] for row in davis_cup_coverage_by_season.values()),
                "firstResultSeason": davis_cup_result_seasons[0] if davis_cup_result_seasons else None,
                "lastResultSeason": davis_cup_result_seasons[-1] if davis_cup_result_seasons else None,
                "seasonsWithResults": len(davis_cup_result_seasons),
                "seasons": [
                    {"year": year, **counts}
                    for year, counts in sorted(davis_cup_coverage_by_season.items())
                ],
            },
            "playersWithEligibleArchiveResults": len(set(season_rows) | set(davis_cup_season_rows)),
            "usage": "Personal, educational and non-commercial research only. Keep TML-derived assets private and do not redistribute or use commercially. Supplementary biographical heights from Jeff Sackmann / Tennis Abstract are under CC BY-NC-SA 4.0; credit Jeff Sackmann and preserve applicable share-alike terms for permitted redistribution.",
            "heightBandsCm": [
                {"id": "under183", "minCm": None, "maxCm": 182, "label": "Under 1.83 m"},
                {"id": "183to185", "minCm": 183, "maxCm": 185, "label": "1.83–1.85 m"},
                {"id": "186to188", "minCm": 186, "maxCm": 188, "label": "1.86–1.88 m"},
                {"id": "189to191", "minCm": 189, "maxCm": 191, "label": "1.89–1.91 m"},
                {"id": "192to194", "minCm": 192, "maxCm": 194, "label": "1.92–1.94 m"},
                {"id": "195plus", "minCm": 195, "maxCm": None, "label": "1.95 m+"},
            ],
        },
        "players": player_rows,
    }
    return payload


def main() -> None:
    payload = build()
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    for path in OUTPUTS:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(encoded, encoding="utf-8")
        temporary.replace(path)
        print(f"wrote {path}: {len(payload['players'])} players, {len(encoded)} bytes")
    meta = payload["meta"]
    print(
        "player stats coverage: "
        f"{meta['coverage']['matchResults']} ATP Tour + Davis Cup match results, "
        f"{meta['coverage']['matchesWithValidStats']} with valid service/return stats, "
        f"{meta['davisCupCoverage']['matchResults']} Davis Cup results "
        f"({meta['davisCupCoverage']['matchesWithValidStats']} with valid service/return stats), "
        f"{meta['playersInCurrentTop100']} current Top 100 players mapped"
    )
    dc_first = meta["davisCupCoverage"]["firstResultSeason"]
    dc_last = meta["davisCupCoverage"]["lastResultSeason"]
    print(
        "Davis Cup result years: "
        + (f"{dc_first}–{dc_last} ({meta['davisCupCoverage']['seasonsWithResults']} seasons)"
           if dc_first is not None and dc_last is not None else "none in the selected archive")
    )

    current_year = int(meta["lastSeason"])
    expanded_snapshot = next(
        row for row in meta["top1000SeasonSnapshots"] if row["year"] == current_year
    )
    cohort = []
    for player in payload["players"]:
        rank = next(
            (entry["rank"] for entry in player.get("top1000RanksBySeason", [])
             if entry["y"] == current_year),
            None,
        )
        if rank is not None and rank <= 1000:
            cohort.append(player)

    known = [player for player in cohort if player.get("heightCm") is not None]
    missing = len(cohort) - len(known)
    height_sources: dict[str, int] = defaultdict(int)
    for player in known:
        height_sources[str(player.get("heightSource") or "source not recorded")] += 1

    print(
        f"current Top 1000 ({current_year}): "
        f"{len(cohort)} identified, {expanded_snapshot['unresolvedPlayers']} unresolved rank rows, "
        f"{len(known)} heights known, {missing} heights missing"
    )
    print(
        "Top-1000 height provenance: "
        + ", ".join(f"{source}={count}" for source, count in sorted(height_sources.items()))
    )
    print(
        "supplementary height fallback: "
        f"{meta['heightEnrichment']['status']}, "
        f"{meta['heightEnrichment']['filledMissingHeights']} missing heights filled"
    )
    print(
        "live ranking identity resolution: "
        f"{expanded_snapshot.get('identityOverridesApplied', 0)} official ATP profile IDs applied, "
        f"{expanded_snapshot.get('unresolvedPlayers', 0)} unresolved rows"
    )
    print(
        "verified player-profile height overrides: "
        f"{meta['heightEnrichment']['curatedProfileHeightsApplied']} missing heights filled"
    )

    current_rank_by_id = {
        player["id"]: next(
            (entry["rank"] for entry in player.get("top1000RanksBySeason", [])
             if entry["y"] == current_year),
            1001,
        )
        for player in cohort
    }
    missing_height_rows = sorted(
        (
            current_rank_by_id[player["id"]],
            player,
        )
        for player in cohort
        if player.get("heightCm") is None
    )
    for rank, player in missing_height_rows:
        country = player.get("country") or "country unavailable"
        print(f"Top-1000 missing height: #{rank} {player['name']} ({country})")

    for row in expanded_snapshot.get("unresolvedEntries", []):
        country = row.get("country") or "country unavailable"
        reason = row.get("reason") or "unresolved identity"
        print(
            f"Top-1000 unresolved identity: #{row.get('rank', 0)} "
            f"{row.get('name', '')} ({country}) — {reason}"
        )

    for band in meta["heightBandsCm"]:
        members = [player for player in cohort
                   if height_band_id(valid_height(player.get("heightCm"))) == band["id"]]
        with_results = 0
        with_valid_stats = 0
        result_player_rows = 0
        valid_stat_player_rows = 0
        for player in members:
            season = next(
                (entry for entry in player.get("heightGroupSeasons", [])
                 if entry["y"] == current_year),
                {},
            )
            bucket = (season.get("b") or {}).get("all") or {}
            matches = int(bucket.get("mp", 0))
            valid_matches = int(bucket.get("sm", 0))
            with_results += matches > 0
            with_valid_stats += valid_matches > 0
            result_player_rows += matches
            valid_stat_player_rows += valid_matches
        print(
            f"height group {band['label']}: players={len(members)}, "
            f"withResults={with_results}, withValidStats={with_valid_stats}, "
            f"playerMatchResults={result_player_rows}, playerMatchStats={valid_stat_player_rows}"
        )

    lower_tier = (meta.get("heightGroupCoverage") or {}).get("challengerAndQualifying") or {}
    print(
        "expanded lower-tier coverage: "
        f"{lower_tier.get('matchResults', 0)} match results, "
        f"{lower_tier.get('matchesWithValidStats', 0)} with valid service/return stats, "
        f"{lower_tier.get('matchesWithoutValidStats', 0)} without valid stats, "
        f"{lower_tier.get('excludedNoPlay', 0)} no-play rows excluded"
    )


if __name__ == "__main__":
    main()
