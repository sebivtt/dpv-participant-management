"""Rauchtest: Die Rauchtests fangen ganze Fehlerklassen der Oberfläche (#327).

Die Kürzel S1 bis S13 und U2 verweisen auf den Kommentar „Szenarien (26.11.2026)“ in #327. Die Wächter selbst
stehen in conftest.py und laufen bei jedem Rauchtest mit: Fehler im Skript, Dateien, die nicht laden, und
überstehender Text machen jeden Rauchtest rot. Hier wird nachgestellt, dass sie das tun, und was der zentrale
Umbruch langer Wörter zeigt. Eingeschmuggelt wird dabei nichts ins Tool: Der Browser bekommt die echten Dateien,
der Test ändert sie nur auf dem Weg zum Browser. Jeder Test läuft in Chromium, Firefox und WebKit. Alle Namen
sind erfunden.
"""

import re

import pytest
from django.contrib.auth import get_user_model
from django.conf import settings
from playwright.sync_api import BrowserContext, Page, Route, expect

from rauchtests.conftest import BASE, check_errors_after_test, check_overflow, login, overflows, script_errors
from rauchtests.test_dialog_umbruch import _daten, _verwaltet, _zeilenenden
from rauchtests.test_entfernen import _walhall_for_erika
from rauchtests.test_fahrtenname_umbruch import STURMVOGEL, _page
from rauchtests.test_organisation import _no_side_scroll
from rauchtests.test_rauchtest import _on_login_page
from tests.test_rollen import unit
from units.models import Unit

pytestmark = pytest.mark.django_db(transaction=True)

U = Unit.Kind
PANNE = "Panne im Test, Teil"
PROFILE = f"{BASE}/profil/"
SAVED = "Dein Fahrtenname ist gespeichert."
WANDERFALKEN = "Stamm Wanderfalkenhorstgemeinschaft"


def _change_file(context: BrowserContext, name: str, change) -> None:
    """Liefert die echte Datei `core/<name>` des Tools, aber mit `change(text)` geändert, an jede Seite des Kontexts."""

    def answer(route: Route) -> None:
        response = route.fetch()
        route.fulfill(response=response, body=change(response.text()))

    context.route(f"**/static/core/{name}", answer)


def _breakdown_in_part(context: BrowserContext, part: str) -> None:
    """Baut in den Teil `part` von app.js einen Skriptfehler ein, gleich an seinem Anfang (S1, S2)."""

    def change(text: str) -> str:
        breakdown = f'throw new Error("{PANNE} {part}");'
        start = re.search(rf'part\("{re.escape(part)}", function \(\) {{\n', text)
        if start:
            return text[: start.end()] + f"    {breakdown}\n" + text[start.end() :]
        # Vor #327 gab es keine Teile, die für sich laufen; die Panne steht dann vor dem Kommentar des Teils.
        heading = re.search(rf"\n  // {re.escape(part)}[ :(]", text)
        assert heading, f"Teil {part!r} fehlt in app.js"
        return text[: heading.start()] + f"\n  {breakdown}" + text[heading.start() :]

    _change_file(context, "app.js", change)


def _add_css(context: BrowserContext, rule: str) -> None:
    _change_file(context, "app.css", lambda text: f"{text}\n{rule}\n")


def _wait_for(page: Page, found) -> None:
    """Wartet bis zu 5 Sekunden, bis `found()` etwas liefert; manche Meldungen kommen kurz nach dem Laden."""
    for _ in range(50):
        if found():
            return
        page.wait_for_timeout(100)
    raise AssertionError("Der Browser hat nach 5 Sekunden nichts gemeldet.")


def _report(page: Page, expected: tuple[str, ...] = ()) -> str:
    """Was der Wächter am Ende des Tests meldete, als Text; leer, wenn er grün bliebe."""
    page.context.close()
    try:
        check_errors_after_test(expected)
    except AssertionError as error:
        return str(error)
    return ""


