"""Tkinter window for the chess analytics app.

Slow tasks run in the background so the window doesn't freeze, and a
"check" function shows the result once each one is done.
"""

import sqlite3
import threading
import tkinter as tk
from contextlib import closing
from tkinter import filedialog
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from chess_analytics.analysis import TIME_CONTROLS, most_improved, open_database, opening_popularity
from chess_analytics.preprocessing import preprocess
from chess_analytics.similarity import SIMILARITY_METRICS, find_similar_players

# Text shown before the user picks a file
NO_DATABASE = "No database chosen"
NO_RAW_FILE = "No raw file chosen"
NO_OUTPUT_FILE = "No save location chosen"


def choose_database(label, on_change=None):
    """Let the user pick the database file, then run on_change if given."""
    path = filedialog.askopenfilename(filetypes=[("Database files", "*.sqlite3 *.db")])
    if path:
        label.config(text=path)
        if on_change is not None:
            on_change()


def choose_raw_file(label):
    """Let the user pick the raw .zst file to preprocess."""
    path = filedialog.askopenfilename(filetypes=[("Compressed files", "*.zst")])
    if path:
        label.config(text=path)


def choose_output_file(label):
    """Let the user pick where the new database gets saved."""
    path = filedialog.asksaveasfilename(defaultextension=".sqlite3",
                                        filetypes=[("Database files", "*.sqlite3")])
    if path:
        label.config(text=path)


def run_preprocessing(raw_path, output_path, result):
    """Run preprocessing in the background and store the result."""
    try:
        result["summary"] = preprocess(raw_path, output_path)
    except Exception as error:
        result["error"] = error


def check_preprocessing(window, thread, result, output_path, database_label,
                        message_label, bar, start_button):
    """Wait for preprocessing to finish, then show how it went."""
    # Still running, so check again in a moment
    if thread.is_alive():
        window.after(200, lambda: check_preprocessing(window, thread, result, output_path,
                                                      database_label, message_label,
                                                      bar, start_button))
        return

    bar.stop()
    start_button.config(state="normal")
    if "error" in result:
        message_label.config(text=f"Preprocessing failed: {result['error']}")
    elif result["summary"]["games_saved"] == 0:
        message_label.config(text="No games were saved, so the database is not usable.")
    else:
        saved = result["summary"]["games_saved"]
        excluded = result["summary"]["games_excluded"]
        message_label.config(text=f"Done. {saved} games saved, {excluded} excluded.")
        database_label.config(text=output_path)


def start_preprocessing(window, raw_label, output_label, database_label,
                        message_label, bar, start_button):
    """Start preprocessing once both files have been chosen."""
    raw_path = raw_label.cget("text")
    output_path = output_label.cget("text")

    if raw_path == NO_RAW_FILE:
        message_label.config(text="Please choose a raw file.")
        return
    if output_path == NO_OUTPUT_FILE:
        message_label.config(text="Please choose where to save the database.")
        return

    result = {}
    thread = threading.Thread(target=run_preprocessing, args=(raw_path, output_path, result))
    thread.start()
    message_label.config(text="Working...")
    start_button.config(state="disabled")
    bar.start()
    check_preprocessing(window, thread, result, output_path, database_label,
                        message_label, bar, start_button)


def read_rating(text, name):
    """Turn the rating text into a number, or None if the box is empty."""
    text = text.strip()
    if text == "":
        return None
    if not text.isdigit():
        raise ValueError(name + " rating must be a whole number.")
    return int(text)


def draw_chart(figure, canvas, openings):
    """Draw the opening popularity bar chart, or clear it if openings is empty."""
    figure.clear()
    if len(openings) > 0:
        axes = figure.add_subplot(111)
        axes.bar([name for name, _ in openings],
                 [percentage for _, percentage in openings])
        axes.set_xlabel("Opening")
        axes.set_ylabel("Percentage of games (%)")
        axes.tick_params(axis="x", labelrotation=45)
        for label in axes.get_xticklabels():
            label.set_horizontalalignment("right")
        figure.tight_layout()
    canvas.draw()


