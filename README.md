# Industrial Programming Coursework

A Python application for preprocessing and analysing Lichess chess-game data.
It can be used through a GUI or from the command line.

## Setup

Developed with Python 3.12. Create a virtual environment in the repository folder:

```
python -m venv .venv
```

Activate it:

- Windows (PowerShell): `.\.venv\Scripts\Activate.ps1`
- macOS / Linux: `source .venv/bin/activate`

Install the dependencies:

```
python -m pip install -r requirements.txt
```

## Running the app

Open the GUI by running with no arguments:

```
python cw2.py
```

Or use the command line, one task at a time:

```
# Turn a raw Lichess file into a database
python cw2.py --raw-data games.pgn.zst --outfile games.sqlite3

# Opening popularity (time control and rating filters are optional)
python cw2.py --datafile games.sqlite3 --popular-openings --time-control blitz --min-rating 1500 --max-rating 2000

# Ten most improved players in a time control
python cw2.py --datafile games.sqlite3 --top10 --time-control rapid

# Players similar to someone, by time formats or by favourite opening as black
python cw2.py --datafile games.sqlite3 --players-similar-to SomePlayer --time-formats
python cw2.py --datafile games.sqlite3 --players-similar-to SomePlayer --black-openings
```

Run `python cw2.py --help` to see every option.

## Project layout

| File | What it does |
|---|---|
| `cw2.py` | Starts the GUI or the CLI |
| `chess_analytics/preprocessing.py` | Reads the raw file and builds the database |
| `chess_analytics/database.py` | Database tables and saving games |
| `chess_analytics/analysis.py` | Opening popularity and most improved players |
| `chess_analytics/similarity.py` | Player similarity metrics |
| `chess_analytics/cli.py` | Command-line interface |
| `chess_analytics/gui.py` | Tkinter GUI |

## Running the tests

```
python -m unittest discover -s tests -v
```

The tests use small temporary files and do not need the full Lichess datasets.
