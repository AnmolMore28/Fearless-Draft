"""Walk-forward test of Fearless risk versus remaining usual-pool depth."""
import argparse
import random
from collections import Counter, defaultdict
from dataclasses import dataclass

from analysis_offpool import load_games
from data_loader import read_games, read_rosters
from engine import forecast
from pools import TeamGame, pools_from_games

MIN_PRIOR_PLAYS = 2


@dataclass(frozen=True)
class PickObservation:
    game_id: str
    series_id: str
    off_pool: bool
    tool_risk: float
    remaining_usual: int


@dataclass
class WalkForwardResult:
    observations: list[PickObservation]
    games_seen: int
    complete_games: int
    cold_start_picks: int


def walk_forward(games, *, min_history=10, runs=500):
    """Score current-game picks using only earlier games from the same team."""
    history = defaultdict(list)
    prior_picks = defaultdict(Counter)
    prior_games = Counter()
    series_used = defaultdict(set)
    observations = []
    complete_games = 0
    cold_start_picks = 0

    for game_index, game in enumerate(games):
        teams = game["teams"]
        try:
            game_number = int(game["game_number"])
        except (TypeError, ValueError):
            game_number = 0

        complete = (game_number > 0 and len(teams) == 2
                    and all(len(team["picks"]) == 5 for team in teams.values()))
        if complete:
            complete_games += 1
            team_pools = {
                team_id: pools_from_games(history[team_id], min_games=MIN_PRIOR_PLAYS)
                for team_id in teams
            }
            pools_by_id = {
                team_id: {pool.player_id: pool for pool in pools}
                for team_id, pools in team_pools.items()
            }
            used = set(series_used[game["series_id"]])
            used_keys = {champion.casefold() for champion in used}

            for side_index, (team_id, team) in enumerate(teams.items()):
                opponent_id = next(other_id for other_id in teams if other_id != team_id)

                def engine_pools(target_id):
                    result = {}
                    for player_id in teams[target_id]["picks"]:
                        pool = pools_by_id[target_id].get(player_id)
                        result[player_id] = ([(stat.name, stat.games) for stat in pool.champions]
                                             if pool else [])
                    return result

                ours = engine_pools(team_id)
                theirs = engine_pools(opponent_id)
                risk_by_player = forecast(
                    ours, theirs, used, game_number, best_of=game_number,
                    runs=runs, seed=game_index * 2 + side_index + 1,
                )[game_number]

                for player_id, (_, champion) in team["picks"].items():
                    key = (team_id, player_id)
                    if prior_games[key] < min_history:
                        cold_start_picks += 1
                        continue

                    pool = pools_by_id[team_id].get(player_id)
                    remaining = sum(stat.name.casefold() not in used_keys
                                    for stat in pool.champions) if pool else 0
                    observations.append(PickObservation(
                        game_id=game["game_id"],
                        series_id=game["series_id"],
                        off_pool=prior_picks[key][champion.casefold()] < MIN_PRIOR_PLAYS,
                        tool_risk=risk_by_player.get(player_id, 1.0),
                        remaining_usual=remaining,
                    ))

        for team_id, team in teams.items():
            history[team_id].append(TeamGame(
                series_id=game["series_id"],
                game_id=game["game_id"],
                game_number=str(game["game_number"]),
                date=game.get("date"),
                patch=None,
                players=[(player_id, name, champion)
                         for player_id, (name, champion) in team["picks"].items()],
            ))
            for player_id, (_, champion) in team["picks"].items():
                key = (team_id, player_id)
                prior_picks[key][champion.casefold()] += 1
                prior_games[key] += 1
                series_used[game["series_id"]].add(champion)

    return WalkForwardResult(observations, len(games), complete_games, cold_start_picks)


