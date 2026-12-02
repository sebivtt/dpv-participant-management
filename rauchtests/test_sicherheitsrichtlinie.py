"""Rauchtest der Sicherheitsrichtlinie für Skripte im Browser (#278).

Die Kürzel verweisen auf den Kommentar „Szenarien (14.11.2026)“ in #278. Dass jede Antwort die
Richtlinie trägt (E4), prüft tests/test_sicherheitsrichtlinie.py, die Testumgebung (E5) die
Container-Prüfung. Dass die übrigen Seiten wie immer gehen und kein Browser einen Verstoß meldet
(E2, E3), prüfen alle Rauchtests: Jeder wird rot, sobald der Browser einen meldet (conftest.py),
außer der Meldung, die WebKit selbst an einem Auswahlfeld auslöst (#393, unten).

Eingeschmuggelt wird hier nichts ins Tool: Der Browser bekommt die echte Seite mit ihren echten
Kopfzeilen, der Test hängt nur auf dem Weg zum Browser ein Stück an. Der fremde Server
`fremd.example` ist ebenso nur im Test erfunden; jede Anfrage dorthin wird festgehalten.
"""

import re

import pytest
from django.conf import settings
from playwright.sync_api import Page, Route, expect

from rauchtests.conftest import BASE, assert_no_csp_violations, check_after_test, csp_violations, login

# Ohne https: WebKit lädt sonst die Seite des Tools (http) nicht in den Rahmen der fremden Seite.
FOREIGN = "http://fremd.example"
PROFILE = f"{BASE}/profil/"


def _inject(page: Page, address: str, piece: str) -> None:
    """Hängt `piece` an den Inhalt der echten Seite unter `address` an, mit ihren echten Kopfzeilen."""

    def answer(route: Route) -> None:
        response = route.fetch()
        route.fulfill(response=response, body=response.text().replace("</main>", f"{piece}</main>"))

    page.route(address, answer)


def _record_foreign(page: Page) -> list[str]:
    """Hält jede Anfrage an den fremden Server fest; käme eine an, bekäme sie eine leere Antwort."""
    requests: list[str] = []

    def answer(route: Route) -> None:
        requests.append(route.request.url)
        route.fulfill(status=200, body="")

    page.context.route(f"{FOREIGN}/**", answer)
    return requests


def _wait_for_violations(page: Page, *rules: str) -> str:
    """Wartet, bis der Browser für jede Regel einen Verstoß gemeldet hat, und gibt alle Meldungen zurück.

    Ohne Richtlinie kommt keine Meldung; nach 5 Sekunden wird der Test dann rot.
    """
    for _ in range(50):
        found = " ".join(csp_violations(page.context))
        if all(rule in found for rule in rules):
            return found
        page.wait_for_timeout(100)
    raise AssertionError(f"Keine Meldung zu {rules}; gemeldet: {found!r}")


def _settle(page: Page) -> None:
    # Meldungen und Anfragen kommen ein wenig nach dem Laden der Seite.
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)


# E1: Login mit der Richtlinie, ohne Verstoß, in allen drei Browsern
def test_erika_meldet_sich_mit_der_richtlinie_an(pc):
    response = pc.goto(f"{BASE}/anmelden/")
    assert "content-security-policy" in response.headers

    login(pc)

    expect(pc.get_by_role("heading", name="Hallo Erika!")).to_be_visible()


# E1: Auch die Registrierung startet weiter bei Keycloak („Konto anlegen“), trotz der Regel für Formulare.
def test_registrierung_startet_weiter_bei_keycloak(pc):
    response = pc.goto(f"{BASE}/anmelden/")
    assert "content-security-policy" in response.headers

    pc.get_by_role("button", name="Noch kein Konto? Registrieren").click()

    pc.wait_for_url(f"{settings.KEYCLOAK_REALM_URL}/**")
    expect(pc.locator("#kc-register-form")).to_be_visible()


# V1 und G1: Eingeschmuggeltes Skript läuft nicht; der Rauchtest wird rot und nennt den Verstoß.
def test_eingeschmuggeltes_skript_laeuft_nicht_und_der_rauchtest_nennt_es(pc, verstoesse_erwartet):
    login(pc)
    _inject(pc, PROFILE, '<script>document.title = "eingeschmuggelt";</script><p style="color: red">x</p>')

    pc.goto(PROFILE)
    _settle(pc)

    assert pc.title() != "eingeschmuggelt"
    _wait_for_violations(pc, "script-src", "style-src")
    with pytest.raises(AssertionError, match="script-src") as report:
        assert_no_csp_violations(csp_violations(pc.context))
    assert "style-src" in str(report.value)


