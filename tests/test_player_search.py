import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from chess_analytics.database import create_tables
from chess_analytics.gui import find_player_suggestions


class TestPlayerSuggestions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'players.sqlite3'
        with closing(sqlite3.connect(self.path)) as connection:
            create_tables(connection)
            names = ['Alice', 'ALINA', 'Bob', 'A_One', 'A%Two']
            names += [f'User{i:03}' for i in range(120)]
            connection.executemany('INSERT INTO players(name) VALUES (?)',
                                   [(name,) for name in names])
            connection.commit()

    def tearDown(self):
        self.temp.cleanup()

    def test_blank_returns_at_most_one_hundred(self):
        self.assertEqual(len(find_player_suggestions(self.path, '')), 100)

    def test_prefix_is_case_insensitive_and_not_substring(self):
        self.assertEqual(find_player_suggestions(self.path, 'ali'), ['Alice', 'ALINA'])
        self.assertEqual(find_player_suggestions(self.path, 'lice'), [])

    def test_wildcard_characters_are_literal(self):
        self.assertEqual(find_player_suggestions(self.path, 'A_'), ['A_One'])
        self.assertEqual(find_player_suggestions(self.path, 'A%'), ['A%Two'])

    def test_missing_database_is_not_created(self):
        missing = self.path.parent / 'missing.sqlite3'
        with self.assertRaises(FileNotFoundError):
            find_player_suggestions(missing, '')
        self.assertFalse(missing.exists())


if __name__ == '__main__':
    unittest.main()
