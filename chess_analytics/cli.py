import argparse

from chess_analytics.preprocessing import preprocess


def build_parser():
    parser = argparse.ArgumentParser(
        description="Analyse Lichess chess-game data."
    )

    parser.add_argument("--raw-data", help="Path to a compressed PGN file.")
    parser.add_argument("--outfile", help="Path for the processed database.")

    return parser

def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.raw_data is None or args.outfile is None:
        parser.error("Preprocessing requires both --raw-data and --outfile.")

    try:
        summary = preprocess(args.raw_data, args.outfile)
    except (OSError, ValueError) as error:
        parser.exit(status=1, message=f"Error: {error}\n")

    print(f"Games saved: {summary['games_saved']:,}")
    print(f"Games excluded: {summary['games_excluded']:,}")