def show_openings(database_label, time_box, min_box, max_box, message_label,
                  figure, canvas):
    """Get the popular openings for the chosen filters and draw the chart."""
    draw_chart(figure, canvas, [])
    database_path = database_label.cget("text")
    time_control = time_box.get()

    if database_path == NO_DATABASE:
        message_label.config(text="Please choose a database.")
        return

    try:
        min_rating = read_rating(min_box.get(), "Minimum")
        max_rating = read_rating(max_box.get(), "Maximum")
    except ValueError as error:
        message_label.config(text=str(error))
        return

    if time_control == "all" or time_control == "":
        time_control = None

    try:
        openings = opening_popularity(database_path, time_control, min_rating, max_rating)
    except (OSError, sqlite3.Error, ValueError) as error:
        message_label.config(text=f"Could not show the openings: {error}")
        return

    if len(openings) == 0:
        message_label.config(text="No games match these choices.")
    else:
        draw_chart(figure, canvas, openings)
        message_label.config(text="")


def find_player_suggestions(database_path, prefix, limit=100):
    """Return up to 100 player names that start with what was typed."""
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    with closing(open_database(database_path)) as connection:
        rows = connection.execute(
            "SELECT name FROM players WHERE name LIKE ? ESCAPE '\\' "
            "ORDER BY name COLLATE NOCASE, name LIMIT ?",
            (escaped + "%", limit),
        ).fetchall()
    return [row[0] for row in rows]


class PlayerSearch:
    """Searches for player names as the user types in the similarity tab."""

    def __init__(self, window, database_label, player_box, message_label, names):
        """Store the widgets the search needs."""
        self.window = window
        self.database_label = database_label
        self.player_box = player_box
        self.message_label = message_label
        self.names = names
        self.generation = 0
        self.pending = None
        self.database_path = None

    def schedule(self, delay=300):
        """Start a new search after a short wait."""
        self.generation += 1
        generation = self.generation
        if self.pending is not None:
            self.window.after_cancel(self.pending)
            self.pending = None

        # Clear the player box if a different database was picked
        path = self.database_label.cget("text")
        if path != self.database_path:
            self.database_path = path
            self.player_box.set("")
        self.names.clear()
        self.player_box.config(values=[])
        if path == NO_DATABASE:
            self.message_label.config(text="Please choose a database.")
            return
        prefix = self.player_box.get()
        self.message_label.config(text="Searching players...")
        self.pending = self.window.after(
            delay, lambda: self.start(path, prefix, generation)
        )

    def start(self, path, prefix, generation):
        """Look up the names in the background."""
        self.pending = None
        result = {}

        def query():
            """Get the matching names from the database."""
            try:
                result["names"] = find_player_suggestions(path, prefix)
            except Exception as error:
                result["error"] = error

        worker = threading.Thread(target=query, daemon=True)
        worker.start()
        self.poll(worker, result, path, prefix, generation)

    def poll(self, worker, result, path, prefix, generation):
        """Wait for the lookup to finish, then fill the drop-down."""
        if generation != self.generation or self.database_label.cget("text") != path:
            return
        if worker.is_alive():
            self.window.after(100, lambda: self.poll(worker, result, path, prefix, generation))
            return
        if self.player_box.get() != prefix:
            return
        if "error" in result:
            self.message_label.config(text=f"Could not read the database: {result['error']}")
            return
        self.names[:] = result["names"]
        self.player_box.config(values=self.names)
        self.message_label.config(text=f"{len(self.names)} suggestion.")


def fill_similar_table(table, similar):
    """Replace the similarity table's rows with (name, distance) pairs."""
    for row in table.get_children():
        table.delete(row)

    for name, distance in similar:
        table.insert("", "end", values=(name, round(distance, 3)))


