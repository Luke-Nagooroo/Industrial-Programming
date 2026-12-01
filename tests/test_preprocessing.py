import unittest

from chess_analytics.preprocessing import process_headers


def make_headers(**changes):
    """Make a valid set of headers, with optional values changed."""
    headers = {
        "White": "Alice",
        "Black": "Bob",
        "WhiteElo": "1500",
        "BlackElo": "1601",
        "WhiteRatingDiff": "+5",
        "BlackRatingDiff": "-7",
        "Opening": "Italian Game: Classical Variation",
        "TimeControl": "300+0",
        "UTCDate": "2026.08.01",
        "UTCTime": "12:30:45",
    }
    headers.update(changes)
    return headers


class TestPreprocessing(unittest.TestCase):
    def test_time_control_boundaries(self):
        cases = [
            ("29+0", None),
            ("30+0", "bullet"),
            ("179+0", "bullet"),
            ("180+0", "blitz"),
            ("479+0", "blitz"),
            ("480+0", "rapid"),
            ("1499+0", "rapid"),
            ("1500+0", None),
        ]

        for value, expected in cases:
            with self.subTest(time_control=value):
                game = process_headers(make_headers(TimeControl=value))
                self.assertEqual(game["time_control"], expected)

    def test_increment_contributes_to_duration(self):
        # 60 + (40 × 3) = 180 seconds, the start of blitz.
        game = process_headers(make_headers(TimeControl="60+3"))
        self.assertEqual(game["time_control"], "blitz")

    def test_correspondence_time_control_is_excluded(self):
        game = process_headers(make_headers(TimeControl="-"))
        self.assertIsNone(game["time_control"])

    def test_player_names_and_ratings(self):
        game = process_headers(make_headers())

        self.assertEqual(game["white_name"], "Alice")
        self.assertEqual(game["black_name"], "Bob")
        self.assertEqual(game["white_rating_before"], 1500)
        self.assertEqual(game["black_rating_before"], 1601)
        self.assertEqual(game["white_rating_after"], 1505)
        self.assertEqual(game["black_rating_after"], 1594)
        self.assertEqual(game["game_rating"], 1550.5)

    def test_missing_rating_changes_are_unknown(self):
        headers = make_headers()
        del headers["WhiteRatingDiff"]
        del headers["BlackRatingDiff"]

        game = process_headers(headers)

        self.assertIsNone(game["white_rating_after"])
        self.assertIsNone(game["black_rating_after"])

    def test_zero_rating_change_is_not_missing(self):
        game = process_headers(
            make_headers(WhiteRatingDiff="0", BlackRatingDiff="0")
        )

        self.assertEqual(game["white_rating_after"], 1500)
        self.assertEqual(game["black_rating_after"], 1601)

    def test_opening_variation_is_removed(self):
        game = process_headers(make_headers())
        self.assertEqual(game["opening"], "Italian Game")

    def test_opening_without_variation_is_preserved(self):
        game = process_headers(make_headers(Opening="Modern Defense"))
        self.assertEqual(game["opening"], "Modern Defense")

    def test_unknown_opening_is_none(self):
        for value in ("?", "", "   "):
            with self.subTest(opening=value):
                game = process_headers(make_headers(Opening=value))
                self.assertIsNone(game["opening"])

        headers = make_headers()
        del headers["Opening"]
        self.assertIsNone(process_headers(headers)["opening"])

    def test_timestamp_is_combined_and_formatted_as_utc(self):
        game = process_headers(make_headers())
        self.assertEqual(game["played_at"], "2026-08-01T12:30:45Z")

    def test_invalid_rating_raises_error(self):
        headers = make_headers(WhiteElo="not-a-rating")

        with self.assertRaises(ValueError):
            process_headers(headers)


if __name__ == "__main__":
    unittest.main()