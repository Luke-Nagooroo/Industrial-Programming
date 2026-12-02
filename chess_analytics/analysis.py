"""Analysis functions that read the processed SQLite database."""

import sqlite3
from pathlib import Path

TIME_CONTROLS = ("bullet", "blitz", "rapid")


def open_database(db_path):
    """Opens the processed database read-only.
    Raises the FileNotFoundError if the file does not exist, instead of
    letting sqlite3 create a new empty database.
    """
    if not Path(db_path).is_file():
        raise FileNotFoundError(f"Database file not found: {db_path}")
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def opening_popularity(db_path, time_control=None, min_rating=None, max_rating=None):
    """Return openings used in at least 1% of the matching games.
    Args:
        db_path: path to the processed SQLite database.
        time_control: "bullet", "blitz", "rapid", or None for all.
        min_rating: lowest game rating to include (inclusive), or None.
        max_rating: highest game rating to include (inclusive), or None.
    Returns:
        A list of (opening_name, percentage) pairs, most popular first.
        An empty list if no games match the filters.
    Games with an unknown opening are counted in the total, so the
    percentages are out of all matching games.
    """
    # check the inputs
    if time_control is not None and time_control not in TIME_CONTROLS:
        raise ValueError(f"Time control must be one of {', '.join(TIME_CONTROLS)}.")
    if min_rating is not None and max_rating is not None and min_rating > max_rating:
        raise ValueError("Minimum rating cannot be higher than maximum rating.")

    #build the WHERE part from the filters that were given
    conditions = []
    values = []
    if time_control is not None:
        conditions.append("time_control = ?")
        values.append(time_control)
    if min_rating is not None:
        conditions.append("game_rating >= ?")
        values.append(min_rating)
    if max_rating is not None:
        conditions.append("game_rating <= ?")
        values.append(max_rating)

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    connection = open_database(db_path)
    try:
        #total number of matching games
        total = connection.execute(
            f"SELECT COUNT(*) FROM games {where}", values
        ).fetchone()[0]

        if total == 0:
            return []

        #number of matching games for each opening
        rows = connection.execute(
            f"""
            SELECT openings.name, COUNT(*)
            FROM games
            JOIN openings ON games.opening_id = openings.opening_id
            {where}
            GROUP BY openings.name
            ORDER BY COUNT(*) DESC, openings.name
            """,
            values,
        ).fetchall()
    finally:
        connection.close()

    # turn counts into percentages and keep openings with at least 1%
    results = []
    for name, count in rows:
        percentage = count / total * 100
        if percentage >= 1:
            results.append((name, percentage))
    return results