"""Baustein „Flächen untereinander“ (#434): 20 Pixel zwischen Flächen, die auf einer Seite untereinander stehen.

Die Kürzel verweisen auf die „Szenarien (30.11.2026)“ in #434
(https://github.com/sebivtt/dpv-participant-management/issues/434#issuecomment-7270636577). Hier steht, welche
Seiten den Baustein einbinden und dass keine ihn nachbaut; die 20 Pixel selbst misst erst der Browser
(rauchtests/test_anmeldungen.py für A1, A2 und G1, rauchtests/test_flaechen_untereinander.py für den Katalog,
rauchtests/test_kreise.py für U2). Inhalt und Rechte der Seite einer Anmeldung (U1) prüft weiter
tests/test_anmeldungen.py. Alle Daten sind erfunden.
"""

import pytest
from django.test.html import Element

from access.rights import Rights
from tests.test_anmeldungen import build_people, registration_address
from tests.test_bausteinkatalog import ADDRESS, _all_templates, _client_for, _included, _section
from tests.test_gestaltung import _all, _attr, _by_tag, _classes, _text, _tree
from tests.test_organisation import client_for

pytestmark = pytest.mark.django_db

OPEN = "core/_flaechen_auf.html"
CLOSE = "core/_flaechen_zu.html"


def _areas(stack) -> list[Element]:
    """Die Flächen direkt im Baustein, in ihrer Reihenfolge."""
    return [e for e in stack.children if isinstance(e, Element) and "a-flaeche" in _classes(e)]


# ---------- A3: der Eintrag im Bausteinkatalog ----------


@pytest.mark.bausteinkatalog
def test_a3_der_katalog_zeigt_flaechen_untereinander(settings):
    settings.BUILDING_BLOCKS_VISIBLE = True
    people = build_people()

    root = _tree(_client_for(people.erika).get(ADDRESS))

    entry = _section(root, "h-flaechenuntereinander")
    assert _text(_by_tag(entry, "h2")[0]) == "Flächen untereinander"
    where = _text(_all(entry, lambda e: "a-baustein-seiten" in _classes(e))[0])
    assert where == "Genutzt auf: Veranstaltungen, Kreise"
    stacks = _all(entry, lambda e: "a-flaechen" in _classes(e))
    assert len(stacks) == 1
    assert len(_areas(stacks[0])) >= 2


# ---------- A3: die Seiten binden genau diesen Baustein ein ----------


@pytest.mark.parametrize("page", ["core/anmeldung.html", "core/kreise.html", "core/kreis.html"])
def test_a3_die_seiten_binden_den_baustein_ein(page):
    assert {OPEN, CLOSE} <= _included(_all_templates()[page])


def test_a3_keine_vorlage_baut_den_abstand_selbst():
    """Die Klasse des Abstands steht nur im Baustein; jede Seite holt sie über ihn."""
    own = [name for name, source in _all_templates().items() if "a-flaechen" in source and name != OPEN]
    assert own == []


def test_a1_auf_der_seite_einer_anmeldung_stehen_beide_flaechen_im_baustein():
    o = build_people()
    entry = Rights(o.wanda).register(o.probelager, [o.wanda, o.paul, o.lena, o.theo])

    root = _tree(client_for(o.bea).get(registration_address(entry)))

    stacks = _all(root, lambda e: "a-flaechen" in _classes(e))
    assert len(stacks) == 1
    labels = [_attr(e, "aria-labelledby") for e in _areas(stacks[0])]
    assert labels == ["h-anmeldung-veranstaltung", "h-anmeldung-personen"]


# ---------- U3: die übrigen Seiten bleiben, wie sie sind ----------


@pytest.mark.parametrize("page", ["core/profil.html", "core/organisation.html", "core/verband.html",
                                  "core/veranstaltung.html"])
def test_u3_andere_seiten_binden_den_baustein_noch_nicht_ein(page):
    """„Mein Profil“, „Organisation“ und „Verband“ gleicht erst #438 an; die Veranstaltung hat ihre Kacheln."""
    assert OPEN not in _included(_all_templates()[page])
