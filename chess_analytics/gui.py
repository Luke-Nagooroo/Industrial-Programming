"""Tkinter window for the chess analytics app."""

import sqlite3
import threading
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from chess_analytics.analysis import get_player_names, most_improved, opening_popularity
from chess_analytics.preprocessing import preprocess
from chess_analytics.similarity import SIMILARITY_METRICS, find_similar_players

NO_DATABASE = "No database chosen"
NO_RAW_FILE = "No raw file chosen"
NO_OUTPUT_FILE = "No save location chosen"


# I let the user pick the database file
def choose_database(label):
    path = filedialog.askopenfilename(filetypes=[("Database files", "*.sqlite3 *.db")])
    if path:
        label.config(text=path)


# I let the user pick the raw file to read
def choose_raw_file(label):
    path = filedialog.askopenfilename(filetypes=[("Compressed files", "*.zst")])
    if path:
        label.config(text=path)


# I let the user pick where the new database is saved
def choose_output_file(label):
    path = filedialog.asksaveasfilename(defaultextension=".sqlite3",
                                        filetypes=[("Database files", "*.sqlite3")])
    if path:
        label.config(text=path)


# I run preprocess in a thread so the window does not freeze
def run_preprocessing(raw_path, output_path, result):
    try:
        result["summary"] = preprocess(raw_path, output_path)
    except Exception as error:
        result["error"] = error


# I check if the thread has finished, and if so I show the result
def check_preprocessing(window, thread, result, output_path, database_label,
                        message_label, bar, start_button):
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


# I start preprocessing after checking both files were chosen
def start_preprocessing(window, raw_label, output_label, database_label,
                        message_label, bar, start_button):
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


# I turn the rating text into a number
def read_rating(text, name):
    text = text.strip()
    if text == "":
        return None
    if not text.isdigit():
        raise ValueError(name + " rating must be a whole number.")
    return int(text)


# I draw the bar chart
def draw_chart(figure, canvas, openings):
    figure.clear()
    if len(openings) > 0:
        axes = figure.add_subplot(111)
        axes.bar([name for name, percentage in openings],
                 [percentage for name, percentage in openings])
        axes.set_xlabel("Opening")
        axes.set_ylabel("Percentage of games (%)")
        axes.tick_params(axis="x", labelrotation=45)
        for label in axes.get_xticklabels():
            label.set_horizontalalignment("right")
        figure.tight_layout()
    canvas.draw()


# I get the openings and show the chart
def show_openings(database_label, time_box, min_box, max_box, message_label,
                  figure, canvas):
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


# I load the player names into the drop-down
def load_players(database_label, player_box, message_label, names):
    player_box.set("")
    names.clear()
    database_path = database_label.cget("text")

    if database_path == NO_DATABASE:
        message_label.config(text="Please choose a database.")
        return

    try:
        names.extend(get_player_names(database_path))
    except (OSError, sqlite3.Error) as error:
        message_label.config(text=f"Could not read the database: {error}")
        return

    player_box.config(values=names)
    message_label.config(text=str(len(names)) + " players loaded.")


# I only keep the names that match what was typed
def search_players(player_box, names):
    typed = player_box.get().lower()
    player_box.config(values=[name for name in names if typed in name.lower()])


# I fill the similar players table
def fill_similar_table(table, similar):
    for row in table.get_children():
        table.delete(row)

    for name, distance in similar:
        table.insert("", "end", values=(name, round(distance, 3)))


# I find the similar players and show them
def show_similar(database_label, player_box, metric_box, message_label, table, names):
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

    try:
        similar = find_similar_players(database_path, player, SIMILARITY_METRICS[metric])
    except (OSError, sqlite3.Error, ValueError) as error:
        message_label.config(text=f"Could not find similar players: {error}")
        return

    if len(similar) == 0:
        message_label.config(text="No similar players found for " + player + ".")
    else:
        fill_similar_table(table, similar)
        message_label.config(text="Found " + str(len(similar)) + " similar players.")


# I fill the table with the players
def fill_table(table, players):
    for row in table.get_children():
        table.delete(row)

    for player in players:
        values = (player["name"], player["start_rating"], player["final_rating"],
                  player["change"], player["games"])
        table.insert("", "end", values=values)


# I get the most improved players and show them
def show_players(database_label, time_box, message_label, table):
    fill_table(table, [])
    database_path = database_label.cget("text")
    time_control = time_box.get()

    if database_path == NO_DATABASE:
        message_label.config(text="Please choose a database.")
        return
    if time_control == "":
        message_label.config(text="Please pick a time control.")
        return

    try:
        players = most_improved(database_path, time_control)
    except (OSError, sqlite3.Error) as error:
        message_label.config(text=f"Could not read the database: {error}")
        return

    if len(players) == 0:
        message_label.config(text="No players found for " + time_control + ".")
    else:
        fill_table(table, players)
        message_label.config(text="")


