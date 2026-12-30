import streamlit as st

from data_loader import get_teams, read_games, read_rosters
from engine import ROLES, key_bans, remaining
from pools import build_team, lineup_to_engine

DEFAULT_TEAM = "Cloud9 Kia"

st.set_page_config(page_title="Fearless Stress Test", layout="wide")
st.title("Fearless Stress Test")
st.write("See each player's remaining usual champions after earlier picks are removed.")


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
                                window_days=window_days, last_n=last_n, min_games=2)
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
        st.caption(f"Defaults are the players from the team's most recent game. Roles are estimated from the champions each player uses.")

    if len(set(lineup.values())) < len(lineup):
        with column:
            st.error("The same player is chosen for two roles. Pick five different players.")
        st.stop()

    slots, labels = lineup_to_engine(pools, lineup)
    return pools, slots, labels


our_pools, ours, our_labels = team_lineup(team_columns[0], selected_teams[0], "ours")
their_pools, theirs, their_labels = team_lineup(team_columns[1], selected_teams[1], "theirs")
if not our_pools or not their_pools:
    st.error("The selected team has no games inside the chosen window.")
    st.stop()

if has_dates:
    window_description = f"the last {window_days} days" if window_days else "all available games"
else:
    window_description = f"the last {last_n} games" if last_n else "all available games"
st.caption(f"Usual champions are those played in at least two games within {window_description}.")

st.subheader("Series so far")
everyone = sorted({champion for team in (ours, theirs) for pool in team.values()
                   for champion, _ in pool})
used = st.multiselect("Champions already picked in earlier games (both teams)", everyone)

st.subheader("Remaining usual champions")
remaining_ours = {role: remaining(ours[role], used) for role in ROLES}
counts = {role: len(pool) for role, pool in remaining_ours.items()}
for role in ROLES:
    names = [champion for champion, _ in remaining_ours[role]]
    st.markdown(f"**{role} - {our_labels[role]}**")
    st.write(f"{len(names)} remaining: {', '.join(names) or 'None'}")

lowest_count = min(counts.values())
lowest_players = [f"{role} ({our_labels[role]})" for role, count in counts.items()
                  if count == lowest_count]
if lowest_count == 0:
    st.warning(f"No usual champions remain for {', '.join(lowest_players)} (0 remaining).")
else:
    st.warning(f"Fewest remaining usual champions: {', '.join(lowest_players)} ({lowest_count} left).")

st.subheader("Bans that squeeze the opponent")
shown = set()
for champ, role, after in key_bans(theirs, used, top=10):
    if champ in shown or len(shown) == 5:
        continue
    shown.add(champ)
    st.write(f"Ban **{champ}**. {role} ({their_labels[role]}) would have {after} pool picks left.")
