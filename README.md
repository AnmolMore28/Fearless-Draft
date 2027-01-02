# Fearless Stress Test
In Fearless Draft, a champion picked earlier in a series cannot be picked again. This tool shows coaches which usual champions each player still has left (played at least twice in the selected time window).

## Run
1. Get the data, in a folder outside this project: https://github.com/cloud9esports/stl-hackathon-2026-grid-starter
2. Install: `pip install -r requirements.txt`
3. Set `GRID_DATA_DIR` to the data folder. In PowerShell: `$env:GRID_DATA_DIR = "path\to\stl-hackathon-2026-grid-starter"`
4. Start: `streamlit run app.py`

## What we tested
We compared a simulation with a simple count of remaining champions on past pro games. The count did better at picking out which players went outside their usual pool (AUC 0.632 vs 0.551, where 0.5 is guessing; 100 simulation runs, full history). So the main screen uses the count, over a recent time window.

## Limits
The signal is modest, roles are estimated, and no coach has tested it yet.

## How it was built
Built in PyCharm with its AI agent. Claude also wrote much of the code, including the first version and later fixes.

Not endorsed by Riot Games.
