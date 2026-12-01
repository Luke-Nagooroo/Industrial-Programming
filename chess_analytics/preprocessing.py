from datetime import datetime, timezone
from pathlib import Path
import tempfile
import sqlite3
from chess_analytics.database import create_tables, save_game
import io
import chess.pgn
import zstandard
from contextlib import closing
import os


def preprocess (raw_path, output_path):
    """
    Preprocess a compressed PGN file and save the processed games to a SQLite database.

    Args:
        raw_path (str): The path to the compressed PGN file.
        output_path (str): The path to the output SQLite database file.
    """
    saved_count = 0;
    excluded_count = 0;
    raw_path = Path(raw_path)
    output_path = Path(output_path)

    if not raw_path.is_file():
        raise FileNotFoundError(f"The specified raw_path does not exist: {raw_path}")

    if output_path.exists():
        raise FileExistsError(f"The specified output_path already exists: {output_path}")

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
            with open(raw_path, "rb") as compressed_file:
                decompressor = zstandard.ZstdDecompressor()
                with decompressor.stream_reader(compressed_file) as reader:
                    with io.TextIOWrapper(reader, encoding="utf-8") as text_file:
                        while True:
                            headers = chess.pgn.read_headers(text_file)
                            if headers is None:
                                break
                            try:
                                processed_game = process_headers(headers)
                            except Exception as e:
                                print(f"Error processing headers: {e}")
                                print("Game headers:", headers)
                                raise
                            if processed_game["time_control"] is None:
                                excluded_count += 1
                            else:
                                save_game(connection, processed_game)
                                saved_count += 1
                            total_processed = saved_count + excluded_count
                            if total_processed % 10000 == 0:
                                print(f"Games processed: {total_processed:,}")

            connection.commit()

        os.link(temp_path, output_path)
        return {
                "games_saved": saved_count,
                "games_excluded": excluded_count,
        }
    finally:
        if temp_path.is_file():
            temp_path.unlink()


def process_headers(headers):
    """
    Process the headers of a chess game and extract relevant information.

    Args:
        headers (dict): A dictionary containing the headers of a chess game.
    """
    white_before = int(headers["WhiteElo"])
    black_before = int(headers["BlackElo"])

    White_diff = headers.get("WhiteRatingDiff")
    black_diff = headers.get("BlackRatingDiff")

    white_after = white_before + int(White_diff) if White_diff is not None else None
    black_after = black_before + int(black_diff) if black_diff is not None else None

    opening = headers.get("Opening")
    if opening is None or opening.strip() in ["", "?"]:
        opening = None
    else:
        opening = opening.split(":", 1)[0].strip()
    time_control = headers.get("TimeControl")
    if time_control == "-":
        time_control = None
    else:
        intial, increment = map(int, time_control.split("+"))
        duration = intial + 40 * increment
        if 30 <= duration < 180:
            time_control = "bullet"
        elif 180 <= duration < 480:
            time_control = "blitz"
        elif 480 <= duration < 1500:
            time_control = "rapid"
        else:
            time_control = None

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
        "game_rating": (white_before + black_before) / 2,
        "opening": opening,
        "time_control": time_control,
        "played_at": played_at_text
    }
