"""Halfsies sub-app (mounted at /halfsies). Rules in game.py, rooms in src/duo.py."""
from pathlib import Path

from src import duo
from src.halfsies.game import Game

app = duo.make_app("halfsies", "halfsies", Game, Path(__file__).parent / "static")
