import sqlite3
import unittest

from chess_analytics.database import (
    create_tables,
    get_or_create_opening,
    get_or_create_player,
    save_game,
)


def make_game(**changes):
    game = {
        "white_name": "Alice",
        "black_name": "Bob",
        "opening": "Italian Game",
        "white_rating_before": 1500,
        "white_rating_after": 1505,
        "black_rating_before": 1600,
        "black_rating_after": 1595,
        "game_rating": 1550.0,
        "time_control": "blitz",
        "played_at": "2026-08-01T12:30:45Z",
    }
    game.update(changes)
    return game


class TestDatabase(unittest.TestCase):
    def setUp(self):
        # Each test gets its own empty database.
        self.connection = sqlite3.connect(":memory:")
        self.connection.execute("PRAGMA foreign_keys = ON")
        create_tables(self.connection)

    def tearDown(self):
        self.connection.close()

    def test_tables_are_created(self):
        rows = self.connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()

        table_names = {row[0] for row in rows}
        self.assertTrue({"players", "openings", "games"} <= table_names)

    def test_player_is_not_duplicated(self):
        first_id = get_or_create_player(self.connection, "Alice")
        second_id = get_or_create_player(self.connection, "Alice")

        count = self.connection.execute(
            "SELECT COUNT(*) FROM players"
        ).fetchone()[0]

        self.assertEqual(first_id, second_id)
        self.assertEqual(count, 1)

    def test_opening_is_not_duplicated(self):
        first_id = get_or_create_opening(self.connection, "Italian Game")
        second_id = get_or_create_opening(self.connection, "Italian Game")

        count = self.connection.execute(
            "SELECT COUNT(*) FROM openings"
        ).fetchone()[0]

        self.assertEqual(first_id, second_id)
        self.assertEqual(count, 1)

    def test_game_links_to_correct_players_and_opening(self):
        save_game(self.connection, make_game())

        result = self.connection.execute(
            """
            SELECT white.name, black.name, openings.name, games.game_rating
            FROM games
            JOIN players AS white ON games.white_player_id = white.player_id
            JOIN players AS black ON games.black_player_id = black.player_id
            JOIN openings ON games.opening_id = openings.opening_id
            """
        ).fetchone()

        self.assertEqual(result, ("Alice", "Bob", "Italian Game", 1550.0))

    def test_missing_values_can_be_saved(self):
        save_game(
            self.connection,
            make_game(
                opening=None,
                white_rating_after=None,
                black_rating_after=None,
            ),
        )

        result = self.connection.execute(
            """
            SELECT opening_id, white_rating_after, black_rating_after
            FROM games
            """
        ).fetchone()

        self.assertEqual(result, (None, None, None))

    def test_invalid_player_reference_is_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.connection.execute(
                """
                INSERT INTO games (
                    white_player_id, black_player_id, opening_id,
                    white_rating_before, white_rating_after,
                    black_rating_before, black_rating_after,
                    game_rating, time_control, played_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (999, 998, None, 1500, 1505, 1600, 1595,
                 1550.0, "blitz", "2026-08-01T12:30:45Z"),
            )


if __name__ == "__main__":
    unittest.main()