def main():
    window = tk.Tk()
    window.title("Chess Analytics")
    window.geometry("900x600")

    database_label = ttk.Label(window, text=NO_DATABASE)
    database_button = ttk.Button(window, text="Choose database",
                                 command=lambda: choose_database(database_label))
    database_button.pack()
    database_label.pack()

    notebook = ttk.Notebook(window)
    notebook.pack(fill="both", expand=True)

    preprocessing_tab = ttk.Frame(notebook)
    notebook.add(preprocessing_tab, text="Preprocessing")

    raw_label = ttk.Label(preprocessing_tab, text=NO_RAW_FILE)
    raw_button = ttk.Button(preprocessing_tab, text="Choose raw file",
                            command=lambda: choose_raw_file(raw_label))
    raw_button.pack()
    raw_label.pack()

    output_label = ttk.Label(preprocessing_tab, text=NO_OUTPUT_FILE)
    output_button = ttk.Button(preprocessing_tab, text="Choose where to save",
                               command=lambda: choose_output_file(output_label))
    output_button.pack()
    output_label.pack()

    preprocess_message = ttk.Label(preprocessing_tab, text="")
    preprocess_bar = ttk.Progressbar(preprocessing_tab, mode="indeterminate", length=300)
    start_button = ttk.Button(preprocessing_tab, text="Start preprocessing",
                              command=lambda: start_preprocessing(
                                  window, raw_label, output_label, database_label,
                                  preprocess_message, preprocess_bar, start_button))
    start_button.pack()
    preprocess_bar.pack()
    preprocess_message.pack()

    opening_tab = ttk.Frame(notebook)
    notebook.add(opening_tab, text="Opening popularity")

    opening_time_label = ttk.Label(opening_tab, text="Time control:")
    opening_time_label.pack()
    opening_time_box = ttk.Combobox(opening_tab, values=["all", "bullet", "blitz", "rapid"],
                                    state="readonly")
    opening_time_box.set("all")
    opening_time_box.pack()

    min_label = ttk.Label(opening_tab, text="Minimum rating (optional):")
    min_label.pack()
    min_box = ttk.Entry(opening_tab)
    min_box.pack()

    max_label = ttk.Label(opening_tab, text="Maximum rating (optional):")
    max_label.pack()
    max_box = ttk.Entry(opening_tab)
    max_box.pack()

    opening_message = ttk.Label(opening_tab, text="")
    chart_button = ttk.Button(opening_tab, text="Show chart",
                              command=lambda: show_openings(database_label, opening_time_box,
                                                            min_box, max_box, opening_message,
                                                            chart_figure, chart_canvas))
    chart_button.pack()
    opening_message.pack()

    chart_figure = Figure()
    chart_canvas = FigureCanvasTkAgg(chart_figure, master=opening_tab)
    chart_canvas.get_tk_widget().pack(fill="both", expand=True)

    improved_tab = ttk.Frame(notebook)
    notebook.add(improved_tab, text="Most improved players")

    time_label = ttk.Label(improved_tab, text="Time control:")
    time_label.pack()

    time_box = ttk.Combobox(improved_tab, values=["bullet", "blitz", "rapid"],
                            state="readonly")
    time_box.pack()

    time_message = ttk.Label(improved_tab, text="")
    show_button = ttk.Button(improved_tab, text="Show players",
                             command=lambda: show_players(database_label, time_box,
                                                          time_message, player_table))
    show_button.pack()
    time_message.pack()

    player_columns = ("Name", "Start rating", "Final rating", "Change", "Games")
    player_table = ttk.Treeview(improved_tab, columns=player_columns, show="headings")
    for column in player_columns:
        player_table.heading(column, text=column)
        player_table.column(column, width=150)
    player_table.pack(fill="both", expand=True)

    similarity_tab = ttk.Frame(notebook)
    notebook.add(similarity_tab, text="Player similarity")

    player_names = []
    similar_message = ttk.Label(similarity_tab, text="")

    load_button = ttk.Button(similarity_tab, text="Load players",
                             command=lambda: load_players(database_label, player_box,
                                                          similar_message, player_names))
    load_button.pack()

    player_label = ttk.Label(similarity_tab, text="Player (type to search):")
    player_label.pack()
    player_box = ttk.Combobox(similarity_tab)
    player_box.bind("<KeyRelease>", lambda event: search_players(player_box, player_names))
    player_box.pack()

    metric_label = ttk.Label(similarity_tab, text="Similarity type:")
    metric_label.pack()
    metric_box = ttk.Combobox(similarity_tab, values=list(SIMILARITY_METRICS),
                              state="readonly")
    metric_box.pack()

    similar_button = ttk.Button(similarity_tab, text="Find similar players",
                                command=lambda: show_similar(database_label, player_box,
                                                             metric_box, similar_message,
                                                             similar_table, player_names))
    similar_button.pack()
    similar_message.pack()

    similar_columns = ("Name", "Distance")
    similar_table = ttk.Treeview(similarity_tab, columns=similar_columns, show="headings")
    for column in similar_columns:
        similar_table.heading(column, text=column)
        similar_table.column(column, width=150)
    similar_table.pack(fill="both", expand=True)

    window.mainloop()


if __name__ == "__main__":
    main()