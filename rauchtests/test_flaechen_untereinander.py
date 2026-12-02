"""Rauchtest: Baustein „Flächen untereinander“ im Bausteinkatalog (#434, A3), am PC und am Handy.

Den Abstand zwischen zwei Flächen bestimmt erst der Browser; deshalb wird er hier gemessen. Die Seiten, die
den Baustein einbinden, messen ihre eigenen Rauchtests (rauchtests/test_anmeldungen.py, rauchtests/test_kreise.py).
Das Kürzel verweist auf die „Szenarien (30.11.2026)“ in #434.

Seit #438 misst die Datei auch „Mein Profil“, „Organisation“, „Verband“ und Schritt 1 von „Veranstaltung anlegen“;
deren Kürzel stehen mit „#438“ davor und verweisen auf die „Szenarien (02.12.2026)“ in #438. Welche Flächen im
Baustein stehen, prüft tests/test_flaechen_untereinander.py. Alle Daten sind erfunden.
"""

import pytest
from playwright.sync_api import Page

from rauchtests.conftest import BASE, login
from rauchtests.test_fussbereich import ABSTAND, _lage
from rauchtests.test_organisation import _no_side_scroll, _walhall_for_erika
from rauchtests.test_verband import _verband_for_erika
from roles.models import Role
from tests.test_rollen import give, person

pytestmark = pytest.mark.django_db(transaction=True)

EINTRAG = 'section[aria-labelledby="h-flaechenuntereinander"]'


def _abstaende_im_eintrag(page: Page) -> list[int]:
    """Die senkrechten Abstände zwischen den Flächen des Katalogeintrags, in Pixeln."""
    return page.locator(f"{EINTRAG} .a-flaechen").evaluate("""stack => {
        const flaechen = [...stack.children].filter(e => e.classList.contains("a-flaeche"));
        const found = [];
        for (let i = 1; i < flaechen.length; i++) {
            found.push(Math.round(flaechen[i].getBoundingClientRect().top - flaechen[i - 1].getBoundingClientRect().bottom));
        }
        return found;
    }""")


@pytest.mark.bausteinkatalog
@pytest.mark.parametrize("geraet", ["pc", "handy"])
# browser_name steht hier, damit der Test in allen drei Browsern läuft (conftest.py); das Gerät kommt erst im Test.
def test_a3_im_katalog_stehen_20_pixel_zwischen_den_flaechen(request, browser_name, geraet):
    page = request.getfixturevalue(geraet)
    login(page)

    page.goto(f"{BASE}/bausteine/")

    assert _abstaende_im_eintrag(page) == [20]
    _no_side_scroll(page)


# ---------- #438: die Seiten, die den Baustein seit #438 einbinden ----------


def _abstaende(page: Page, selectors: list[str]) -> list[int]:
    """Die senkrechten Abstände zwischen den Teilen, je vom unteren Rand des einen zum oberen des nächsten, in Pixeln."""
    return page.evaluate(
        """selectors => {
            const teile = selectors.map(s => document.querySelector(s));
            const found = [];
            for (let i = 1; i < teile.length; i++) {
                found.push(Math.round(teile[i].getBoundingClientRect().top - teile[i - 1].getBoundingClientRect().bottom));
            }
            return found;
        }""",
        selectors,
    )


def _seitenende(page: Page, letzte_flaeche: str) -> int:
    """Abstand zwischen der letzten Fläche und der Linie des Fußbereichs, auf einer Seite, die länger als das Fenster ist.

    Gemessen ab der Fläche selbst, nicht ab dem untersten Kasten: Auf „Organisation“ lag der Abstand unter der letzten
    Fläche am PC innerhalb der Seite rechts und wäre sonst nicht zu sehen (unabhängige Prüfung zu #438, B1).
    """
    lage = _lage(page)
    assert lage["seite"] > lage["fenster"], lage
    unten = page.locator(letzte_flaeche).last.evaluate("e => e.getBoundingClientRect().bottom + scrollY")
    assert abs(lage["inhalt"] - unten) <= 1, (lage, unten)
    return round(lage["oben"] - unten)


ORGA = [".a-orga-kopf", "#abschnitt-leitungen", "#abschnitt-darunter", "#abschnitt-personen"]


