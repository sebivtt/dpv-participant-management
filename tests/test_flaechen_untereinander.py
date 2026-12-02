"""Baustein „Flächen untereinander“ (#434): 20 Pixel zwischen Flächen, die auf einer Seite untereinander stehen.

Die Kürzel verweisen auf die „Szenarien (30.11.2026)“ in #434
(https://github.com/sebivtt/dpv-participant-management/issues/434#issuecomment-7270636577). Hier steht, welche
Seiten den Baustein einbinden und dass keine ihn nachbaut; die 20 Pixel selbst misst erst der Browser
(rauchtests/test_anmeldungen.py für A1, A2 und G1, rauchtests/test_flaechen_untereinander.py für den Katalog,
rauchtests/test_kreise.py für U2). Inhalt und Rechte der Seite einer Anmeldung (U1) prüft weiter
tests/test_anmeldungen.py.

Seit #438 binden auch „Mein Profil“, „Organisation“, „Verband“ und Schritt 1 von „Veranstaltung anlegen“ den
Baustein ein; deren Kürzel stehen mit „#438“ davor und verweisen auf die „Szenarien (02.12.2026)“ in #438
(https://github.com/sebivtt/dpv-participant-management/issues/438#issuecomment-7340510817). Die Pixel misst
rauchtests/test_flaechen_untereinander.py. Alle Daten sind erfunden.
"""

import re
from pathlib import Path

import pytest
from django.test.html import Element

from access.rights import Rights
from tests.test_anmeldungen import build_people, registration_address
from tests.test_bausteinkatalog import ADDRESS, _all_templates, _client_for, _included, _section
from tests.test_gestaltung import _all, _attr, _by_tag, _classes, _text, _tree
from tests import test_organisation
from tests.test_organisation import client_for, unit_address

pytestmark = pytest.mark.django_db

# Die Personen aus tests/test_organisation.py (#438): Wanda (walhall_leitung), Vera (verbandsleitung), Max, Otto.
org = test_organisation.org
base_org = test_organisation.base_org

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
    assert where == "Genutzt auf: Mein Profil, Organisation, Veranstaltungen, Kreise"
    stacks = _all(entry, lambda e: "a-flaechen" in _classes(e))
    assert len(stacks) == 1
    assert len(_areas(stacks[0])) >= 2


# ---------- A3: die Seiten binden genau diesen Baustein ein ----------


@pytest.mark.parametrize("page", ["core/anmeldung.html", "core/kreise.html", "core/kreis.html",
                                  # #438 A5 und A6
                                  "core/profil.html", "core/organisation.html", "core/verband.html",
                                  "core/veranstaltung_anlegen.html"])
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


# ---------- U3: die Veranstaltung bleibt bei ihren Kacheln ----------


def test_u3_die_veranstaltung_bindet_den_baustein_nicht_ein():
    """Die Seite einer Veranstaltung hat ihre Kacheln (#434 U3, #438 U4)."""
    assert OPEN not in _included(_all_templates()["core/veranstaltung.html"])


# ---------- #438: „Mein Profil“, „Organisation“, „Verband“ und „Veranstaltung anlegen“ ----------

CSS = Path(__file__).resolve().parent.parent / "core" / "static" / "core" / "app.css"


def _stacks(root) -> list[Element]:
    return _all(root, lambda e: "a-flaechen" in _classes(e))


def _labels(stack) -> list[str | None]:
    """Je Fläche im Baustein ihre Überschrift; der Kopf einer Organisation hat keine und heißt hier „Kopf“."""
    return ["Kopf" if "a-orga-kopf" in _classes(e) else _attr(e, "aria-labelledby") for e in _areas(stack)]


def _rules(class_name: str) -> list[str]:
    """Die Regeln aus app.css, die `class_name` selbst gestalten, je als „Auswahl { Inhalt }“.

    Gemeint sind Auswahlen, die mit der Klasse enden, etwa „.a-baustein > .a-orga-kopf“; Regeln für etwas darin
    („.a-orga-kopf .a-unterzeile“) oder in Klammern („:is(.a-ort-flaeche) .a-textfeld“) zählen nicht.
    """
    source = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    found = []
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", source):
        pieces = re.sub(r"\([^()]*\)", "", selector).split(",")
        if any(re.search(rf"{re.escape(class_name)}$", piece.strip()) for piece in pieces):
            found.append(f"{selector.strip()} {{{body}}}")
    return found


