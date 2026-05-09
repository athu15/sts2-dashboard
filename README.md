# Slay the Spire 2 — Run Analysis Dashboard

Local dashboard that reads your Slay the Spire 2 save files and shows win rates
by card, relic, event choice, and enemy/death stats. Single-player runs only.

## Features

- **Overview** — total runs, wins, time played, win-rate per character
- **Cards** — for each card in your final deck: runs, wins, win rate, Wilson lower bound, pick rate from card-choice screens
- **Relics** — same shape, per relic
- **Events** — win rate per event, plus per-individual-choice breakdown
- **Enemies & Deaths** — top killers, avg/median/max damage taken per encounter, death-floor histogram
- Filter sidebar: character, ascension
- Auto-syncs new `.run` files from the Steam path each refresh

### Why Wilson lower bound?

A card you picked once and won with shows 100% win rate, but that's noise. The
Wilson lower bound is the lower edge of a 95% confidence interval — it shrinks
toward zero with small samples and toward the raw rate with large samples.
Sorting by it surfaces cards with both a high win rate *and* enough evidence.

## Setup (WSL2 / Linux)

```bash
pip install --user -r requirements.txt
```

If the Steam path differs from the hardcoded default, set:

```bash
export STS2_STEAM_HISTORY="/mnt/c/Program Files (x86)/Steam/userdata/<id>/2868840/remote/profile1/saves/history"
```

## Running

```bash
streamlit run sts2_dashboard/app.py
```

Then open <http://localhost:8501>. The dashboard auto-syncs new run files on
every refresh — finish a run, hit refresh, see updated stats. There's also a
"🔄 Sync now" button and an optional 30-second auto-refresh toggle.

## Project layout

```
sts2_dashboard/
  app.py        # Streamlit UI
  parser.py     # .run file parsing -> records and DataFrames
  stats.py      # win-rate aggregations + Wilson CI
  sync.py       # Steam -> data/ file copy
  config.py     # paths and constants
data/           # synced .run files (gitignored)
```

Run files are gitignored — the repo holds code only.

## Roadmap

- Per-act / per-floor win rates
- Card synergy graphs (which card pairs win together)
- Card-choice regret (cards skipped, then run lost)
- Relic-buying patterns from shops
- Ascension-by-ascension breakdown
- Statistical significance tests between strategies
- Streak tracking and time-of-day patterns
