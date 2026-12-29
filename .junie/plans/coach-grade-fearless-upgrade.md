---
sessionId: session-261223-122435-1hww
---

# Requirements

### Overview & Goals
Turn Fearless Stress Test from a diagnostic prototype ("Player 3 may run dry") into a prescriptive, coach-usable tool: real roles, meta-aware (recency/patch) pools, next-pick / flex / ban recommendations, a game-by-game live series workflow, charts, and a **backtest** that tests on past GRID series whether the recency-weighted pick model beats the plain Fearless-filtered pool (half-life tuned on 2025 games, reported on 2026 games) — all driven from the local GRID export in `GRID_DATA_DIR`.

**Delivery boundary for this round:** implement only the data layer (`data_loader.py`), the pool model (`pools.py`) and the backtest (`backtest.py`) — Steps 1 to 3 — then run the tests and report. The recommendation layer, the app rewrite, live series mode, charts and the in-app backtest expander are **deferred** and must not be started (see the Deferred Work tab).

### Scope
**In scope**
- Role inference (Top/Jungle/Mid/Bot/Support) from roster order per game, validated by a champion-to-role table, with manual override in the UI.
- Recency weighting: exponential decay (half-life slider) plus optional "last N games / since date" window, using `meta/games.csv` when it has date/patch columns, otherwise game order.
- Prescriptive panel: ranked next-game picks per role by cost to future flexibility, flex-champion assignment, and count/impact-weighted ban suggestions.
- Live series mode: record each game's picks (both teams) and winner; forecast and recommendations update automatically; undo/reset.
- Visuals (Altair heatmap + depletion bars) and `st.cache_data` caching.
- Backtest: for every past series, from game 2 onwards, predict each team's picks using only games that happened before that game; report how many actual picks appear in the top-K suggestions for `fearless_recency` versus the `fearless` baseline (and the naive `most_played` reference). The half-life is chosen on 2025 games and the headline numbers are reported on 2026 games (CLI + app section).
- Tests for every new module; `pytest` added to requirements; README methodology section.
- A plain-language report after Step 3: what changed in each file, how the backtest works, the actual `pytest` result, and the backtest numbers from the real export (if `GRID_DATA_DIR` is available) — stated honestly even if `fearless_recency` does not beat `fearless`.

**Deferred (planned, not in this round — do not start)**
- `recommend.py`, `engine.py` changes (`key_bans` weighting, `next_bans`, `team_risk`), the Streamlit rewrite (sidebar, roles view, caching), live series mode, prescriptive panel, Altair charts and the Backtest expander.

**Out of scope**
- Backtesting the Monte Carlo opponent-ban model or win prediction; the backtest only scores pick suggestions.
- Parsing `.zst` series/event files (schema unknown; loader uses only the three CSVs and degrades gracefully).
- Win-rate modelling, opponent ban-tendency model, multi-opponent scenario comparison.
- Any copying of data files into the repo.

### User Stories
- As a coach, I want each player shown with their role so the analysis matches how I think about the roster.
- As a coach, I want old-patch games to count less (or be excluded) so pools reflect the current meta.
- As a coach, between games I want to enter what was picked and see updated risk and advice immediately.
- As a coach, I want to know which champion to spend now vs save, who should take a flex champion, and which ban hurts the opponent most.
- As a judge/viewer, I want a clear chart of risk per player per game and transparent assumptions.
- As a judge/coach, I want out-of-sample evidence (tuned on 2025, reported on 2026) that recency weighting predicts real picks better than the plain Fearless-filtered pool, with the naive most-played list shown as a reference.

### Functional Requirements
1. **Roles**: each player gets exactly one role per team; the UI shows `Role - Player name`. The inference method (order / champions / manual) is displayed. Fallback when inference fails: `Player N` labels as today.
2. **Recency**: sidebar controls `Half-life (games)` (default 10, 0 = no decay), `Last N games` (0 = all), and `Since date` / `Patch >=` (only shown when `games.csv` exposes them). Pools display `Champion (weighted / all-time)`.
3. **Live series**: session state keeps a list of recorded games `{number, our_picks, their_picks, winner}`. Buttons: Record game, Undo last, Reset series. Series score and next game number derive from the list. An extra multiselect remains for champions used outside the record.
4. **Prescriptive panel** for the next game:
   - Next picks: per our role, top candidates ranked by lowest increase in team empty-pool risk over remaining games (cheap to spend vs save).
   - Flex champions: champions in two or more of our players' pools, with the recommended player to spend it.
   - Bans: top 5 opponent champions by increase in their empty-pool risk; `key_bans` fallback uses weights not rank order.
