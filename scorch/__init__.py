"""Scorched Earth v1.5 - Python reimplementation.

A true-to-form port of Wendell Hicken's 1995 DOS game, built from a static
reverse-engineering of 1.5/SCORCH.EXE (Borland C++ 1993, 16-bit real mode).
The program flow, struct layouts, physics force model, damage law, economy,
scoring, and AI all track the recovered originals; functions carry their
FUN_<seg>_<off> / DAT_<seg>_<off> provenance in comments for traceability.

See ../scorch-re/MECHANICS.md and ../scorch-re/FLOW.md for the source spec.
"""

__version__ = "1.5-py"
