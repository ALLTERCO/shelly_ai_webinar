#!/usr/bin/env python3
"""Stable display formatting shared by standalone reports."""

from __future__ import annotations

import html
from collections.abc import Iterable, Mapping
from typing import Any


def display_text(value: Any, *, missing: str = "—") -> str:
    """Return a human-readable value without losing false or numeric zero."""
    if value is None or value == "":
        return missing
    if value is True:
        return "On"
    if value is False:
        return "Off"
    if isinstance(value, Mapping):
        if not value:
            return missing
        return ", ".join(
            f"{display_text(key, missing=missing)}: "
            f"{display_text(item, missing=missing)}"
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        )
    if isinstance(value, (list, tuple, set, frozenset)):
        if not value:
            return missing
        items = sorted(value, key=str) if isinstance(value, (set, frozenset)) else value
        return ", ".join(display_text(item, missing=missing) for item in items)
    return str(value)


def html_text(value: Any, *, missing: str = "—") -> str:
    """Format and HTML-escape one display value."""
    return html.escape(display_text(value, missing=missing), quote=True)


def html_list(
    values: Iterable[Any] | None,
    *,
    empty: str = "—",
    separator: str = ", ",
) -> str:
    """Format a compact escaped list while omitting absent members."""
    present = [value for value in values or () if value is not None and value != ""]
    if not present:
        return html.escape(empty, quote=True)
    return separator.join(html_text(value) for value in present)