@pytest.mark.parametrize("geraet", ["pc", "handy"])
def test_438_a1_a2_g1_a4_a6_u2_20_pixel_auf_profil_organisation_und_beim_anlegen(request, browser_name, geraet):
    page = request.getfixturevalue(geraet)
    login(page)
    orgs = _walhall_for_erika()
    # Genug Mitglieder, dass die Seite von Walhall am PC länger ist als die Gliederung daneben; sonst bestimmt die
    # Gliederung das Seitenende (unabhängige Prüfung zu #438, B1). Namen erfunden.
    for nummer in range(1, 13):
        give(person(f"mia.mitglied{nummer}", "Mia", f"Mitglied {nummer}"), Role.Kind.MEMBER, orgs["walhall"])

    # A1: „Mein Profil“
    page.goto(f"{BASE}/profil/")
    assert _abstaende(page, ['[aria-labelledby="h-angaben"]', "#abschnitt-rollen"]) == [20]
    assert _seitenende(page, "#abschnitt-rollen") == ABSTAND
    _no_side_scroll(page)

    # A2: Seite eines Stammes, Kopf und drei Flächen
    page.goto(f"{BASE}/organisation/{orgs['walhall'].key}/")
    assert _abstaende(page, ORGA) == [20, 20, 20]
    # Am PC vorher 72 Pixel (16 unter der letzten Fläche dazu); jetzt wie überall (Sebastian: „56 wie überall“).
    assert _seitenende(page, "#abschnitt-personen") == ABSTAND
    _no_side_scroll(page)

    # G1: Seite einer Gruppe ohne „Organisationen darunter“
    page.goto(f"{BASE}/organisation/{orgs['falken'].key}/")
    assert _abstaende(page, [ORGA[0], ORGA[1], ORGA[3]]) == [20, 20]
    _no_side_scroll(page)

    # A2: Am PC steht die Seite der eigenen Organisation auch rechts neben der Gliederung der Übersicht;
    # am Handy zeigt die Übersicht nur die Gliederung.
    if geraet == "pc":
        page.goto(f"{BASE}/organisation/")
        assert _abstaende(page, ORGA) == [20, 20, 20]
        _no_side_scroll(page)

    # A6: Schritt 1 von „Veranstaltung anlegen“, wie vorher
    page.goto(f"{BASE}/veranstaltungen/erstellen/")
    assert _abstaende(page, ['[aria-labelledby="h-schritt"]', '[aria-labelledby="h-ort"]']) == [20]
    _no_side_scroll(page)


@pytest.mark.parametrize("geraet", ["pc", "handy"])
def test_438_a3_a4_20_pixel_auf_verband_und_buende_mit_ihren_abstaenden(request, browser_name, geraet):
    page = request.getfixturevalue(geraet)
    login(page)
    _verband_for_erika()

    page.goto(f"{BASE}/organisation/")

    # Verbandsleitung → Team: 20; Team → „Bünde“: 40; „Bünde“ → erster Bund: 20; zwischen den Bünden: 20.
    teile = ["#abschnitt-verbandsleitung", "#abschnitt-team", "#h-buende", ".a-bund", ".a-bund ~ .a-bund"]
    assert _abstaende(page, teile) == [20, 40, 20, 20]
    # Vorher 72 Pixel; jetzt wie überall (Sebastian bei der Vorschau: „56 wie überall“).
    assert _seitenende(page, ".a-bund") == ABSTAND
    _no_side_scroll(page)


@pytest.mark.bausteinkatalog
@pytest.mark.parametrize("geraet", ["pc", "handy"])
def test_438_u3_im_katalog_stehen_die_koepfe_einer_organisation_wie_vorher(request, browser_name, geraet):
    page = request.getfixturevalue(geraet)
    login(page)

    page.goto(f"{BASE}/bausteine/")

    abstaende = page.locator('section[aria-labelledby="h-orgakopf"]').evaluate("""eintrag => {
        const koepfe = [...eintrag.querySelectorAll(".a-orga-kopf")];
        return koepfe.slice(1).map((kopf, i) => Math.round(kopf.getBoundingClientRect().top - koepfe[i].getBoundingClientRect().bottom));
    }""")
    assert abstaende == [16, 16]
