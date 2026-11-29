"""Evens sub-app (mounted at /evens). Rules in game.py, rooms in src/duo.py."""
from pathlib import Path

from src import duo
from src.evens.game import Game

app = duo.make_app("evens", "evens", Game, Path(__file__).parent / "static")
