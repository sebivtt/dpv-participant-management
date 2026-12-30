"""Rauchtest „Bund anlegen“ und „… bearbeiten“ auf der Seite „Verband“ im Browser (#431): am PC und am Handy, nur mit der Tastatur.

Erika meldet sich wirklich bei der Keycloak-Testumgebung an und ist danach Verbandsleitung wie Vera in den
Szenarien. Geprüft wird, was nur ein Browser zeigt: Knopf, Stift und Schalter sind mit der Tastatur erreichbar,
die Dialoge sind modal, der Stift verdeckt den Namen des Bundes nicht, Enter wirkt je Feld, nichts steht seitlich
über, und die Seiten bestehen die Prüfung auf Barrierefreiheit. Die Regeln selbst prüft tests/test_buende.py. Alle Namen sind erfunden.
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
    # Der Text muss auch zu sehen sein: Neben „Speichern“ steht das Feld in einer eigenen Zeile, und Bootstrap blendet
    # den Fehler nur direkt neben dem Feld ein.
    expect(dialog.locator(".invalid-feedback")).to_be_visible()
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
def test_der_stift_verdeckt_einen_langen_namen_des_bundes_nicht(request, browser_name, device):
    page = request.getfixturevalue(device)
    login(page)
    units = _verband_for_erika()
    Unit.objects.filter(pk=units["boreas"].pk).update(name="Pfadfinderinnen- und Pfadfinderbund Boreas im hohen Norden")
    page.goto(ADDRESS)

    pen = page.locator(_pen(units["boreas"])).bounding_box()
    # Die Zeilen des Namens selbst, nicht sein Kasten: Der darf bis zum Rand reichen.
    lines = page.evaluate("""id => {
        const range = document.createRange();
        range.selectNodeContents(document.getElementById(id));
        return Array.from(range.getClientRects(), r => ({x: r.x, y: r.y, width: r.width, height: r.height}));
    }""", f"h-bund-{units['boreas'].key}")

    assert lines
    for line in lines:
        beside = line["x"] + line["width"] <= pen["x"]
        below = line["y"] >= pen["y"] + pen["height"]
        assert beside or below, (line, pen)
    _no_side_scroll(page)


def _open_pen(page: Page, bund):
    """Öffnet „… bearbeiten“ über den Stift und gibt den Dialog zurück, sobald er steht."""
    page.goto(ADDRESS)
    page.locator(_pen(bund)).click()
    page.wait_for_url(f"{ADDRESS}verband/bund/{bund.key}/bearbeiten/*")
    expect(_dialog(page).locator("h2")).to_have_text(f"{bund.name} bearbeiten")
    return _dialog(page)


@pytest.mark.parametrize("device", ["pc", "handy"])
def test_getippter_name_bleibt_beim_suchen_und_wird_beim_benennen_nicht_gespeichert(request, browser_name, device):
    """S2 bis S4 im Browser: Enter im Suchfeld sucht, statt den Namen zu speichern."""
    page = request.getfixturevalue(device)
    login(page)
    units = _verband_for_erika()
    boreas = units["boreas"]
    dialog = _open_pen(page, boreas)

    page.get_by_label("Name (Pflicht)").fill("Pfadfinderbund Nordwind")
    page.get_by_label("Mail oder Benutzername").fill("otto.ohne@example.org")
    page.keyboard.press("Enter")

    expect(dialog.locator(".a-treffer")).to_contain_text("Otto Ohne")
    expect(page.get_by_label("Name (Pflicht)")).to_have_value("Pfadfinderbund Nordwind")
    expect(page.get_by_label("Mail oder Benutzername")).to_be_focused()
    assert "#" not in page.url  # mit Skript bleibt die Seite stehen, statt zum Abschnitt zu springen (#220)
    _no_side_scroll(page)
    assert run_axe(page) == []
    dialog.get_by_role("button", name="Benennen Otto Ohne").click()

    page.wait_for_url(ADDRESS)
    expect(page.locator(".a-kurz")).to_contain_text(
        "Otto Ohne ist jetzt Bundesleitung von Pfadfinderbund Boreas. Der neue Name ist nicht gespeichert.")
    boreas.refresh_from_db()
    assert boreas.name == "Pfadfinderbund Boreas"


def test_enter_im_namen_speichert_auch_wenn_im_suchfeld_etwas_steht(pc):
    login(pc)
    boreas = _verband_for_erika()["boreas"]
    _open_pen(pc, boreas)

    pc.get_by_label("Mail oder Benutzername").fill("otto.ohne@example.org")
    pc.get_by_label("Name (Pflicht)").fill("Pfadfinderbund Nordwind")
    pc.keyboard.press("Enter")

    pc.wait_for_url(ADDRESS)
    expect(pc.locator(".a-kurz")).to_contain_text("Pfadfinderbund Boreas heißt jetzt Pfadfinderbund Nordwind.")


def test_ohne_skript_bleibt_der_getippte_name_beim_suchen_stehen(pc_ohne_skript):
    page = pc_ohne_skript
    login(page)
    boreas = _verband_for_erika()["boreas"]
    dialog = _open_pen(page, boreas)

    page.get_by_label("Name (Pflicht)").fill("Pfadfinderbund Nordwind")
    page.get_by_label("Mail oder Benutzername").fill("otto.ohne@example.org")
    page.keyboard.press("Enter")
    expect(dialog.locator(".a-treffer")).to_contain_text("Otto Ohne")
    expect(page.get_by_label("Name (Pflicht)")).to_have_value("Pfadfinderbund Nordwind")

    page.get_by_label("Mail oder Benutzername").fill("niemand@example.org")
    dialog.get_by_role("button", name="Suchen").click()
    expect(dialog).to_contain_text("Kein Konto gefunden.")
    expect(page.get_by_label("Name (Pflicht)")).to_have_value("Pfadfinderbund Nordwind")
    boreas.refresh_from_db()
    assert boreas.name == "Pfadfinderbund Boreas"