def run_similarity(database_path, player, metric, result, profile_cache=None):
    """Find similar players in the background and store the result."""
    try:
        result["players"] = find_similar_players(
            database_path, player, metric, profile_cache=profile_cache
        )
    except Exception as error:
        result["error"] = error


def check_similarity(window, thread, result, message_label, table, button,
                     database_label, database_path, player_box, player, metric_box, metric):
    """Wait for the similarity search to finish, then show the results."""
    if thread.is_alive():
        window.after(200, lambda: check_similarity(
            window, thread, result, message_label, table, button,
            database_label, database_path, player_box, player, metric_box, metric
        ))
        return
    button.config(state="normal")
    if (database_label.cget("text") != database_path or player_box.get() != player
            or metric_box.get() != metric):
        message_label.config(text="Selection changed. Please search again.")
    elif "error" in result:
        message_label.config(text=f"Could not find similar players: {result['error']}")
    elif not result["players"]:
        message_label.config(text="No comparable players found.")
    else:
        fill_similar_table(table, result["players"])
        message_label.config(text=f"Found {len(result['players'])} similar players.")


def show_similar(window, database_label, player_box, metric_box, message_label,
                 table, names, button, similarity_cache):
    """Check the choices, then start the similarity search."""
    fill_similar_table(table, [])
    database_path = database_label.cget("text")
    player = player_box.get()
    metric = metric_box.get()

    if database_path == NO_DATABASE:
        message_label.config(text="Please choose a database.")
        return
    if player not in names:
        message_label.config(text="Please pick a player from the list.")
        return
    if metric == "":
        message_label.config(text="Please pick a similarity type.")
        return
    if similarity_cache["database"] != database_path:
        similarity_cache["database"] = database_path
        similarity_cache["profiles"] = {}
    result = {}
    worker = threading.Thread(
        target=run_similarity,
        args=(
            database_path,
            player,
            SIMILARITY_METRICS[metric],
            result,
            similarity_cache["profiles"],
        ),
        daemon=True,
    )
    button.config(state="disabled")
    message_label.config(text="Finding similar players...")
    worker.start()
    check_similarity(window, worker, result, message_label, table, button,
                     database_label, database_path, player_box, player, metric_box, metric)


def fill_table(table, players):
    """Replace the most-improved table's rows with the given players."""
    for row in table.get_children():
        table.delete(row)

    for player in players:
        values = (player["name"], player["start_rating"], player["final_rating"],
                  player["change"], player["games"])
        table.insert("", "end", values=values)


def run_most_improved(database_path, time_control, result):
    """Get the most improved players in the background and store the result."""
    try:
        result["players"] = most_improved(database_path, time_control)
    except Exception as error:
        result["error"] = error


def check_most_improved(window, thread, result, message_label, table, show_button,
                        database_label, database_path, time_box, time_control):
    """Wait for the most improved search to finish, then fill the table."""
    if thread.is_alive():
        window.after(200, lambda: check_most_improved(
            window, thread, result, message_label, table, show_button,
            database_label, database_path, time_box, time_control
        ))
        return

    show_button.config(state="normal")
    if database_label.cget("text") != database_path or time_box.get() != time_control:
        message_label.config(text="Selection changed. Please search again.")
    elif "error" in result:
        message_label.config(text=f"Could not read the database: {result['error']}")
    elif not result["players"]:
        message_label.config(text="No players found for that time control.")
    else:
        fill_table(table, result["players"])
        message_label.config(text="")


def show_players(window, database_label, time_box, message_label, table, show_button):
    """Check the choices, then start the most improved search."""
    fill_table(table, [])
    database_path = database_label.cget("text")
    time_control = time_box.get()

    if database_path == NO_DATABASE:
        message_label.config(text="Please choose a database.")
        return
    if time_control == "":
        message_label.config(text="Please pick a time control.")
        return

    result = {}
    thread = threading.Thread(
        target=run_most_improved, args=(database_path, time_control, result), daemon=True
    )
    show_button.config(state="disabled")
    message_label.config(text="Working...")
    thread.start()
    check_most_improved(window, thread, result, message_label, table, show_button,
                        database_label, database_path, time_box, time_control)


