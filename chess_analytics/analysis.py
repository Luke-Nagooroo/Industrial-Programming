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

def most_improved(db_path, time_control):
    """Return the ten players whose rating improved the most.

    A player's improvement is their rating after their last game minus
    their rating before their first game, counting only games in the
    chosen time control. Games are ordered by time; games with the same
    timestamp are ordered by game_id (the order they appeared in the data).
    Players whose last game has no recorded post-game rating are excluded.
          Args:
          db_path: path to the processed SQLite database.
          time_control: "bullet", "blitz" or "rapid" (required).
    Returns:
        Up to ten dictionaries with the keys "name", "start_rating",
        "final_rating", "change" and "games", biggest improvement first.
        Players with the same change are ordered by name.
        An empty list if there are no games in that time control.

    If a game has no recorded rating change, the player's final rating
    is taken from their last game that does have one.
    """
    if time_control not in TIME_CONTROLS:
        raise ValueError(f"Time control must be one of {', '.join(TIME_CONTROLS)}.")

    # Each game appears twice that is, once for the white player, once for the black player.
    query = """
        SELECT players.name AS name,
               games.white_rating_before AS rating_before,
               games.white_rating_after AS rating_after,
               games.played_at AS played_at,
               games.game_id AS game_id
        FROM games
        JOIN players ON games.white_player_id = players.player_id
        WHERE games.time_control = ?

        UNION ALL

        SELECT players.name,
               games.black_rating_before,
               games.black_rating_after,
               games.played_at,
               games.game_id
        FROM games
        JOIN players ON games.black_player_id = players.player_id
        WHERE games.time_control = ?

        ORDER BY played_at, game_id
    """

    players = {}
    connection = open_database(db_path)
    try:
        # Rows arrive in time order, so the first row for a player is their
        # first game and the last row is their last game.
        for name, rating_before, rating_after, played_at, game_id in connection.execute(
            query, (time_control, time_control)
        ):
            if name not in players:
                players[name] = {"start_rating": rating_before, "final_rating": None, "games": 0}
            player = players[name]
            player["games"] += 1
            player["final_rating"] = rating_after
    finally:
        connection.close()

    results = []
    for name, player in players.items():
        if player["final_rating"] is None:
            continue   # The last game's post-game rating is unknown.
        results.append({
            "name": name,
            "start_rating": player["start_rating"],
            "final_rating": player["final_rating"],
            "change": player["final_rating"] - player["start_rating"],
            "games": player["games"],
        })

    # Sort by biggest improvement, then by name
    results.sort(key=lambda player: (-player["change"], player["name"]))
    return results[:10]

def get_player_names(db_path):
    """Return every player name in the database, sorted alphabetically.

    Used by the GUI so the user can only pick players that exist.
    Sorting ignores upper/lower case, so "alice" and "Alice" sit together.
    """
    connection = open_database(db_path)
    try:
        rows = connection.execute(
            "SELECT name FROM players ORDER BY name COLLATE NOCASE"
        ).fetchall()
    finally:
        connection.close()
    return [row[0] for row in rows]