def test_438_a1_auf_mein_profil_stehen_beide_flaechen_im_baustein(org):
    root = _tree(client_for(org.walhall_leitung).get("/profil/"))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["h-angaben", "h-rollen"]


def test_438_g3_ohne_organisation_steht_die_warnung_in_der_zweiten_flaeche_des_bausteins(org):
    root = _tree(client_for(org.ohne).get("/profil/"))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["h-angaben", "h-rollen"]
    assert "Du bist noch keiner Organisation zugeordnet." in _text(_areas(stacks[0])[1])


def test_438_a2_auf_der_seite_eines_stammes_stehen_kopf_und_flaechen_im_baustein(org):
    root = _tree(client_for(org.walhall_leitung).get(unit_address(org.walhall)))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["Kopf", "h-leitungen", "h-darunter", "h-personen"]


def test_438_a2_auch_auf_der_uebersicht_rechts_neben_der_gliederung(org):
    root = _tree(client_for(org.walhall_leitung).get("/organisation/"))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["Kopf", "h-leitungen", "h-darunter", "h-personen"]


def test_438_g1_auf_der_seite_einer_gruppe_ohne_organisationen_darunter(org):
    root = _tree(client_for(org.walhall_leitung).get(unit_address(org.falken)))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["Kopf", "h-leitungen", "h-personen"]


def test_438_g2_ein_admin_ohne_support_zugang_sieht_nur_den_kopf_im_baustein(org):
    root = _tree(client_for(org.max).get(unit_address(org.walhall)))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["Kopf"]


def test_438_a3_auf_verband_zwei_bausteine_und_die_ueberschrift_buende_dazwischen(org):
    root = _tree(client_for(org.verbandsleitung).get("/organisation/"))

    stacks = _stacks(root)
    assert [_labels(stack) for stack in stacks] == [
        ["h-verbandsleitung", "h-team"],
        # Die Bünde nach Namen: „DPBM Mosaik“ vor „Pfadfinderbund Boreas“.
        [f"h-bund-{org.mosaik.key}", f"h-bund-{org.boreas.key}"],
    ]
    # „Bünde“ steht außerhalb der Bausteine und behält ihre Abstände (#438, Frage 3).
    buende = _section(root, "h-buende")
    assert stacks[1] in buende.children
    assert not _all(stacks[0], lambda e: _attr(e, "id") == "h-buende")


def test_438_a6_veranstaltung_anlegen_schritt_1_grunddaten_und_ort_im_baustein(org):
    root = _tree(client_for(org.walhall_leitung).get("/veranstaltungen/erstellen/"))

    stacks = _stacks(root)
    assert len(stacks) == 1
    assert _labels(stacks[0]) == ["h-schritt", "h-ort"]


@pytest.mark.parametrize("selector", [".a-profilflaeche", ".a-orga-flaeche", ".a-ort-flaeche"])
def test_438_a5_die_flaechen_setzen_keinen_eigenen_abstand(selector):
    """Den Abstand zwischen den Flächen gibt nur noch der Baustein; die Klassen der Seiten setzen keinen Außenabstand."""
    assert [rule for rule in _rules(selector) if re.search(r"(^|[;{\s])margin(-top|-bottom)?\s*:", rule)] == []


def test_438_a5_der_kopf_einer_organisation_hat_seinen_abstand_nur_noch_im_katalog():
    """Im Bausteinkatalog stehen die drei Beispiele des Kopfs weiter mit 16 Pixeln untereinander (U3)."""
    with_margin = [rule for rule in _rules(".a-orga-kopf") if re.search(r"(^|[;{\s])margin\s*:", rule)]
    assert with_margin == [".a-baustein > .a-orga-kopf { margin: 0 0 16px; }"]
