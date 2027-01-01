"""Was die automatische Code-Prüfung meldet (`ruff.toml`, `CONTRIBUTING.md`, Abschnitt 2, #474).

Jeder Test gibt ruff ein kurzes Stück Code über die Standardeingabe und nennt dazu den Ort, an dem
es läge; so gelten genau die Regeln und Ausnahmen aus `ruff.toml`, ohne dass eine Datei entsteht.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Je eine öffentliche Klasse, Methode und Funktion ohne Kurzbeschreibung.
OHNE_KURZBESCHREIBUNG = "class Probe:\n    def zeigen(self):\n        return 1\n\n\ndef probe():\n    return 1\n"
KURZBESCHREIBUNGEN = {"D101", "D102", "D103"}


def gemeldet(pfad: str, code: str) -> set[str]:
    """Die Nummern der Regeln, die ruff für `code` am Ort `pfad` meldet."""
    befehl = [sys.executable, "-m", "ruff", "check", "--no-cache", "--force-exclude", "--output-format", "json",
              "--stdin-filename", pfad, "-"]
    lauf = subprocess.run(befehl, cwd=ROOT, input=code, capture_output=True, text=True, check=False)  # noqa: S603 -- fester Befehl mit dem eigenen Python
    assert lauf.returncode in (0, 1), lauf.stderr  # 2 heißt: ruff selbst ist gescheitert.
    return {fund["code"] for fund in json.loads(lauf.stdout or "[]")}


@pytest.mark.parametrize("pfad", [
    "core/probe.py", "units/management/commands/probe.py", ".github/probe.py", ".claude/hooks/probe.py",
])
def test_oeffentliches_ohne_kurzbeschreibung_wird_gemeldet(pfad):
    assert gemeldet(pfad, OHNE_KURZBESCHREIBUNG) == KURZBESCHREIBUNGEN


@pytest.mark.parametrize("pfad", ["core/probe.py", "units/management/commands/probe.py"])
def test_print_wird_auch_in_verwaltungsbefehlen_gemeldet(pfad):
    assert gemeldet(pfad, 'print("Probe")\n') == {"T201"}


@pytest.mark.parametrize("pfad", [
    "tests/test_probe.py", "rauchtests/test_probe.py", "containertests/test_probe.py", "core/migrations/0999_probe.py",
])
def test_tests_und_migrationen_brauchen_keine_kurzbeschreibung(pfad):
    assert gemeldet(pfad, OHNE_KURZBESCHREIBUNG) == set()
