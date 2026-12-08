import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chess_analytics.similarity import (
    SIMILARITY_METRICS,
    PlayerNotFoundError,
    find_similar_players,
)
from test_analysis import build_database, make_game


def game(white, black, time_control="blitz", opening="Italian Game"):
    """Shorter way to make a game when only players, time control and opening matter."""
    return make_game(white_name=white, black_name=black,
                     time_control=time_control, opening=opening)


class SimilarityTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def assertResults(self, actual, expected):
        """Compare (name, distance) lists, allowing for rounding."""
        self.assertEqual([name for name, _ in actual], [name for name, _ in expected])
        for (_, actual_distance), (_, expected_distance) in zip(actual, expected):
            self.assertAlmostEqual(actual_distance, expected_distance, places=2)


class TestTimeFormatSimilarity(SimilarityTestCase):
    def test_distances(self):
        # Tom and Ann: 50% bullet, 50% blitz, 0% rapid    -> distance 0
        # Ben and Cat: 0% bullet, 50% blitz, 50% rapid    -> sqrt(50² + 0² + 50²) = 70.71
        # Ben and Cat are tied, so they are ordered by name.
        # Only 3 other players exist, so this also checks the fewer-than-ten case.
        build_database(self.db_path, [
            game("Tom", "Ann", "bullet"),
            game("Tom", "Ann", "blitz"),
            game("Ben", "Cat", "rapid"),
            game("Ben", "Cat", "blitz"),
        ])

        results = find_similar_players(self.db_path, "Tom", SIMILARITY_METRICS["time-formats"])
        self.assertResults(results, [("Ann", 0.0), ("Ben", 70.71), ("Cat", 70.71)])


class TestBlackOpeningSimilarity(SimilarityTestCase):
    def setUp(self):
        super().setUp()
        # "White" plays white in every game, so the black players are:
        # Tom: French x2, Sicilian x1      -> favourite French, 66.67%
        # Pam: French x1                   -> favourite French, 100%    -> difference 33.33
        # Quinn: French x3, Italian x1     -> favourite French, 75%     -> difference 8.33
        # Rob: Sicilian x2                 -> favourite Sicilian        -> not compared
        # Sue: French x1, Italian x1 (tie) -> favourites French and Italian, 50%
        #                                     shares French with Tom    -> difference 16.67
        black_games = [
            ("Tom", "French Defense"), ("Tom", "French Defense"), ("Tom", "Sicilian Defense"),
            ("Pam", "French Defense"),
            ("Quinn", "French Defense"), ("Quinn", "French Defense"),
            ("Quinn", "French Defense"), ("Quinn", "Italian Game"),
            ("Rob", "Sicilian Defense"), ("Rob", "Sicilian Defense"),
            ("Sue", "French Defense"), ("Sue", "Italian Game"),
        ]
        build_database(self.db_path, [
            game("White", black, opening=opening) for black, opening in black_games
        ])

    def test_only_players_sharing_a_favourite_are_compared(self):
        results = find_similar_players(self.db_path, "Tom", SIMILARITY_METRICS["black-openings"])
        self.assertResults(results, [("Quinn", 8.33), ("Sue", 16.67), ("Pam", 33.33)])

    def test_player_with_no_black_games(self):
        with self.assertRaises(ValueError):
            find_similar_players(self.db_path, "White", SIMILARITY_METRICS["black-openings"])


