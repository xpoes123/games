"""Pineapple OFC sub-app (mounted at /ofc). Rules in game.py, rooms in src/duo.py."""
from pathlib import Path

from src import duo
from src.ofc.game import Game

app = duo.make_app("ofc", "pineapple", Game, Path(__file__).parent / "static")
