"""Tkinter window for the chess analytics app."""

import sqlite3
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk

from chess_analytics.analysis import most_improved

NO_DATABASE = "No database chosen"


# This will let the user pick the database file
def choose_database(label):
    path = filedialog.askopenfilename(filetypes=[("Database files", "*.sqlite3 *.db")])
    if path:
        label.config(text=path)


# Empties the table, then adds one row for each player
def fill_table(table, players):
    for row in table.get_children():
        table.delete(row)

    for player in players:
        values = (player["name"], player["start_rating"], player["final_rating"],
                  player["change"], player["games"])
        table.insert("", "end", values=values)


# Gets the most improved players and shows them, or shows what went wrong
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