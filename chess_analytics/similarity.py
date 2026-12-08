"""Player similarity: two similarity metrics and one shared ranking function.

How to add a new similarity metric:
    1. Write a class with two methods:
         build_profiles(connection) -> dict mapping player name to a "profile"
             (whatever data the metric needs about each player)
         distance(profile_a, profile_b) -> a number (smaller = more similar),
             or None if the two players cannot be compared
       and a no_profile_message string used when the chosen player has no profile.
    2. Add an instance of it to SIMILARITY_METRICS.
    The ranking function find_similar_players() does not need to change.
"""
from pathlib import Path
import math

from chess_analytics.analysis import TIME_CONTROLS, open_database


class PlayerNotFoundError(ValueError):
    """Raised when a player name does not appear in the database."""


class TimeFormatSimilarity:
    """Compares players by the percentage of their games played as bullet, blitz and rapid."""

    no_profile_message = "{name} has no games in the database."

    def build_profiles(self, connection):
        """Return {player name: (bullet %, blitz %, rapid %)}, counting games as white and black."""
        rows = connection.execute(
            """
            SELECT players.name, player_games.time_control, COUNT(*)
            FROM (
                SELECT white_player_id AS player_id, time_control FROM games
                UNION ALL
                SELECT black_player_id, time_control FROM games
            ) AS player_games
            JOIN players ON player_games.player_id = players.player_id
            GROUP BY players.name, player_games.time_control
            """
        )

        # First collect the counts: {name: {"bullet": 3, "blitz": 1, ...}}
        counts = {}
        for name, time_control, count in rows:
            counts.setdefault(name, {})[time_control] = count

        # Then turn the counts into percentages, always in the same order
        profiles = {}
        for name, player_counts in counts.items():
            total = sum(player_counts.values())
            profiles[name] = tuple(
                player_counts.get(time_control, 0) / total * 100
                for time_control in TIME_CONTROLS
            )
        return profiles

    def distance(self, profile_a, profile_b):
        """The distance formula from the coursework brief."""
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(profile_a, profile_b)))


class BlackOpeningSimilarity:
    """Compares players by how often they play their favourite opening as black."""

    no_profile_message = "{name} has no games as black with a known opening."

    def build_profiles(self, connection):
        """Return {player name: (set of favourite openings, favourite opening %)}.

        If several openings are tied for most-played, all of them count as favourites.
        The percentage is out of all the player's games as black.
        """
        # Number of games each player played as black
        black_totals = dict(connection.execute(
            """
            SELECT players.name, COUNT(*)
            FROM games
            JOIN players ON games.black_player_id = players.player_id
            GROUP BY players.name
            """
        ))

        # Number of times each player played each opening as black
        rows = connection.execute(
            """
            SELECT players.name, openings.name, COUNT(*)
            FROM games
            JOIN players ON games.black_player_id = players.player_id
            JOIN openings ON games.opening_id = openings.opening_id
            GROUP BY players.name, openings.name
            """
        )
        # Collect the counts: {player: {opening: count}}
        opening_counts = {}
        for player, opening, count in rows:
            opening_counts.setdefault(player, {})[opening] = count

        # Find each player's favourite opening(s) and how often they play it
        profiles = {}
        for player, counts in opening_counts.items():
            top_count = max(counts.values())
            favourites = {opening for opening, count in counts.items() if count == top_count}
            percentage = top_count / black_totals[player] * 100
            profiles[player] = (favourites, percentage)
        return profiles

    def distance(self, profile_a, profile_b):
        """Absolute difference in favourite-opening percentage.

        Returns None if the players do not share a favourite opening.
        """
        favourites_a, percentage_a = profile_a
        favourites_b, percentage_b = profile_b
        if not favourites_a & favourites_b:
            return None
        return abs(percentage_a - percentage_b)


# The metrics the CLI and GUI can choose from, by name.
SIMILARITY_METRICS = {
    "time-formats": TimeFormatSimilarity(),
    "black-openings": BlackOpeningSimilarity(),
}

def database_signature(db_path):
    """Return details about the database file so we can tell if it has changed."""
    database = Path(db_path).resolve()
    wal_file = Path(str(database) + "-wal")

    def file_details(path):
        """Return details about one file, or None if it doesn't exist."""
        try:
            info = path.stat()
        except FileNotFoundError:
            return None

        return (
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )

    return file_details(database), file_details(wal_file)

def find_similar_players(db_path, player_name, metric, limit=10, profile_cache=None):
    """Return the players most similar to player_name according to metric.

    This function works with any metric object that has build_profiles(),
    distance() and no_profile_message, so new metrics can be added
    without changing it.

    Args:
        db_path: path to the processed SQLite database.
        player_name: the player to compare everyone else with.
        metric: a similarity metric, e.g. SIMILARITY_METRICS["time-formats"].
        limit: how many players to return (10 by default).
        profile_cache: optional dictionary to reuse profiles between searches.

    Returns:
        A list of up to `limit` (name, distance) pairs, most similar first.
        Players with the same distance are ordered by name.

    Raises:
        PlayerNotFoundError: if the player is not in the database.
        ValueError: if the player has no data for this metric.
    """
    connection = open_database(db_path)
    try:
        found = connection.execute(
            "SELECT 1 FROM players WHERE name = ?", (player_name,)
        ).fetchone()
        if found is None:
            raise PlayerNotFoundError(f"Player not found: {player_name}")

        # Reuse saved profiles if the database hasn't changed, otherwise build them
        cache_key = (str(Path(db_path).resolve()), metric)
        signature = database_signature(db_path)

        cached = (
            profile_cache.get(cache_key)
            if profile_cache is not None
            else None
        )

        if cached is not None and cached[0] == signature:
            profiles = cached[1]
        else:
            profiles = metric.build_profiles(connection)

            if profile_cache is not None:
                # Don't cache profiles if the files changed while building.
                if database_signature(db_path) == signature:
                    profile_cache[cache_key] = (signature, profiles)
    finally:
        connection.close()

    if player_name not in profiles:
        raise ValueError(metric.no_profile_message.format(name=player_name))

    # Compare the chosen player with everyone else
    target = profiles[player_name]
    results = []
    for name, profile in profiles.items():
        if name == player_name:
            continue
        distance = metric.distance(target, profile)
        if distance is not None:
            results.append((name, distance))

    results.sort(key=lambda result: (result[1], result[0]))
    return results[:limit]