"""Turns a raw Lichess .pgn.zst file into the processed SQLite database."""

import io
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import chess.pgn
import zstandard

from chess_analytics.database import create_tables, save_game

# How often (in games) to print a progress message
PROGRESS_EVERY = 10000


def preprocess(raw_path, output_path):
    """Read a compressed PGN file and save its games to a new SQLite database.

    Games that aren't bullet, blitz or rapid are skipped and counted as excluded.

    Args:
        raw_path: path to the compressed .pgn.zst file.
        output_path: where to save the new database (must not exist yet).

    Returns:
        A dictionary with "games_saved" and "games_excluded" counts.
    """
    saved_count = 0
    excluded_count = 0
    raw_path = Path(raw_path)
    output_path = Path(output_path)

    if not raw_path.is_file():
        raise FileNotFoundError(f"The specified raw_path does not exist: {raw_path}")

    if output_path.exists():
        raise FileExistsError(f"The specified output_path already exists: {output_path}")

    # Save to a temporary file first so a failed run doesn't leave a broken database
    with tempfile.NamedTemporaryFile(
        prefix="chess-",
        suffix=".sqlite3",
        dir=output_path.parent,
        delete=False,
    ) as temp_file:
        temp_path = Path(temp_file.name)

    try:
        with closing(sqlite3.connect(temp_path)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            create_tables(connection)
            # Open the file and decompress it as a stream of text
            with open(raw_path, "rb") as compressed_file:
                decompressor = zstandard.ZstdDecompressor()
                with decompressor.stream_reader(compressed_file) as reader:
                    with io.TextIOWrapper(reader, encoding="utf-8") as text_file:
                        # Read one game's headers at a time until the file runs out
                        while True:
                            headers = chess.pgn.read_headers(text_file)
                            if headers is None:
                                break
                            try:
                                processed_game = process_headers(headers)
                            except Exception as error:
                                print(f"Error processing headers: {error}")
                                print("Game headers:", headers)
                                raise

                            # No time control means it's not bullet, blitz or rapid, so skip it
                            if processed_game["time_control"] is None:
                                excluded_count += 1
                            else:
                                save_game(connection, processed_game)
                                saved_count += 1

                            # Print progress now and then so big files don't look stuck
                            total_processed = saved_count + excluded_count
                            if total_processed % PROGRESS_EVERY == 0:
                                print(f"Games processed: {total_processed:,}")

            connection.commit()

        # Everything worked, so put the finished database where it was asked for
        move_into_place(temp_path, output_path)
        return {
            "games_saved": saved_count,
            "games_excluded": excluded_count,
        }
    finally:
        # Always tidy up the temp file, whether it worked or not
        if temp_path.is_file():
            temp_path.unlink()


def move_into_place(temp_path, output_path):
    """Move the finished database to output_path without overwriting anything.

    Some drives (like USB sticks) don't support os.link, so we fall back
    to renaming the file instead.
    """
    try:
        os.link(temp_path, output_path)
    except FileExistsError:
        raise
    except OSError:
        if output_path.exists():
            raise FileExistsError(f"The specified output_path already exists: {output_path}")
        os.rename(temp_path, output_path)


def get_time_control(time_control_text):
    """Return "bullet", "blitz" or "rapid" for a TimeControl header like "180+2".

    Returns None for games with no clock ("-") or that are too short or long.
    """
    if time_control_text is None or time_control_text == "-":
        return None

    # Estimated game length = starting time + 40 moves' worth of increment
    initial, increment = map(int, time_control_text.split("+"))
    duration = initial + 40 * increment
    if 30 <= duration < 180:
        return "bullet"
    if 180 <= duration < 480:
        return "blitz"
    if 480 <= duration < 1500:
        return "rapid"
    return None


def process_headers(headers):
    """Pull the bits we need out of one game's headers.

    Args:
        headers: the PGN headers of one game.

    Returns:
        A dictionary ready to save to the database. "time_control" is
        None if the game isn't bullet, blitz or rapid.
    """
    # Rating after the game = rating before + rating change (if there is one)
    white_before = int(headers["WhiteElo"])
    black_before = int(headers["BlackElo"])

    white_diff = headers.get("WhiteRatingDiff")
    black_diff = headers.get("BlackRatingDiff")

    white_after = white_before + int(white_diff) if white_diff is not None else None
    black_after = black_before + int(black_diff) if black_diff is not None else None

    # Keep just the main opening name, e.g. "Sicilian Defense: Najdorf" -> "Sicilian Defense"
    opening = headers.get("Opening")
    if opening is None or opening.strip() in ["", "?"]:
        opening = None
    else:
        opening = opening.split(":", 1)[0].strip()

    # Join the date and time into one timestamp
    date_time = headers["UTCDate"] + " " + headers["UTCTime"]
    played_at = datetime.strptime(date_time, "%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc)
    played_at_text = played_at.strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "white_name": headers["White"],
        "black_name": headers["Black"],
        "white_rating_before": white_before,
        "black_rating_before": black_before,
        "white_rating_after": white_after,
        "black_rating_after": black_after,
        "game_rating": (white_before + black_before) / 2,  # Average of the two players
        "opening": opening,
        "time_control": get_time_control(headers.get("TimeControl")),
        "played_at": played_at_text,
    }