def _set_scout_name(value: str) -> None:
    get_user_model().objects.filter(username="erika.testfrau").update(scout_name=value)


# ---------- A. Fehler im Skript ----------


# S1: Ein Fehler im Teil „Gliederung“ macht jeden Rauchtest rot, der eine Seite des Tools öffnet; der Bericht
# nennt Meldung und Seite. Der Wächter läuft bei jedem Rauchtest mit.
def test_s1_skriptfehler_macht_den_rauchtest_rot_und_nennt_meldung_und_seite(request, pc):
    assert "_keine_fehler_und_nichts_ragt_hinaus" in request.fixturenames
    login(pc)
    _breakdown_in_part(pc.context, "Gliederung")

    pc.goto(PROFILE)
    _wait_for(pc, lambda: script_errors(pc.context))

    report = _report(pc)
    assert f"Skriptfehler auf {PROFILE}: Error: {PANNE} Gliederung" in report, report


# S2: Dieselbe Panne im Teil „Zahl der Zeichen“: Erika speichert am Handy ihren Fahrtennamen, die kurze Meldung
# erscheint trotzdem und verschwindet wieder, das Menü öffnet und schließt sich. Der Fehler steht in der
# Fehlerliste des Browsers; ohne die Angabe der Panne wäre der Test nach S1 rot.
@pytest.mark.fehler_erwartet(rf"Skriptfehler auf .*: Error: {PANNE} Zahl der Zeichen$")
def test_s2_panne_in_einem_teil_laesst_die_anderen_teile_laufen(handy):
    login(handy)
    _set_scout_name("Falkenflug")
    _breakdown_in_part(handy.context, "Zahl der Zeichen")
    handy.goto(PROFILE)

    handy.locator("[data-oeffnen]").click()
    field = handy.get_by_label("Fahrtenname", exact=True)
    field.fill("Kiwi")
    with handy.expect_navigation(wait_until="load"):
        field.press("Enter")

    notice = handy.locator("#kurzmeldungen .a-kurz")
    expect(notice).to_contain_text(SAVED)
    expect(notice).to_have_count(0, timeout=10_000)
    handy.get_by_role("button", name="Menü").click()
    menu = handy.get_by_role("dialog", name="Menü")
    expect(menu).to_be_visible()
    menu.get_by_role("button", name="Menü schließen").click()
    expect(menu).to_be_hidden()
    assert f"{PANNE} Zahl der Zeichen" in " ".join(script_errors(handy.context))


# S3: Die Gestaltungsdatei oder das Skript lädt nicht: Der Rauchtest wird rot und nennt die Datei.
@pytest.mark.parametrize("name", ["app.css", "app.js"])
def test_s3_datei_des_tools_laedt_nicht_und_der_rauchtest_nennt_sie(pc, name):
    login(pc)
    pc.context.route(f"**/static/core/{name}", lambda route: route.fulfill(status=404, body="Nicht gefunden"))

    pc.goto(PROFILE)
    _wait_for(pc, lambda: script_errors(pc.context))

    report = _report(pc)
    assert f"Datei des Tools lädt nicht (404): {BASE}/static/core/{name} auf {PROFILE}" in report, report


# S4: Ein Test, der absichtlich einen Serverfehler nachstellt und ihn angibt, bleibt grün; kommt ein anderer,
# nicht angegebener Fehler dazu, wird er rot. Den echten Fall zeigt rauchtests/test_vorschlaege_fehlschlag.py.
def test_s4_angegebene_panne_bleibt_gruen_jeder_andere_fehler_wird_rot(pc):
    login(pc)
    probe = f"{BASE}/probe-serverfehler/"
    pc.context.route(probe, lambda route: route.fulfill(status=500, body="Serverfehler"))
    pc.goto(PROFILE)
    expected = (r"\(500\): .*/probe-serverfehler/",)

    pc.evaluate("address => fetch(address)", probe)
    _wait_for(pc, lambda: script_errors(pc.context))
    assert script_errors(pc.context) == [f"Datei des Tools lädt nicht (500): {probe} auf {PROFILE}"]

    pc.evaluate("setTimeout(() => { throw new Error('nicht angegeben'); })")
    _wait_for(pc, lambda: len(script_errors(pc.context)) > 1)
    report = _report(pc, expected)
    assert "Error: nicht angegeben" in report, report
    assert "probe-serverfehler" not in report, report


