"""Rauchtest „Bund anlegen“ und „… bearbeiten“ auf der Seite „Verband“ im Browser (#431): am PC und am Handy, nur mit der Tastatur.

Erika meldet sich wirklich bei der Keycloak-Testumgebung an und ist danach Verbandsleitung wie Vera in den
Szenarien. Geprüft wird, was nur ein Browser zeigt: Knopf, Stift und Schalter sind mit der Tastatur erreichbar,
die Dialoge sind modal, der Stift verdeckt den Knopf „Bundesleitung benennen“ nicht, nichts steht seitlich über, und
die Seiten bestehen die Prüfung auf Barrierefreiheit. Die Regeln selbst prüft tests/test_buende.py. Alle Namen sind erfunden.
"""

import pytest
from playwright.sync_api import Page, expect

from rauchtests.conftest import expect_modal, login, run_axe
from rauchtests.test_organisation import _no_side_scroll
from rauchtests.test_rauchtest import _all_visible, _stations_to_element, _type_like_a_phone
from rauchtests.test_verband import ADDRESS, _dialog, _settled, _verband_for_erika
from units.models import Unit

CREATE = 'a[href*="/bund-anlegen/"]'
SWITCH = 'dialog input[role="switch"]'


def _pen(bund) -> str:
    return f"#abschnitt-bund-{bund.key} .a-stift"


def _create_with_rings(page: Page, units: dict, type_name) -> None:
    """Nur mit der Tastatur: Knopf, Name, Schalter, „Anlegen“; danach steht der Bund mit der Meldung da."""
    page.goto(ADDRESS)
    _no_side_scroll(page)
    assert run_axe(page) == []
    expect(page.locator(CREATE)).to_have_accessible_name("Bund anlegen")
    _all_visible(_stations_to_element(page, CREATE, steps=60))
    page.keyboard.press("Enter")

    page.wait_for_url(f"{ADDRESS}verband/{units['dpv'].key}/bund-anlegen/")
    dialog = _dialog(page)
    expect(dialog).to_be_visible()
    expect_modal(dialog)
    expect(dialog.locator("h2")).to_have_text("Bund anlegen")
    field = page.get_by_label("Name (Pflicht)")
    expect(field).to_be_focused()
    _no_side_scroll(page)
    assert run_axe(page) == []
    type_name(field)
    expect(field).to_have_value("Pfadfinderbund Polarlicht")
    _all_visible(_stations_to_element(page, SWITCH, steps=10))
    expect(page.locator(SWITCH)).not_to_be_checked()
    page.keyboard.press(" ")
    expect(page.locator(SWITCH)).to_be_checked()
    _all_visible(_stations_to_element(page, "dialog .btn-primary", steps=10))
    page.keyboard.press("Enter")

    page.wait_for_url(ADDRESS)
    expect(page.locator(".a-kurz")).to_contain_text("Pfadfinderbund Polarlicht ist angelegt und hat Ringe.")
    expect(page.locator(".a-bund").filter(has_text="Pfadfinderbund Polarlicht")).to_be_visible()
    _settled(page)
    _no_side_scroll(page)
    assert run_axe(page) == []
    assert Unit.objects.get(name="Pfadfinderbund Polarlicht").has_rings


def _rename(page: Page, units: dict) -> None:
    """Nur mit der Tastatur: Stift von Boreas, ein doppelter Name mit Fehler am Feld, dann der neue Name."""
    boreas = units["boreas"]
    page.goto(ADDRESS)
    expect(page.locator(_pen(boreas))).to_have_accessible_name("Pfadfinderbund Boreas bearbeiten")
    _all_visible(_stations_to_element(page, _pen(boreas), steps=60))
    page.keyboard.press("Enter")

    page.wait_for_url(f"{ADDRESS}verband/bund/{boreas.key}/bearbeiten/")
    dialog = _dialog(page)
    expect(dialog.locator("h2")).to_have_text("Pfadfinderbund Boreas bearbeiten")
    expect(dialog.locator(SWITCH)).to_have_count(0)
    field = page.get_by_label("Name (Pflicht)")
    expect(field).to_be_focused()
    expect(field).to_have_value("Pfadfinderbund Boreas")
    _no_side_scroll(page)
    field.fill("dpbm mosaik")
    page.keyboard.press("Enter")
    expect(dialog.locator(".invalid-feedback")).to_have_text("Es gibt schon einen Bund ‚DPBM Mosaik‘.")
    assert run_axe(page) == []

    page.get_by_label("Name (Pflicht)").fill("Pfadfinderbund Nordwind")
    page.keyboard.press("Enter")
    page.wait_for_url(ADDRESS)
    expect(page.locator(".a-kurz")).to_contain_text("Pfadfinderbund Boreas heißt jetzt Pfadfinderbund Nordwind.")
    expect(page.locator(f"#h-bund-{boreas.key}")).to_have_text("Pfadfinderbund Nordwind")


def test_am_pc_nur_mit_der_tastatur_einen_bund_anlegen_und_umbenennen(pc):
    login(pc)
    units = _verband_for_erika()

    _create_with_rings(pc, units, lambda field: field.press_sequentially("Pfadfinderbund Polarlicht"))
    _rename(pc, units)


def test_am_handy_nur_mit_der_tastatur_und_mit_wortvorschlag_anlegen_und_umbenennen(handy):
    login(handy)
    units = _verband_for_erika()

    _create_with_rings(handy, units,
                       lambda field: _type_like_a_phone(field, "Pfadfinderbund", " Polar", " Polarlicht", ""))
    _rename(handy, units)


@pytest.mark.parametrize("device", ["pc", "handy"])
def test_stift_und_bundesleitung_benennen_stehen_nebeneinander_ohne_sich_zu_verdecken(request, browser_name, device):
    page = request.getfixturevalue(device)
    login(page)
    units = _verband_for_erika()
    Unit.objects.filter(pk=units["boreas"].pk).update(name="Pfadfinderinnen- und Pfadfinderbund Boreas im hohen Norden")
    page.goto(ADDRESS)

    pen = page.locator(_pen(units["boreas"])).bounding_box()
    button = page.locator(f"#abschnitt-bund-{units['boreas'].key} .a-flaeche-aktion").bounding_box()

    assert button["x"] + button["width"] <= pen["x"], (button, pen)
    _no_side_scroll(page)