def _game_concordance(observations, score_name):
    by_game = defaultdict(list)
    for observation in observations:
        by_game[observation.game_id].append(observation)

    result = {}
    for game_id, picks in by_game.items():
        positives = [pick for pick in picks if pick.off_pool]
        negatives = [pick for pick in picks if not pick.off_pool]
        if not positives or not negatives:
            continue
        concordant = 0.0
        for positive in positives:
            positive_score = (positive.tool_risk if score_name == "tool_risk"
                              else -positive.remaining_usual)
            for negative in negatives:
                negative_score = (negative.tool_risk if score_name == "tool_risk"
                                  else -negative.remaining_usual)
                if positive_score > negative_score:
                    concordant += 1
                elif positive_score == negative_score:
                    concordant += 0.5
        result[game_id] = (picks[0].series_id, concordant, len(positives) * len(negatives))
    return result


def ranking_summary(observations, score_name):
    stats = _game_concordance(observations, score_name)
    pairs = sum(pair_count for _, _, pair_count in stats.values())
    concordant = sum(value for _, value, _ in stats.values())
    return {
        "auc": concordant / pairs if pairs else float("nan"),
        "games": len(stats),
        "pairs": pairs,
        "picks": len(observations),
        "off_pool": sum(pick.off_pool for pick in observations),
    }


def bootstrap_delta_ci(observations, *, iterations=500, seed=17):
    """Paired 95% series-cluster bootstrap CI for tool AUC minus count AUC."""
    tool = _game_concordance(observations, "tool_risk")
    count = _game_concordance(observations, "remaining_usual")
    by_series = defaultdict(list)
    for game_id, (series_id, tool_wins, pairs) in tool.items():
        count_wins = count[game_id][1]
        by_series[series_id].append((tool_wins, count_wins, pairs))
    series_ids = list(by_series)
    if not series_ids:
        return None

    rng = random.Random(seed)
    deltas = []
    for _ in range(iterations):
        multiplicity = Counter(rng.choice(series_ids) for _ in series_ids)
        tool_wins = count_wins = pairs = 0.0
        for series_id, repeats in multiplicity.items():
            for tool_value, count_value, pair_count in by_series[series_id]:
                tool_wins += repeats * tool_value
                count_wins += repeats * count_value
                pairs += repeats * pair_count
        if pairs:
            deltas.append((tool_wins - count_wins) / pairs)
    deltas.sort()
    if not deltas:
        return None
    return deltas[int(0.025 * (len(deltas) - 1))], deltas[int(0.975 * (len(deltas) - 1))]


def format_report(result, *, min_history, runs):
    observations = result.observations
    tool = ranking_summary(observations, "tool_risk")
    count = ranking_summary(observations, "remaining_usual")
    interval = bootstrap_delta_ci(observations)
    lines = [
        (f"Walk-forward: {result.games_seen} games; {result.complete_games} complete 5v5 games scored; "
         f"{result.cold_start_picks} cold-start picks excluded (<{min_history} earlier team games)."),
        (f"Off-pool = champion played fewer than {MIN_PRIOR_PLAYS} times previously for that team; "
         f"both methods use only earlier games, with {runs} forecast runs."),
        "",
        "Method | Within-game AUC | Off-pool / eligible picks | Mixed-label games | Pairs",
    ]
    for label, stats in (("Tool forecast risk", tool), ("Remaining usual champions (inverse count)", count)):
        lines.append(
            f"{label} | {stats['auc']:.3f} | {stats['off_pool']} / {stats['picks']} | "
            f"{stats['games']} | {stats['pairs']}"
        )
    if interval:
        delta = tool["auc"] - count["auc"]
        lines.append(f"Paired Delta AUC (tool - count): {delta:+.3f} (95% series-bootstrap CI {interval[0]:+.3f} to {interval[1]:+.3f})")
    else:
        lines.append("Paired Delta AUC: not estimable (no games had both off-pool and in-pool picks).")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-history", type=int, default=10)
    parser.add_argument("--runs", type=int, default=500)
    args = parser.parse_args(argv)

    rows = [row for row in read_rosters()
            if (row.get("participation_status") or "active").strip().casefold() == "active"
            and (row.get("character_name") or "").strip()]
    games, _ = load_games(rows, read_games())
    result = walk_forward(games, min_history=args.min_history, runs=args.runs)
    print(format_report(result, min_history=args.min_history, runs=args.runs))


if __name__ == "__main__":
    main()