import sqlite3
import tempfile
import unittest
from pathlib import Path

from chess_analytics.analysis import get_player_names, most_improved, opening_popularity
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


def player_game(white, white_before, white_after, black, black_before, black_after,
                played_at, time_control="blitz"):
    """Shorter way to make a game when only the players and ratings matter."""
    return make_game(
        white_name=white, white_rating_before=white_before, white_rating_after=white_after,
        black_name=black, black_rating_before=black_before, black_rating_after=black_after,
        game_rating=(white_before + black_before) / 2,
        time_control=time_control, played_at=played_at,
    )


class TestMostImproved(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def build(self, games):
        build_database(self.db_path, games)

    def test_games_out_of_order_and_both_colours(self):
        # Games are saved out of time order (14:00, 10:00, 12:00).
        # Alice plays as both white and black:
        #   first game by time (10:00, as black) starts at 1400,
        #   last game by time (14:00, as white) ends at 1600  ->  +200 over 3 games.
        # Only 3 players exist, so this also checks the fewer-than-ten case.
        self.build([
            player_game("Alice", 1580, 1600, "Dan", 1600, 1580, "2026-08-01T14:00:00Z"),
            player_game("Eve", 1400, 1410, "Alice", 1400, 1390, "2026-08-01T10:00:00Z"),
            player_game("Alice", 1390, 1580, "Eve", 1410, 1400, "2026-08-01T12:00:00Z"),
        ])

        self.assertEqual(most_improved(self.db_path, "blitz"), [
            {"name": "Alice", "start_rating": 1400, "final_rating": 1600, "change": 200, "games": 3},
            {"name": "Eve", "start_rating": 1400, "final_rating": 1400, "change": 0, "games": 2},
            {"name": "Dan", "start_rating": 1600, "final_rating": 1580, "change": -20, "games": 1},
        ])

    def test_only_selected_time_control_is_counted(self):
        # Frank's huge bullet gain must not appear in the blitz results.
        self.build([
            player_game("Frank", 1000, 2000, "Gina", 1500, 1490, "2026-08-01T09:00:00Z", "bullet"),
            player_game("Hana", 1500, 1510, "Ivan", 1500, 1490, "2026-08-01T10:00:00Z", "blitz"),
        ])

        names = [player["name"] for player in most_improved(self.db_path, "blitz")]
        self.assertEqual(names, ["Hana", "Ivan"])

    def test_same_timestamp_uses_game_order(self):
        # Both of Hank's games have the same timestamp; the one saved second
        # counts as his last game, so his final rating is 1530, not 1510.
        self.build([
            player_game("Hank", 1500, 1510, "Ian", 1500, 1490, "2026-08-01T10:00:00Z"),
            player_game("Hank", 1510, 1530, "Jay", 1500, 1480, "2026-08-01T10:00:00Z"),
        ])

        hank = most_improved(self.db_path, "blitz")[0]
        self.assertEqual(hank["name"], "Hank")
        self.assertEqual(hank["final_rating"], 1530)
        self.assertEqual(hank["change"], 30)

    def test_missing_final_rating_uses_last_known_rating(self):
        # Kim's last game has no rating change recorded, so her final
        # rating comes from her previous game (1550).
        self.build([
            player_game("Kim", 1500, 1550, "Leo", 1500, 1450, "2026-08-01T10:00:00Z"),
            player_game("Kim", 1550, None, "Max", 1500, None, "2026-08-01T11:00:00Z"),
        ])

        results = most_improved(self.db_path, "blitz")
        self.assertEqual(results[0],
                         {"name": "Kim", "start_rating": 1500, "final_rating": 1550, "change": 50, "games": 2})
        # Max has no known final rating at all, so he is left out.
        self.assertNotIn("Max", [player["name"] for player in results])


class TestGetPlayerNames(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_names_are_unique_and_sorted(self):
        # Alice plays twice (as white and as black) but should appear once.
        build_database(self.db_path, [
            make_game(white_name="charlie", black_name="Alice"),
            make_game(white_name="Alice", black_name="Bob"),
        ])
        self.assertEqual(get_player_names(self.db_path), ["Alice", "Bob", "charlie"])

    def test_missing_database_file(self):
        with self.assertRaises(FileNotFoundError):
            get_player_names(Path(self.temp_dir.name) / "missing.sqlite3")


if __name__ == "__main__":
    unittest.main()