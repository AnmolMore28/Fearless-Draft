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

In Fearless Draft, a champion picked earlier in a series cannot be picked again. Fearless Stress Test shows coaches which usual champions each player still has left (played at least twice in the selected time window).

Method: we built a simulation and tested it against a simple count of remaining champions on past pro games. The count did better (AUC 0.609 vs 0.551, where 0.5 is guessing; 100 simulation runs, full history), so the main screen uses the count, over a recent time window.

Limits: the signal is modest, roles are estimated, and no coach has tested it yet.

Built in PyCharm with its AI agent. Claude also wrote much of the code, including the first version and later fixes.
