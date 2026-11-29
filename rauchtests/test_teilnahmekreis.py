"""Rauchtest „Teilnahmekreis“ im Browser (#387, TG8 und TG9): Schritt 3 „Anmeldung“, der Dialog „Teilnahmekreis
festlegen“ und die Kachel „Teilnahmekreis“, am PC und am Handy, je nur mit der Tastatur und ohne Skript.

Erika meldet sich wirklich bei der Keycloak-Testumgebung an, ist Mitglied der Sippe Falken (Stamm Walhall, Bund Boreas)
und legt das „Pfingstlager 2028“ gerade an, mit Beginn in rund einem halben Jahr (wie rauchtests/test_fristen.py).
Geprüft wird, was nur ein Browser zeigt: „Festlegen“ öffnet den Dialog mit Enter; mit Skript filtert „Organisation
suchen“ die Liste beim Tippen und zeigt die Organisationen darüber zur Orientierung, ohne Skript tut „Suchen“ dasselbe
(TG9); die Leertaste setzt das Häkchen, die Marke erscheint unter „Gewählt:“, „Übernehmen“ zeigt sie in Schritt 3; nichts
steht seitlich über, der Fokus ist zu sehen, und die Seiten bestehen die Prüfung auf Barrierefreiheit (nur mit Skript,
wie in den übrigen Rauchtests ohne Skript). Die Regeln selbst prüft tests/test_teilnahmekreis.py. Alle Namen sind
erfunden.
"""

from datetime import time, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from playwright.sync_api import Page, expect

from events.models import AudiencePart, Event
from rauchtests.conftest import BASE, expect_modal, login, run_axe
from rauchtests.test_organisation import _no_side_scroll
from rauchtests.test_rauchtest import _all_visible, _stations_to_element
from rauchtests.test_veranstaltungen import _dialog, _erika_in_den_falken
from roles.models import Role
from tests.test_rollen import unit
from units.models import Unit

LIST = f"{BASE}/veranstaltungen/"
SET_BUTTON = '.a-kreisfeld button[name="teilnahmekreis"]'
SEARCH = 'dialog input[name="suche"]'
SUBMIT = 'dialog.a-dialog .a-dialog-fuss button[type="submit"]'
TILE = '[aria-labelledby="h-teilnahmekreis"]'
U = Unit.Kind


def _pfingstlager(creating: bool) -> Event:
    erika = get_user_model().objects.get(username="erika.testfrau")
    start = timezone.localdate() + timedelta(days=180)
    found = Event.objects.create(name="Pfingstlager 2028", start=start, start_time=time(18, 0),
                                 end=start + timedelta(days=3), end_time=time(12, 0), location="Burg Ludwigstein",
                                 creating_by=erika if creating else None)
    found.leads.add(erika)
    return found


def _boreas_mit_zugvoegeln() -> Unit:
    """Erika in den Falken, dazu der Stamm Zugvögel mit der Sippe Adler im selben Bund."""
    _erika_in_den_falken()
    boreas = Role.objects.get(user__username="erika.testfrau", kind=Role.Kind.MEMBER).unit.parent.parent
    zugvoegel = unit(U.TROOP, "Zugvögel", boreas)
    unit(U.GROUP, "Sippe Adler", zugvoegel)
    return Unit.objects.get(name="Sippe Falken")


def _marke(where) -> None:
    """Genau eine Marke „Sippe Falken“ mit „Stamm Walhall“ klein daneben."""
    expect(where.locator(".a-kreismarke .a-kreismarke-name")).to_have_text(["Sippe Falken"])
    expect(where.locator(".a-kreismarke small")).to_have_text(["Stamm Walhall"])


def _sichtbar(page: Page) -> list[str]:
    """Die Namen der Einträge im Dialog, die gerade zu sehen sind."""
    return page.locator("dialog .a-ka-eintrag:visible .a-ka-name").all_inner_texts()


def _mit_der_tastatur(page: Page, steps: int) -> None:
    login(page)
    falken = _boreas_mit_zugvoegeln()
    entry = _pfingstlager(creating=True)
    page.goto(f"{LIST}{entry.key}/anlegen/anmeldung/")
    expect(page.locator(".a-kreisfeld")).to_contain_text("Noch nicht festgelegt")
    _no_side_scroll(page)
    assert run_axe(page) == []

    _all_visible(_stations_to_element(page, SET_BUTTON, steps=steps))
    page.keyboard.press("Enter")
    page.wait_for_url(f"{LIST}{entry.key}/anlegen/anmeldung/teilnahmekreis/")
    dialog = _dialog(page)
    expect(dialog).to_be_visible()
    expect_modal(dialog)
    expect(dialog.locator("h2")).to_have_text("Teilnahmekreis festlegen")
    # Mit Skript filtert die Liste beim Tippen; der Knopf „Suchen“ ist nicht nötig (TG9, N3).
    expect(dialog.locator(".a-textfeld.ist-filter button")).to_be_hidden()
    _no_side_scroll(page)
    assert run_axe(page) == []

    _all_visible(_stations_to_element(page, SEARCH, steps=10))
    page.keyboard.type("Fal")
    expect(dialog.locator(".a-ka-eintrag:visible")).to_have_count(3)
    assert _sichtbar(page) == ["Pfadfinderbund Boreas", "Stamm Walhall", "Sippe Falken"]
    # Enter sucht nicht neu und schickt nichts ab.
    page.keyboard.press("Enter")
    expect(dialog).to_be_visible()
    assert page.url.endswith("/anlegen/anmeldung/teilnahmekreis/")

    box = f'dialog input[value="organisation-{falken.key}"]'
    _all_visible(_stations_to_element(page, box, steps=10))
    page.keyboard.press(" ")
    expect(page.locator(box)).to_be_checked()
    _marke(dialog.locator(".a-ka-gewaehlt"))
    expect(dialog.locator("summary .a-ka-zahl").first).to_have_text("1 gewählt")
    # Leeren zeigt wieder alles; das Häkchen bleibt (TG9).
    page.locator(SEARCH).fill("")
    page.locator(SEARCH).dispatch_event("input")
    expect(dialog.locator(".a-ka-eintrag:visible")).to_have_count(5)
    assert run_axe(page) == []

    _all_visible(_stations_to_element(page, SUBMIT, steps=20))
    page.keyboard.press("Enter")
    page.wait_for_url(f"{LIST}{entry.key}/anlegen/anmeldung/**")
    _marke(page.locator(".a-kreisfeld"))
    _no_side_scroll(page)
    assert run_axe(page) == []


