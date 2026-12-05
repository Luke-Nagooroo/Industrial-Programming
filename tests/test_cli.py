import unittest
from unittest.mock import patch
import tempfile
from pathlib import Path
from chess_analytics.cli import main
import zstandard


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

    @patch("chess_analytics.cli.plt.show")
    @patch("chess_analytics.cli.opening_popularity")
    def test_opening_popularity_calls_analysis(self, mock_analysis, mock_show):
        mock_analysis.return_value = [("Italian Game", 25.0)]

        main([
            "--datafile=games.sqlite3",
            "--popular-openings",
            "--time-control=blitz",
            "--min-rating=1200",
        ])

        mock_analysis.assert_called_once_with(
            "games.sqlite3",
            time_control="blitz",
            min_rating=1200,
            max_rating=None,
        )
        mock_show.assert_called_once()

    @patch("chess_analytics.cli.opening_popularity")
    def test_opening_popularity_requires_database(self, mock_analysis):
        with self.assertRaises(SystemExit) as result:
            main(["--popular-openings"])

        self.assertNotEqual(result.exception.code, 0)
        mock_analysis.assert_not_called()

    @patch("chess_analytics.cli.most_improved")
    def test_top10_calls_analysis(self, mock_analysis):
        mock_analysis.return_value = [{
            "name": "Alice",
            "start_rating": 1500,
            "final_rating": 1520,
            "change": 20,
            "games": 4,
        }]

        main([
            "--datafile=games.sqlite3",
            "--top10",
            "--time-control=blitz",
        ])

        mock_analysis.assert_called_once_with("games.sqlite3", "blitz")

    @patch("chess_analytics.cli.most_improved")
    def test_top10_requires_time_control(self, mock_analysis):
        with self.assertRaises(SystemExit) as result:
            main(["--datafile=games.sqlite3", "--top10"])

        self.assertNotEqual(result.exception.code, 0)
        mock_analysis.assert_not_called()

    @patch("chess_analytics.cli.find_similar_players")
    def test_similarity_calls_selected_metric(self, mock_find):
        mock_find.return_value = [("Bob", 0.0)]

        main([
            "--datafile=games.sqlite3",
            "--players-similar-to=Alice",
            "--time-formats",
        ])

        from chess_analytics.similarity import SIMILARITY_METRICS

        mock_find.assert_called_once_with(
            "games.sqlite3",
            "Alice",
            SIMILARITY_METRICS["time-formats"],
        )

    @patch("chess_analytics.cli.find_similar_players")
    def test_similarity_requires_one_metric(self, mock_find):
        cases = [
            [],
            ["--time-formats", "--black-openings"],
        ]

        for metric_flags in cases:
            with self.subTest(metric_flags=metric_flags):
                with self.assertRaises(SystemExit) as result:
                    main([
                        "--datafile=games.sqlite3",
                        "--players-similar-to=Alice",
                        *metric_flags,
                    ])

                self.assertNotEqual(result.exception.code, 0)

        mock_find.assert_not_called()

    @patch("chess_analytics.cli.opening_popularity")
    @patch("chess_analytics.cli.most_improved")
    def test_conflicting_tasks_are_rejected(self, mock_top10, mock_openings):
        with self.assertRaises(SystemExit) as result:
            main([
                "--datafile=games.sqlite3",
                "--popular-openings",
                "--top10",
            ])

        self.assertNotEqual(result.exception.code, 0)
        mock_top10.assert_not_called()
        mock_openings.assert_not_called()

    def test_invalid_database_reports_error(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "not-a-database.txt"
            database_path.write_text("This is not a database.", encoding="utf-8")

            with self.assertRaises(SystemExit) as result:
                main([
                    f"--datafile={database_path}",
                    "--top10",
                    "--time-control=blitz",
                ])

            self.assertNotEqual(result.exception.code, 0)

    @patch("chess_analytics.cli.most_improved")
    def test_rating_filter_rejected_for_top10(self, mock_top10):
        with self.assertRaises(SystemExit) as result:
            main([
                "--datafile=games.sqlite3",
                "--top10",
                "--time-control=blitz",
                "--min-rating=2000",
            ])

        self.assertNotEqual(result.exception.code, 0)
        mock_top10.assert_not_called()

    @patch("chess_analytics.cli.most_improved")
    def test_similarity_flag_rejected_for_top10(self, mock_top10):
        with self.assertRaises(SystemExit) as result:
            main([
                "--datafile=games.sqlite3",
                "--top10",
                "--time-control=blitz",
                "--time-formats",
            ])

        self.assertNotEqual(result.exception.code, 0)
        mock_top10.assert_not_called()

    @patch("chess_analytics.cli.find_similar_players")
    def test_time_control_rejected_for_similarity(self, mock_find):
        with self.assertRaises(SystemExit) as result:
            main([
                "--datafile=games.sqlite3",
                "--players-similar-to=Alice",
                "--time-formats",
                "--time-control=blitz",
            ])

        self.assertNotEqual(result.exception.code, 0)
        mock_find.assert_not_called()

    @patch("chess_analytics.cli.preprocess")
    def test_datafile_rejected_for_preprocessing(self, mock_preprocess):
        with self.assertRaises(SystemExit) as result:
            main([
                "--raw-data=input.pgn.zst",
                "--outfile=output.sqlite3",
                "--datafile=games.sqlite3",
            ])

        self.assertNotEqual(result.exception.code, 0)
        mock_preprocess.assert_not_called()

    def test_corrupt_compressed_file_reports_error(self):
        with tempfile.TemporaryDirectory() as directory:
            raw_path = Path(directory) / "corrupt.pgn.zst"
            output_path = Path(directory) / "output.sqlite3"

            raw_path.write_bytes(b"This is not compressed data.")

            with self.assertRaises(SystemExit) as result:
                main([
                    f"--raw-data={raw_path}",
                    f"--outfile={output_path}",
                ])

            self.assertNotEqual(result.exception.code, 0)
            self.assertFalse(output_path.exists())

    def test_missing_required_header_reports_error(self):
        game = """\
                [Event "Rated Blitz game"]
                [White "Alice"]
                [Black "Bob"]
                [BlackElo "1600"]
                [Opening "Italian Game"]
                [TimeControl "300+0"]
                [UTCDate "2026.08.01"]
                [UTCTime "12:00:00"]

                1. e4 e5 *

                """

        with tempfile.TemporaryDirectory() as directory:
            raw_path = Path(directory) / "missing-header.pgn.zst"
            output_path = Path(directory) / "output.sqlite3"

            compressed = zstandard.ZstdCompressor().compress(
                game.encode("utf-8")
            )
            raw_path.write_bytes(compressed)

            with self.assertRaises(SystemExit) as result:
                main([
                    f"--raw-data={raw_path}",
                    f"--outfile={output_path}",
                ])

            self.assertNotEqual(result.exception.code, 0)
            self.assertFalse(output_path.exists())
if __name__ == "__main__":
    unittest.main()