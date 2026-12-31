import csv
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).with_name("app.py")
ROLES = ("Top", "Jungle", "Mid", "Bot", "Support")


def write_grid_fixture(data_dir):
    meta = data_dir / "meta"
    meta.mkdir()
    columns = [
        "series_id", "game_id", "game_number", "team_id", "team_name", "side",
        "player_id", "player_name", "character_name", "participation_status",
    ]
    team_picks = {
        "Cloud9 Kia": {
            "Top": ("Aatrox", "Aatrox", "Gnar", "Gnar", "Garen"),
            "Jungle": ("Lee Sin", "Lee Sin", "Vi", "Vi", "Amumu"),
            "Mid": ("Orianna", "Orianna", "Ahri", "Ahri", "Corki"),
            "Bot": ("Jinx", "Jinx", "Ashe", "Ashe", "Xayah"),
            "Support": ("Braum", "Braum", "Nautilus", "Nautilus", "Lulu"),
        },
        "Team Liquid": {
            "Top": ("Camille", "Camille", "Renekton", "Renekton", "Garen"),
            "Jungle": ("Jarvan IV", "Jarvan IV", "Sejuani", "Sejuani", "Amumu"),
            "Mid": ("Viktor", "Viktor", "Syndra", "Syndra", "Corki"),
            "Bot": ("Ezreal", "Ezreal", "Aphelios", "Aphelios", "Xayah"),
            "Support": ("Leona", "Leona", "Nautilus", "Nautilus", "Lulu"),
        },
    }
    with (meta / "rosters.csv").open("w", newline="", encoding="utf-8") as roster_file:
        writer = csv.writer(roster_file)
        writer.writerow(columns)
        for game_number in range(5):
            for team_id, (team_name, picks) in enumerate(team_picks.items(), start=1):
                for role in ROLES:
                    writer.writerow([
                        "series-1", f"game-{game_number + 1}", str(game_number + 1),
                        str(team_id), team_name, "blue", f"{team_id}-{role}",
                        f"Player {role}", picks[role][game_number], "played",
                    ])


def test_main_screen_shows_remaining_usual_champions_and_tied_lowest(tmp_path, monkeypatch):
    write_grid_fixture(tmp_path)
    monkeypatch.setenv("GRID_DATA_DIR", str(tmp_path))
    st.cache_data.clear()

    app = AppTest.from_file(str(APP_PATH)).run(timeout=15)
    assert not app.exception
    app.multiselect[0].set_value(["Aatrox", "Gnar", "Lee Sin", "Vi"]).run()

    screen_text = "\n".join(
        [element.value for element in app.subheader]
        + [element.value for element in app.markdown]
    )
    assert "Remaining usual champions" in screen_text
    assert "Garen" not in screen_text
    assert "2 remaining" in screen_text
    assert "Orianna" in screen_text and "Ahri" in screen_text
    assert any("Top (Player Top)" in warning.value for warning in app.warning)
    assert any("Jungle (Player Jungle)" in warning.value for warning in app.warning)
    assert not app.table
    assert not any("Chance a player has no pool pick left" in item.value for item in app.subheader)