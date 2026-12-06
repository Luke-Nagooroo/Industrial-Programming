"""Tkinter window for the chess analytics app."""

import sqlite3
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from chess_analytics.analysis import most_improved, opening_popularity

NO_DATABASE = "No database chosen"


# I let the user pick the database file
def choose_database(label):
    path = filedialog.askopenfilename(filetypes=[("Database files", "*.sqlite3 *.db")])
    if path:
        label.config(text=path)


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

    window.mainloop()


if __name__ == "__main__":
    main()