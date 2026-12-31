"""Fehler, die die Oberflaeche in ihrer Sprache melden kann.

``code`` und ``params`` sind Teil der Schnittstelle: Zu jedem Code gibt es einen Text unter ``error`` in
``frontend/src/locales/*.json``. Der deutsche Text gilt fuer Logs und Aufrufer ohne Oberflaeche.
"""
from __future__ import annotations

from typing import Any


class Problem(ValueError):
    def __init__(self, code: str, text: str, **params: Any) -> None:
        super().__init__(text)
        self.code = code
        self.text = text
        self.params = params

    def __str__(self) -> str:
        return self.text


class RobotOffline(Problem, RuntimeError):
    def __init__(self) -> None:
        super().__init__("robot_offline", "Roboter nicht verbunden")


class RobotTimeout(Problem, TimeoutError):
    def __init__(self, method: str) -> None:
        super().__init__("robot_timeout", f"Keine Antwort auf {method}", method=method)


class RobotRejected(Problem, RuntimeError):
    def __init__(self, what: str, robot_code: Any) -> None:
        super().__init__("robot_rejected", f"Roboter hat {what} abgelehnt (Code {robot_code})", robot_code=robot_code)


def invalid(field: str, text: str) -> Problem:
    """Wert ausserhalb des Erlaubten; die Oberflaeche bietet ihn gar nicht erst an."""
    return Problem("invalid_value", text, field=field)


def describe(exc: Exception) -> dict[str, Any]:
    """``error`` und, wenn bekannt, ``code`` und ``params``."""
    if isinstance(exc, Problem):
        return {"error": exc.text, "code": exc.code, "params": exc.params}
    return {"error": str(exc)}


def failure(exc: Exception, **extra: Any) -> dict[str, Any]:
    """Antwort auf eine Anfrage, die nicht ausgefuehrt wurde."""
    return {"ok": False, **describe(exc), **extra}