def main():
    """Build the window and all four tabs, then start the app."""
    window = tk.Tk()
    window.title("Chess Analytics")
    window.geometry("1050x720")
    window.minsize(850, 600)
    window.configure(background="#eef2f7")

    # Colours and fonts for the whole app
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure("TFrame", background="#eef2f7")
    style.configure("TLabel", background="#eef2f7", foreground="#25354a",
                    font=("Segoe UI", 10))
    style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground="#142c48")
    style.configure("Subtitle.TLabel", font=("Segoe UI", 10), foreground="#63748a")
    style.configure("Section.TLabel", font=("Segoe UI", 15, "bold"), foreground="#142c48")
    style.configure("Field.TLabel", font=("Segoe UI", 9, "bold"), foreground="#40536b")
    style.configure("Status.TLabel", foreground="#426180", font=("Segoe UI", 10))
    style.configure("TButton", font=("Segoe UI", 10), padding=(14, 8))
    style.configure("Accent.TButton", background="#275b85", foreground="white",
                    font=("Segoe UI", 10, "bold"), padding=(16, 9))
    style.map("Accent.TButton", background=[("disabled", "#a7b5c4"),
                                            ("active", "#1c466b")],
              foreground=[("disabled", "#edf1f5")])
    style.configure("TNotebook", background="#eef2f7", borderwidth=0)
    style.configure("TNotebook.Tab", padding=(18, 10), font=("Segoe UI", 10))
    style.map("TNotebook.Tab", background=[("selected", "#ffffff")],
              foreground=[("selected", "#205a88")])
    style.configure("Treeview", rowheight=30, font=("Segoe UI", 10),
                    background="white", fieldbackground="white", foreground="#25354a")
    style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"),
                    background="#dce6f0", foreground="#25354a", padding=8)

    # Header: title plus the database picker, which all the tabs share
    header = ttk.Frame(window, padding=(28, 22, 28, 14))
    header.pack(fill="x")
    ttk.Label(header, text="Chess Analytics", style="Title.TLabel").pack(anchor="w")
    ttk.Label(header, text="Explore Lichess games and player statistics",
              style="Subtitle.TLabel").pack(anchor="w", pady=(2, 15))

    database_row = ttk.Frame(header)
    database_row.pack(fill="x")
    database_label = ttk.Label(database_row, text=NO_DATABASE, style="Status.TLabel")
    database_button = ttk.Button(database_row, text="Choose database",
                                 command=lambda: choose_database(
                                     database_label, lambda: player_search.schedule(0)))
    database_button.pack(side="left")
    database_label.pack(side="left", fill="x", expand=True, padx=(14, 0))

    notebook = ttk.Notebook(window)
    notebook.pack(fill="both", expand=True, padx=28, pady=(0, 22))

    # Tab 1: Preprocessing
    preprocessing_tab = ttk.Frame(notebook, padding=24)
    notebook.add(preprocessing_tab, text="Preprocessing")
    ttk.Label(preprocessing_tab, text="Prepare a dataset", style="Section.TLabel").pack(anchor="w")
    ttk.Label(preprocessing_tab, text="Choose a compressed PGN file and where to save the database.",
              style="Subtitle.TLabel").pack(anchor="w", pady=(3, 20))

    ttk.Label(preprocessing_tab, text="RAW DATA FILE", style="Field.TLabel").pack(anchor="w")
    raw_row = ttk.Frame(preprocessing_tab)
    raw_row.pack(fill="x", pady=(6, 18))
    raw_label = ttk.Label(raw_row, text=NO_RAW_FILE, style="Status.TLabel")
    ttk.Button(raw_row, text="Choose raw file", command=lambda: choose_raw_file(raw_label)).pack(side="left")
    raw_label.pack(side="left", fill="x", expand=True, padx=(14, 0))

    ttk.Label(preprocessing_tab, text="OUTPUT DATABASE", style="Field.TLabel").pack(anchor="w")
    output_row = ttk.Frame(preprocessing_tab)
    output_row.pack(fill="x", pady=(6, 22))
    output_label = ttk.Label(output_row, text=NO_OUTPUT_FILE, style="Status.TLabel")
    ttk.Button(output_row, text="Choose where to save",
               command=lambda: choose_output_file(output_label)).pack(side="left")
    output_label.pack(side="left", fill="x", expand=True, padx=(14, 0))

    preprocess_message = ttk.Label(preprocessing_tab, text="", style="Status.TLabel", wraplength=850)
    preprocess_bar = ttk.Progressbar(preprocessing_tab, mode="indeterminate", length=360)
    start_button = ttk.Button(preprocessing_tab, text="Start preprocessing", style="Accent.TButton",
                              command=lambda: start_preprocessing(
                                  window, raw_label, output_label, database_label,
                                  preprocess_message, preprocess_bar, start_button))
    start_button.pack(anchor="w")
    preprocess_bar.pack(anchor="w", pady=(18, 4))
    preprocess_message.pack(anchor="w", pady=(8, 0))

    # Tab 2: Opening popularity
    opening_tab = ttk.Frame(notebook, padding=24)
    notebook.add(opening_tab, text="Opening popularity")
    ttk.Label(opening_tab, text="Opening popularity", style="Section.TLabel").pack(anchor="w")
    ttk.Label(opening_tab, text="Explore openings by time control and game rating.",
              style="Subtitle.TLabel").pack(anchor="w", pady=(3, 16))
    opening_controls = ttk.Frame(opening_tab)
    opening_controls.pack(fill="x")
    ttk.Label(opening_controls, text="Time control", style="Field.TLabel").grid(row=0, column=0, sticky="w")
    ttk.Label(opening_controls, text="Minimum rating", style="Field.TLabel").grid(row=0, column=1, sticky="w", padx=(16, 0))
    ttk.Label(opening_controls, text="Maximum rating", style="Field.TLabel").grid(row=0, column=2, sticky="w", padx=(16, 0))
    opening_time_box = ttk.Combobox(opening_controls, values=["all", *TIME_CONTROLS],
                                    state="readonly", width=17)
    opening_time_box.set("all")
    opening_time_box.grid(row=1, column=0, sticky="w", pady=(6, 0))
    min_box = ttk.Entry(opening_controls, width=17)
    min_box.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(6, 0))
    max_box = ttk.Entry(opening_controls, width=17)
    max_box.grid(row=1, column=2, sticky="w", padx=(16, 0), pady=(6, 0))
    opening_message = ttk.Label(opening_tab, text="", style="Status.TLabel", wraplength=850)
    chart_button = ttk.Button(opening_controls, text="Show chart", style="Accent.TButton",
                              command=lambda: show_openings(database_label, opening_time_box,
                                                            min_box, max_box, opening_message,
                                                            chart_figure, chart_canvas))
    chart_button.grid(row=1, column=3, sticky="w", padx=(20, 0))
    opening_message.pack(anchor="w", pady=(10, 4))
    chart_figure = Figure(facecolor="white")
    chart_canvas = FigureCanvasTkAgg(chart_figure, master=opening_tab)
    chart_canvas.get_tk_widget().pack(fill="both", expand=True, pady=(8, 0))

    # Tab 3: Most improved players
    improved_tab = ttk.Frame(notebook, padding=24)
    notebook.add(improved_tab, text="Most improved players")
    ttk.Label(improved_tab, text="Most improved players", style="Section.TLabel").pack(anchor="w")
    ttk.Label(improved_tab, text="Compare rating changes within a time control.",
              style="Subtitle.TLabel").pack(anchor="w", pady=(3, 16))
    improved_controls = ttk.Frame(improved_tab)
    improved_controls.pack(fill="x")
    ttk.Label(improved_controls, text="Time control", style="Field.TLabel").pack(side="left", padx=(0, 12))
    time_box = ttk.Combobox(improved_controls, values=list(TIME_CONTROLS),
                            state="readonly", width=18)
    time_box.pack(side="left")
    time_message = ttk.Label(improved_tab, text="", style="Status.TLabel", wraplength=850)
    show_button = ttk.Button(improved_controls, text="Show players", style="Accent.TButton",
                             command=lambda: show_players(window, database_label, time_box,
                                                          time_message, player_table, show_button))
    show_button.pack(side="left", padx=(16, 0))
    time_message.pack(anchor="w", pady=(12, 4))
    player_columns = ("Name", "Start rating", "Final rating", "Change", "Games")
    player_table = ttk.Treeview(improved_tab, columns=player_columns, show="headings")
    for column in player_columns:
        player_table.heading(column, text=column)
        player_table.column(column, width=150, anchor="w")
    player_table.pack(fill="both", expand=True, pady=(8, 0))

    # Tab 4: Player similarity
    similarity_tab = ttk.Frame(notebook, padding=24)
    notebook.add(similarity_tab, text="Player similarity")
    ttk.Label(similarity_tab, text="Player similarity", style="Section.TLabel").pack(anchor="w")
    ttk.Label(similarity_tab, text="Find players with similar time formats or black-opening preferences.",
              style="Subtitle.TLabel").pack(anchor="w", pady=(3, 16))
    similar_controls = ttk.Frame(similarity_tab)
    similar_controls.pack(fill="x")
    ttk.Label(similar_controls, text="Player (type the start of a name)", style="Field.TLabel").grid(row=0, column=0, sticky="w")
    ttk.Label(similar_controls, text="Similarity type", style="Field.TLabel").grid(row=0, column=1, sticky="w", padx=(16, 0))
    player_names = []
    similar_message = ttk.Label(similarity_tab, text="", style="Status.TLabel", wraplength=850)
    similarity_cache = {"database": None, "profiles": {}}
    player_box = ttk.Combobox(similar_controls, width=30)
    player_box.grid(row=1, column=0, sticky="w", pady=(6, 0))

    # Search for matching names as the user types
    player_search = PlayerSearch(window, database_label, player_box, similar_message, player_names)
    player_box.bind("<KeyRelease>", lambda event: player_search.schedule())

    def on_tab_changed(event):
        """Refresh the player suggestions whenever the similarity tab is opened."""
        if notebook.select() == str(similarity_tab):
            player_search.schedule(0)

    notebook.bind("<<NotebookTabChanged>>", on_tab_changed)

    metric_box = ttk.Combobox(similar_controls, values=list(SIMILARITY_METRICS),
                              state="readonly", width=19)
    metric_box.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(6, 0))
    similar_button = ttk.Button(similar_controls, text="Find similar players", style="Accent.TButton",
                                command=lambda: show_similar(window, database_label, player_box,
                                                             metric_box, similar_message,
                                                             similar_table, player_names,
                                                             similar_button, similarity_cache))
    similar_button.grid(row=1, column=2, sticky="w", padx=(20, 0))
    similar_message.pack(anchor="w", pady=(12, 4))
    similar_columns = ("Name", "Distance")
    similar_table = ttk.Treeview(similarity_tab, columns=similar_columns, show="headings")
    for column in similar_columns:
        similar_table.heading(column, text=column)
        similar_table.column(column, width=150, anchor="w")
    similar_table.pack(fill="both", expand=True, pady=(8, 0))

    window.mainloop()


if __name__ == "__main__":
    main()
