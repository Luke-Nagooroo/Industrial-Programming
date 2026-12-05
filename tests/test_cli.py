import unittest
from unittest.mock import patch

from chess_analytics.cli import main


class TestPreprocessingCLI(unittest.TestCase):
    @patch("chess_analytics.cli.preprocess")
    def test_calls_preprocess_with_both_paths(self, mock_preprocess):
        mock_preprocess.return_value = {
            "games_saved": 20,
            "games_excluded": 0,
        }

        main([
            "--raw-data=input.pgn.zst",
            "--outfile=output.sqlite3",
        ])

        mock_preprocess.assert_called_once_with(
            "input.pgn.zst", "output.sqlite3"
        )

    @patch("chess_analytics.cli.preprocess")
    def test_missing_output_is_rejected(self, mock_preprocess):
        with self.assertRaises(SystemExit) as result:
            main(["--raw-data=input.pgn.zst"])

        self.assertNotEqual(result.exception.code, 0)
        mock_preprocess.assert_not_called()

    @patch("chess_analytics.cli.preprocess")
    def test_existing_output_reports_error(self, mock_preprocess):
        mock_preprocess.side_effect = FileExistsError("output already exists")

        with self.assertRaises(SystemExit) as result:
            main([
                "--raw-data=input.pgn.zst",
                "--outfile=output.sqlite3",
            ])

        self.assertNotEqual(result.exception.code, 0)


if __name__ == "__main__":
    unittest.main()