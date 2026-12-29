"""Off-pool pick analysis on the local GRID export (read-only, walk-forward).

A pick is "off-pool" when the player had played that champion in fewer than
two earlier games (strictly before the current game, by started_at).

Usage: set GRID_DATA_DIR, then `python analysis_offpool.py [--min-history 10]`.
"""
import argparse
import math
from collections import Counter, OrderedDict, defaultdict

from data_loader import read_games, read_rosters
from engine import ROLES
from pools import infer_roles, team_games

MIN_PRIOR_PLAYS = 2


def wilson(hits, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = hits / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((centre - spread) / denom, (centre + spread) / denom)


def pct(x):
    return "n/a" if x != x else f"{x:.0%}"


def ci(hits, n):
    lo, hi = wilson(hits, n)
    return f"[{pct(lo)}, {pct(hi)}]"


def diff_ci(h1, n1, h0, n0, z=1.96):
    """Normal-approximation CI for p1 - p0 (percentage points)."""
    if n1 == 0 or n0 == 0:
        return None
    p1, p0 = h1 / n1, h0 / n0
    se = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    d = p1 - p0
    return d, d - z * se, d + z * se


def stratified_diff(strata):
    """Size-weighted mean of per-stratum differences; strata = [(h1,n1,h0,n0)]."""
    total_w = 0.0
    d_sum = 0.0
    var_sum = 0.0
    for h1, n1, h0, n0 in strata:
        if n1 == 0 or n0 == 0:
            continue
        w = n1 * n0 / (n1 + n0)
        p1, p0 = h1 / n1, h0 / n0
        d_sum += w * (p1 - p0)
        var_sum += w * w * (p1 * (1 - p1) / max(n1, 1) + p0 * (1 - p0) / max(n0, 1))
        total_w += w
    if total_w == 0:
        return None
    d = d_sum / total_w
    se = math.sqrt(var_sum) / total_w
    return d, d - 1.96 * se, d + 1.96 * se


def load_games(rows, games_meta):
    games = OrderedDict()
    for row in rows:
        champion = (row.get("character_name") or "").strip()
        if not champion:
            continue
        key = row["game_id"]
        game = games.setdefault(key, {
            "series_id": row["series_id"], "game_number": row.get("game_number"),
            "teams": OrderedDict()})
        team = game["teams"].setdefault(row["team_id"], {"name": row["team_name"], "picks": OrderedDict()})
        team["picks"].setdefault(row["player_id"], (row["player_name"], champion))
    out = []
    for game_id, game in games.items():
        meta = games_meta.get(game_id)
        out.append({
            "game_id": game_id, "date": meta.date if meta else None,
            "winner": meta.winner_team_id if meta else None, **game})
    undated = sum(1 for g in out if not g["date"])
    out.sort(key=lambda g: (g["date"] or "9999", g["series_id"], g["game_number"] or ""))
    return out, undated


def career_roles(rows, games_meta):
    roles = {}
    for team_name in OrderedDict.fromkeys(r["team_name"] for r in rows):
        for player_id, assignment in infer_roles(team_games(rows, team_name, games_meta)).items():
            roles.setdefault(player_id, assignment.role)
    return roles


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-history", type=int, default=10,
                        help="player needs this many earlier games to be counted (cold-start otherwise)")
    args = parser.parse_args(argv)

    rows = read_rosters()
    games_meta = read_games()
    games, undated = load_games(rows, games_meta)
    roles = career_roles(rows, games_meta)
    has_winner = any(g["winner"] for g in games)

    print(f"Games: {len(games)} ({undated} without a date), with winner: {sum(1 for g in games if g['winner'])}")
    if not has_winner:
        print("games.csv has NO winner information: win-rate sections are skipped.")

    prior = defaultdict(Counter)
    prior_games = Counter()
    by_number = defaultdict(lambda: {"picks": 0, "off": 0, "cold": 0})
    by_role = defaultdict(lambda: {"picks": 0, "off": 0})
    win_team = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # gn -> flag -> [wins, n]
    win_role = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))  # role -> gn -> flag
    unknown_role = 0
    skipped_no_winner = 0

    for game in games:
        gn = str(game["game_number"] or "?")
        updates = []
        team_flags = {}
        role_flags = {}
        for team_id, team in game["teams"].items():
            flagged = False
            for player_id, (_, champion) in team["picks"].items():
                updates.append((player_id, champion))
                if prior_games[player_id] < args.min_history:
                    by_number[gn]["cold"] += 1
                    continue
                off = prior[player_id][champion] < MIN_PRIOR_PLAYS
                by_number[gn]["picks"] += 1
                by_number[gn]["off"] += off
                role = roles.get(player_id) or "Unknown"
                if role == "Unknown":
                    unknown_role += 1
                by_role[role]["picks"] += 1
                by_role[role]["off"] += off
                role_flags[(team_id, role)] = role_flags.get((team_id, role), False) or off
                flagged = flagged or off
            team_flags[team_id] = flagged
        if has_winner and game["winner"] in game["teams"] and len(game["teams"]) == 2:
            for team_id in game["teams"]:
                won = team_id == game["winner"]
                eligible = any(prior_games[p] >= args.min_history for p in game["teams"][team_id]["picks"])
                if not eligible:
                    continue
                cell = win_team[gn][team_flags[team_id]]
                cell[0] += won
                cell[1] += 1
                for (tid, role), off in role_flags.items():
                    if tid == team_id:
                        cell = win_role[role][gn][off]
                        cell[0] += won
                        cell[1] += 1
        elif has_winner:
            skipped_no_winner += 1
        for player_id, champion in updates:
            prior[player_id][champion] += 1
            prior_games[player_id] += 1

    print(f"\nRule: off-pool = champion played < {MIN_PRIOR_PLAYS} times by that player in earlier games;"
          f" players with < {args.min_history} earlier games are cold-start and excluded.")
    print(f"Roles are career labels from the champion-role table (picks with unknown role: {unknown_role}).")

    print("\n== Off-pool pick rate by game number ==")
    print(f"{'Game':>4} {'picks':>6} {'off-pool':>8} {'rate':>6} {'95% CI':>14} {'cold-start':>10}")
    for gn in sorted(by_number, key=lambda g: (len(g), g)):
        c = by_number[gn]
        rate = c["off"] / c["picks"] if c["picks"] else float("nan")
        print(f"{gn:>4} {c['picks']:>6} {c['off']:>8} {pct(rate):>6} {ci(c['off'], c['picks']):>14} {c['cold']:>10}")
    tot_p = sum(c["picks"] for c in by_number.values())
    tot_o = sum(c["off"] for c in by_number.values())
    print(f"{'all':>4} {tot_p:>6} {tot_o:>8} {pct(tot_o / tot_p if tot_p else float('nan')):>6} {ci(tot_o, tot_p):>14}")

    print("\n== Off-pool pick rate by role (all game numbers) ==")
    for role in ROLES + ["Unknown"]:
        c = by_role.get(role)
        if not c:
            continue
        print(f"{role:>8} {c['picks']:>6} {c['off']:>6} {pct(c['off'] / c['picks']):>6} {ci(c['off'], c['picks'])}")

    if not has_winner:
        return
    print(f"\n== Team win rate, team had >= 1 off-pool pick vs none (same game number) == (games skipped, no usable winner: {skipped_no_winner})")
    print(f"{'Game':>4} {'with: W/N':>12} {'win%':>6} {'95% CI':>14} {'without: W/N':>14} {'win%':>6} {'95% CI':>14} {'diff pp [95% CI]':>22}")
    strata = []
    for gn in sorted(win_team, key=lambda g: (len(g), g)):
        w1, n1 = win_team[gn][True]
        w0, n0 = win_team[gn][False]
        strata.append((w1, n1, w0, n0))
        d = diff_ci(w1, n1, w0, n0)
        dtxt = f"{d[0]*100:+.1f} [{d[1]*100:+.1f}, {d[2]*100:+.1f}]" if d else "n/a"
        print(f"{gn:>4} {f'{w1}/{n1}':>12} {pct(w1 / n1 if n1 else float('nan')):>6} {ci(w1, n1):>14}"
              f" {f'{w0}/{n0}':>14} {pct(w0 / n0 if n0 else float('nan')):>6} {ci(w0, n0):>14} {dtxt:>22}")
    s = stratified_diff(strata)
    if s:
        print(f"Stratified (by game number) difference with - without: {s[0]*100:+.1f} pp [{s[1]*100:+.1f}, {s[2]*100:+.1f}]")

    print("\n== Team win rate by role of the off-pool player (stratified by game number) ==")
    print(f"{'Role':>8} {'with: W/N':>12} {'win%':>6} {'without: W/N':>14} {'win%':>6} {'stratified diff pp [95% CI]':>30}")
    for role in ROLES + ["Unknown"]:
        if role not in win_role:
            continue
        strata = []
        W1 = N1 = W0 = N0 = 0
        for gn, cells in win_role[role].items():
            w1, n1 = cells[True]
            w0, n0 = cells[False]
            strata.append((w1, n1, w0, n0))
            W1 += w1; N1 += n1; W0 += w0; N0 += n0
        s = stratified_diff(strata)
        stxt = f"{s[0]*100:+.1f} [{s[1]*100:+.1f}, {s[2]*100:+.1f}]" if s else "n/a"
        print(f"{role:>8} {f'{W1}/{N1}':>12} {pct(W1 / N1 if N1 else float('nan')):>6}"
              f" {f'{W0}/{N0}':>14} {pct(W0 / N0 if N0 else float('nan')):>6} {stxt:>30}")
        print("         per game number:" + "; ".join(
            f" G{gn}: {cells[True][0]}/{cells[True][1]} vs {cells[False][0]}/{cells[False][1]}"
            for gn, cells in sorted(win_role[role].items(), key=lambda kv: (len(kv[0]), kv[0]))))


if __name__ == "__main__":
    main()
