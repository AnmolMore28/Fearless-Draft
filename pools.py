"""Role inference and recency-weighted champion pools for GRID rosters."""
import re
from collections import Counter, OrderedDict, defaultdict
from itertools import permutations
from dataclasses import dataclass, field
from datetime import date as date_type, datetime, timedelta

from engine import ROLES


CHAMPION_ROLES = {
    "Aatrox": "Top", "Ahri": "Mid", "Akali": "Mid", "Alistar": "Support",
    "Amumu": "Jungle", "Annie": "Mid", "Aphelios": "Bot", "Ashe": "Bot",
    "Aurelion Sol": "Mid", "Azir": "Mid", "Bard": "Support", "Bel'Veth": "Jungle",
    "Blitzcrank": "Support", "Brand": "Support", "Braum": "Support", "Camille": "Top",
    "Cassiopeia": "Mid", "Cho'Gath": "Top", "Corki": "Mid", "Darius": "Top",
    "Diana": "Jungle", "Dr. Mundo": "Top", "Draven": "Bot", "Ekko": "Mid",
    "Elise": "Jungle", "Evelynn": "Jungle", "Ezreal": "Bot", "Fiora": "Top",
    "Fizz": "Mid", "Galio": "Mid", "Gangplank": "Top", "Garen": "Top",
    "Gnar": "Top", "Gragas": "Jungle", "Graves": "Jungle", "Gwen": "Top",
    "Hecarim": "Jungle", "Heimerdinger": "Mid", "Illaoi": "Top", "Irelia": "Top",
    "Ivern": "Jungle", "Janna": "Support", "Jarvan IV": "Jungle", "Jax": "Top",
    "Jayce": "Top", "Jhin": "Bot", "Jinx": "Bot", "Kai'Sa": "Bot",
    "Kalista": "Bot", "Karma": "Support", "Karthus": "Jungle", "Kassadin": "Mid",
    "Katarina": "Mid", "Kayle": "Top", "Kayn": "Jungle", "Kennen": "Top",
    "Kha'Zix": "Jungle", "Kindred": "Jungle", "Kled": "Top", "Kog'Maw": "Bot",
    "LeBlanc": "Mid", "Lee Sin": "Jungle", "Leona": "Support", "Lillia": "Jungle",
    "Lissandra": "Mid", "Lucian": "Bot", "Lulu": "Support", "Lux": "Mid",
    "Malphite": "Top", "Maokai": "Jungle", "Master Yi": "Jungle", "Milio": "Support",
    "Miss Fortune": "Bot", "Mordekaiser": "Top", "Morgana": "Support", "Nami": "Support",
    "Nasus": "Top", "Nautilus": "Support", "Neeko": "Mid", "Nidalee": "Jungle",
    "Nilah": "Bot", "Nocturne": "Jungle", "Olaf": "Top", "Orianna": "Mid",
    "Ornn": "Top", "Pantheon": "Top", "Poppy": "Top", "Pyke": "Support",
    "Qiyana": "Mid", "Quinn": "Top", "Rakan": "Support", "Rell": "Support",
    "Renata Glasc": "Support", "Renekton": "Top", "Rengar": "Jungle", "Riven": "Top",
    "Rumble": "Top", "Ryze": "Mid", "Samira": "Bot", "Sejuani": "Jungle",
    "Senna": "Bot", "Seraphine": "Bot", "Sett": "Top", "Shen": "Top",
    "Shyvana": "Jungle", "Singed": "Top", "Sion": "Top", "Sivir": "Bot",
    "Skarner": "Jungle", "Smolder": "Bot", "Sona": "Support", "Soraka": "Support",
    "Swain": "Mid", "Sylas": "Mid", "Syndra": "Mid", "Tahm Kench": "Support",
    "Taliyah": "Mid", "Talon": "Mid", "Taric": "Support", "Teemo": "Top",
    "Thresh": "Support", "Tristana": "Bot", "Trundle": "Top", "Tryndamere": "Top",
    "Twisted Fate": "Mid", "Twitch": "Bot", "Udyr": "Jungle", "Urgot": "Top",
    "Varus": "Bot", "Vayne": "Bot", "Veigar": "Mid", "Vel'Koz": "Mid",
    "Vex": "Mid", "Vi": "Jungle", "Viego": "Jungle", "Viktor": "Mid",
    "Vladimir": "Mid", "Volibear": "Jungle", "Warwick": "Jungle", "Wukong": "Jungle",
    "Xayah": "Bot", "Xerath": "Mid", "Xin Zhao": "Jungle", "Yasuo": "Mid",
    "Yone": "Mid", "Yorick": "Top", "Yuumi": "Support", "Zac": "Jungle",
    "Zed": "Mid", "Zeri": "Bot", "Ziggs": "Bot", "Zilean": "Support",
    "Zoe": "Mid", "Zyra": "Support",
}
_CHAMPION_ROLE_LOOKUP = {name.casefold(): role for name, role in CHAMPION_ROLES.items()}