5. **Visuals**: heatmap (our players x games, risk %), bar chart of weighted pool depth remaining per player; existing table retained.
6. **Performance**: changing a widget must not re-read CSVs; forecasts cached by inputs; recommendation forecasts use fewer runs (about 300) so the panel renders in a few seconds.
7. **Backtest**:
   - Walk-forward: games are ordered chronologically (date from `games.csv` when available, otherwise series first-seen order then `game_number`). For a game in position `n >= 2` of its series, each team's pools are built only from that team's games strictly before it (including earlier series), and `used` = all champions picked by either team in games 1..n-1 of the same series.
   - Strategies compared, each producing a top-K list per player (`K` in {1, 3, 5}, default report K=3):
     `fearless` (**main baseline**: all-time counts, champions already used in the series removed), `fearless_recency` (the app's model: decay-weighted counts, used removed), and `most_played` (naive reference: all-time counts, no Fearless filter) shown for context only.
   - Metrics per strategy and K: `hits / picks` where a hit means the player's actual champion is in that player's top-K; also a team-level hit rate where the actual champion is in the union of the team's five top-K lists (captures role/flex swaps). For `fearless_recency` the report also prints the difference in hit rate versus `fearless` (percentage points). Picks by players with fewer than `min_history` (default 3) prior games are counted separately as cold-start and excluded from the rates.
   - **Tune / report split by year**: games whose date (from `games.csv`) falls in 2025 form the tuning set, games in 2026 form the report set. The half-life is chosen from the grid `{3, 5, 10, 20, 0}` by the highest `fearless_recency` player hit rate at K=3 on the tuning set (ties -> 10); the headline table is computed on the report set with that half-life. History for a 2026 game still includes all earlier games (2025 included). The default half-life everywhere in the app is 10; `--half-life N` on the CLI skips tuning and uses `N`.
   - If `games.csv` has no usable date column the year split is impossible: tuning is skipped, half-life 10 is used, all games are reported, and the output says so explicitly.
   - Output: `python backtest.py [--k 3] [--half-life N] [--min-history 3] [--team NAME] [--tune-year 2025] [--report-year 2026]` prints the tuning table (half-life -> hit rate), the chosen half-life, series/games/picks evaluated on the report set and the strategy table with the delta column; the app shows the same in a collapsed "Backtest" expander, cached, computed on demand via a button (expander deferred to a later round).
8. **Honest reporting** (end of this round): run the whole `pytest` suite and, when `GRID_DATA_DIR` is set, `python backtest.py`; the final answer explains in simple language what each new/changed file does, how walk-forward scoring and the 2025/2026 split work, and quotes the real hit rates. If `fearless_recency` is not better than `fearless` (delta <= 0, or within noise given the pick count), the report says so plainly and does not change the default half-life to hide it; it may suggest why (small 2026 sample, stable pools, no dates) without overclaiming.

### Non-Functional Requirements
- No new heavy dependencies: `pandas` and `altair` already ship with Streamlit; only `pytest` is added for tests.
- All loader/pool/recommend functions are pure and deterministic (seeded RNG) for testability.
- Nothing in `GRID_DATA_DIR` is ever written or copied; `.gitignore` rules remain.

# Technical Design

### Current Implementation
- `data_loader.py`: `get_teams()` / `get_team_pools(team)` read `meta/rosters.csv` and return `[{player_id, player_name, champions: [(name, games)]}]` in first-seen order.
- `engine.py`: `forecast(ours, theirs, used, next_game, best_of, bans, runs, seed)` Monte Carlo over `dict[slot -> [(name, weight)]]`; `_pick` weights by count; `key_bans` still scores by `1/(rank+1)`; `ROLES` constant exists but is unused by the app.
- `app.py`: two team selectboxes -> `simulation_slots()` maps players to `Player N` -> `forecast` -> `st.table`, weak-point message, `key_bans`. No caching, no session state.

### Key Decisions
- **Two new modules** (`pools.py`, `recommend.py`); `data_loader.py` stays raw-only; `engine.py` keeps its `(name, weight)` contract so existing tests keep passing.
- **Role inference = roster order per game first**, champion-role table as validator/fallback, manual override last; never crashes, falls back to `Player N`.
- **Recency = decay x window**: weight `0.5 ** (age / half_life)` where `age` is the number of team games since that game (0 = most recent), after applying the window filter. Date/patch come from `games.csv` if detectable; otherwise order by `(series_id, game_number)` first-seen position.
- **Recommendations by paired counterfactual forecast**: baseline and candidate runs always cover the **same later games with the same seed**, so the difference is attributable to the candidate only and is stable between reruns; reduced runs (300), reusing `engine.forecast`; easy to explain to judges.
- **Bans are one-game events**: `ban_impact` applies the hypothetical ban to the next game only via a new `next_bans` argument of `engine.forecast`; it is never added to `used` (which would wrongly lock the champion for the rest of the series).
- **UI state in `st.session_state`** for the live series; all data functions wrapped with `st.cache_data` in `app.py` (modules stay Streamlit-free).
- **Charts with Altair** (already a Streamlit dependency).
- **Backtest = walk-forward replay in a separate `backtest.py`**, ranking by the same weights `_pick` uses (weight-proportional top-K), not by Monte Carlo, so it is deterministic, fast (no simulation per game) and directly measures the pool model. Incremental per-team history avoids rebuilding pools from the full CSV for every game; `pools.pools_from_games()` is the shared counting function so the backtest scores exactly what the app shows.
- **Backtest is built before the recommendation layer and the UI** (step 3) so the half-life default (10) is validated on data before it is wired into the sidebar; `fearless` is the baseline that `fearless_recency` must beat, `most_played` is only a sanity reference.
- **Year-based tune/report split** (2025 -> choose half-life, 2026 -> report) instead of a random split, because a random split would leak future games into history; graceful degradation to "no tuning, half-life 10" when dates are missing.

### Proposed Changes
**`data_loader.py` (extend)**
- `read_rosters(data_dir=None) -> list[dict]` (public alias of `_read_rosters`).
- `read_games(data_dir=None) -> dict[game_id, GameMeta]`: loads `meta/games.csv` if present (returns `{}` if missing). Detects a date column from candidates `['start_time','started_at','start_date','date','game_start','scheduled_at']`, a patch column from `['patch','patch_version','game_version','version']`, and a winner column from `['winner_team_id','winning_team_id','winner_id']`.
- `get_team_pools` keeps its output but delegates to `pools.build_team_pools(..., half_life=0)` so there is a single counting path.

**`pools.py` (new)**
- `CHAMPION_ROLES: dict[str, str]` with about 80 common pro champions.
- `team_games(rows, team_name, games_meta) -> list[TeamGame]` where `TeamGame(series_id, game_id, game_number, date, patch, players: list[(player_id, player_name, champion)])` keeps row order and is sorted chronologically (date if available, else first-seen order).
- `apply_window(team_games, last_n=0, since=None, min_patch=None)`.
- `infer_roles(team_games) -> dict[player_id, RoleAssignment(role, method)]`: for games with exactly 5 distinct players, slot i votes `ROLES[i]`; per player take the modal slot. Validation: compute each player's champion-table majority role; if half or more of the players disagree with the order-based role, use table roles (`method='champions'`). Resolve duplicate roles greedily by vote strength; unresolved players get `method='unassigned'`.
- `pools_from_games(team_games, half_life=0, role_assignments=None) -> list[PlayerPool]`: the single counting path (decay, dedupe by `(series_id, game_id)`, sorting) over an already filtered chronological `TeamGame` list; used by both `build_team_pools` and `backtest.py`.
- `build_team_pools(rows, team_name, games_meta, half_life=0, last_n=0, since=None, min_patch=None, role_overrides=None) -> list[PlayerPool]` = `team_games` -> `apply_window` -> `infer_roles` -> `pools_from_games`, sorted by `weighted` desc then `games` desc, deduped by `(series_id, game_id)` as today.
- `to_engine(team_pools) -> (dict[label -> [(name, weighted)]], dict[label -> display_name])`; label is the role when assigned else `Player N`.

**`engine.py` (small changes)**
- `key_bans(theirs, used, top=5)`: score = `weight / total remaining weight of that pool` (consistent with `_pick`).
- `forecast(..., next_bans=())`: new keyword; the champions in `next_bans` are added to `taken` for game `next_game` only (like the random bans, they are not added to `locked`), so a hypothetical ban affects one game and the champion is available again afterwards.
- Add `team_risk(result, games=None) -> float` (mean over the given games, default all, and slots) for `recommend.py`.

**`recommend.py` (new)**
- `next_pick_costs(ours, theirs, used, next_game, best_of, per_role=4, runs=300, seed=1)`: evaluates only the later games `next_game + 1 .. best_of`. Baseline = `team_risk(forecast(ours, theirs, used, next_game + 1, best_of, runs=runs, seed=seed))`; for each role and each of its top `per_role` remaining champions, cost = `team_risk(forecast(ours, theirs, used + [champ], next_game + 1, best_of, runs=runs, seed=seed)) - baseline`. Same games, same seed, same runs for every forecast, so the costs are paired differences; sorted ascending. Returns an empty result when `next_game == best_of`.
- `flex_champions(ours, used)`: champions present in two or more of our remaining pools; recommended role = the holder with the largest remaining weighted depth excluding that champion.
- `ban_impact(ours, theirs, used, next_game, best_of, candidates=8, runs=300, seed=1)`: top opponent champions by remaining weight; baseline = `team_risk(forecast(theirs, ours, used, next_game, best_of, runs=runs, seed=seed))` (sides swapped so the result is the opponent's risk); delta = `team_risk(forecast(theirs, ours, used, next_game, best_of, runs=runs, seed=seed, next_bans=[champ])) - baseline`. The ban is applied to the next game only and `used` is untouched. Falls back to `engine.key_bans` when there are no candidates.

**`backtest.py` (new, pure Python + `argparse` CLI)**
- `all_games(rows, games_meta) -> list[GameRecord]`: groups roster rows by `(series_id, game_id)`, one record per game with both teams' `(team_name, player_id, player_name, champion)` rows; sorted by date when `games_meta` has dates, otherwise by first appearance of the series in `rosters.csv` then `game_number`; `position` = 1-based index of the game inside its series.
- `suggest(pool: PlayerPool, used, k, fearless) -> list[str]`: top-K champion names by `weighted` (ties by `games`, then name), dropping `used` when `fearless=True`.
- `evaluate(games, *, k_values, half_life, min_history, team, score_filter) -> BacktestReport`: single chronological pass over all games; keeps `history[team] -> list[TeamGame]` and `series_used[series_id] -> set[str]`; for each game with `position >= 2` that passes `score_filter(game)` and each team (optionally filtered to `team`): pools = `pools_from_games(history[team], half_life)` for `fearless_recency` and `pools_from_games(history[team], 0)` for `fearless` / `most_played`, score every player's actual pick against the three strategies for every K, then append the game to `history` and its picks to `series_used`. Games that fail the filter (and game-1 games) still update history/used, so a 2026 game sees all 2025 history.
- `tune_half_life(games, *, grid=(3, 5, 10, 20, 0), year=2025, k=3, min_history, team) -> (chosen, {half_life: hit_rate})`: runs `evaluate` once per grid value with `score_filter = game.date.year == year`; picks the highest `fearless_recency` player hit rate at `k`, ties resolved in favour of 10; returns `(10, {})` when no game has a date.
- `run_backtest(rows, games_meta=None, *, k_values=(1, 3, 5), half_life=None, min_history=3, team=None, tune_year=2025, report_year=2026) -> BacktestReport`: `games = all_games(...)`; if `half_life is None` and dates exist -> `tune_half_life`; otherwise `half_life = half_life if half_life is not None else 10`; report = `evaluate(..., score_filter = year == report_year)` when dates exist, otherwise over all games with `dated=False`. Fills `chosen_half_life`, `tuning`, `dated` on the report; each `fearless_recency` `StrategyScore` gets `delta_vs_fearless` (percentage points of player hit rate against the `fearless` score with the same K).
- `format_report(report) -> str`: tuning table, chosen half-life, ordering/dating note, summary line, then `Strategy | K | Player hit rate | Team hit rate | Delta vs fearless`. `main(argv)` reads `GRID_DATA_DIR` through `data_loader.read_rosters` / `read_games` with flags `--k`, `--half-life`, `--min-history`, `--team`, `--tune-year`, `--report-year`.

**`app.py` (rewrite in place)**
- Cached wrappers: `load_rows()`, `load_games()`, `cached_pools(team, half_life, last_n, since, min_patch, overrides)`, `cached_forecast(...)`, `cached_recommendations(...)` with hashable (tuple/string) arguments.
- Sidebar: team selectors, recency controls (half-life slider defaulting to 10, conditional date/patch widgets), series length, Advanced expander with per-player role override selectboxes.
- Pools section: per team a table `Role | Player | Champions (weighted / games)` plus an inference-method caption.
- Live series section: `st.session_state['series']` list; form with two multiselects (max 5 each, options = that team's champions) and a winner radio; buttons Record game, Undo last, Reset; derived `used`, `next_game`, score line; extra multiselect for other champions already used.
- Results: Altair heatmap (`mark_rect`, x=Game, y=Player, color=Risk), depletion bar chart (remaining weighted depth per player), existing table and weak-point callout.
- Prescriptive panel in three columns: Spend vs save, Flex champions, Bans that hurt most.
- Backtest expander (collapsed by default): a "Tune half-life on 2025" checkbox (on by default; off = use the sidebar half-life), K and min-history inputs, a "Run backtest" button, then `cached_backtest(half_life_or_none, min_history, tune_year, report_year)` -> tuning table and chosen half-life, summary line (`series / games / picks evaluated on 2026, cold-start picks`), a `Strategy | K | Player hit rate | Team hit rate | Delta vs fearless` table and an Altair grouped bar chart of player hit rate by strategy, plus a one-line caption explaining walk-forward evaluation and the year split (or the "no dates, not tuned" notice).

**`requirements.txt`**: add `pytest`, `pandas`, `altair`. **`README.md`**: add a Methodology & assumptions section (roles, decay formula and the half-life 10 default from the 2025/2026 backtest, paired counterfactual recommendations, one-game bans, limits).

### Data Models / Contracts
In `pools.py`:
```python
@dataclass
class ChampionStat: name: str; games: int; weighted: float; last_age: int
@dataclass
class PlayerPool: player_id: str; player_name: str; role: str | None; role_method: str; champions: list[ChampionStat]

def build_team_pools(rows, team_name, games_meta=None, *, half_life=0, last_n=0,
                     since=None, min_patch=None, role_overrides=None) -> list[PlayerPool]
def to_engine(pools) -> tuple[dict[str, list[tuple[str, float]]], dict[str, str]]
```
In `recommend.py`:
```python
PickAdvice = namedtuple('PickAdvice', 'champion weight cost')
FlexAdvice = namedtuple('FlexAdvice', 'champion holders recommended_role')
BanAdvice  = namedtuple('BanAdvice', 'champion role delta')
```
In `backtest.py`:
```python
@dataclass
class GameRecord: series_id: str; game_id: str; position: int; date: str | None
                  teams: dict[str, list[tuple[str, str, str]]]  # team -> [(player_id, player_name, champion)]
@dataclass
class StrategyScore: strategy: str; k: int; hits: int; team_hits: int; picks: int
                     delta_vs_fearless: float | None = None   # pp of player hit rate, fearless_recency only
    # properties: hit_rate = hits / picks, team_hit_rate = team_hits / picks (0 when picks == 0)
@dataclass
class BacktestReport: series: int; games: int; picks: int; cold_start: int; scores: list[StrategyScore]
                      chosen_half_life: float; tuning: dict[float, float]; dated: bool
                      tune_year: int | None; report_year: int | None

STRATEGIES = ('fearless', 'fearless_recency', 'most_played')   # fearless = main baseline
DEFAULT_HALF_LIFE = 10
HALF_LIFE_GRID = (3, 5, 10, 20, 0)
def run_backtest(rows, games_meta=None, *, k_values=(1, 3, 5), half_life=None,
                 min_history=3, team=None, tune_year=2025, report_year=2026) -> BacktestReport
```
In `engine.py` / `recommend.py`:
```python
def forecast(ours, theirs, used, next_game, best_of=5, bans=3, runs=3000, seed=1, next_bans=())
def team_risk(result, games=None) -> float
def next_pick_costs(ours, theirs, used, next_game, best_of, per_role=4, runs=300, seed=1) -> list[PickAdvice]
def ban_impact(ours, theirs, used, next_game, best_of, candidates=8, runs=300, seed=1) -> list[BanAdvice]
```
In `app.py` session state:
```python
st.session_state['series'] = [
  {'number': 1, 'our_picks': [...], 'their_picks': [...], 'winner': 'ours' | 'theirs'},
]
```
Decay weight for a game with age `a` (0 = latest): `w = 1.0 if half_life == 0 else 0.5 ** (a / half_life)`; `ChampionStat.weighted = sum(w)` over distinct games, `games = count`.

### File Structure
- `data_loader.py` - modified (add `read_rosters`, `read_games`, `GameMeta`)
- `pools.py` - new (roles, recency, `PlayerPool`, `to_engine`)
- `recommend.py` - new (next picks, flex, ban impact)
- `backtest.py` - new (walk-forward pick backtest, CLI entry point)
- `engine.py` - modified (`key_bans` weighting, `team_risk`)
- `app.py` - modified (sidebar, live series, charts, panel, caching)
- `test_pools.py`, `test_recommend.py`, `test_backtest.py` - new; `test_engine.py`, `test_data_loader.py` - extended
- `requirements.txt`, `README.md` - modified

### Architecture Diagram
```mermaid
graph LR
  CSV[GRID_DATA_DIR meta CSVs] --> DL[data_loader.py read_rosters / read_games]
  DL --> P[pools.py roles + recency -> PlayerPool]
  P -->|to_engine| E[engine.py forecast / key_bans]
  E --> R[recommend.py next picks / flex / ban impact]
  P --> A[app.py sidebar + live series session_state]
  E --> A
  R --> A
  A --> V[Altair heatmap + depletion chart]
  DL --> B[backtest.py walk-forward replay]
  P -->|pools_from_games| B
  B --> CLI[python backtest.py report]
  B --> A
```

### Risks
- **Roster order may not be role order** in this export: validation against `CHAMPION_ROLES` switches to champion-based roles; manual override covers the rest; the app never blocks.
- **`games.csv` schema unknown**: column detection with candidate names; if nothing matches, recency uses first-seen game order and date/patch widgets are hidden.
- **Recommendation latency**: up to 5 roles x 4 candidates + 8 bans, about 28 forecasts x 300 runs; cached by inputs and recomputed only when series state or recency changes; runs tunable in the sidebar.
- **Flex champions in Fearless**: once spent by either player it is gone for the team; the recommendation is depth-based only (documented).
- **Chronology without dates**: if `games.csv` has no date column, the backtest orders series by first appearance in `rosters.csv`; if the export is not chronological this can leak future games into history. The report states which ordering was used, and the risk is documented in the README.
- **Backtest runtime on a large export**: pools are recomputed per team per evaluated game from the incremental history (O(total team-games x pool size)); acceptable for thousands of games, and the app only runs it on button click with `st.cache_data`.
- **Baseline fairness**: `fearless` is the baseline that `fearless_recency` is measured against (same pools, same Fearless filter, only the decay differs), so the delta isolates the recency effect; `most_played` is kept as a naive reference to show the Fearless filter's own gain.
- **Tuning needs dates**: if `games.csv` has no date column (or no 2025/2026 games), the year split cannot be formed; the backtest then skips tuning, uses half-life 10 and labels the report as untuned instead of failing. Tuning on 2025 and reporting on 2026 is a genuine out-of-sample test only if the export's dates are reliable.
- **Small 2026 sample**: early-season exports may contain few 2026 games; the report prints the pick count so judges can weigh the result, and `--report-year` lets the user widen it.

# Deferred Work

The following steps are fully designed in the Technical Design tab but are **not to be started in this round**. They stay here so the next round can pick them up unchanged.

### Deferred A: Add recommend.py, next-game bans and count-weighted bans in engine
- Change `engine.key_bans` to score by `weight / remaining pool weight`; add `next_bans` to `engine.forecast` (applied to `next_game` only); add `engine.team_risk(result, games=None)`.
- Implement `recommend.next_pick_costs()` (paired forecasts over the same later games and seed, `runs=300`), `recommend.flex_champions()` and `recommend.ban_impact()` (sides swapped, ban via `next_bans`, `used` untouched; fallback to `key_bans`).
- Add `test_recommend.py` and extend `test_engine.py`.

### Deferred B: Rebuild app sidebar, role-aware pool view and caching
- `st.cache_data` wrappers; sidebar with team selectors, half-life slider (default 10), last-N input, conditional date/patch widgets, series length, role overrides; `Role | Player | Champion (weighted / games)` tables.

### Deferred C: Add live series mode and prescriptive draft panel
- `st.session_state['series']` record form with Record / Undo / Reset; three-column panel (Spend vs save, Flex champions, Bans that hurt most).

### Deferred D: Add charts, backtest expander, dependencies and methodology docs
- Altair heatmap and depletion bar chart; collapsed Backtest expander wrapping `run_backtest`; remaining `requirements.txt` additions (`pandas`, `altair`); README UI workflow section; final browser smoke test.

# Testing

### Validation Approach
Run `pytest` (after adding it to `requirements.txt`) for the pure modules — `test_data_loader.py`, `test_pools.py`, `test_backtest.py` and the existing `test_engine.py`. If `GRID_DATA_DIR` is set in the environment, also run `python backtest.py --k 3` against the real export and quote its output in the final report. No Streamlit/browser verification in this round because `app.py` is not changed.

### Key Scenarios
- `pools.infer_roles`: fixture where each game lists 5 players in Top..Support order gives roles with `method='order'`; a player in slot 3 in 4 of 5 games gets Mid.
- Order disagrees with champions for most players (e.g. slot-1 player only plays Jinx/Kai'Sa): champion-based roles are used.
- Fewer than 5 players per game or unknown champions: `role=None`, labels fall back to `Player N`, app still renders.
- Recency: with `half_life=1`, a champion played only in the oldest of 3 games has `weighted` about 0.25 while `games == 1`; with `last_n=1` only the latest game counts.
- `read_games` returns `{}` when `games.csv` is absent and detects date/patch under any candidate column name.
- `engine.key_bans` ranks a champion with weight 9 above one with weight 1 in the same pool.
- `engine.forecast(next_bans=[X])`: with a one-champion pool `[X]`, risk for `next_game` is 1.0 but risk for `next_game + 1` equals the run without `next_bans` (ban does not persist); `team_risk(result, games=[g])` averages only game `g`.
- `recommend.next_pick_costs`: spending the top champion of a deep pool costs less than spending one of a two-champion pool (assert ordering, not exact values); calling it twice with the same inputs returns identical costs (same seed); every cost is `>= 0` because baseline and candidate share games and seed and the candidate only removes options.
- `recommend.flex_champions`: a champion shared by Mid and Top is recommended for the role with the larger remaining weighted depth.
- `recommend.ban_impact`: banning the only remaining champion of an opponent role yields the largest delta; the `used` list passed in is not mutated and the banned champion is still available to the opponent in later games (verified via `forecast` on `next_game + 1` being unchanged).
- (Deferred) Live series in the browser: record game 1 picks, confirm next game becomes 2, picked champions disappear from options, heatmap and recommendations update, Undo restores.
- `backtest.run_backtest` on a fixture of two series: game 1 of each series is never scored (`picks` counts only games at position >= 2); a champion first played in game 3 is not suggested for game 2 (no leakage); a champion picked in game 1 of the series is in `most_played` top-K but absent from `fearless` top-K for game 2; with `min_history=1` and a player whose only prior game is in an earlier series, that pick is scored (history crosses series), while with `min_history=3` it is counted in `cold_start`.
- `backtest.suggest`: with `half_life=1`, a champion played in the two most recent games outranks one played three times long ago in `fearless_recency` but not in `fearless`.
- `backtest.tune_half_life` on a dated fixture (series in 2025 and 2026): only 2025 games are scored during tuning, the grid value with the best K=3 hit rate is returned, ties resolve to 10; `run_backtest()` then scores only 2026 games, whose history includes the 2025 games (a champion seen only in 2025 is still suggested in 2026).
- `run_backtest(half_life=5)` skips tuning (`tuning == {}`, `chosen_half_life == 5`); with an undated fixture `dated is False`, `chosen_half_life == 10` and all game-2+ picks are reported.
- `delta_vs_fearless` equals `fearless_recency.hit_rate - fearless.hit_rate` for the same K and is `None` for other strategies.
- `backtest.format_report` / `python backtest.py --k 3` against a fake `GRID_DATA_DIR` prints the tuning table, the chosen half-life and the strategy table with the delta column and exits 0 (app expander is deferred).
- Final report: the `pytest` summary line (passed/failed counts) and, when the real export is reachable, the real strategy table are copied into the answer verbatim; a non-positive or near-zero `Delta vs fearless` is reported as "recency weighting did not beat the baseline on this data".

### Edge Cases
- Team with a substitute (6 distinct players across games): duplicate role resolved by vote count, extra player labelled `Player 6`.
- Duplicate roster rows for the same `(series_id, game_id, player)` counted once (existing test).
- `next_game == best_of`: next-pick panel shows a note instead of costs.
- Missing or empty `GRID_DATA_DIR`: existing error message, app stops cleanly.
- Backtest with only single-game series or a `--team` filter matching nothing: report has `picks == 0`, rates print as `n/a`, no division error; tuning with zero scored 2025 picks returns 10.
- Export with dates but no 2026 games: report set is empty, output says "0 picks in 2026" and suggests `--report-year`.
- A game with fewer than five roster rows for a team is still scored for the players present.

### Test Changes
- Add `test_pools.py` (roles, window, decay, `to_engine` labels).
- Add `test_backtest.py` (game ordering, no leakage, Fearless filter, cold-start handling, year-based tune/report split, untuned fallback, delta column, CLI output).
- Extend `test_data_loader.py` (`read_games` detection, `get_team_pools` output unchanged); `test_engine.py` must keep passing unchanged.
- Deferred: `test_recommend.py` and the `test_engine.py` extensions (`key_bans` weighting, `next_bans`, `team_risk`).

# Delivery Steps

### ✓ Step 1: Extend data_loader with games.csv metadata and public row access
`data_loader.py` exposes raw roster rows and optional per-game date/patch/winner metadata without breaking `get_team_pools`.

- Add `read_rosters(data_dir=None)` (public) and the `GameMeta` dataclass.
- Add `read_games(data_dir=None)` that returns `{}` when `meta/games.csv` is missing and otherwise detects date, patch and winner columns from candidate-name lists.
- Keep `get_teams()` / `get_team_pools()` signatures and output identical.
- Extend `test_data_loader.py`: `read_games` with and without the file, column detection under alternative names, existing pool test still passes.

### ✓ Step 2: Create pools.py with role inference and recency weighting
`pools.build_team_pools()` returns role-labelled, recency-weighted `PlayerPool` objects and `to_engine()` converts them to the engine's `(name, weight)` contract.

- Add the `CHAMPION_ROLES` table (about 80 pro champions).
- Implement `team_games()` (chronological `TeamGame` list) and `apply_window()` (last N / since / min patch).
- Implement `infer_roles()`: roster-order votes per game, champion-table validation and fallback, duplicate-role resolution, `role_method` reporting.
- Implement `pools_from_games()` (decay `0.5 ** (age/half_life)`, dedupe by `(series_id, game_id)`, sorting) and `build_team_pools()` on top of it with `role_overrides` support, plus `to_engine()` producing role labels or `Player N` fallback.
- Re-point `data_loader.get_team_pools` to `build_team_pools(half_life=0)` so there is a single counting path.
- Add `test_pools.py` covering order-based roles, champion fallback, incomplete games, decay and window maths, `to_engine` labels.

### ✓ Step 2b: Lineup-based app fixes requested by the user (inserted before the backtest)
`app.py` simulates exactly five players per team (one per role), defaulting to the team's most recent game and editable via selectboxes; pools are role-labelled via `pools.py`, built from recent games only (`window_days` from `games.csv` dates, or `last_n` when there are no dates) with a `min_games` threshold (default 2); "Your team" defaults to Cloud9 Kia.

- `pools.py`: `recent_since()`, `min_games` / `window_days` on `pools_from_games` / `build_team_pools`, `build_team()`, `default_lineup()`, `lineup_to_engine()`.
- `test_pools.py`: min-games filter, date window, latest-game lineup (including substitutes and date-vs-row-order), engine slots per role.
- `requirements.txt`: `pytest` added.

###   Step 3: Add walk-forward backtest module and CLI with year-based half-life tuning
Running `python backtest.py` reports, on 2026 games, how often actual game-2+ picks appear in the top-K suggestions for `fearless_recency` versus the `fearless` baseline (and the `most_played` reference), with the half-life chosen on 2025 games.

- Create `backtest.py` with `all_games()` (chronological `GameRecord` list, date-based when `games.csv` has dates, else series first-seen order then `game_number`), `suggest()` (top-K by weight, optional Fearless filter) and `evaluate()` (single pass with incremental per-team history and per-series `used` set; `score_filter` restricts which games are scored while every game updates history; cold-start picks counted separately).
- Implement `tune_half_life()` over the grid `(3, 5, 10, 20, 0)` on games dated in `tune_year` (2025), picking the best `fearless_recency` K=3 hit rate (ties -> 10), and `run_backtest()` that tunes unless `--half-life` is given, reports on `report_year` (2026), fills `delta_vs_fearless`, and degrades to "untuned, half-life 10, all games" when no dates exist.
- Add `format_report()` (tuning table, chosen half-life, summary, strategy table with delta vs fearless) and an `argparse` `main()` (`--k`, `--half-life`, `--min-history`, `--team`, `--tune-year`, `--report-year`) reading via `data_loader.read_rosters` / `read_games`.
- Add `test_backtest.py` (ordering, no leakage, Fearless filter removes game-1 picks, cold-start vs cross-series history, recency ordering, year split and untuned fallback, delta column, CLI prints table), add `pytest` to `requirements.txt`, and document the backtest method, the baseline choice and the ordering/dating caveats in `README.md`.

###   Step 4: Run the tests and report the results honestly (stop here)
The full `pytest` suite has been run, the backtest has been run on the real export when reachable, and the user has a plain-language explanation of the changes and the backtest outcome. Steps from the Deferred Work tab are **not** started.

- Run `python -m pytest -q` from the project root; if `pytest` is missing, install it from `requirements.txt` first; fix any failures in Steps 1–3 code before reporting.
- If `GRID_DATA_DIR` is set, run `python backtest.py --k 3` and capture the tuning table, chosen half-life, pick counts and strategy table; if it is not set, say so and report only the fixture-based test results.
- Write the final answer in simple language: one short paragraph per file (`data_loader.py`, `pools.py`, `backtest.py`, tests, `README.md`, `requirements.txt`), then "how the backtest works" (walk-forward replay, Fearless filter, 2025 tuning / 2026 reporting, cold-start rule), then the actual numbers.
- State plainly whether `fearless_recency` beat `fearless` (delta in percentage points and the number of picks it is based on); if it did not, or the margin is tiny, say "recency weighting did not beat the plain baseline on this data" and offer likely reasons without changing defaults to make the result look better.
- Do not touch `app.py`, `engine.py` or create `recommend.py` in this round.