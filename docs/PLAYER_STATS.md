# Player Stats

## Purpose and isolation

Player Stats is a separate annual ATP and Davis Cup singles statistics module. It does not reuse or modify CPI readings, tournament Surface Speed ratings, the live ATP calculation, its baseline, `PaceData`, or `AppViewModel`. The Android screen reads its own `player_stats.json` asset through `PlayerStatsRepository`. ATP and Davis Cup aggregates are stored in separate player-season ledgers and combined only in the user-selected competition scope.

The independent builder is `tools/build_player_stats.py`. It downloads source CSVs into the temporary `.cache/player_stats/` directory and writes two byte-identical outputs:

- `data/player_stats.json`
- `app/src/main/assets/player_stats.json`

Raw CSVs and raw ranking API responses are not committed. The dedicated Player Stats workflow stages only these two JSON outputs; it does not run the CPI/Surface Speed data builders or change `pace_dataset.json` / `data/latest.json`.

## Player directory and calendar-year coverage

The directory includes every identified player with at least one eligible ATP or Davis Cup singles result in the annual archive, plus players appearing in a year-specific Top 1000 ranking snapshot if they are not present in a match row. It does not create placeholder people for unresolved source IDs. Davis Cup-only players are included even when they never appeared in an ATP Tour main draw. Players remain searchable when their match result exists but their height or service/return statistics are missing.

The ATP Tour ledger includes Grand Slams, Masters, ATP 500, ATP 250 and the ATP Finals. The separate Davis Cup ledger includes annual archive rows marked `tourney_level=D`. Challenger and ATP Tour qualifying remain in the expanded Height Groups ledger; doubles, Futures and exhibitions remain excluded. The Players screen offers **ATP + Davis Cup** (default), **ATP Tour** and **Davis Cup** scopes. The default combines the ATP Tour and Davis Cup ledgers without changing or overwriting either source.

The year selector uses the calendar year in the tournament ID, with the tournament date as fallback only when that ID has no valid year. It is not a rolling 52-week view. The annual source files are processed from 1968 through the latest available season, so Davis Cup W–L covers every identified result in that archive range. Reliable service/return box-score fields are much more complete from the modern match-stat era, generally 1991 onward, and are especially sparse in older Davis Cup records. Each season and surface retains its real denominators; unavailable values are left blank rather than estimated.

Played retirements count in W–L, but partial-match service/return statistics are excluded. Walkovers, no-play defaults and abandoned matches are excluded. A played result with missing or inconsistent service/return counters still contributes to W–L but not to Hold% or Break%.

## Davis Cup results and statistical availability

Davis Cup is not treated as an ATP Tour tournament level or mixed into the ATP-only archive ledger. The annual TML match files are read once and every row marked `D` is aggregated into a distinct `davisCupSeasons` record for both players. This covers every year and player represented by the available annual files, beginning with the archive's 1968 season. Played retirements count in match results; walkovers, defaults and other no-play rows do not.

The source does not publish a complete, consistent service-game/break-point line for every Davis Cup match and season. Hold% and Break% therefore use only matches whose six service-game and break-point counters are present and pass the same consistency checks as the ATP ledger. A Davis Cup result with missing or invalid counters still contributes to W–L, but contributes no service/return games and no valid-stat match count. No missing counters are inferred from the score.

The live annual/ongoing feed uses separate Davis Cup result and stat dedupe keys. A result can appear first and have its service counters enriched later without adding its W–L record twice. Davis Cup rows are not copied into the ATP Tour or ATP-expanded Height Groups ledgers. The Height Groups competition selector separately offers All competitions, All ATP levels, ATP Tour only and Davis Cup only.

## Definitions and ranking rules

For each player, season and surface/environment bucket:

- **Hold %** = service games held ÷ service games played × 100.
- **Break %** = return games won ÷ return games played × 100.
- **Combined H+B** = Hold % + Break %.

H+B is a combined index in percentage points, not a separately normalized probability and not the average of the two percentages.

The match archive supplies service games played and break points faced/saved for each player. The builder derives:

- Service games held = that player's service games played − (that player's break points faced − break points saved).
- Return games won = opponent's break points faced − opponent's break points saved.
- Return games played = opponent's service games played.

The six service-game / break-point counters must be present and internally consistent. Breaks conceded cannot exceed service games played, and break points saved cannot exceed break points faced. Invalid or missing counters never become zeroes. Aggregation uses total game numerators and denominators across the season; it does not average percentages match by match.

The three descending leaderboards are Hold%, Break% and H+B. The default qualification threshold is 100 relevant games: service games for Hold, return games for Break, and at least 100 of each for H+B. The UI allows 0, 50, 100 or 250 games. Players below the selected threshold remain searchable and are labelled low-sample/unranked.

