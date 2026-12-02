import sqlite3
import tempfile
import unittest
from pathlib import Path

from chess_analytics.analysis import opening_popularity
from chess_analytics.database import create_tables, save_game


def make_game(**changes):
    """Return a valid game; pass keyword arguments to change any field."""
    game = {
        "white_name": "Alice",
        "black_name": "Bob",
        "opening": "Italian Game",
        "white_rating_before": 1500,
        "white_rating_after": 1505,
        "black_rating_before": 1500,
        "black_rating_after": 1495,
        "game_rating": 1500.0,
        "time_control": "blitz",
        "played_at": "2026-08-01T12:00:00Z",
    }
    game.update(changes)
    return game


def build_database(path, games):
    """Create a database file at path containing the given games."""
    connection = sqlite3.connect(path)
    create_tables(connection)
    for game in games:
        save_game(connection, game)
    connection.commit()
    connection.close()


class TestOpeningPopularity(unittest.TestCase):
    def setUp(self):
        # Six games with known answers. The last one has an unknown opening.
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.sqlite3"
        build_database(self.db_path, [
            make_game(opening="Italian Game", time_control="blitz", game_rating=1500),
            make_game(opening="Italian Game", time_control="blitz", game_rating=1600),
            make_game(opening="Sicilian Defense", time_control="blitz", game_rating=1700),
            make_game(opening="Sicilian Defense", time_control="bullet", game_rating=1800),
            make_game(opening="French Defense", time_control="rapid", game_rating=2000),
            make_game(opening=None, time_control="blitz", game_rating=1550),
        ])

    def tearDown(self):
        self.temp_dir.cleanup()

    def assertResults(self, actual, expected):
        """Compare (name, percentage) lists, allowing for rounding."""
        self.assertEqual([name for name, _ in actual], [name for name, _ in expected])
        for (_, actual_pct), (_, expected_pct) in zip(actual, expected):
            self.assertAlmostEqual(actual_pct, expected_pct, places=2)

    def test_no_filters(self):
        # Unknown opening counts in the total (6 games), so percentages sum below 100.
        # Tied openings are listed alphabetically.
        self.assertResults(opening_popularity(self.db_path), [
            ("Italian Game", 33.33),
            ("Sicilian Defense", 33.33),
            ("French Defense", 16.67),
        ])

    def test_time_control_filter(self):
        # 4 blitz games: Italian x2, Sicilian x1, unknown x1
        self.assertResults(opening_popularity(self.db_path, time_control="blitz"), [
            ("Italian Game", 50.0),
            ("Sicilian Defense", 25.0),
        ])

    def test_min_rating_is_inclusive(self):
        # The game rated exactly 1600 must be included.
        self.assertResults(opening_popularity(self.db_path, min_rating=1600), [
            ("Sicilian Defense", 50.0),
            ("French Defense", 25.0),
            ("Italian Game", 25.0),
        ])

    def test_max_rating_is_inclusive(self):
        # Games rated 1500, 1550 (unknown opening) and exactly 1600.
        self.assertResults(opening_popularity(self.db_path, max_rating=1600), [
            ("Italian Game", 66.67),
        ])

    def test_min_and_max_rating_together(self):
        self.assertResults(opening_popularity(self.db_path, min_rating=1600, max_rating=1700), [
            ("Italian Game", 50.0),
            ("Sicilian Defense", 50.0),
        ])

    def test_no_matching_games_returns_empty_list(self):
        self.assertEqual(opening_popularity(self.db_path, min_rating=3000), [])

    def test_invalid_time_control(self):
        with self.assertRaises(ValueError):
            opening_popularity(self.db_path, time_control="classical")

    def test_min_rating_above_max_rating(self):
        with self.assertRaises(ValueError):
            opening_popularity(self.db_path, min_rating=2000, max_rating=1000)

    def test_missing_database_file(self):
        with self.assertRaises(FileNotFoundError):
            opening_popularity(Path(self.temp_dir.name) / "missing.sqlite3")


class TestOpeningPopularityCutOff(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_exactly_one_percent_is_included(self):
        # 1 French game out of 100 = exactly 1%
        games = [make_game(opening="Italian Game")] * 99 + [make_game(opening="French Defense")]
        build_database(self.db_path, games)

        names = [name for name, _ in opening_popularity(self.db_path)]
        self.assertIn("French Defense", names)

    def test_below_one_percent_is_excluded(self):
        # 1 French game out of 200 = 0.5%
        games = [make_game(opening="Italian Game")] * 199 + [make_game(opening="French Defense")]
        build_database(self.db_path, games)

        names = [name for name, _ in opening_popularity(self.db_path)]
        self.assertNotIn("French Defense", names)


if __name__ == "__main__":
    unittest.main()