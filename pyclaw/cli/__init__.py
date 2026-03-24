"""CLI — Typer-based command-line interface.

Mirrors Go's cmd/ (Cobra CLI).
Entry point: pyclaw
"""
from pyclaw.cli.app import app

__all__ = ["app"]