## Surface and indoor/outdoor filters

The screen provides All surfaces, Clay, Grass, Outdoor hard, Indoor hard and All hard. Carpet is also retained as a separate filter rather than silently classified as hard.

TennisMyLife's ATP match schema includes a surface field and a separate indoor/outdoor field. The builder recognizes its documented Yes/No values as well as equivalent I/O, Indoor/Outdoor, Boolean and 1/0 encodings. A missing or unrecognized setting remains unknown: it is not guessed as indoor or outdoor. Unknown-setting hard matches remain in the combined All hard aggregate and are counted separately in coverage metadata.

The archive builder also writes `meta.tournamentIndoorById`, a compact tournament-ID-to-venue map for hard-court ATP Tour events. It stores `indoor` or `outdoor` only when all observed explicit flags for that tournament agree; conflicting flags become `unknown`, and missing flags are omitted. The on-device ATP live updater maintains the same map for newly published current-season rows. H2H uses this tournament lookup only for surface-specific title counts because the player-performance JSON endpoint does not expose the CSV's `indoor` field. The lookup does not replace or modify the existing W/L buckets.

## Year-specific Top 100, Top 500 and Top 1000 height cohorts

The height-group analysis offers **Top 100, Top 500 and Top 1000 cohorts for each selected calendar year**. The default remains Top 100. For a completed season, each option uses that year's final available ATP ranking snapshot published within that calendar year. The live season uses the latest available ranking list for the current season. A current Top 100 is never projected backward, and the cohorts are not rolling 52-week rankings. Group performance always uses match results and valid game statistics belonging to that same calendar year.

The ranking refresh stores stable player IDs and ranks through position 1000 in one year-specific membership list. The Top 100 and Top 500 options are filtered from that same snapshot, so each option is nested consistently within the Top 1000. Co-ranked positions at a cutoff are retained, meaning a cohort may contain slightly more than its nominal size. A cohort is defined by rank values (for example, every player with rank <= 500), not by forcing exactly 500 or 1,000 player rows; rank gaps and unresolved source identities can make the identified count lower. No synthetic players or ranks are added. If a source snapshot does not extend through a selected cutoff, that year's larger cohort is marked unavailable; the app does not silently substitute Top 100 or a partial cohort.

**Ranking sources**
- Top 100 remains anchored to the existing TML dated ranking API, preserving the established cohort dates and player IDs.
- For completed years, Top 500/Top 1000 membership is read from the TML Rankings Archive CSV for that exact same selected date: `https://github.com/Tennismylife/TML-Rankings-Database/tree/main/TML%20Rankings`.
- For the live year, the builder uses the full ATP CSV's `official_rank` field from KickServe: `https://kick-serve.com/data/ratings_atp.csv`. KickServe's internal IDs are crosswalked to stable TML IDs through unique normalized names. Any Top 100 members omitted by that ratings feed are restored from the same dated TML Top 100 snapshot; conflicting ranks fail the refresh, and the resulting Top 100 must match exactly. KickServe's data page requests attribution; the app metadata records the provider and source URL.

The dates are selected from `https://stats.tennismylife.org/api/ranking/dates`: the latest date within each completed calendar year, or the latest published date for the live year. The exact date, source URL and provider are stored in `meta.top100SeasonSnapshots` and `meta.top1000SeasonSnapshots`; each player stores Top 100 membership in `top100RanksBySeason` and rank membership through 1000 in `top1000RanksBySeason`. The ranking's stable player ID is joined directly to the match/player database ID. Tied rank positions are preserved at the 100, 500 and 1000 cutoffs. Rows with missing or placeholder IDs are counted separately at each cutoff but excluded from player-level height calculations; they are never merged into a synthetic person across years. Duplicate real player IDs or a missing selected snapshot fail the refresh rather than substituting another cohort. No fuzzy player-name matching is used.

## Heights and bands

Height is stored once in centimetres. The ATP player roster is preferred; when its height is missing, the latest valid height recorded in an eligible match row is used. Implausible values outside 140–220 cm are treated as missing. The Android screen derives metres and feet/inches from that one value. Missing height is not imputed and appears in an unassigned-height count.

The six bands are exhaustive and non-overlapping:

| Group | Canonical height | Display |
|---|---:|---|
| 1 | Up to 182 cm | Under 1.83 m / under 6′0″ |
| 2 | 183–185 cm | 1.83–1.85 m / 6′0.0″–6′0.8″ |
| 3 | 186–188 cm | 1.86–1.88 m / 6′1.2″–6′2.0″ |
| 4 | 189–191 cm | 1.89–1.91 m / 6′2.4″–6′3.2″ |
| 5 | 192–194 cm | 1.92–1.94 m / 6′3.6″–6′4.4″ |
| 6 | 195 cm and above | 1.95 m+ / approximately 6′5″+ |