@dataclass(frozen=True)
class TeamGame:
    series_id: str
    game_id: str
    game_number: str
    date: str | None
    patch: str | None
    players: list[tuple[str, str, str]]


@dataclass(frozen=True)
class RoleAssignment:
    role: str | None
    method: str


@dataclass
class ChampionStat:
    name: str
    games: int
    weighted: float
    last_age: int


@dataclass
class PlayerPool:
    player_id: str
    player_name: str
    role: str | None
    role_method: str
    champions: list[ChampionStat] = field(default_factory=list)


def _meta_value(meta, *names):
    if meta is None:
        return None
    for name in names:
        value = getattr(meta, name, None)
        if value is None and isinstance(meta, dict):
            value = meta.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return None


def _game_number_key(number, fallback):
    try:
        return 0, int(number)
    except (TypeError, ValueError):
        return 1, str(number or ""), fallback


def team_games(rows, team_name, games_meta=None):
    """Group a team's roster rows into chronologically ordered games."""
    requested_team = str(team_name).strip().casefold()
    grouped = OrderedDict()
    series_order = {}

    for row_index, row in enumerate(rows):
        if (row.get("team_name") or "").strip().casefold() != requested_team:
            continue
        series_id = (row.get("series_id") or "").strip()
        game_number = (row.get("game_number") or "").strip()
        game_id = (row.get("game_id") or "").strip() or game_number
        if not game_id:
            continue
        key = series_id, game_id
        if series_id not in series_order:
            series_order[series_id] = len(series_order)
        game = grouped.setdefault(key, {
            "series_id": series_id,
            "game_id": game_id,
            "game_number": game_number,
            "first_seen": row_index,
            "players": OrderedDict(),
        })

        player_name = (row.get("player_name") or "").strip()
        player_id = (row.get("player_id") or "").strip() or player_name
        if not player_id:
            continue
        champion = (row.get("character_name") or "").strip()
        player = game["players"].setdefault(player_id, [player_name or player_id, champion])
        if not player[1] and champion:
            player[1] = champion

    records = []
    for key, game in grouped.items():
        meta = (games_meta or {}).get(game["game_id"])
        records.append((key, game, _meta_value(meta, "date", "start_time", "started_at", "start_date"),
                        _meta_value(meta, "patch", "patch_version", "game_version", "version")))

    has_dates = any(date for _, _, date, _ in records)
    if has_dates:
        records.sort(key=lambda item: (item[2] or "9999-12-31", item[1]["first_seen"]))
    else:
        records.sort(key=lambda item: (
            series_order[item[1]["series_id"]],
            _game_number_key(item[1]["game_number"], item[1]["first_seen"]),
            item[1]["first_seen"],
        ))

    return [
        TeamGame(
            series_id=game["series_id"],
            game_id=game["game_id"],
            game_number=game["game_number"],
            date=date,
            patch=patch,
            players=[(player_id, values[0], values[1]) for player_id, values in game["players"].items()],
        )
        for _, game, date, patch in records
    ]


def _patch_key(value):
    return tuple((0, int(part)) if part.isdigit() else (1, part.casefold())
                 for part in re.findall(r"\d+|[A-Za-z]+", str(value or "")))


def apply_window(games, last_n=0, since=None, min_patch=None):
    """Apply optional date, patch and trailing-game filters."""
    result = list(games)
    if since:
        since_value = since.isoformat() if hasattr(since, "isoformat") else str(since)
        result = [game for game in result if game.date and game.date >= since_value]
    if min_patch:
        minimum = _patch_key(min_patch)
        result = [game for game in result if game.patch and _patch_key(game.patch) >= minimum]
    if last_n and last_n > 0:
        result = result[-last_n:]
    return result


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except ValueError:
        match = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value))
        return date_type(*map(int, match.groups())) if match else None