# V2: Skript, Gestaltung, Schrift und Bild von einem fremden Server lädt der Browser nicht. Firefox meldet die
# gesperrte Schrift zusätzlich als Fehler; das ist die nachgestellte Panne (#327, S4).
@pytest.mark.fehler_erwartet(r'downloadable font: .*content blocked source: http://fremd\.example/schrift\.woff2')
def test_nichts_von_fremden_servern(pc, verstoesse_erwartet):
    login(pc)
    foreign = _record_foreign(pc)
    # Die Schrift steht in einer Gestaltung, die scheinbar vom eigenen Server kommt; nur so prüft
    # der Test die Regel für Schriften und nicht die für Gestaltung.
    own_css = f"{BASE}/static/core/probe-fremde-schrift.css"
    pc.route(
        own_css,
        lambda route: route.fulfill(
            content_type="text/css",
            body=f"@font-face {{ font-family: Fremd; src: url({FOREIGN}/schrift.woff2); }} body {{ font-family: Fremd; }}",
        ),
    )
    _inject(
        pc,
        PROFILE,
        f'<script src="{FOREIGN}/skript.js"></script><link rel="stylesheet" href="{FOREIGN}/gestaltung.css">'
        f'<link rel="stylesheet" href="{own_css}"><img src="{FOREIGN}/bild.png" alt="">',
    )

    pc.goto(PROFILE)
    _settle(pc)

    _wait_for_violations(pc, "script-src", "style-src", "font-src", "img-src")
    assert foreign == []


# V3: Ein eingeschmuggeltes Formular an eine fremde Seite schickt der Browser nicht ab.
def test_eingeschmuggeltes_formular_an_fremde_seite_geht_nicht_ab(pc, verstoesse_erwartet):
    login(pc)
    foreign = _record_foreign(pc)
    _inject(pc, PROFILE, f'<form method="post" action="{FOREIGN}/abgreifen"><button>Weiter</button></form>')
    pc.goto(PROFILE)

    # Abschicken wie mit dem Knopf. Ein Klick wartete auf eine Weiterleitung, die nie kommt.
    pc.locator(f"form[action='{FOREIGN}/abgreifen']").evaluate("form => form.requestSubmit()")

    _wait_for_violations(pc, "form-action")
    _settle(pc)
    assert foreign == []
    assert pc.url == PROFILE


# V4: Eine fremde Seite kann das Tool nicht in einem Rahmen zeigen. Der Test entfernt den älteren Schutz
# gegen Einbetten (X-Frame-Options), damit nur die Richtlinie wirkt; der bleibt im Tool unverändert.
def test_fremde_seite_kann_das_tool_nicht_einbetten(pc, browser_name):
    if browser_name == "firefox":
        # Auf GitHub blieb Firefox beim Umleiten der Antwort an den fremden Rahmen zweimal hängen, bis
        # der Teil nach 25 Minuten abbrach (PR #337). Ohne Umleiten schützt dort schon der ältere
        # Schutz, und der Test sagte nichts über die Richtlinie. Dass sie Einbetten verbietet, prüft
        # tests/test_sicherheitsrichtlinie.py an der Kopfzeile.
        pytest.skip("Firefox bleibt beim Umleiten der Antwort an einen fremden Rahmen hängen (PR #337).")
    # Die echte Antwort des Tools vorher holen, nicht erst beim Umleiten: Firefox blieb dabei hängen.
    real = pc.request.get(f"{BASE}/anmelden/")
    assert "x-frame-options" in real.headers
    headers = {k: v for k, v in real.headers.items() if k != "x-frame-options"}
    # Nur die Richtlinie schützt hier: Der ältere Schutz ist weg, die Richtlinie da.
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    body = real.body()
    served: list[str] = []

    def without_old_protection(route: Route) -> None:
        served.append(route.request.url)
        route.fulfill(status=real.status, headers=headers, body=body)

    # Am ganzen Kontext, nicht nur an der Seite: Firefox lädt den fremden Rahmen getrennt.
    pc.context.route(f"{BASE}/anmelden/", without_old_protection)
    pc.context.route(
        f"{FOREIGN}/rahmen",
        lambda route: route.fulfill(content_type="text/html", body=f'<iframe src="{BASE}/anmelden/"></iframe>'),
    )

    pc.goto(f"{FOREIGN}/rahmen", wait_until="commit", timeout=15000)
    # Erst weiter, wenn das Tool dem Rahmen geantwortet hat; sonst wäre er nur noch leer.
    for _ in range(100):
        if served:
            break
        pc.wait_for_timeout(100)
    assert served == [f"{BASE}/anmelden/"]
    pc.wait_for_timeout(500)

    frame = pc.frame_locator("iframe")
    expect(frame.get_by_role("button", name="Mit DPV-Konto anmelden")).to_have_count(0, timeout=5000)


