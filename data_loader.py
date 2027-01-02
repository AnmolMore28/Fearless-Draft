"""Load team champion pools from a local GRID export."""
import csv
import os
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GameMeta:
    date: str | None = None
    patch: str | None = None
    winner_team_id: str | None = None


def _rosters_path(data_dir=None):
    data_dir = data_dir or os.environ.get("GRID_DATA_DIR")
    if not data_dir:
        raise ValueError("Set GRID_DATA_DIR to the local GRID data folder.")
    return Path(data_dir) / "meta" / "rosters.csv"


def _is_lol(row):
    """The GRID export mixes VALORANT and League rows; keep League only."""
    return (row.get("title") or "lol").strip().casefold() == "lol"


def _read_rosters(data_dir=None):
    path = _rosters_path(data_dir)
    with path.open(newline="", encoding="utf-8-sig") as roster_file:
        return [row for row in csv.DictReader(roster_file) if _is_lol(row)]


def read_rosters(data_dir=None):
    """Return the raw roster rows from the local GRID export."""
    return _read_rosters(data_dir)


def read_games(data_dir=None):
    """Return optional date, patch and winner metadata keyed by game ID."""
    root = data_dir or os.environ.get("GRID_DATA_DIR")
    if not root:
        return {}

    path = Path(root) / "meta" / "games.csv"
    if not path.is_file():
        return {}

    date_columns = ("start_time", "started_at", "start_date", "date", "game_start", "scheduled_at")
    patch_columns = ("patch", "patch_version", "game_version", "version")
    winner_columns = ("winner_team_id", "winning_team_id", "winner_id")
    result = {}
    with path.open(newline="", encoding="utf-8-sig") as games_file:
        reader = csv.DictReader(games_file)
        columns = {name.casefold(): name for name in (reader.fieldnames or [])}
        game_id_column = columns.get("game_id") or columns.get("id")
        if not game_id_column:
            return {}

        date_column = next((columns[name] for name in date_columns if name in columns), None)
        patch_column = next((columns[name] for name in patch_columns if name in columns), None)
        winner_column = next((columns[name] for name in winner_columns if name in columns), None)
        def value(row, column):
            return ((row.get(column) or "").strip() or None) if column else None

        for row in reader:
            game_id = (row.get(game_id_column) or "").strip()
            if not game_id or not _is_lol(row):
                continue

            result[game_id] = GameMeta(
                date=value(row, date_column),
                patch=value(row, patch_column),
                winner_team_id=value(row, winner_column),
            )
    return result


def get_teams(data_dir=None):
    """Return team names in the order they first appear in rosters.csv."""
    teams = OrderedDict()
    for row in _read_rosters(data_dir):
        team_name = (row.get("team_name") or "").strip()
        if team_name:
            teams.setdefault(team_name, None)
    return list(teams)


def get_team_pools(team_name, data_dir=None):
    """Return ordered players and their champions, sorted by games played."""
    from pools import build_team_pools

    pools = build_team_pools(_read_rosters(data_dir), team_name, half_life=0)
    return [{
        "player_id": player.player_id,
        "player_name": player.player_name,
        "champions": [(champion.name, champion.games) for champion in player.champions],
    } for player in pools]