# S4, der grüne Fall für sich: nur die angegebene Panne.
def test_s4_nur_die_angegebene_panne_bleibt_gruen(pc):
    login(pc)
    probe = f"{BASE}/probe-serverfehler/"
    pc.context.route(probe, lambda route: route.fulfill(status=500, body="Serverfehler"))
    pc.goto(PROFILE)

    pc.evaluate("address => fetch(address)", probe)
    _wait_for(pc, lambda: script_errors(pc.context))

    assert _report(pc, (r"\(500\): .*/probe-serverfehler/",)) == ""


# S5: Der Browser meldet nur eine Warnung: grün. Zum Vergleich macht dieselbe Meldung als Fehler den Test rot.
def test_s5_warnung_zaehlt_nicht_eine_fehlermeldung_schon(pc):
    login(pc)
    pc.goto(PROFILE)

    pc.evaluate("console.warn('nur eine Warnung')")
    pc.wait_for_timeout(300)
    assert script_errors(pc.context) == []

    pc.evaluate("console.error('eine Fehlermeldung')")
    _wait_for(pc, lambda: script_errors(pc.context))
    assert f"Fehlermeldung des Browsers auf {PROFILE}: eine Fehlermeldung" in _report(pc)


# S6: Eine Seite von Keycloak meldet einen Fehler: Der Rauchtest bleibt deswegen grün.
def test_s6_fehler_auf_einer_seite_von_keycloak_zaehlt_nicht(pc):
    pc.goto(f"{BASE}/")
    pc.get_by_role("button", name="Mit DPV-Konto anmelden").click()
    pc.wait_for_url(f"{settings.KEYCLOAK_REALM_URL}/**")

    pc.evaluate("console.error('Fehler bei Keycloak'); setTimeout(() => { throw new Error('Fehler bei Keycloak'); })")
    pc.wait_for_timeout(500)

    assert script_errors(pc.context) == []
    assert _report(pc) == ""


# ---------- B. Überstehender Text ----------


# S7: Eine Kachel auf der Seite einer Organisation wird breiter als der Bildschirm: Der Rauchtest wird rot und
# nennt Seite und Element, am PC und am Handy, mit und ohne Skript.
@pytest.mark.parametrize("device", ["pc", "handy", "pc_ohne_skript", "handy_ohne_skript"])
def test_s7_zu_breite_kachel_macht_den_rauchtest_rot_und_nennt_seite_und_element(request, browser_name, device):
    page: Page = request.getfixturevalue(device)
    login(page)
    units = _walhall_for_erika()
    address = f"{BASE}/organisation/{units['walhall'].key}/"
    _add_css(page.context, "#abschnitt-leitungen { min-width: 1500px; }")

    page.goto(address)

    report = _report(page)
    assert f"{address} bei " in report, report
    assert re.search(r'<section id="abschnitt-leitungen" class="[^"]*a-orga-flaeche[^"]*"> „[^“]*“ ragt \d+ Pixel über den rechten Rand', report), report
    assert "Seite ist " in report, report


# S7 auf einer Zwischenseite (Befund M1 der unabhängigen Prüfung): Verlässt der Test die Seite gleich nach dem Laden
# wieder, meldet der Wächter den Überstand trotzdem, auch wenn er die Seite kein zweites Mal messen kann.
def test_s7_ueberstand_auf_einer_seite_die_der_test_gleich_verlaesst_wird_gemeldet(pc):
    login(pc)
    units = _walhall_for_erika()
    address = f"{BASE}/organisation/{units['walhall'].key}/"
    _add_css(pc.context, "#abschnitt-leitungen { min-width: 1500px; }")

    pc.goto(address)
    pc.goto(PROFILE)

    report = _report(pc)
    assert f"{address} bei " in report, report