def recent_since(games, days):
    """Return the cut-off date keeping the last `days` days before the latest dated game."""
    if not days or days <= 0:
        return None
    latest = max((_parse_date(game.date) for game in games if game.date), default=None)
    if latest is None:
        return None
    return (latest - timedelta(days=days - 1)).isoformat()


def _majority_role(votes):
    if not votes:
        return None
    return min(votes, key=lambda role: (-votes[role], ROLES.index(role)))


def infer_roles(games):
    """Infer unique player roles from roster slots, validating against champions."""
    player_order = OrderedDict()
    order_votes = defaultdict(Counter)
    champion_votes = defaultdict(Counter)
    for game in games:
        players = list(OrderedDict((player_id, (player_name, champion))
                                   for player_id, player_name, champion in game.players).items())
        for player_id, (player_name, champion) in players:
            player_order.setdefault(player_id, player_name)
            champion_role = _CHAMPION_ROLE_LOOKUP.get(champion.casefold()) if champion else None
            if champion_role:
                champion_votes[player_id][champion_role] += 1
        if len(players) == len(ROLES):
            for slot, (player_id, _) in enumerate(players):
                order_votes[player_id][ROLES[slot]] += 1

    comparable = [player_id for player_id in player_order
                  if order_votes[player_id] and champion_votes[player_id]]
    disagreements = sum(
        _majority_role(order_votes[player_id]) != _majority_role(champion_votes[player_id])
        for player_id in comparable
    )
    use_champions = bool(comparable) and disagreements * 2 >= len(comparable)

    preferences = {}
    methods = {}
    for player_id in player_order:
        if use_champions and champion_votes[player_id]:
            votes, method = champion_votes[player_id], "champions"
        elif order_votes[player_id]:
            votes, method = order_votes[player_id], "order"
        elif champion_votes[player_id]:
            votes, method = champion_votes[player_id], "champions"
        else:
            votes, method = Counter(), "unassigned"
        preferences[player_id] = sorted(votes, key=lambda role: (-votes[role], ROLES.index(role)))
        methods[player_id] = method

    candidates = []
    for player_index, player_id in enumerate(player_order):
        votes = champion_votes[player_id] if methods[player_id] == "champions" else order_votes[player_id]
        for role in preferences[player_id]:
            candidates.append((-votes[role], ROLES.index(role), player_index, player_id, role))
    candidates.sort()

    assigned = {}
    used_roles = set()
    for _, _, _, player_id, role in candidates:
        if player_id not in assigned and role not in used_roles:
            assigned[player_id] = RoleAssignment(role, methods[player_id])
            used_roles.add(role)
    for player_id in player_order:
        assigned.setdefault(player_id, RoleAssignment(None, "unassigned"))
    return assigned


def pools_from_games(games, half_life=0, role_assignments=None, min_games=1):
    """Count each player's champions once per distinct team game.

    Champions played in fewer than `min_games` distinct games are dropped.
    """
    if half_life < 0:
        raise ValueError("half_life must be zero or a positive number")

    unique_games = []
    seen_games = set()
    for game in games:
        key = game.series_id, game.game_id
        if key not in seen_games:
            unique_games.append(game)
            seen_games.add(key)

    accumulated = OrderedDict()
    game_count = len(unique_games)
    for game_index, game in enumerate(unique_games):
        age = game_count - game_index - 1
        weight = 1.0 if half_life == 0 else 0.5 ** (age / half_life)
        players_seen = set()
        for player_id, player_name, champion in game.players:
            if player_id in players_seen:
                continue
            players_seen.add(player_id)
            player = accumulated.setdefault(player_id, {
                "player_name": player_name,
                "champions": OrderedDict(),
            })
            if player_name:
                player["player_name"] = player_name
            champion_key = champion.casefold() if champion else ""
            if not champion_key:
                continue
            stat = player["champions"].setdefault(champion_key, {
                "name": champion,
                "games": 0,
                "weighted": 0.0,
                "last_age": age,
            })
            stat["games"] += 1
            stat["weighted"] += weight
            stat["last_age"] = min(stat["last_age"], age)

    result = []
    role_assignments = role_assignments or {}
    for player_id, player in accumulated.items():
        assignment = role_assignments.get(player_id, RoleAssignment(None, "unassigned"))
        champions = [ChampionStat(**stat) for stat in player["champions"].values()
                     if stat["games"] >= max(1, min_games)]
        champions.sort(key=lambda stat: (-stat.weighted, -stat.games))
        result.append(PlayerPool(
            player_id=player_id,
            player_name=player["player_name"],
            role=assignment.role,
            role_method=assignment.method,
            champions=champions,
        ))
    return result


