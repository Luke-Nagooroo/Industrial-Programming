"""Create a small development database from the checked-in PGN extract.

This deliberately handles only the known example, not arbitrary PGN or zstd.
"""
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3

HERE = Path(__file__).resolve().parent
source = HERE / 'real-sample-20.pgn'
destination = HERE / 'real-sample-20.sqlite3'
if destination.exists():
    raise SystemExit(f'Refusing to overwrite {destination}')

text = source.read_text(encoding='utf-8')
blocks = [b for b in re.split(r'(?m)(?=^\[Event )', text) if b.strip()]
if len(blocks) != 20:
    raise ValueError('Expected exactly 20 example games')

with sqlite3.connect(destination) as db:
    db.execute('PRAGMA foreign_keys = ON')
    db.executescript('''
        CREATE TABLE players (player_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE openings (opening_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE games (
            game_id INTEGER PRIMARY KEY,
            white_player_id INTEGER NOT NULL REFERENCES players(player_id),
            black_player_id INTEGER NOT NULL REFERENCES players(player_id),
            opening_id INTEGER NOT NULL REFERENCES openings(opening_id),
            white_rating_before INTEGER NOT NULL, white_rating_after INTEGER NOT NULL,
            black_rating_before INTEGER NOT NULL, black_rating_after INTEGER NOT NULL,
            game_rating REAL NOT NULL,
            time_control TEXT NOT NULL CHECK(time_control IN ('bullet', 'blitz', 'rapid')),
            played_at TEXT NOT NULL
        );
    ''')
    for block in blocks:
        h = dict(re.findall(r'^\[([^ ]+) "(.*)"\]$', block, re.M))
        initial, increment = map(int, h['TimeControl'].split('+'))
        duration = initial + 40 * increment
        control = ('bullet' if 30 <= duration < 180 else
                   'blitz' if 180 <= duration < 480 else
                   'rapid' if 480 <= duration < 1500 else None)
        if control is None:
            continue
        white, black = h['White'], h['Black']
        opening = h['Opening'].split(':', 1)[0].strip()
        for name in (white, black):
            db.execute('INSERT OR IGNORE INTO players(name) VALUES (?)', (name,))
        db.execute('INSERT OR IGNORE INTO openings(name) VALUES (?)', (opening,))
        wid = db.execute('SELECT player_id FROM players WHERE name = ?', (white,)).fetchone()[0]
        bid = db.execute('SELECT player_id FROM players WHERE name = ?', (black,)).fetchone()[0]
        oid = db.execute('SELECT opening_id FROM openings WHERE name = ?', (opening,)).fetchone()[0]
        wr, br = int(h['WhiteElo']), int(h['BlackElo'])
        timestamp = datetime.strptime(h['UTCDate'] + ' ' + h['UTCTime'], '%Y.%m.%d %H:%M:%S').replace(tzinfo=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        db.execute('INSERT INTO games (white_player_id, black_player_id, opening_id, white_rating_before, white_rating_after, black_rating_before, black_rating_after, game_rating, time_control, played_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                   (wid, bid, oid, wr, wr + int(h['WhiteRatingDiff']), br, br + int(h['BlackRatingDiff']), (wr + br) / 2, control, timestamp))
print(f'Created {destination}')
