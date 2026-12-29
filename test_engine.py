import random

from engine import ROLES, _pick, forecast, parse_pool


def test_parse_removes_duplicates():
    assert parse_pool("Azir, azir , Vi,") == ["Azir", "Vi"]

def test_empty_pool_is_certain_risk():
    ours = {r: [] for r in ROLES}
    assert forecast(ours, ours, [], 1, runs=10)[1]["Mid"] == 1


def test_champion_game_counts_weight_picks():
    rng = random.Random(5)
    picks = [_pick([("Azir", 9), ("Vi", 1)], rng) for _ in range(500)]
    assert picks.count("Azir") > picks.count("Vi") * 5
