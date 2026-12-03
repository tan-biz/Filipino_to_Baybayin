"""Run the ISALIN Flet interface as a Python module."""

import flet as ft

from flet_app import main


def run() -> None:
    """Launch the Flet application entry point."""
    ft.run(main)


if __name__ == "__main__":
    run()
