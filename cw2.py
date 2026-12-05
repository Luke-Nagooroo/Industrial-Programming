import sys

from chess_analytics import cli, gui


if __name__ == "__main__":
    if len(sys.argv) == 1:
        gui.main()
    else:
        cli.main()