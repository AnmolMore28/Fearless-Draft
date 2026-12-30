from data_loader import GameMeta
from engine import ROLES
from pools import (
    PlayerPool,
    apply_window,
    build_team,
    build_team_pools,
    infer_roles,
    lineup_to_engine,
    recent_since,
    team_games,
    to_engine,
)


def roster_row(game_number, player_id, champion, player_name=None, team="Test Team"):
    return {
        "series_id": "series-1",
        "game_id": f"game-{game_number}",
        "game_number": str(game_number),
        "team_name": team,
        "player_id": player_id,
        "player_name": player_name or player_id,
        "character_name": champion,
    }


def test_infers_roles_from_five_player_roster_order():
    rows = [roster_row(1, f"p{index}", f"Unknown {index}") for index in range(1, 6)]

    assignments = infer_roles(team_games(rows, "Test Team"))

    assert [(assignments[f"p{index}"].role, assignments[f"p{index}"].method)
            for index in range(1, 6)] == [
        ("Top", "order"), ("Jungle", "order"), ("Mid", "order"),
        ("Bot", "order"), ("Support", "order"),
    ]


def test_champion_roles_replace_order_when_at_least_half_disagree():
    rows = [
        roster_row(1, "p1", "Jinx"),
        roster_row(1, "p2", "Azir"),
        roster_row(1, "p3", "Vi"),
        roster_row(1, "p4", "Gnar"),
        roster_row(1, "p5", "Nautilus"),
    ]

    assignments = infer_roles(team_games(rows, "Test Team"))

    assert {player_id: assignment.role for player_id, assignment in assignments.items()} == {
        "p1": "Bot", "p2": "Mid", "p3": "Jungle", "p4": "Top", "p5": "Support",
    }
    assert {assignment.method for assignment in assignments.values()} == {"champions"}


def test_incomplete_games_leave_unknown_roles_unassigned():
    games = team_games([roster_row(1, f"p{index}", "Unknown") for index in range(1, 5)], "Test Team")

    assert all(assignment.role is None for assignment in infer_roles(games).values())


def test_decay_counts_distinct_games_and_last_n_window():
    rows = [
        roster_row(1, "p1", "Old"),
        roster_row(1, "p1", "Old"),
        roster_row(2, "p1", "Middle"),
        roster_row(3, "p1", "Recent"),
    ]

    pools = build_team_pools(rows, "Test Team", half_life=1)
    stats = {stat.name: stat for stat in pools[0].champions}

    assert stats["Old"].games == 1
    assert stats["Old"].weighted == 0.25
    assert stats["Old"].last_age == 2
    assert stats["Middle"].weighted == 0.5
    assert stats["Recent"].weighted == 1
    assert [game.game_id for game in apply_window(team_games(rows, "Test Team"), last_n=1)] == ["game-3"]


def test_date_and_patch_windows_filter_games():
    rows = [roster_row(index, "p1", f"Champion {index}") for index in range(1, 4)]
    metadata = {
        "game-1": GameMeta("2025-01-01", "14.1"),
        "game-2": GameMeta("2025-02-01", "14.2"),
        "game-3": GameMeta("2025-03-01", "15.1"),
    }

    games = team_games(rows, "Test Team", metadata)

    assert [game.game_id for game in apply_window(games, since="2025-02-01")] == ["game-2", "game-3"]
    assert [game.game_id for game in apply_window(games, min_patch="14.2")] == ["game-2", "game-3"]


def test_to_engine_uses_role_slots_and_player_fallbacks():
    pools = [
        PlayerPool("p1", "Alpha", "Top", "order", []),
        PlayerPool("p2", "Beta", None, "unassigned", []),
    ]

    slots, labels = to_engine(pools)

    assert slots == {"Top": [], "Player 2": []}
    assert labels == {"Top": "Alpha", "Player 2": "Beta"}


def test_min_games_drops_one_off_champions():
    rows = [
        roster_row(1, "p1", "Staple"),
        roster_row(2, "p1", "Staple"),
        roster_row(3, "p1", "OneOff"),
    ]

    names = [stat.name for stat in build_team_pools(rows, "Test Team", min_games=2)[0].champions]

    assert names == ["Staple"]


def test_window_days_keeps_only_recent_dated_games():
    rows = [roster_row(index, "p1", f"Champion {index}") for index in range(1, 4)]
    metadata = {
        "game-1": GameMeta("2025-01-01T10:00:00Z"),
        "game-2": GameMeta("2025-03-01T10:00:00Z"),
        "game-3": GameMeta("2025-03-10T10:00:00Z"),
    }

    assert recent_since(team_games(rows, "Test Team", metadata), 30) == "2025-02-09"
    pools = build_team_pools(rows, "Test Team", metadata, window_days=30)
    assert [stat.name for stat in pools[0].champions] == ["Champion 2", "Champion 3"]
    # No dates -> the window is ignored instead of emptying the pool.
    assert len(build_team_pools(rows, "Test Team", window_days=30)[0].champions) == 3


def test_default_lineup_uses_latest_game_one_player_per_role():
    starters = ["top", "jg", "mid", "bot", "sup"]
    rows = [roster_row(1, player_id, "Unknown") for player_id in starters]
    rows += [roster_row(2, player_id, "Unknown") for player_id in ["top", "jg", "mid", "sub-bot", "sup"]]

    pools, lineup = build_team(rows, "Test Team")

    assert lineup == {"Top": "top", "Jungle": "jg", "Mid": "mid", "Bot": "sub-bot", "Support": "sup"}
    slots, labels = lineup_to_engine(pools, lineup)
    assert list(slots) == ROLES
    assert labels["Bot"] == "sub-bot"


def test_default_lineup_follows_dates_not_row_order():
    rows = [roster_row(2, f"new{index}", "Unknown") for index in range(1, 6)]
    rows += [roster_row(1, f"old{index}", "Unknown") for index in range(1, 6)]
    metadata = {"game-1": GameMeta("2025-05-01"), "game-2": GameMeta("2025-01-01")}

    _, lineup = build_team(rows, "Test Team", metadata)

    assert set(lineup.values()) == {f"old{index}" for index in range(1, 6)}


def test_lineup_to_engine_fills_missing_roles_with_empty_pools():
    slots, labels = lineup_to_engine([PlayerPool("p1", "Alpha", "Top", "order", [])], {"Top": "p1"})

    assert list(slots) == ROLES
    assert slots["Mid"] == [] and labels["Mid"] == "(nobody)"


def test_manual_role_override_is_reported():
    rows = [roster_row(1, "p1", "Unknown")]

    pools = build_team_pools(rows, "Test Team", role_overrides={"p1": "Mid"})

    assert pools[0].role == "Mid"
    assert pools[0].role_method == "manual"

def test_lineup_never_repeats_a_player_even_with_substitutes():
    def game(number, players):
        return [{"team_name": "Test Team", "series_id": "s", "game_id": str(number),
                 "game_number": str(number), "player_id": name, "player_name": name,
                 "character_name": champion} for name, champion in players]

    rest = [("top", "Gnar"), ("jungle", "Vi"), ("bot", "Jinx"), ("support", "Rell")]
    rows = game(1, rest + [("old_mid", "Azir")]) + game(2, rest + [("new_mid", "Ahri")])
    pools, lineup = build_team(rows, "Test Team")
    assert lineup == {"Top": "top", "Jungle": "jungle", "Mid": "new_mid",
                      "Bot": "bot", "Support": "support"}
    assert {p.player_id: p.role for p in pools}["old_mid"] == "Mid"
