import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing

import zstandard

from chess_analytics.preprocessing import preprocess


# One complete game in PGN format.
VALID_GAME = """\
[Event "Rated Blitz game"]
[Site "https://example.com/game"]
[Date "2026.08.01"]
[Round "-"]
[White "Alice"]
[Black "Bob"]
[Result "1-0"]
[UTCDate "2026.08.01"]
[UTCTime "12:30:45"]
[WhiteElo "1500"]
[BlackElo "1600"]
[WhiteRatingDiff "+5"]
[BlackRatingDiff "-5"]
[Opening "Italian Game: Classical Variation"]
[TimeControl "300+0"]

1. e4 e5 1-0

"""


class TestPreprocessIntegration(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp_dir.name)
        self.raw_path = self.directory / "input.pgn.zst"
        self.output_path = self.directory / "output.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_compressed(self, text):
        compressed = zstandard.ZstdCompressor().compress(
            text.encode("utf-8")
        )
        self.raw_path.write_bytes(compressed)

    def test_creates_database_from_compressed_game(self):
        self.write_compressed(VALID_GAME)

        summary = preprocess(self.raw_path, self.output_path)

        self.assertEqual(
            summary,
            {"games_saved": 1, "games_excluded": 0},
        )
        self.assertTrue(self.output_path.exists())

        with closing(sqlite3.connect(self.output_path)) as connection:
            row = connection.execute(
                """
                SELECT game_rating, time_control, played_at
                FROM games
                """
            ).fetchone()

        self.assertEqual(row, (1550.0, "blitz", "2026-08-01T12:30:45Z"))

    def test_existing_output_is_not_overwritten(self):
        self.write_compressed(VALID_GAME)
        original_contents = b"existing file"
        self.output_path.write_bytes(original_contents)

        with self.assertRaises(FileExistsError):
            preprocess(self.raw_path, self.output_path)

        self.assertEqual(self.output_path.read_bytes(), original_contents)

    def test_failure_does_not_leave_output_or_temporary_database(self):
        invalid_game = VALID_GAME.replace(
            '[WhiteElo "1500"]',
            '[WhiteElo "invalid"]',
        )
        self.write_compressed(invalid_game)

        with self.assertRaises(ValueError):
            preprocess(self.raw_path, self.output_path)

        self.assertFalse(self.output_path.exists())
        self.assertEqual(list(self.directory.glob("chess-*.sqlite3")), [])

    def test_excludes_correspondence_game(self):
        correspondence_game = VALID_GAME.replace(
            '[TimeControl "300+0"]',
            '[TimeControl "-"]',
        )
        self.write_compressed(correspondence_game)

        summary = preprocess(self.raw_path, self.output_path)

        self.assertEqual(
            summary,
            {"games_saved": 0, "games_excluded": 1},
        )


if __name__ == "__main__":
    unittest.main()