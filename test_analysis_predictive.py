from analysis_predictive import PickObservation, ranking_summary, walk_forward


def test_within_game_auc_compares_off_pool_ranking_not_match_base_rates():
    observations = [
        PickObservation("g1", "s1", True, 0.9, 0),
        PickObservation("g1", "s1", True, 0.7, 1),
        PickObservation("g1", "s1", False, 0.3, 3),
        PickObservation("g1", "s1", False, 0.1, 4),
    ]

    assert ranking_summary(observations, "tool_risk")["auc"] == 1
    assert ranking_summary(observations, "remaining_usual")["auc"] == 1


def _game(number, champion_prefix):
    teams = {}
    for team_id in ("red", "blue"):
        teams[team_id] = {
            "name": team_id,
            "picks": {
                f"{team_id}-{player}": (f"Player {player}", f"{champion_prefix}-{team_id}-{player}")
                for player in range(5)
            },
        }
    return {
        "game_id": f"g{number}",
        "series_id": "s1",
        "game_number": str(number),
        "date": f"2025-01-0{number}",
        "teams": teams,
    }


def test_walk_forward_does_not_use_future_champions():
    games = [_game(1, "old"), _game(2, "new"), _game(3, "new")]

    with_future = walk_forward(games, min_history=1, runs=2)
    without_future = walk_forward(games[:2], min_history=1, runs=2)
    current_with = [pick for pick in with_future.observations if pick.game_id == "g2"]
    current_without = [pick for pick in without_future.observations if pick.game_id == "g2"]

    assert len(current_with) == len(current_without) == 10
    assert [(pick.tool_risk, pick.remaining_usual, pick.off_pool) for pick in current_with] == [
        (pick.tool_risk, pick.remaining_usual, pick.off_pool) for pick in current_without
    ]
    assert all(pick.tool_risk == 1 and pick.remaining_usual == 0 and pick.off_pool
               for pick in current_with)