def test_am_pc_nur_mit_der_tastatur(pc):
    _mit_der_tastatur(pc, steps=30)


def test_am_handy_nur_mit_der_tastatur(handy):
    _mit_der_tastatur(handy, steps=30)


def test_einzeln_gewaehlte_gruppe_bleibt_beim_abwaehlen_der_organisation_darueber(pc):
    """Befund M1 der unabhängigen Prüfung: Gespeichert sind „Stamm Walhall“ und „Sippe Falken“ (TG7). Wer mit Skript den
    Haken bei Walhall setzt oder wegnimmt, ändert an der einzeln gewählten Sippe nichts, wie der Server sie zeigt;
    „Übernehmen“ speichert dann nur „Sippe Falken“."""
    login(pc)
    falken = _boreas_mit_zugvoegeln()
    walhall = falken.parent
    entry = _pfingstlager(creating=False)
    for chosen in (walhall, falken):
        AudiencePart.objects.create(event=entry, kind=AudiencePart.Kind.UNIT, unit=chosen)
    pc.goto(f"{LIST}{entry.key}/teilnahmekreis/")
    walhall_box = pc.locator(f'dialog input[value="organisation-{walhall.key}"]')
    falken_box = pc.locator(f'dialog input[value="organisation-{falken.key}"]')
    marks = pc.locator("dialog .a-ka-gewaehlt .a-kreismarke-name")
    expect(falken_box).to_be_checked()
    expect(falken_box).to_be_enabled()
    # Zweite Prüfung, G-D: Wer bei gewähltem Walhall den Haken bei Falken wegnimmt, sieht Falken wieder „mit dabei“.
    falken_box.click()  # uncheck() bestünde darauf, dass der Haken weg bleibt
    expect(falken_box).to_be_checked()
    expect(falken_box).to_be_disabled()
    expect(marks).to_have_text(["Stamm Walhall"])
    pc.goto(f"{LIST}{entry.key}/teilnahmekreis/")

    walhall_box.uncheck()
    expect(falken_box).to_be_checked()
    expect(falken_box).to_be_enabled()
    expect(marks).to_have_text(["Sippe Falken"])
    walhall_box.check()
    expect(falken_box).to_be_checked()
    expect(falken_box).to_be_enabled()
    expect(marks).to_have_text(["Sippe Falken", "Stamm Walhall"])
    walhall_box.uncheck()

    pc.locator(SUBMIT).click()
    pc.wait_for_url(f"{LIST}{entry.key}/**")
    _marke(pc.locator(TILE))
    assert {part.unit_id for part in entry.audience.all()} == {falken.pk}


def _ohne_skript(page: Page) -> None:
    login(page)
    falken = _boreas_mit_zugvoegeln()
    entry = _pfingstlager(creating=False)
    page.goto(f"{LIST}{entry.key}/")
    expect(page.locator(TILE)).to_contain_text("Noch nicht festgelegt")
    page.locator(f"{TILE} a.a-stift").click()
    page.wait_for_url(f"{LIST}{entry.key}/teilnahmekreis/")
    expect(_dialog(page)).to_be_visible()

    # Ohne Skript sucht „Suchen“ und zeigt dasselbe wie das Filtern beim Tippen (TG9).
    page.locator(SEARCH).fill("Fal")
    page.locator("dialog .a-textfeld.ist-filter button").click()
    expect(page.locator("dialog .a-ka-eintrag:visible")).to_have_count(3)
    assert _sichtbar(page) == ["Pfadfinderbund Boreas", "Stamm Walhall", "Sippe Falken"]
    page.locator(f'dialog input[value="organisation-{falken.key}"]').check()
    _no_side_scroll(page)
    page.locator(SUBMIT).click()

    page.wait_for_url(f"{LIST}{entry.key}/**")
    expect(page.get_by_text("Der Teilnahmekreis von Pfingstlager 2028 ist gespeichert.")).to_be_visible()
    _marke(page.locator(TILE))
    _no_side_scroll(page)


def test_am_pc_ohne_skript_mit_der_maus(pc_ohne_skript):
    _ohne_skript(pc_ohne_skript)


def test_am_handy_ohne_skript_mit_tippen(handy_ohne_skript):
    _ohne_skript(handy_ohne_skript)
