"""Tkinter window for the chess analytics app."""

import tkinter as tk
from tkinter import filedialog
from tkinter import ttk


# This will let the user pick the database file
def choose_database(label):
    path = filedialog.askopenfilename(filetypes=[("Database files", "*.sqlite3 *.db")])
    if path:
        label.config(text=path)


# Checks that the user has picked a time control
def check_time_control(box, message_label):
    time_control = box.get()
    if time_control == "":
        message_label.config(text="Please pick a time control.")
    else:
        message_label.config(text="You picked " + time_control)


def main():
    window = tk.Tk()
    window.title("Chess Analytics")
    window.geometry("900x600")

    database_label = ttk.Label(window, text="No database chosen")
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
                             command=lambda: check_time_control(time_box, time_message))
    show_button.pack()
    time_message.pack()

    similarity_tab = ttk.Frame(notebook)
    notebook.add(similarity_tab, text="Player similarity")

    window.mainloop()


if __name__ == "__main__":
    main()