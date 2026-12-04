"""Command-line scripts.

Windows consoles often use the cp1252 code page, which cannot print Hindi.
Every script calls utf8_console() first so Devanagari output never crashes.
"""
import sys


def utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
