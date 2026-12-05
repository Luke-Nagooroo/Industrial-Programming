import argparse
import zstandard
from chess_analytics.preprocessing import preprocess
from chess_analytics.analysis import opening_popularity, most_improved
import matplotlib.pyplot as plt
from chess_analytics.similarity import (
    SIMILARITY_METRICS,
    find_similar_players,
)
import sqlite3

def build_parser():
    parser = argparse.ArgumentParser(
        description="Analyse Lichess chess-game data."
    )

    parser.add_argument("--raw-data", help="Path to a compressed PGN file.")
    parser.add_argument("--outfile", help="Path for the processed database.")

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
        choices=["bullet", "blitz", "rapid"],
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

def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    preprocessing_selected = (
        args.raw_data is not None or args.outfile is not None
    )

    tasks_selected = sum([
        preprocessing_selected,
        args.popular_openings,
        args.top10,
        args.players_similar_to is not None,
    ])

    if tasks_selected > 1:
        parser.error("Choose only one task at a time.")

    rating_filter_selected = (
        args.min_rating is not None or args.max_rating is not None
    )

    if rating_filter_selected and not args.popular_openings:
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
    if args.time_control is not None and not (
        args.popular_openings or args.top10
        ):
        parser.error(
            "--time-control can only be used with "
            "--popular-openings or --top10."
        )
    if args.popular_openings:                         # add
        if args.datafile is None:                     # add
            parser.error("--popular-openings requires --datafile.")  # add

        try:
            openings = opening_popularity(
                args.datafile,
                time_control=args.time_control,
                min_rating=args.min_rating,
                max_rating=args.max_rating,
            )
        except (OSError, ValueError, sqlite3.Error) as error:
            parser.exit(status=1, message=f"Error: {error}\n")

        for name, percentage in openings:
            print(f"{name}: {percentage:.2f}%")

        if not openings:
            print("No openings found for those filters.")
        else:
            names = [name for name, percentage in openings]
            percentages = [percentage for name, percentage in openings]

            plt.bar(names, percentages)
            plt.xlabel("Opening")
            plt.ylabel("Percentage of games")
            plt.title("Opening popularity")
            plt.xticks(rotation=45, ha="right")
            plt.tight_layout()
            plt.show()

    elif args.top10:
        if args.datafile is None:
            parser.error("--top10 requires --datafile.")

        if args.time_control is None:
            parser.error("--top10 requires --time-control.")

        try:
            players = most_improved(args.datafile, args.time_control)
        except (OSError, ValueError, sqlite3.Error) as error:
            parser.exit(status=1, message=f"Error: {error}\n")

        if not players:
            print("No players found for that time control.")
        else:
            for player in players:
                print(
                    f"{player['name']}: "
                    f"{player['start_rating']} → {player['final_rating']} "
                    f"(change: {player['change']:+}, "
                    f"games: {player['games']})"
                )
    elif args.players_similar_to is not None:
        if args.datafile is None:
            parser.error("--players-similar-to requires --datafile.")

        if args.time_formats == args.black_openings:
            parser.error(
                "Choose exactly one of --time-formats or --black-openings."
            )

        if args.time_formats:
            metric = SIMILARITY_METRICS["time-formats"]
        else:
            metric = SIMILARITY_METRICS["black-openings"]

        try:
            players = find_similar_players(
                args.datafile,
                args.players_similar_to,
                metric,
            )
        except (OSError, ValueError, sqlite3.Error) as error:
            parser.exit(status=1, message=f"Error: {error}\n")

        if not players:
            print("No comparable players found.")
        else:
            for name, distance in players:
                print(f"{name}: distance {distance:.2f}")
    else:
        if args.raw_data is None or args.outfile is None:
            parser.error(
                "Preprocessing requires both --raw-data and --outfile."
            )

        try:
            summary = preprocess(args.raw_data, args.outfile)
        except zstandard.ZstdError as error:
            parser.exit(
                status=1,
                message=f"Error: invalid or corrupt compressed file: {error}\n",
            )
        except KeyError as error:
            parser.exit(
                status=1,
                message=f"Error: missing required game header: {error}\n",
            )
        except (OSError, ValueError, sqlite3.Error) as error:
            parser.exit(status=1, message=f"Error: {error}\n")

        print(f"Games saved: {summary['games_saved']:,}")
        print(f"Games excluded: {summary['games_excluded']:,}")