Each group reports its player count, players with selected-year match results, players with valid service/return statistics, Hold%, Break%, H+B, W–L, win percentage and match count. Group rates are pooled from the group's total game counts, not the unweighted mean of player percentages. Surface filters apply to the group comparison as well as the player leaderboard.

These are descriptive associations, not proof that height causes a performance advantage. Group sizes, valid-stat coverage, games played and the selected year's ranking-snapshot date must be considered when interpreting a leading group.

## Source, rights and personal use

Match results, match statistics, indoor/outdoor setting and player heights come from the [TennisMyLife ATP Match Database](https://stats.tennismylife.org/tennis-match-database). The annual CSV files and player roster are listed by its [data-files endpoint](https://stats.tennismylife.org/api/data-files); the dated ranking cohort comes from its ranking API.

The source's public terms limit use to personal, educational and non-commercial research and do not authorize raw database redistribution/resale. This repository is public; therefore any committed TML-derived asset is publicly accessible and should not be treated as cleared for redistribution merely because the source files are not committed. Keep raw source CSVs as temporary local build inputs. Do not publish or distribute derived assets or an APK containing them unless the source terms and any applicable third-party permissions permit it. The project's MIT software licence does not apply to this dataset.

## Refresh and verification

Run:

```bash
python3 -m unittest tools/test_build_player_stats.py -v
python3 tools/build_player_stats.py
```

The dedicated `.github/workflows/refresh-player-stats.yml` workflow tests the parser and formulas, validates every dated Top-100 and Top-1000 season cohort, including co-ranked players and source rank depth, verifies stable IDs and unique player-season rows, checks valid game numerators/denominators, confirms the height and archive-player counts, and verifies the two JSON outputs are byte-identical. It commits only `data/player_stats.json` and `app/src/main/assets/player_stats.json`. It never invokes `tools/compute_speed.py`, `tools/build_dataset.py` or updates the existing CPI/Surface Speed datasets.

The archive workflow runs weekly and refreshes the repository's generated Player Stats asset. The installed Android app does not need a new APK for current-season match updates.

### Automatic live updates

The app uses a separate Player Stats-only updater. It reads TennisMyLife's `api/data-files` manifest and compares the published modification time for:

- `ongoing_tourneys.csv` — newly completed ATP matches from ongoing tour events.
- `YYYY.csv` for the current calendar year — results once they are included in the annual archive.

The two feeds are reconciled using the same stable identity key: tournament ID, match number and the two sorted ATP player IDs. The static archive builder records the current-season keys it already contains. The on-device updater stores the keys it has applied in a private app cache, so moving a match from the ongoing feed into the annual file cannot double-count it.

When a new eligible match appears, both players' W–L, service-game and return-game counters are updated for All surfaces and the corresponding surface/environment buckets. New player IDs are added to the directory automatically; this is not limited to the current Top 100. The updater validates `best_of` and the completed set score before counting a normal result, so partial/in-progress scores are ignored. Explicit played retirements count in W–L but partial-match game statistics are excluded. Walkovers/no-play results are excluded. Invalid or missing game counters contribute W–L only and are never guessed. The updater tracks result keys separately from valid-stat keys: when a final score arrives before the provider's game counters, W–L is counted once and Hold%/Break% are enriched later when those counters appear.

While any app screen is in the foreground, the app checks the source immediately and approximately every 15 seconds after each check completes. The Player Stats screen observes the shared live state, so updates continue while another tab is selected. WorkManager also schedules an immediate one-time check on app launch and connected-network background checks with a 15-minute periodic interval. Android may defer background work for battery and system scheduling reasons; foreground checks are more frequent. If the device is offline or the provider is unavailable, the last saved statistics remain visible and the app retries automatically.

The provider describes the ongoing feed as real-time, but also describes its database refresh cadence as daily/ideally real-time. There is no published delivery-time guarantee. Therefore the app can ingest a match on the first poll after the provider publishes it, but cannot guarantee that every match appears at the exact second the on-court match ends. The interface distinguishes the bundled archive baseline from matches merged by live sync and shows the last successful addition/check state.

Player Stats date displays use the Indian convention: calendar dates are `DD-MM-YY`, and timestamps are converted from UTC to `Asia/Kolkata` and labelled `IST`. Date-only ranking snapshots remain calendar dates and are not timezone-shifted.

The live updater is isolated from CPI, Surface Speed, `PaceData`, and the existing `AppViewModel` refresh loops. It uses the same private personal/non-commercial source boundary as the bundled archive.