# G1: Der Wächter selbst ist bei jedem Rauchtest dabei und wird rot, wenn ein Verstoß gemeldet ist.
def test_waechter_laeuft_bei_jedem_rauchtest_und_wird_rot(request, pc):
    assert "_keine_verstoesse_gegen_die_sicherheitsrichtlinie" in request.fixturenames
    csp_violations(pc.context).append("style-src-elem blockiert inline auf einer erfundenen Seite")

    with pytest.raises(AssertionError, match="style-src-elem"):
        check_after_test(request.fixturenames)
    # Schweigt nur, wenn der Test die Verstöße ausdrücklich selbst erwartet.
    csp_violations(pc.context).append("style-src-elem blockiert inline auf einer erfundenen Seite")
    check_after_test([*request.fixturenames, "verstoesse_erwartet"])


# Auswahlfelder in WebKit (#393): WebKit setzt an jedes Auswahlfeld selbst einen Stil und meldet das als
# Verstoß der Art style-src-attr. Der Wächter nimmt genau das hin, nur in WebKit, nur einmal je Auswahlfeld,
# das die Seite ausliefert. Die Kürzel verweisen auf den Kommentar „Szenarien (18.11.2026)“ in #393. Die
# Auswahlfelder hängt der Test an die echte Login-Seite an, wie ein Adressfeld (#163) sie ausliefert.
LOGIN_PAGE = f"{BASE}/anmelden/"
SELECTS = (
    '<label for="probe-bundesland">Bundesland</label><select id="probe-bundesland" name="state">'
    '<option value="">bitte wählen</option><option value="HE">Hessen</option></select>'
    '<label for="probe-land">Land</label><select id="probe-land" name="country">'
    '<option value="">bitte wählen</option><option value="DE">Deutschland</option></select>'
)


def _wait_for_webkit_notice(page: Page, browser_name: str) -> None:
    """Wartet in WebKit, bis es seine Meldung zu den Auswahlfeldern gemacht hat; sonst prüfte der Test nichts."""
    if browser_name == "webkit":
        _wait_for_violations(page, "Content Security Policy")
    _settle(page)


def _report(page: Page) -> str:
    """Was der Wächter am Ende des Tests meldete, als Text; leer, wenn er grün bliebe."""
    page.context.close()
    try:
        check_after_test([])
    except AssertionError as error:
        return str(error)
    return ""


# S1: Seite mit Auswahlfeld, WebKit meldet selbst style-src-attr daran: grün, sofern sonst nichts kommt.
def test_s1_seite_mit_auswahlfeld_bleibt_gruen(pc, browser_name):
    _inject(pc, LOGIN_PAGE, SELECTS)

    pc.goto(LOGIN_PAGE)
    _wait_for_webkit_notice(pc, browser_name)

    assert _report(pc) == ""


# S1 ohne Skript: Ohne Skript meldet WebKit nur in der Konsole, ohne das Feld zu nennen (Fehlermechanismus:
# die Ausnahme darf nicht am Ereignis aus dem Skript hängen, das es dann nicht gibt).
def test_s1_ohne_skript_seite_mit_auswahlfeld_bleibt_gruen(pc_ohne_skript, browser_name):
    _inject(pc_ohne_skript, LOGIN_PAGE, SELECTS)

    pc_ohne_skript.goto(LOGIN_PAGE)
    _wait_for_webkit_notice(pc_ohne_skript, browser_name)

    assert _report(pc_ohne_skript) == ""


# S2: Mara wählt „Hessen“ und „Deutschland“: grün, die Auswahl steht im Feld. Das Speichern selbst prüft der
# Rauchtest des Adressfelds (#163), der in WebKit erst mit dieser Ausnahme laufen kann.
def test_s2_auswahl_hessen_und_deutschland_bleibt_gruen(pc, browser_name):
    _inject(pc, LOGIN_PAGE, SELECTS)
    pc.goto(LOGIN_PAGE)
    _wait_for_webkit_notice(pc, browser_name)

    pc.get_by_label("Bundesland").select_option(label="Hessen")
    pc.get_by_label("Land", exact=True).select_option(label="Deutschland")
    _settle(pc)

    expect(pc.get_by_label("Bundesland")).to_have_value("HE")
    expect(pc.get_by_label("Land", exact=True)).to_have_value("DE")
    assert _report(pc) == ""


# S3: Liefert eine Seite des Tools selbst eine Stil-Angabe aus, auch an einem Auswahlfeld: rot in jedem
# Browser, die Meldung nennt Seite, Zeile und Element.
def test_s3_stil_angabe_im_html_wird_rot_und_nennt_die_stelle(pc, verstoesse_erwartet):
    _inject(pc, LOGIN_PAGE, '<select name="state" style="width: 10em"><option>Hessen</option></select>')

    pc.goto(LOGIN_PAGE)
    _settle(pc)

    report = _report(pc)
    assert "Stil-Angaben im HTML (#393)" in report
    assert re.search(rf'{re.escape(LOGIN_PAGE)}, Zeile \d+: <select name="state" style=', report), report


