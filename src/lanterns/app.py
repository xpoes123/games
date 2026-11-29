"""Lanterns sub-app (mounted at /lanterns). Rules in game.py, rooms in src/duo.py."""
from pathlib import Path

from src import duo
from src.lanterns.game import Game

app = duo.make_app("lanterns", "lanterns", Game, Path(__file__).parent / "static")
