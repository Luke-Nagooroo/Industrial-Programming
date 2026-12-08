"""Command-line interface for the chess analytics app."""

import argparse
import sqlite3

import matplotlib.pyplot as plt
import zstandard

from chess_analytics.analysis import TIME_CONTROLS, most_improved, opening_popularity
from chess_analytics.preprocessing import preprocess
from chess_analytics.similarity import SIMILARITY_METRICS, find_similar_players

# Errors that just mean bad input or a bad file, shown as a short message
EXPECTED_ERRORS = (OSError, ValueError, sqlite3.Error)


def build_parser():
    """Set up all the command-line options."""
    parser = argparse.ArgumentParser(
        description="Analyse Lichess chess-game data."
    )

    # Preprocessing options
    parser.add_argument("--raw-data", help="Path to a compressed PGN file.")
    parser.add_argument("--outfile", help="Path for the processed database.")

    # Analysis options
    parser.add_argument(
        "--datafile",
        help="Path to the processed SQLite database.",
    )
    parser.add_argument(
        "--popular-openings",
        action="store_true",
        help="Show opening popularity.",
    )
    parser.add_argument(
        "--time-control",
        choices=TIME_CONTROLS,
        help="Filter by time control.",
    )
    parser.add_argument(
        "--min-rating",
        type=int,
        help="Minimum game rating.",
    )
    parser.add_argument(
        "--max-rating",
        type=int,
        help="Maximum game rating.",
    )
    parser.add_argument(
        "--top10",
        action="store_true",
        help="Show the ten most-improved players.",
    )
    parser.add_argument(
        "--players-similar-to",
        help="Find players similar to this player.",
    )
    parser.add_argument(
        "--time-formats",
        action="store_true",
        help="Compare players by their preferred time formats.",
    )
    parser.add_argument(
        "--black-openings",
        action="store_true",
        help="Compare players by their favourite opening as black.",
    )
    return parser


def check_options(parser, args):
    """Stop with an error if the options don't make sense together."""
    preprocessing_selected = args.raw_data is not None or args.outfile is not None

    # Only one task is allowed per run
    tasks_selected = sum([
        preprocessing_selected,
        args.popular_openings,
        args.top10,
        args.players_similar_to is not None,
    ])
    if tasks_selected > 1:
        parser.error("Choose only one task at a time.")

    # Make sure the extra options are only used with the task they belong to
    if (args.min_rating is not None or args.max_rating is not None) and not args.popular_openings:
        parser.error(
            "--min-rating and --max-rating can only be used "
            "with --popular-openings."
        )
    if (args.time_formats or args.black_openings) and args.players_similar_to is None:
        parser.error(
            "--time-formats and --black-openings require "
            "--players-similar-to."
        )
    if preprocessing_selected and args.datafile is not None:
        parser.error(
            "--datafile is for analysis; preprocessing uses "
            "--raw-data and --outfile."
        )
    if args.time_control is not None and not (args.popular_openings or args.top10):
        parser.error(
            "--time-control can only be used with "
            "--popular-openings or --top10."
        )


def show_popular_openings(parser, args):
    """Print the popular openings and show them as a bar chart."""
    if args.datafile is None:
        parser.error("--popular-openings requires --datafile.")

    try:
        openings = opening_popularity(
            args.datafile,
            time_control=args.time_control,
            min_rating=args.min_rating,
            max_rating=args.max_rating,
        )
    except EXPECTED_ERRORS as error:
        parser.exit(status=1, message=f"Error: {error}\n")

    if not openings:
        print("No openings found for those filters.")
        return

    for name, percentage in openings:
        print(f"{name}: {percentage:.2f}%")

    names = [name for name, _ in openings]
    percentages = [percentage for _, percentage in openings]
    plt.bar(names, percentages)
    plt.xlabel("Opening")
    plt.ylabel("Percentage of games")
    plt.title("Opening popularity")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.show()


def show_most_improved(parser, args):
    """Print the ten most improved players for a time control."""
    if args.datafile is None:
        parser.error("--top10 requires --datafile.")
    if args.time_control is None:
        parser.error("--top10 requires --time-control.")

    try:
        players = most_improved(args.datafile, args.time_control)
    except EXPECTED_ERRORS as error:
        parser.exit(status=1, message=f"Error: {error}\n")

    if not players:
        print("No players found for that time control.")
        return

    for player in players:
        print(
            f"{player['name']}: "
            f"{player['start_rating']} -> {player['final_rating']} "
            f"(change: {player['change']:+}, "
            f"games: {player['games']})"
        )


def show_similar_players(parser, args):
    """Print the players most similar to the chosen player."""
    if args.datafile is None:
        parser.error("--players-similar-to requires --datafile.")
    if args.time_formats == args.black_openings:
        parser.error("Choose exactly one of --time-formats or --black-openings.")

    if args.time_formats:
        metric = SIMILARITY_METRICS["time-formats"]
    else:
        metric = SIMILARITY_METRICS["black-openings"]

    try:
        players = find_similar_players(args.datafile, args.players_similar_to, metric)
    except EXPECTED_ERRORS as error:
        parser.exit(status=1, message=f"Error: {error}\n")

    if not players:
        print("No comparable players found.")
        return

    for name, distance in players:
        print(f"{name}: distance {distance:.2f}")


def run_preprocessing(parser, args):
    """Turn the raw file into a database and print how many games were saved."""
    if args.raw_data is None or args.outfile is None:
        parser.error("Preprocessing requires both --raw-data and --outfile.")

    try:
        summary = preprocess(args.raw_data, args.outfile)
    except zstandard.ZstdError as error:
        parser.exit(status=1, message=f"Error: invalid or corrupt compressed file: {error}\n")
    except KeyError as error:
        parser.exit(status=1, message=f"Error: missing required game header: {error}\n")
    except EXPECTED_ERRORS as error:
        parser.exit(status=1, message=f"Error: {error}\n")

    print(f"Games saved: {summary['games_saved']:,}")
    print(f"Games excluded: {summary['games_excluded']:,}")


def main(argv=None):
    """Check the command-line options, then run the chosen task."""
    parser = build_parser()
    args = parser.parse_args(argv)
    check_options(parser, args)

    if args.popular_openings:
        show_popular_openings(parser, args)
    elif args.top10:
        show_most_improved(parser, args)
    elif args.players_similar_to is not None:
        show_similar_players(parser, args)
    else:
        # No analysis task was picked, so this must be preprocessing
        run_preprocessing(parser, args)
