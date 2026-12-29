# Fearless Stress Test
Forecasts which player runs out of comfort picks during a Fearless Draft series.

## Run
    pip install -r requirements.txt
Set `GRID_DATA_DIR` to the local GRID data folder (the one containing `meta/rosters.csv`), then run:
    streamlit run app.py

## How it works
3,000 simulated series. Picks lock for later games; champions are weighted by their
games played, and bans against your team are random. Pools load from GRID rosters.

Not endorsed by Riot Games.