class TestFindSimilarPlayers(SimilarityTestCase):
    def test_unknown_player(self):
        build_database(self.db_path, [game("Tom", "Ann")])
        with self.assertRaises(PlayerNotFoundError):
            find_similar_players(self.db_path, "Nobody", SIMILARITY_METRICS["time-formats"])

    def test_new_metric_works_without_changing_ranking_function(self):
        # A made-up metric: players are similar if they played a similar number of games.
        class GameCountSimilarity:
            no_profile_message = "{name} has no games."

            def build_profiles(self, connection):
                rows = connection.execute(
                    """
                    SELECT players.name, COUNT(*)
                    FROM games
                    JOIN players ON players.player_id IN (games.white_player_id, games.black_player_id)
                    GROUP BY players.name
                    """
                )
                return dict(rows)

            def distance(self, profile_a, profile_b):
                return abs(profile_a - profile_b)

        # Tom 3 games, Ann 2, Ben 1, Cat 2
        build_database(self.db_path, [
            game("Tom", "Ann"), game("Tom", "Ann"), game("Tom", "Ben"), game("Cat", "Cat2"),
            game("Cat", "Cat2"),
        ])

        results = find_similar_players(self.db_path, "Tom", GameCountSimilarity())
        self.assertResults(results, [("Ann", 1), ("Cat", 1), ("Cat2", 1), ("Ben", 2)])

    def test_repeated_search_reuses_profiles(self):
        build_database(self.db_path, [
            game("Tom", "Ann", "bullet"),
            game("Tom", "Ann", "blitz"),
        ])

        metric = SIMILARITY_METRICS["time-formats"]
        profile_cache = {}

        with patch.object(
            metric,
            "build_profiles",
            wraps=metric.build_profiles,
        ) as build_profiles:
            first = find_similar_players(
                self.db_path, "Tom", metric, profile_cache=profile_cache
            )
            second = find_similar_players(
                self.db_path, "Tom", metric, profile_cache=profile_cache
            )

        self.assertEqual(first, second)
        self.assertEqual(build_profiles.call_count, 1)
    def test_different_metrics_build_separate_profiles(self):
        build_database(self.db_path, [
            game("Ann", "Tom", "blitz", "Italian Game"),
            game("Bob", "Tom", "bullet", "French Defense"),
        ])

        time_metric = SIMILARITY_METRICS["time-formats"]
        opening_metric = SIMILARITY_METRICS["black-openings"]
        profile_cache = {}

        with patch.object(
            time_metric,
            "build_profiles",
            wraps=time_metric.build_profiles,
        ) as build_time, patch.object(
            opening_metric,
            "build_profiles",
            wraps=opening_metric.build_profiles,
        ) as build_openings:
            find_similar_players(
                self.db_path, "Tom", time_metric,
                profile_cache=profile_cache,
            )
            find_similar_players(
                self.db_path, "Tom", opening_metric,
                profile_cache=profile_cache,
            )

        self.assertEqual(build_time.call_count, 1)
        self.assertEqual(build_openings.call_count, 1)

    def test_cache_is_refreshed_when_database_changes(self):
        build_database(self.db_path, [
            game("Tom", "Ann", "blitz"),
        ])

        metric = SIMILARITY_METRICS["time-formats"]
        profile_cache = {}

        with patch.object(
            metric,
            "build_profiles",
            wraps=metric.build_profiles,
        ) as build_profiles:
            first = find_similar_players(
                self.db_path, "Tom", metric,
                profile_cache=profile_cache,
            )

            # Add another game to the same database.
            build_database(self.db_path, [
                game("Tom", "Bob", "rapid"),
            ])

            second = find_similar_players(
                self.db_path, "Tom", metric,
                profile_cache=profile_cache,
            )

        self.assertEqual(build_profiles.call_count, 2)
        self.assertNotIn("Bob", [name for name, _ in first])
        self.assertIn("Bob", [name for name, _ in second])
    def test_different_databases_use_separate_profiles(self):
        other_path = self.db_path.parent / "other.sqlite3"

        build_database(self.db_path, [
            game("Tom", "Ann", "blitz"),
        ])
        build_database(other_path, [
            game("Tom", "Bob", "rapid"),
        ])

        metric = SIMILARITY_METRICS["time-formats"]
        profile_cache = {}

        with patch.object(
            metric,
            "build_profiles",
            wraps=metric.build_profiles,
        ) as build_profiles:
            first = find_similar_players(
                self.db_path, "Tom", metric,
                profile_cache=profile_cache,
            )
            second = find_similar_players(
                other_path, "Tom", metric,
                profile_cache=profile_cache,
            )

        self.assertEqual(build_profiles.call_count, 2)
        self.assertEqual([name for name, _ in first], ["Ann"])
        self.assertEqual([name for name, _ in second], ["Bob"])

if __name__ == "__main__":
    unittest.main()