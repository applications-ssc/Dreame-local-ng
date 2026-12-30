"""Was ein Roboter-Modell von der Standardtabelle unterscheidet, an einer Stelle.

Ein weiteres Modell ist ein Eintrag in ``PROFILES``. Nur belegte Werte eintragen (Code, Mitschnitt
oder Log); fuer unbekannte Modelle gelten die Standardwerte aus ``mapping.json``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODE_OPTIONS = ("sweeping", "mopping", "sweeping_and_mopping")
_MODES: dict[str, int] = json.loads((Path(__file__).parent / "mapping.json").read_text())["mode"]


@dataclass(frozen=True)
class ModelProfile:
    # Modusname (GROSS) -> Wert von CLEANING_MODE
    mode_values: dict[str, int] = field(default_factory=lambda: {k: v for k, v in _MODES.items() if v >= 0})
    extra_modes: tuple[str, ...] = ()  # zusaetzliche Eintraege im Modus-Select der Web-UI
    wetness: bool = False  # Feuchtigkeitswert 1..32 (WETNESS_LEVEL, siid 28/piid 1) statt Stufe 1..3
    cleangenius: bool = False  # CleanGenius auch anbieten, bevor der Roboter einen Wert gemeldet hat

    @property
    def mode_options(self) -> list[str]:
        return [*DEFAULT_MODE_OPTIONS, *self.extra_modes]


DEFAULT = ModelProfile()
PROFILES: dict[str, ModelProfile] = {
    "mova.vacuum.r9540h": ModelProfile(
        # Mop-Lifting: 0 = Saugen und Wischen, 2 = Saugen (wie Tasshack/HA; per Vergleich
        # Dreame-UI <-> HA bestaetigt).
        mode_values={"SWEEPING_AND_MOPPING": 0, "MOPPING": 1, "SWEEPING": 2, "MOPPING_AFTER_SWEEPING": 3},
        extra_modes=("mopping_after_sweeping",),
        wetness=True,
        cleangenius=True,
    ),
}


def profile(model: str) -> ModelProfile:
    return PROFILES.get(str(model), DEFAULT)
