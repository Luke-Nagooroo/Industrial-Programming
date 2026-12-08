"""Database tables and the helpers for saving games into them."""

def create_tables(connection):
    """Create the players, openings and games tables if they don't exist yet."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS players (
            player_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS openings (
            opening_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS games (
            game_id INTEGER PRIMARY KEY,
            white_player_id INTEGER NOT NULL,
            black_player_id INTEGER NOT NULL,
            opening_id INTEGER,
            white_rating_before INTEGER NOT NULL,
            white_rating_after INTEGER,
            black_rating_before INTEGER NOT NULL,
            black_rating_after INTEGER,
            game_rating REAL NOT NULL,
            time_control TEXT NOT NULL,
            played_at TEXT NOT NULL,
            FOREIGN KEY (white_player_id) REFERENCES players(player_id),
            FOREIGN KEY (black_player_id) REFERENCES players(player_id),
            FOREIGN KEY (opening_id) REFERENCES openings(opening_id)
        )
        """
    )
def get_or_create_player(connection, name):
    """Return the ID of a player, adding them first if they're new."""
    connection.execute(
        "INSERT OR IGNORE INTO players (name) VALUES (?)",
        (name,),
    )

    row = connection.execute(
        "SELECT player_id FROM players WHERE name = ?",
        (name,),
    ).fetchone()

    return row[0]

def get_or_create_opening(connection, name):
    """Return the ID of an opening, adding it first if it's new."""
    connection.execute(
        "INSERT OR IGNORE INTO openings (name) VALUES (?)",
        (name,),
    )

    row = connection.execute(
        "SELECT opening_id FROM openings WHERE name = ?",
        (name,),
    ).fetchone()

    return row[0]

def save_game(connection, game_data):
    """Save one game to the database."""
    white_id = get_or_create_player(connection, game_data["white_name"])
    black_id = get_or_create_player(connection, game_data["black_name"])

    # Some games have no known opening, so those just get NULL
    if game_data["opening"] is not None:
        opening_id = get_or_create_opening(connection, game_data["opening"])
    else:
        opening_id = None
    connection.execute(
         """
         INSERT INTO games (
             white_player_id,
             black_player_id,
             opening_id,
             white_rating_before,
             white_rating_after,
             black_rating_before,
             black_rating_after,
             game_rating,
             time_control,
             played_at
         ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
         """,
         (
             white_id,
             black_id,
             opening_id,
             game_data["white_rating_before"],
             game_data["white_rating_after"],
             game_data["black_rating_before"],
             game_data["black_rating_after"],
             game_data["game_rating"],
             game_data["time_control"],
             game_data["played_at"]
         )
    )