# S7, Gegenprobe: Ohne die Änderung bleibt dieselbe Seite grün, am PC und am Handy, mit und ohne Skript.
@pytest.mark.parametrize("device", ["pc", "handy", "pc_ohne_skript", "handy_ohne_skript"])
def test_s7_seite_einer_organisation_ohne_aenderung_bleibt_gruen(request, browser_name, device):
    page: Page = request.getfixturevalue(device)
    login(page)
    units = _walhall_for_erika()

    page.goto(f"{BASE}/organisation/{units['walhall'].key}/")

    assert _report(page) == ""


# S8: Die Gliederung einer Organisation mit vielen Stämmen rollt absichtlich innen: grün. Sie ist im Code
# gekennzeichnet; auch was in ihr seitlich übersteht, zählt deshalb nicht.
def test_s8_gliederung_rollt_absichtlich_innen_und_bleibt_gruen(pc):
    login(pc)
    units = _walhall_for_erika()
    # Die Gliederung zeigt aufgeklappt, was unter der geöffneten Organisation liegt; dort stehen die vielen Einheiten.
    for number in range(1, 41):
        unit(U.GROUP, f"Sippe Probe {number:02d}", units["walhall"])
    _add_css(pc.context, ".a-knoten-name { display: inline-block; min-width: 900px; }")

    pc.goto(f"{BASE}/organisation/{units['walhall'].key}/")

    outline = pc.locator(".a-gliederung-rolle")
    expect(outline).to_have_attribute("data-rollt-innen", "")
    sizes = outline.evaluate("e => [e.scrollHeight, e.clientHeight, e.scrollWidth, e.clientWidth]")
    assert sizes[0] > sizes[1] and sizes[2] > sizes[3], f"Gliederung rollt nicht innen: {sizes}"
    assert _report(pc) == ""


# S9: Der Dialog „Verschieben“ mit einer verwalteten Person, deren Vor- und Nachname je 50 Zeichen haben, wird
# am Handy wie jede Seite geprüft: Nichts ragt über den Rand.
def test_s9_dialog_verschieben_mit_langen_namen_am_handy(handy):
    login(handy)
    daten = _daten()

    handy.goto(_verwaltet(daten, "paul", "verschieben"))
    expect(handy.locator("dialog.a-dialog")).to_be_visible()

    check_overflow(handy)
    assert overflows(handy.context) == []
    assert _report(handy) == ""


# S10 (#228): Erika heißt „Sturmvogelwanderfalkenflugkind“; am Handy bricht die Begrüßung auf der Startseite um,
# bei 390 und bei 340 Pixel Breite, und die Seite lässt sich nicht seitlich schieben.
@pytest.mark.parametrize("width", [390, 340])
def test_s10_begruessung_bricht_am_handy_um(browser, browser_name, tool, width):
    page = _page(browser, browser_name, width)
    login(page)
    _set_scout_name(STURMVOGEL)

    page.goto(f"{BASE}/")

    heading = page.get_by_role("heading", name=f"Hallo {STURMVOGEL}!")
    expect(heading).to_be_visible()
    assert _zeilenenden(heading)["ends"], "Die Begrüßung bricht nicht um."
    _no_side_scroll(page)
    assert _report(page) == ""


# ---------- C. Umbruch und Silbentrennung ----------

# Wie ein Element umbricht: Silbentrennung, notfalls mitten im Wort, und ob es über den Bildschirm ragt.
UMBRUCH = """e => {
  const s = getComputedStyle(e);
  const box = e.getBoundingClientRect();
  return {hyphens: s.hyphens || s.webkitHyphens, wrap: s.overflowWrap,
          inside: box.left >= -0.5 && box.right <= document.documentElement.clientWidth + 0.5};
}"""
GETRENNT = {"hyphens": "auto", "wrap": "anywhere", "inside": True}


