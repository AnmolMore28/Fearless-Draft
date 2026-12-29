import streamlit as st

from data_loader import get_teams, read_games, read_rosters
from engine import ROLES, forecast, key_bans, remaining
from pools import build_team, lineup_to_engine

DEFAULT_TEAM = "Cloud9 Kia"

st.set_page_config(page_title="Fearless Stress Test", layout="wide")
st.title("Fearless Stress Test")
st.write("See which of your players runs out of champions before the series ends.")


@st.cache_data(show_spinner="Loading GRID rosters...")
def load_rows():
    return read_rosters()


@st.cache_data
def load_games():
    return read_games()


try:
    rows = load_rows()
    games_meta = load_games()
    team_names = get_teams()
except (OSError, ValueError) as error:
    st.error(f"Unable to load GRID rosters: {error}")
    st.stop()

if not team_names:
    st.error("No teams were found in GRID_DATA_DIR/meta/rosters.csv.")
    st.stop()

has_dates = any(meta.date for meta in games_meta.values())

with st.sidebar:
    st.header("Pool settings")
    if has_dates:
        window_days = st.number_input("Only count games from the last N days (0 = all)", 0, 1000, 120, step=30)
        last_n = 0
    else:
        st.caption("games.csv has no dates; using game order instead.")
        window_days = 0
        last_n = st.number_input("Only count the last N games (0 = all)", 0, 500, 30, step=5)
    min_games = st.number_input("Minimum games for a champion to count", 1, 20, 2)


def default_team_index(label, team_names):
    if label == "Your team" and DEFAULT_TEAM in team_names:
        return team_names.index(DEFAULT_TEAM)
    return min(1 if label == "Opponent" else 0, len(team_names) - 1)


team_columns = st.columns(2)
selected_teams = []
for column, label in zip(team_columns, ("Your team", "Opponent")):
    with column:
        selected_teams.append(st.selectbox(
            label,
            team_names,
            index=default_team_index(label, team_names),
            key=f"{label}-team",
        ))


def team_lineup(column, team_name, key):
    """Show role-labelled pools and let the user pick exactly one player per role."""
    pools, default = build_team(rows, team_name, games_meta,
                                window_days=window_days, last_n=last_n, min_games=min_games)
    if not pools:
        return None, None, None
    by_id = {player.player_id: player for player in pools}
    player_ids = list(by_id)

    def player_label(player_id):
        player = by_id[player_id]
        role = player.role or "role unknown"
        return f"{player.player_name} ({role}, {len(player.champions)} champions)"

    lineup = {}
    with column:
        st.subheader(f"{team_name} lineup")
        for role in ROLES:
            chosen = default.get(role, player_ids[0])
            lineup[role] = st.selectbox(
                role, player_ids,
                index=player_ids.index(chosen) if chosen in player_ids else 0,
                format_func=player_label,
                key=f"{key}-{role}-{team_name}",
            )
        methods = sorted({player.role_method for player in pools})
        st.caption(f"Defaults are the players from the team's most recent game. Roles inferred by: {', '.join(methods)}.")

        st.subheader(f"{team_name} champion pools")
        for role in ROLES:
            player = by_id[lineup[role]]
            st.markdown(f"**{role} - {player.player_name}**")
            st.write(", ".join(f"{stat.name} ({stat.games})" for stat in player.champions)
                     or "No champion meets the minimum games in this window.")
    slots, labels = lineup_to_engine(pools, lineup)
    return pools, slots, labels


our_pools, ours, our_labels = team_lineup(team_columns[0], selected_teams[0], "ours")
their_pools, theirs, their_labels = team_lineup(team_columns[1], selected_teams[1], "theirs")
if not our_pools or not their_pools:
    st.error("The selected team has no games inside the chosen window.")
    st.stop()

st.caption("Roles come from roster order in each game, checked against a champion-role table.")

st.subheader("Series so far")
best_of = st.radio("Series length", [3, 5], index=1, horizontal=True, format_func=lambda n: f"Best of {n}")
everyone = sorted({champion for team in (ours, theirs) for pool in team.values()
                   for champion, _ in pool})
used = st.multiselect("Champions already picked in earlier games (both teams)", everyone)
next_game = st.number_input("Next game number", 1, best_of, min(len(used) // 10 + 1, best_of))


@st.cache_data(show_spinner="Simulating series...")
def cached_forecast(ours, theirs, used, next_game, best_of):
    return forecast(dict(ours), dict(theirs), list(used), next_game, best_of)


def frozen(slots):
    return tuple((slot, tuple(pool)) for slot, pool in slots.items())


result = cached_forecast(frozen(ours), frozen(theirs), tuple(used), next_game, best_of)

st.subheader("Chance a player has no pool pick left")
st.table({f"Game {g}": {f"{slot} - {our_labels[slot]}": f"{p:.0%}" for slot, p in row.items()}
          for g, row in result.items()})

last = result[best_of]
worst = max(ours, key=last.get)
if last[worst] >= 0.2:
    left = ", ".join(champion for champion, _ in remaining(ours[worst], used)) or "nothing"
    st.error(f"{worst} ({our_labels[worst]}) is the weak point: {last[worst]:.0%} risk by game {best_of}. Left now: {left}.")
else:
    st.success("Every player holds up in most simulated series.")

st.subheader("Bans that squeeze the opponent")
for champ, role, after in key_bans(theirs, used):
    st.write(f"Ban **{champ}**. {role} ({their_labels[role]}) would have {after} pool picks left.")

st.caption("A simulation, not a prediction: more frequently played champions are favoured, and bans against you are random.")