def _windowed_games_and_roles(rows, team_name, games_meta, last_n, since, min_patch,
                              role_overrides, window_days):
    games = team_games(rows, team_name, games_meta)
    if window_days and since is None:
        since = recent_since(games, window_days)
    games = apply_window(games, last_n, since, min_patch)
    assignments = infer_roles(games)
    for player_id, role in (role_overrides or {}).items():
        if role in ROLES and player_id in assignments:
            assignments[player_id] = RoleAssignment(role, "manual")
    return games, assignments


def build_team_pools(rows, team_name, games_meta=None, *, half_life=0, last_n=0,
                     since=None, min_patch=None, role_overrides=None, min_games=1,
                     window_days=0):
    """Build role-labelled pools using a date/patch window and decay weights."""
    games, assignments = _windowed_games_and_roles(
        rows, team_name, games_meta, last_n, since, min_patch, role_overrides, window_days)
    return pools_from_games(games, half_life, assignments, min_games)


def player_role_votes(games):
    """Count, per player, the usual role of every champion they played."""
    votes = defaultdict(Counter)
    for game in games:
        for player_id, _, champion in game.players:
            role = _CHAMPION_ROLE_LOOKUP.get(champion.casefold()) if champion else None
            if role:
                votes[player_id][role] += 1
    return votes


def latest_lineup(games, votes):
    """Give the players of the most recent game one role each, best fit overall.

    Every possible player-to-role arrangement is scored by the share of each
    player's games on that role's champions, so nobody can appear twice.
    """
    if not games:
        return {}
    latest = list(OrderedDict.fromkeys(player_id for player_id, _, _ in games[-1].players))[:len(ROLES)]
    players = latest + [None] * (len(ROLES) - len(latest))

    def fit(arrangement):
        return sum(votes[player][role] / sum(votes[player].values())
                   for role, player in zip(ROLES, arrangement) if player and votes.get(player))

    best = max(permutations(players), key=fit)
    return {role: player for role, player in zip(ROLES, best) if player}


def build_team(rows, team_name, games_meta=None, *, half_life=0, last_n=0,
               since=None, min_patch=None, role_overrides=None, min_games=1,
               window_days=0):
    """Return (pools, default lineup) for a team, both from the same game window."""
    games, assignments = _windowed_games_and_roles(
        rows, team_name, games_meta, last_n, since, min_patch, role_overrides, window_days)
    votes = player_role_votes(games)
    lineup = latest_lineup(games, votes)
    lineup_roles = {player_id: role for role, player_id in lineup.items()}
    pools = pools_from_games(games, half_life, assignments, min_games)
    for player in pools:
        # Substitutes may share a role, so each player keeps their own usual one.
        if player.role_method != "manual":
            player.role = lineup_roles.get(player.player_id) or _majority_role(votes.get(player.player_id))
            player.role_method = "champions" if player.role else "unassigned"
    return pools, lineup


def lineup_to_engine(team_pools, lineup):
    """Engine slots for exactly the chosen {role: player_id} lineup, one per role."""
    by_id = {player.player_id: player for player in team_pools}
    slots = {}
    labels = {}
    for role in ROLES:
        player = by_id.get(lineup.get(role))
        slots[role] = [(champion.name, champion.weighted) for champion in player.champions] if player else []
        labels[role] = player.player_name if player else "(nobody)"
    return slots, labels


def to_engine(team_pools):
    """Convert player pools to the engine's slot -> (champion, weight) shape."""
    slots = {}
    labels = {}
    for index, player in enumerate(team_pools, start=1):
        slot = player.role if player.role and player.role not in slots else f"Player {index}"
        slots[slot] = [(champion.name, champion.weighted) for champion in player.champions]
        labels[slot] = player.player_name
    return slots, labels