# S4: Dieselbe Meldung am Auswahlfeld in Chromium oder Firefox bleibt rot. Dort kommt sie von selbst nie;
# der Test legt sie dem Wächter vor wie G1 oben.
def test_s4_meldung_am_auswahlfeld_ausserhalb_von_webkit_bleibt_rot(pc, browser_name):
    if browser_name == "webkit":
        pytest.skip("In WebKit ist das die hingenommene Meldung (S1).")
    _inject(pc, LOGIN_PAGE, SELECTS)
    pc.goto(LOGIN_PAGE)
    _settle(pc)
    csp_violations(pc.context).append(f'style-src-attr blockiert inline an <select name="state"> auf {LOGIN_PAGE}')

    assert '- style-src-attr blockiert inline an <select name="state">' in _report(pc)


# S5: WebKit meldet style-src-attr an einem anderen Element als einem Auswahlfeld: rot, auch neben einem
# Auswahlfeld. Die Meldung nennt das Element.
def test_s5_meldung_an_anderem_element_bleibt_rot(pc, verstoesse_erwartet):
    _inject(pc, LOGIN_PAGE, SELECTS + '<input name="probe" style="color: red">')

    pc.goto(LOGIN_PAGE)
    _wait_for_violations(pc, "an <input")
    _settle(pc)

    report = _report(pc)
    assert '- style-src-attr blockiert inline an <input name="probe">' in report


# S6: Auf einer Seite mit Auswahlfeld kommt ein anderer Verstoß dazu: rot, die Meldung nennt ihn und nur ihn.
def test_s6_anderer_verstoss_neben_auswahlfeld_bleibt_rot(pc, browser_name, verstoesse_erwartet):
    _inject(pc, LOGIN_PAGE, SELECTS + '<script>document.title = "eingeschmuggelt";</script>')

    pc.goto(LOGIN_PAGE)
    _wait_for_violations(pc, "script-src")
    _settle(pc)

    report = _report(pc)
    assert "script-src" in report
    if browser_name == "webkit":
        assert "style-src-attr" not in report, report


# S6 ohne Skript: Ohne Skript zählt der Wächter WebKits Meldungen in der Konsole gegen die ausgelieferten
# Auswahlfelder (Fehlermechanismus: ein eingebetteter Stil meldet dort denselben Wortlaut wie ein Auswahlfeld).
def test_s6_ohne_skript_eingebetteter_stil_neben_auswahlfeld_bleibt_rot(pc_ohne_skript, browser_name, verstoesse_erwartet):
    if browser_name != "webkit":
        pytest.skip("Die Ausnahme gilt nur in WebKit; die anderen Browser prüft S6 mit Skript.")
    _inject(pc_ohne_skript, LOGIN_PAGE, SELECTS + "<style>main { color: red; }</style>")

    pc_ohne_skript.goto(LOGIN_PAGE)
    _settle(pc_ohne_skript)

    assert "Konsole: Refused to apply a stylesheet" in _report(pc_ohne_skript)


# Befund B1 der unabhängigen Prüfung: Setzt das Skript einen Stil an ein ausgeliefertes Auswahlfeld, meldet
# WebKit ein zweites Mal am selben Feld; das ist mehr als eine Meldung je Feld und bleibt rot.
def test_s5_stil_aus_dem_skript_am_auswahlfeld_bleibt_rot(pc, browser_name, verstoesse_erwartet):
    _inject(pc, LOGIN_PAGE, SELECTS)
    pc.goto(LOGIN_PAGE)
    _wait_for_webkit_notice(pc, browser_name)

    pc.locator("select[name=state]").evaluate("select => select.setAttribute('style', 'color: red')")
    _settle(pc)

    assert '- style-src-attr blockiert inline an <select name="state">' in _report(pc)


# Befund B2 der unabhängigen Prüfung: Ein Auswahlfeld in einer Vorlage (<template>) stellt WebKit nicht dar und
# meldet es nicht; zählte der Wächter es mit, ginge ohne Skript ein eingebetteter Stil daneben durch.
def test_s6_ohne_skript_auswahlfeld_in_vorlage_zaehlt_nicht(pc_ohne_skript, browser_name, verstoesse_erwartet):
    if browser_name != "webkit":
        pytest.skip("Die Ausnahme gilt nur in WebKit; die anderen Browser prüft S6 mit Skript.")
    _inject(pc_ohne_skript, LOGIN_PAGE, '<template><select name="vorlage"><option>a</option></select></template><style>main { color: red; }</style>')

    pc_ohne_skript.goto(LOGIN_PAGE)
    _settle(pc_ohne_skript)

    assert "Konsole: Refused to apply a stylesheet" in _report(pc_ohne_skript)
