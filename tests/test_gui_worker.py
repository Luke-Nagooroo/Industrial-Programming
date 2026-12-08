import threading
import unittest
from unittest.mock import Mock, patch

from chess_analytics import gui


class TestMostImprovedWorker(unittest.TestCase):
    def test_worker_calculates_off_the_caller_thread(self):
        result = {}
        caller = threading.get_ident()
        with patch.object(gui, 'most_improved', side_effect=lambda *_: threading.get_ident()):
            worker = threading.Thread(target=gui.run_most_improved,
                                      args=('sample.sqlite3', 'blitz', result))
            worker.start()
            worker.join(timeout=5)
        self.assertFalse(worker.is_alive())
        self.assertNotEqual(result['players'], caller)

    def test_worker_records_errors(self):
        result = {}
        with patch.object(gui, 'most_improved', side_effect=ValueError('bad database')):
            gui.run_most_improved('sample.sqlite3', 'blitz', result)
        self.assertEqual(str(result['error']), 'bad database')

    def test_completed_worker_displays_results_and_reenables_button(self):
        window, worker, message, table, button, database, time_box = (Mock() for _ in range(7))
        worker.is_alive.return_value = False
        database.cget.return_value = 'sample.sqlite3'
        time_box.get.return_value = 'blitz'
        players = [{'name': 'Alice', 'start_rating': 1000, 'final_rating': 1010,
                    'change': 10, 'games': 1}]
        with patch.object(gui, 'fill_table') as fill:
            gui.check_most_improved(window, worker, {'players': players}, message, table, button,
                                    database, 'sample.sqlite3', time_box, 'blitz')
        fill.assert_called_once_with(table, players)
        button.config.assert_called_with(state='normal')

    def test_running_worker_schedules_poll_without_touching_results(self):
        window, worker, message, table, button, database, time_box = (Mock() for _ in range(7))
        worker.is_alive.return_value = True
        gui.check_most_improved(window, worker, {}, message, table, button,
                                database, 'sample.sqlite3', time_box, 'blitz')
        window.after.assert_called_once()
        button.config.assert_not_called()

    def test_changed_selection_does_not_display_old_results(self):
        window, worker, message, table, button, database, time_box = (Mock() for _ in range(7))
        worker.is_alive.return_value = False
        database.cget.return_value = 'sample.sqlite3'
        time_box.get.return_value = 'rapid'
        with patch.object(gui, 'fill_table') as fill:
            gui.check_most_improved(window, worker, {'players': [{'name': 'Alice'}]},
                                    message, table, button, database, 'sample.sqlite3',
                                    time_box, 'blitz')
        fill.assert_not_called()
        message.config.assert_called_with(text='Selection changed. Please search again.')

    def test_changed_database_does_not_display_old_results(self):
        window, worker, message, table, button, database, time_box = (Mock() for _ in range(7))
        worker.is_alive.return_value = False
        database.cget.return_value = 'other.sqlite3'
        time_box.get.return_value = 'blitz'
        with patch.object(gui, 'fill_table') as fill:
            gui.check_most_improved(window, worker, {'players': [{'name': 'Alice'}]},
                                    message, table, button, database, 'sample.sqlite3',
                                    time_box, 'blitz')
        fill.assert_not_called()


class TestSimilarityWorker(unittest.TestCase):
    def test_worker_records_results(self):
        result = {}
        metric = object()
        with patch.object(gui, 'find_similar_players', return_value=[('Bob', 2.0)]) as find:
            gui.run_similarity('sample.sqlite3', 'Alice', metric, result)
        find.assert_called_once_with('sample.sqlite3', 'Alice', metric, profile_cache=None)
        self.assertEqual(result['players'], [('Bob', 2.0)])

    def test_worker_records_errors(self):
        result = {}
        with patch.object(gui, 'find_similar_players', side_effect=ValueError('bad player')):
            gui.run_similarity('sample.sqlite3', 'Alice', object(), result)
        self.assertEqual(str(result['error']), 'bad player')

    def test_completed_worker_displays_results(self):
        window, worker, message, table, button, database, player_box, metric_box = (Mock() for _ in range(8))
        worker.is_alive.return_value = False
        database.cget.return_value = 'sample.sqlite3'
        player_box.get.return_value = 'Alice'
        metric_box.get.return_value = 'time-formats'
        with patch.object(gui, 'fill_similar_table') as fill:
            gui.check_similarity(window, worker, {'players': [('Bob', 2.0)]},
                                 message, table, button, database, 'sample.sqlite3',
                                 player_box, 'Alice', metric_box, 'time-formats')
        fill.assert_called_once_with(table, [('Bob', 2.0)])
        button.config.assert_called_with(state='normal')

    def test_results_from_previous_database_are_not_displayed(self):
        window, worker, message, table, button, database, player_box, metric_box = (Mock() for _ in range(8))
        worker.is_alive.return_value = False
        database.cget.return_value = 'different.sqlite3'
        with patch.object(gui, 'fill_similar_table') as fill:
            gui.check_similarity(window, worker, {'players': [('Bob', 2.0)]},
                                 message, table, button, database, 'sample.sqlite3',
                                 player_box, 'Alice', metric_box, 'time-formats')
        fill.assert_not_called()
        button.config.assert_called_with(state='normal')
    def test_worker_passes_shared_cache_to_analysis(self):
        result = {}
        metric = object()
        profile_cache = {}

        with patch.object(
            gui,
            "find_similar_players",
            return_value=[("Bob", 2.0)],
        ) as find:
            gui.run_similarity(
                "sample.sqlite3", "Alice", metric, result, profile_cache
            )

        find.assert_called_once_with(
            "sample.sqlite3",
            "Alice",
            metric,
            profile_cache=profile_cache,
        )

    def test_changed_player_or_metric_does_not_display_old_results(self):
        for changed_player, changed_metric in [('Bob', 'time-formats'),
                                               ('Alice', 'black-openings')]:
            with self.subTest(player=changed_player, metric=changed_metric):
                window, worker, message, table, button, database, player_box, metric_box = (
                    Mock() for _ in range(8)
                )
                worker.is_alive.return_value = False
                database.cget.return_value = 'sample.sqlite3'
                player_box.get.return_value = changed_player
                metric_box.get.return_value = changed_metric
                with patch.object(gui, 'fill_similar_table') as fill:
                    gui.check_similarity(window, worker, {'players': [('Bob', 2.0)]},
                                         message, table, button, database, 'sample.sqlite3',
                                         player_box, 'Alice', metric_box, 'time-formats')
                fill.assert_not_called()
                message.config.assert_called_with(text='Selection changed. Please search again.')

if __name__ == '__main__':
    unittest.main()
