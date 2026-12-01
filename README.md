# Industrial Programming Coursework

A Python application for preprocessing and analysing Lichess chess-game data.

## Setup

This project is being developed with Python 3.12.

Create and activate a virtual environment in the repository folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the project dependencies:

```powershell
python -m pip install -r requirements.txt
```

## Running the tests

```powershell
python -m unittest discover -s tests -v
```

The tests use small temporary files and do not require the full Lichess datasets.

## Project status

Preprocessing and database creation have an initial implementation. The GUI, analysis functions and command-line interface are still being developed.