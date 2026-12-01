import chess.pgn

from chess_analytics.database import create_tables, save_game
from chess_analytics.preprocessing import process_headers
"""Create a small development database from the checked-in PGN extract.

This deliberately handles only the known example, not arbitrary PGN or zstd.
"""
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3

HERE = Path(__file__).resolve().parent
source = HERE / 'real-sample-20.pgn'
destination = HERE / 'real-sample-20-new.sqlite3'
if destination.exists():
    raise SystemExit(f'Refusing to overwrite {destination}')


with sqlite3.connect(destination) as db:
    db.execute('PRAGMA foreign_keys = ON')
    create_tables(db)
    with source.open("r", encoding="utf-8") as pgn_file:
        while True:
            headers = chess.pgn.read_headers(pgn_file)

            if headers is None:
                break

            game = process_headers(headers)

            if game["time_control"] is not None:
                save_game(db, game)