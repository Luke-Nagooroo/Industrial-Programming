"""Tkinter window for the chess analytics app."""

import tkinter as tk
from tkinter import ttk


def main():
    window = tk.Tk()
    window.title("Chess Analytics")
    window.geometry("900x600")

    notebook = ttk.Notebook(window)
    notebook.pack(fill="both", expand=True)

    preprocessing_tab = ttk.Frame(notebook)
    notebook.add(preprocessing_tab, text="Preprocessing")

    opening_tab = ttk.Frame(notebook)
    notebook.add(opening_tab, text="Opening popularity")

    improved_tab = ttk.Frame(notebook)
    notebook.add(improved_tab, text="Most improved players")

    similarity_tab = ttk.Frame(notebook)
    notebook.add(similarity_tab, text="Player similarity")

    window.mainloop()


if __name__ == "__main__":
    main()