def _breaks_in_word(element, word: str) -> None:
    lines = _zeilenenden(element)
    start = lines["text"].index(word)
    assert [i for i in lines["ends"] if start < i < start + len(word)], f"{word!r} bricht nicht im Wort um: {lines}"


# S11: „Stamm Wanderfalkenhorstgemeinschaft“ in schmaler Breite: auf der Seite und im Dialog getrennt, mit
# Trennstrich, wo der Browser das Wort trennen kann, sonst notfalls ohne; es ragt in keinem Fall hinaus.
def test_s11_langer_name_einer_organisation_wird_getrennt_und_ragt_nicht_hinaus(browser, browser_name, tool):
    page = _page(browser, browser_name, 340)
    login(page)
    units = _walhall_for_erika()
    stamm = units["walhall"]
    Unit.objects.filter(pk=stamm.pk).update(name=WANDERFALKEN)
    address = f"{BASE}/organisation/{stamm.key}/"

    page.goto(address)
    name = page.locator(".a-orga-name")
    expect(name).to_have_text(WANDERFALKEN)
    assert name.evaluate(UMBRUCH) == GETRENNT
    _breaks_in_word(name, "Wanderfalkenhorstgemeinschaft")

    page.goto(f"{address}bearbeiten/")
    title = page.locator("dialog.a-dialog h2")
    expect(title).to_contain_text(WANDERFALKEN)
    assert title.evaluate(UMBRUCH) == GETRENNT
    assert _report(page) == ""


# S12: In normalem Text, auch bei Namen wie „Erika Mustermann“, darf am Zeilenende ein Trennstrich stehen.
def test_s12_normale_texte_und_namen_duerfen_getrennt_werden(pc):
    login(pc)
    pc.goto(PROFILE)

    for element in (pc.locator(".a-anzeigename"), pc.locator("main p").first, pc.locator("main h1, main h2").first):
        expect(element).to_be_visible()
        assert element.evaluate(UMBRUCH)["hyphens"] == "auto"


# S13: Die Regel steht an einer Stelle: Ein neuer Teil einer Seite oder eines Dialogs ohne eigene Regel zum
# Umbruch trennt und bricht trotzdem wie in S11. Dass app.css die Regel nur einmal hat, prüft
# tests/test_gestaltung.py.
def test_s13_neuer_teil_ohne_eigene_regel_bricht_wie_alle_anderen(browser, browser_name, tool):
    page = _page(browser, browser_name, 340)
    login(page)
    daten = _daten()
    new_part = """([where, text]) => {
        const box = document.createElement('div');
        box.className = 'probe-neu';
        box.append(Object.assign(document.createElement('p'), {textContent: text}));
        document.querySelector(where).append(box);
        return box.querySelector('p');
    }"""
    word = "Wanderfalkenhorstgemeinschaftsversammlung"

    for address, where in ((f"{BASE}/", "main"), (_verwaltet(daten, "paul", "verschieben"), "dialog.a-dialog .a-dialog-inhalt")):
        page.goto(address)
        page.evaluate(new_part, [where, f"Stamm {word}"])
        probe = page.locator(f"{where} .probe-neu p")
        assert probe.evaluate(UMBRUCH) == GETRENNT
        _breaks_in_word(probe, word)
    assert _report(page) == ""


# ---------- Was bleibt unverändert? ----------


# U2: Abmelden geht weiter sofort, auch wenn ein späterer Teil des Skripts abbricht.
@pytest.mark.fehler_erwartet(rf"Error: {PANNE} Handy-Menü$")
def test_u2_abmelden_geht_sofort_auch_wenn_ein_spaeterer_teil_abbricht(pc):
    login(pc)
    _breakdown_in_part(pc.context, "Handy-Menü")
    pc.goto(PROFILE)

    pc.get_by_role("complementary", name="Seitenleiste").get_by_role("button", name="Abmelden").click()

    _on_login_page(pc)
    assert f"{PANNE} Handy-Menü" in " ".join(script_errors(pc.context))
