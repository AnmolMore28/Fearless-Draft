import csv

from data_loader import GameMeta, get_team_pools, get_teams, read_games, read_rosters


def test_loads_ordered_team_pools_with_game_counts(tmp_path, monkeypatch):
    meta = tmp_path / "meta"
    meta.mkdir()
    columns = [
        "series_id", "game_id", "game_number", "team_id", "team_name", "side",
        "player_id", "player_name", "character_name", "participation_status",
    ]
    rows = [
        ["series-1", "game-1", "1", "c9", "Cloud9 Kia", "blue", "p1", "Player One", "Ahri", "played"],
        ["series-1", "game-1", "1", "c9", "Cloud9 Kia", "blue", "p2", "Player Two", "Gnar", "played"],
        ["series-1", "game-2", "2", "c9", "Cloud9 Kia", "blue", "p1", "Player One", "Vi", "played"],
        ["series-1", "game-3", "3", "c9", "Cloud9 Kia", "blue", "p1", "Player One", "Ahri", "played"],
        ["series-1", "game-3", "3", "c9", "Cloud9 Kia", "blue", "p1", "Player One", "Ahri", "played"],
        ["series-1", "game-1", "1", "tl", "Team Liquid", "red", "p3", "Player Three", "Jinx", "played"],
    ]
    with (meta / "rosters.csv").open("w", newline="", encoding="utf-8") as roster_file:
        writer = csv.writer(roster_file)
        writer.writerow(columns)
        writer.writerows(rows)

    monkeypatch.setenv("GRID_DATA_DIR", str(tmp_path))

    assert len(read_rosters()) == len(rows)
    assert get_teams() == ["Cloud9 Kia", "Team Liquid"]
    assert get_team_pools("Cloud9 Kia") == [
        {
            "player_id": "p1",
            "player_name": "Player One",
            "champions": [("Ahri", 2), ("Vi", 1)],
        },
        {
            "player_id": "p2",
            "player_name": "Player Two",
            "champions": [("Gnar", 1)],
        },
    ]


def test_read_games_returns_empty_when_file_is_missing(tmp_path):
    assert read_games(tmp_path) == {}


def test_read_games_detects_alternative_metadata_columns(tmp_path):
    meta = tmp_path / "meta"
    meta.mkdir()
    with (meta / "games.csv").open("w", newline="", encoding="utf-8") as games_file:
        writer = csv.writer(games_file)
        writer.writerow(["id", "start_date", "patch_version", "winning_team_id"])
        writer.writerow(["game-1", "2025-03-01T12:00:00Z", "15.4", "team-1"])

    assert read_games(tmp_path) == {
        "game-1": GameMeta(
            date="2025-03-01T12:00:00Z",
            patch="15.4",
            winner_team_id="team-1",
        ),
    }

def test_valorant_rows_are_ignored(tmp_path):
    from data_loader import get_teams

    meta = tmp_path / "meta"
    meta.mkdir()
    (meta / "rosters.csv").write_text("title,team_name\nlol,League Team\nval,Valorant Team\n", encoding="utf-8")
    assert get_teams(tmp_path) == ["League Team"]
