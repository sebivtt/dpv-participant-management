"""Gemeinsames für den Rauchtest im Browser (#7): Browser, Tool auf eigenem Port, Login.

Der Rauchtest bedient das Tool wie eine Person: in Chromium, Firefox und WebKit (die Technik
hinter Safari), am PC und mit Handy-Bildschirm, mit Maus und nur mit der Tastatur. Er meldet
sich wirklich bei der Keycloak-Testumgebung an (dev/docker-compose.yml) mit den erfundenen
Konten aus dev/keycloak/dpv-realm.json.

Er läuft in einem eigenen pytest-Lauf (pruefen.sh), weil Playwright in diesem Lauf eine
Ereignisschleife betreibt. Django hält Datenbankzugriffe daneben für unsicher und bricht sie
ab; pruefen.sh schaltet diese Warnung nur für diesen Lauf mit DJANGO_ALLOW_ASYNC_UNSAFE ab.
Die Datenbankzugriffe hier sind trotzdem sicher: Das Tool selbst läuft in einem eigenen Faden.

Das Tool läuft hier auf einem eigenen Port (tests/check_ports.py), nicht auf Port 8000 des
eigenen Tools aus README Schritt 9; beide können gleichzeitig laufen (#167). Ein Rauchtest aus
einer anderen Arbeitskopie läuft erst, wenn dieser fertig ist (#184).

Rauchtests haben keine eigene Zeitgrenze: Ein Test, der hängt, läuft lokal weiter, bis jemand den
Lauf abbricht; auf GitHub beendet ihn erst das Zeitlimit des Schritts „Prüfungen dieses Teils“
(#256, #307).

Auf GitHub läuft jeder Browser in einem eigenen Teil auf einem eigenen Rechner (#307):
`./pruefen.sh teil rauchtest-<browser>` setzt RAUCHTEST_BROWSER. Dann läuft nur dieser Browser,
und Tests ohne Browser laufen nur im Teil des ersten Browsers, damit jeder Test genau einmal läuft.
Ohne RAUCHTEST_BROWSER laufen wie bisher alle drei.
"""

import contextlib
import os
import re
import shutil
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

import urllib.request

import pytest
from django.conf import settings
from playwright.sync_api import Browser, BrowserContext, Error, Locator, Page, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from tests.check_ports import PORT_RELEASE_SECONDS, SMOKE_TEST_LOCK_PORT, SMOKE_TEST_PORT, fail_if_busy, tell, wait_for_turn
from tests.nur_lokales_keycloak import require_local_keycloak

# Das Kennzeichen der Tests zum Bausteinkatalog für den schnellen Lauf (#304) und der nachgestellte Suchdienst von
# OpenStreetMap (#163), wie in tests/.
pytest_plugins = ["tests.katalogtests", "tests.adresssuche_fake"]

# Keycloak lässt die Rückkehr zu diesem Port zu (dev/keycloak/dpv-realm.json), deshalb läuft das
# Tool im Rauchtest genau dort. pytest-django liest die Adresse beim ersten Start.
os.environ["DJANGO_LIVE_TEST_SERVER_ADDRESS"] = f"localhost:{SMOKE_TEST_PORT}"
BASE = f"http://localhost:{SMOKE_TEST_PORT}"

BROWSERS = ["chromium", "firefox", "webkit"]
AXE = Path(__file__).resolve().parent.parent / "tests" / "vendor" / "axe-core" / "axe.min.js"

ERIKA = ("erika.testfrau", "testpasswort-erika")
OHNE_NAME = ("ohne.name", "testpasswort-ohne-name")

PC = {"viewport": {"width": 1366, "height": 900}}
HANDY = {"viewport": {"width": 390, "height": 844}, "has_touch": True}


def _selected_browser() -> str | None:
    """Der Browser aus RAUCHTEST_BROWSER (#307), ohne Angabe None für alle drei."""
    selected = os.environ.get("RAUCHTEST_BROWSER", "")
    if not selected:
        return None
    if selected not in BROWSERS:
        raise pytest.UsageError(f"RAUCHTEST_BROWSER={selected!r} ist kein Browser des Rauchtests; erlaubt: {', '.join(BROWSERS)}.")
    return selected


def pytest_configure(config):
    _selected_browser()
    config.addinivalue_line(
        "markers",
        "fehler_erwartet(*muster): Rauchtest, der absichtlich eine Panne nachstellt (#327); Fehler, die zu einem der "
        "Muster passen, macht der Wächter nicht rot, jeden anderen schon",
    )


def pytest_collection_finish(session):
    """Jeder Rauchtest meldet sich bei Keycloak an: nur gegen das auf dem eigenen Rechner (#325, V11)."""
    if session.items:
        require_local_keycloak()


def pytest_generate_tests(metafunc):
    """Jeder Test, der einen Browser braucht, läuft in allen drei Browsern, mit RAUCHTEST_BROWSER nur in diesem."""
    if "browser_name" in metafunc.fixturenames:
        selected = _selected_browser()
        metafunc.parametrize("browser_name", [selected] if selected else BROWSERS, scope="session")


def pytest_collection_modifyitems(config, items):
    """Tests ohne Browser laufen nur im Teil des ersten Browsers (#307)."""
    selected = _selected_browser()
    if selected is None or selected == BROWSERS[0]:
        return
    without_browser = [item for item in items if "browser_name" not in getattr(item, "fixturenames", ())]
    if without_browser:
        config.hook.pytest_deselected(items=without_browser)
        items[:] = [item for item in items if item not in without_browser]


@pytest.fixture(scope="session", autouse=True)
def _vorbedingungen(request):
    """Wartet, bis kein anderer Rauchtest läuft (#184), und bricht mit einer verständlichen
    Meldung ab, wenn Keycloak fehlt oder der Port des Rauchtests belegt ist."""
    with wait_for_turn(SMOKE_TEST_LOCK_PORT, "Rauchtest", say=tell(request.config)):
        _keycloak_erreichbar()
        fail_if_busy(SMOKE_TEST_PORT, "das Tool im Rauchtest", seconds=PORT_RELEASE_SECONDS)
        yield


def _keycloak_erreichbar():
    address = f"{settings.KEYCLOAK_REALM_URL}/.well-known/openid-configuration"
    try:
        urllib.request.urlopen(address, timeout=5).close()  # noqa: S310 -- feste Adresse aus .env, nicht von außen
    except OSError as error:
        pytest.fail(
            f"Keycloak unter {settings.KEYCLOAK_REALM_URL} nicht erreichbar ({type(error).__name__}). "
            "Erst die Keycloak-Testumgebung starten (README.md, „Projekt starten“, Schritt 7)."
        )


@pytest.fixture(scope="session")
def _playwright():
    with sync_playwright() as playwright:
        yield playwright


# Verstöße gegen die Sicherheitsrichtlinie für Skripte (#278) meldet der Browser auf zwei Wegen: als
# Ereignis in der Seite (geht nur mit Skript; es nennt das Element) und als Zeile in der Konsole (auch ohne
# Skript; Firefox meldet sie vielleicht nicht dorthin). Beide zählen, aber nur auf Seiten des Tools selbst,
# nicht bei Keycloak oder auf einer fremden Seite im Test.
_CSP_EVENT = """document.addEventListener('securitypolicyviolation', (event) => {
    const element = event.target instanceof Element ? event.target : null;
    const name = element && element.getAttribute('name') ? ` name="${element.getAttribute('name')}"` : '';
    const where = element ? ` an <${element.localName}${name}>` : '';
    window.__cspVerstoss(`${event.effectiveDirective} blockiert ${event.blockedURI || '?'}${where} auf ${event.documentURI}`);
});"""
_CSP_CONSOLE = re.compile(r"Content.Security.Policy", re.IGNORECASE)
_csp_violations: dict[BrowserContext, list[str]] = {}

# Auswahlfelder in WebKit (#393, grenzt #278, Punkt 3 ein): WebKit setzt an jedes Auswahlfeld selbst einen
# Stil und meldet das als Verstoß, einmal als Ereignis am Feld und einmal in der Konsole, dort ohne das Feld
# zu nennen. Der Wächter nimmt in WebKit je Auswahlfeld, das eine Seite des Tools ausliefert, genau eine
# solche Meldung auf jedem der beiden Wege hin, sonst nichts. Einen Stil, den das Tool selbst setzt, kann
# er davon nicht unterscheiden; darum prüft er zusätzlich in jedem Browser, dass das HTML des Tools keine
# Stil-Angaben enthält.
_WEBKIT_SELECT_EVENT = re.compile(r"style-src-attr blockiert inline an <select[ >]")
_WEBKIT_STYLE_CONSOLE = (
    "Konsole: Refused to apply a stylesheet because its hash, its nonce, or 'unsafe-inline' does not appear in "
    "the style-src directive of the Content Security Policy."
)
_delivered: dict[BrowserContext, "_DeliveredHtml"] = {}


class _DeliveredHtml(HTMLParser):
    """Liest das HTML, das das Tool ausliefert: zählt die Auswahlfelder und hält jede Stil-Angabe fest."""

    def __init__(self) -> None:
        super().__init__()
        self.selects = 0
        self.styles: list[str] = []
        self.address = ""
        # Was in <template> oder <noscript> steht, stellt WebKit (mit Skript) nicht dar und meldet es nicht.
        self.not_shown = 0

    def read(self, address: str, html: str) -> None:
        self.address = address
        self.not_shown = 0
        self.reset()
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("template", "noscript"):
            self.not_shown += 1
        if tag == "select" and not self.not_shown:
            self.selects += 1
        if any(name == "style" for name, _ in attrs):
            line = self.get_starttag_text().splitlines()[0][:120]
            self.styles.append(f"{self.address}, Zeile {self.getpos()[0]}: {line}")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in ("template", "noscript"):
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("template", "noscript") and self.not_shown:
            self.not_shown -= 1


def _from_tool(message) -> bool:
    """Kommt die Meldung aus einer Seite des Tools? Zählt das Dokument mit dem Verstoß, sonst die Seite.

    Nicht nur die Seite: Leitet sie gleich danach zu Keycloak weiter, stünde dort schon dessen Adresse.
    """
    address = (message.location or {}).get("url") or (message.page.url if message.page else "")
    return address.startswith(BASE)


def _watch_csp(context: BrowserContext) -> None:
    """Sammelt jeden Verstoß gegen die Sicherheitsrichtlinie, den der Browser in diesem Kontext meldet,
    und liest jede Seite des Tools, die er bekommt (#393)."""
    seen = _csp_violations.setdefault(context, [])
    delivered = _delivered.setdefault(context, _DeliveredHtml())

    def from_page(source, text: str) -> None:
        if text.split(" auf ", 1)[-1].startswith(BASE):
            seen.append(text)

    def read_page(response) -> None:
        is_tool_page = response.request.resource_type == "document" and response.url.startswith(BASE)
        if not is_tool_page or "text/html" not in response.headers.get("content-type", ""):
            return
        # Ist die Seite schon weg, bevor ihr Inhalt da ist, fehlt hier ihr Auswahlfeld; dann wird der Test
        # in WebKit eher rot als zu Unrecht grün.
        with contextlib.suppress(Error):
            delivered.read(response.url, response.text())

    context.expose_binding("__cspVerstoss", from_page)
    context.add_init_script(_CSP_EVENT)
    context.on(
        "console",
        lambda message: seen.append(f"Konsole: {message.text}")
        if _CSP_CONSOLE.search(message.text) and _from_tool(message)
        else None,
    )
    context.on("response", read_page)


def _without_webkit_selects(found: list[str], selects: int) -> list[str]:
    """Lässt je ausgeliefertes Auswahlfeld eine Meldung von WebKit weg, als Ereignis und in der Konsole (#393)."""
    allowed = {"Ereignis": selects, "Konsole": selects}
    remaining = []
    for text in found:
        way = "Ereignis" if _WEBKIT_SELECT_EVENT.match(text) else "Konsole" if text == _WEBKIT_STYLE_CONSOLE else None
        if way and allowed[way] > 0:
            allowed[way] -= 1
        else:
            remaining.append(text)
    return remaining


def csp_violations(context: BrowserContext) -> list[str]:
    """Die Verstöße, die der Browser in diesem Kontext bisher gemeldet hat (#278).

    Ein Test, der absichtlich einen Verstoß auslöst, prüft ihn hier und nutzt `verstoesse_erwartet`;
    sonst wird er am Ende rot.
    """
    return _csp_violations.setdefault(context, [])


def _listed(heading: str, items: list[str]) -> str:
    return heading + "\n" + "\n".join(f"  - {item}" for item in items)


def assert_no_csp_violations(found: list[str]) -> None:
    """Rot mit Nennung jedes Verstoßes, sobald der Browser einen gemeldet hat (#278, G1)."""
    assert not found, _listed("Der Browser meldet Verstöße gegen die Sicherheitsrichtlinie für Skripte (#278):", found)


@pytest.fixture
def verstoesse_erwartet():
    """Für einen Test, der absichtlich Verstöße auslöst und sie selbst mit csp_violations prüft (#278).

    Der Wächter unten schweigt dann; der Browser meldet manche Verstöße mehrfach und verspätet.
    """


@pytest.fixture(autouse=True)
def _keine_verstoesse_gegen_die_sicherheitsrichtlinie(request):
    """Jeder Rauchtest wird rot, wenn der Browser einen Verstoß gegen die Richtlinie meldet (#278), außer
    der Meldung von WebKit an einem Auswahlfeld, oder eine Seite des Tools Stil-Angaben ausliefert (#393).

    Geprüft wird nach dem Test, wenn alle Seiten geschlossen sind; der Bericht nennt jeden Verstoß.
    """
    _csp_violations.clear()
    _delivered.clear()
    yield
    check_after_test(request.fixturenames)


def check_after_test(fixturenames: list[str]) -> None:
    """Prüfung des Wächters nach einem Test: rot bei jedem Verstoß und jeder Stil-Angabe im HTML des Tools,
    außer der Test erwartet sie selbst. In WebKit zählt die Meldung an einem Auswahlfeld nicht (#393)."""
    found: list[str] = []
    styles: list[str] = []
    for context in {*_csp_violations, *_delivered}:
        seen = _csp_violations.get(context, [])
        delivered = _delivered.get(context, _DeliveredHtml())
        is_webkit = context.browser is not None and context.browser.browser_type.name == "webkit"
        found += _without_webkit_selects(seen, delivered.selects) if is_webkit else seen
        styles += delivered.styles
    _csp_violations.clear()
    _delivered.clear()
    if "verstoesse_erwartet" not in fixturenames:
        report = []
        if found:
            report.append(_listed("Der Browser meldet Verstöße gegen die Sicherheitsrichtlinie für Skripte (#278):", found))
        if styles:
            report.append(_listed("Seiten des Tools liefern Stil-Angaben im HTML (#393), WebKit meldet sie wie ein Auswahlfeld:", styles))
        assert not report, "\n".join(report)


# Fehler im Skript (#327, A): Jeder Rauchtest wird rot, wenn auf einer Seite des Tools ein Skriptfehler auftritt,
# der Browser eine Fehlermeldung schreibt oder eine Datei des Tools nicht lädt. Warnungen zählen nicht, Seiten von
# Keycloak oder fremde Seiten auch nicht. Verstöße gegen die Sicherheitsrichtlinie prüft der Wächter oben (#278);
# ihre Zeilen in der Konsole zählen hier nicht noch einmal. „Failed to load resource“ schreiben Chromium und WebKit
# auch für eine Seite, die das Tool absichtlich als Fehlerseite ausliefert (404, 403); ob eine Datei des Tools
# nicht lädt, liest der Wächter deshalb an der Antwort selbst ab, in jedem Browser gleich.
_script_errors: dict[BrowserContext, list[str]] = {}
_FAILED_LOAD = re.compile(r"^Failed to load resource\b")


def _page_address(page) -> str:
    with contextlib.suppress(Error):
        return page.url if page is not None else ""
    return ""


def _watch_errors(context: BrowserContext) -> None:
    """Sammelt Skriptfehler, Fehlermeldungen des Browsers und Dateien, die nicht laden, auf Seiten des Tools."""
    seen = _script_errors.setdefault(context, [])

    def add(text: str) -> None:
        if text not in seen:
            seen.append(text)

    def on_web_error(web_error) -> None:
        address = _page_address(web_error.page)
        if address.startswith(BASE):
            error = web_error.error
            add(f"Skriptfehler auf {address}: {error.name}: {error.message}")

    def on_console(message) -> None:
        text = message.text
        if message.type != "error" or _CSP_CONSOLE.search(text) or _FAILED_LOAD.match(text):
            return
        # Firefox nennt als Ort einer Meldung aus eingeschobenem Code keine Adresse; dann zählt die Seite.
        where = (message.location or {}).get("url") or ""
        if not where.startswith("http"):
            where = _page_address(message.page)
        if where.startswith(BASE):
            add(f"Fehlermeldung des Browsers auf {_page_address(message.page) or where}: {text}")

    def on_response(response) -> None:
        request = response.request
        if response.status < 400 or request.resource_type == "document" or not response.url.startswith(BASE):
            return
        where = ""
        with contextlib.suppress(Error):
            where = request.frame.url
        add(f"Datei des Tools lädt nicht ({response.status}): {response.url} auf {where or '?'}")

    context.on("weberror", on_web_error)
    context.on("console", on_console)
    context.on("response", on_response)


def script_errors(context: BrowserContext) -> list[str]:
    """Die Skriptfehler, Fehlermeldungen und nicht geladenen Dateien, die der Browser in diesem Kontext gemeldet hat."""
    return _script_errors.setdefault(context, [])


def unexpected_errors(found: list[str], expected: tuple[str, ...]) -> list[str]:
    """Was von `found` übrig bleibt, wenn alles wegfällt, was zu einem der erwarteten Muster passt (#327, S4)."""
    return [text for text in found if not any(re.search(pattern, text) for pattern in expected)]


# Überstehender Text (#327, B): Auf jeder Seite des Tools prüft der Wächter nach jedem Laden und am Ende jedes Tests,
# ob die Seite breiter ist als der Bildschirm oder ein sichtbares Element über den linken oder rechten Rand ragt.
# Bereiche, die absichtlich innen rollen, tragen `data-rollt-innen`; was darin steht, zählt nicht. Was ein Kasten
# abschneidet (overflow hidden, clip), ragt nicht sichtbar hinaus; rollt ein Kasten ohne Kennzeichnung seitlich,
# zählt das dagegen. Ein Element, das sich gerade bewegt (Animation), zählt in diesem Augenblick nicht. Geprüft wird
# mit und ohne Skript: `evaluate` läuft auch ohne Skript der Seite.
_overflows: dict[BrowserContext, list[str]] = {}
_OVERFLOW = """() => {
  const doc = document.documentElement;
  const width = doc.clientWidth;
  const found = [];
  const name = (el) => {
    let text = '<' + el.localName;
    if (el.id) text += ` id="${el.id}"`;
    if (el.classList && el.classList.length) text += ` class="${[...el.classList].join(' ')}"`;
    const words = (el.textContent || '').trim().split(/\\s+/).join(' ').slice(0, 50);
    return words ? `${text}> „${words}“` : `${text}>`;
  };
  if (doc.scrollWidth > width + 1) found.push(`Seite ist ${doc.scrollWidth} Pixel breit, der Bildschirm ${width}`);
  const controls = new Set(['input', 'textarea', 'select']);
  const walk = (el, clipped) => {
    for (const child of el.children) {
      if (child.hasAttribute('data-rollt-innen')) continue;
      const style = getComputedStyle(child);
      if (style.display === 'none') continue;
      const cut = (style.clip && style.clip !== 'auto') || (style.clipPath && style.clipPath !== 'none');
      if (cut) continue;
      // Was gerade hinein- oder hinausgleitet (etwa das Menü am Handy), steht erst danach an seinem Platz.
      if (child.getAnimations().some((a) => a.playState === 'running')) continue;
      const box = child.getBoundingClientRect();
      const left = box.left + window.scrollX;
      const right = box.right + window.scrollX;
      if (!clipped && style.visibility === 'visible' && box.width > 0 && box.height > 0) {
        if (right > width + 1) found.push(`${name(child)} ragt ${Math.round(right - width)} Pixel über den rechten Rand`);
        else if (left < -1) found.push(`${name(child)} ragt ${Math.round(-left)} Pixel über den linken Rand`);
      }
      const rolls = style.overflowX === 'auto' || style.overflowX === 'scroll';
      if (rolls && !controls.has(child.localName) && child.scrollWidth > child.clientWidth + 1) {
        found.push(`${name(child)} rollt seitlich (${child.scrollWidth} statt ${child.clientWidth} Pixel)`);
      }
      walk(child, clipped || style.overflowX !== 'visible');
    }
  };
  walk(document.body, false);
  return {width: width, found: found};
}"""


def check_overflow(page: Page, first: dict | None = None, address: str | None = None) -> None:
    """Prüft eine Seite des Tools auf überstehenden Text und hält jeden Fund mit Seite und Element fest (#327).

    `first` ist eine Messung, die die Seite unter `address` selbst beim Laden gemacht hat (`_OVERFLOW_ON_LOAD`); ohne
    sie misst der Test.
    """
    address = address or _page_address(page)
    if not address.startswith(BASE):
        return
    seen = _overflows.setdefault(page.context, [])
    if first is None:
        try:
            first = page.evaluate(_OVERFLOW)
        except Error:
            return  # Die Seite wechselt gerade; die nächste prüft ihr eigenes Laden.
    found = first["found"]
    if found:
        # Manches steht gleich nach dem Laden kurz noch nicht an seinem Platz, etwa ein langer Text, den der Editor
        # Trix erst einsetzt (WebKit). Gezählt wird, was nach einer kurzen Weile noch übersteht, verglichen ohne die
        # Zahl der Pixel. Ist die Seite inzwischen weg (der Test ging weiter, Befund M1 der unabhängigen Prüfung),
        # bleibt der erste Fund: eher rot als zu Unrecht grün. Die Weile kostet nur Zeit, wenn etwas gefunden wurde.
        try:
            page.wait_for_timeout(300)
            again = page.evaluate(_OVERFLOW) if not page.is_closed() and page.url == address else None
        except Error:
            again = None
        if again is not None:
            still = {_without_pixels(item) for item in again["found"]}
            found = [item for item in found if _without_pixels(item) in still]
    for item in found:
        text = f"{address} bei {first['width']} Pixel Breite: {item}"
        if text not in seen:
            seen.append(text)


def _without_pixels(item: str) -> str:
    return re.sub(r"\d+", "#", item)


# Mit Skript misst die Seite selbst im Ereignis „load“ und meldet das Ergebnis, bevor der Test weitergehen kann.
# Misst nur der Test nach dem Laden, kann er die Seite schon verlassen haben (Befund M1 der unabhängigen Prüfung).
# Ohne Skript gibt es diesen Weg nicht; dort misst nur der Test, nach dem Laden und vor dem Schließen.
_OVERFLOW_ON_LOAD = f"""window.addEventListener('load', () => {{
  if (window.top !== window) return;
  const result = ({_OVERFLOW})();
  if (result.found.length) window.__ueberstand(result);
}});"""


def _watch_overflow(context: BrowserContext) -> None:
    """Prüft jede Seite dieses Kontexts nach jedem Laden und, bevor der Kontext schließt, ein letztes Mal."""
    _overflows.setdefault(context, [])
    # Was die Seite meldet, wird erst später nachgeprüft (_settle_reported): Wartet der Test hier selbst, hängt er.
    context.expose_binding(
        "__ueberstand", lambda source, result: _reported.append((source["page"], source["page"].url, result))
    )
    context.add_init_script(_OVERFLOW_ON_LOAD)
    context.on("page", lambda page: page.on("load", check_overflow))
    close = context.close

    def close_after_check(**options) -> None:
        _settle_reported(context)
        for page in context.pages:
            check_overflow(page)
        close(**options)

    context.close = close_after_check


_reported: list[tuple[Page, str, dict]] = []


def _settle_reported(context: BrowserContext | None = None) -> None:
    """Hält fest, was Seiten beim Laden selbst gemeldet haben (in `context` oder allen), nachgeprüft wie nach dem Laden."""
    for entry in [entry for entry in _reported if context is None or entry[0].context is context]:
        _reported.remove(entry)
        page, address, first = entry
        check_overflow(page, first, address)


def overflows(context: BrowserContext) -> list[str]:
    """Was der Wächter in diesem Kontext bisher als überstehend gefunden hat (#327)."""
    return _overflows.setdefault(context, [])


@pytest.fixture(autouse=True)
def _keine_fehler_und_nichts_ragt_hinaus(request):
    """Jeder Rauchtest wird rot bei einem Fehler im Skript oder überstehendem Text auf einer Seite des Tools (#327).

    Ein Test, der absichtlich eine Panne nachstellt, nennt sie mit `@pytest.mark.fehler_erwartet(<Muster>)`; jeder
    andere Fehler im selben Test bleibt rot. Der Bericht nennt jede Meldung mit Seite und jedes Element.
    """
    _script_errors.clear()
    _overflows.clear()
    _reported.clear()
    yield
    marker = request.node.get_closest_marker("fehler_erwartet")
    check_errors_after_test(marker.args if marker else ())


def check_errors_after_test(expected: tuple[str, ...] = ()) -> None:
    """Prüfung nach einem Test: rot bei jedem Fehler, der zu keinem erwarteten Muster passt, und bei jedem Überstand.

    Auch Seiten, deren Kontext der Test nicht geschlossen hat, werden am Ende noch einmal geprüft.
    """
    _settle_reported()
    for context in list(_overflows):
        with contextlib.suppress(Error):
            for page in context.pages:
                check_overflow(page)
    errors = [text for found in _script_errors.values() for text in found]
    wide = [text for found in _overflows.values() for text in found]
    _script_errors.clear()
    _overflows.clear()
    report = []
    remaining = unexpected_errors(errors, expected)
    if remaining:
        report.append(_listed("Fehler im Skript oder Dateien, die nicht laden, auf Seiten des Tools (#327):", remaining))
    if wide:
        report.append(_listed("Überstehender Text auf Seiten des Tools (#327):", wide))
    assert not report, "\n".join(report)


# Belege bei Rot (#349): Mit RAUCHTEST_SPUREN (auf GitHub gesetzt, .github/workflows/ci.yml) zeichnet jeder
# Kontext auf, was im Browser geschah (Playwright-Trace: Schritte, Seiten, Anfragen). Die Aufzeichnung liegt
# erst in einer Zwischendatei; nach dem Test bleibt sie im Ordner aus RAUCHTEST_SPUREN nur, wenn er rot war.
# So lassen sich die seltenen Hänger beim Anmelden später nachvollziehen. Ohne RAUCHTEST_SPUREN, also lokal,
# zeichnet nichts auf, und die Rauchtests laufen so schnell wie bisher.
_recording: list[dict] = []
_RED = pytest.StashKey[bool]()


def _trace_folder() -> Path | None:
    folder = os.environ.get("RAUCHTEST_SPUREN", "")
    return Path(folder) if folder else None


def _record(context: BrowserContext) -> None:
    """Startet die Aufzeichnung dieses Kontexts, wenn RAUCHTEST_SPUREN gesetzt ist; beim Schließen endet sie."""
    if _trace_folder() is None:
        return
    handle, target = tempfile.mkstemp(prefix="rauchtest-", suffix=".zip")
    os.close(handle)
    entry = {"context": context, "target": Path(target), "stopped": False}
    _recording.append(entry)
    # Ohne laufende Bildschirmfotos: Sie machten die Rauchtests lokal gut 12 % langsamer statt rund 8 %; die
    # Seiten zeigt die Aufzeichnung trotzdem, nachgebaut aus den gespeicherten Seiteninhalten (#349).
    context.tracing.start(snapshots=True)
    close = context.close

    def close_after_trace(**options) -> None:
        _stop_trace(entry)
        close(**options)

    context.close = close_after_trace


def _stop_trace(entry: dict) -> None:
    if entry["stopped"]:
        return
    entry["stopped"] = True
    # Ist der Browser schon abgestürzt, gibt es nichts mehr zu sichern; der Test bleibt, wie er war.
    with contextlib.suppress(Error):
        entry["context"].tracing.stop(path=entry["target"])


def keep_traces(name: str, failed: bool) -> list[Path]:
    """Beendet die Aufzeichnungen des laufenden Tests und legt sie ab, wenn er rot war; sonst fallen sie weg.

    Auch ein Kontext, den der Test nicht geschlossen hat, zählt. Die Dateien heißen `<name>-<Nummer>.zip`
    und lassen sich mit `uv run playwright show-trace <Datei>` oder auf trace.playwright.dev ansehen.
    """
    folder = _trace_folder()
    kept = []
    for number, entry in enumerate(_recording, start=1):
        _stop_trace(entry)
        target = entry["target"]
        if failed and folder is not None and target.exists() and target.stat().st_size:
            folder.mkdir(parents=True, exist_ok=True)
            kept.append(Path(shutil.move(target, folder / f"{name}-{number}.zip")))
        else:
            target.unlink(missing_ok=True)
    _recording.clear()
    return kept


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Nach dem Abbau jedes Tests (#349): Aufzeichnungen behalten, wenn Aufbau, Test oder Abbau rot war."""
    outcome = yield
    report = outcome.get_result()
    if report.failed:
        item.stash[_RED] = True
    if report.when == "teardown":
        keep_traces(re.sub(r"[^\w.-]+", "_", item.nodeid).strip("_")[:150], failed=item.stash.get(_RED, False))


@pytest.fixture(scope="session")
def browser(_playwright, browser_name) -> Browser:
    """Startet den Browser einmal je Lauf.

    Firefox von Playwright startet unter macOS 27 nicht („Could not find profile folder“,
    belegt am 21.10.2026 auf Sebastians Mac, auch im eigenen Terminal). Nur genau dann wird
    Firefox auf dem Mac übersprungen, sichtbar im Ergebnis. Auf GitHub (CI) nie: Dort muss
    Firefox laufen, sonst ist die Prüfung rot.
    """
    try:
        browser = getattr(_playwright, browser_name).launch()
    except Error as error:
        known_mac_problem = (
            browser_name == "firefox"
            and sys.platform == "darwin"
            and "Could not find profile folder" in str(error)
            and not os.environ.get("CI")
        )
        if known_mac_problem:
            pytest.skip("Firefox startet unter macOS 27 nicht (bekanntes Problem); läuft auf GitHub mit.")
        raise
    # Jeder Kontext beobachtet die Sicherheitsrichtlinie (#278), Fehler im Skript und überstehenden Text (#327)
    # und zeichnet auf GitHub auf (#349), auch einer, den ein Test selbst mit browser.new_context oder
    # browser.new_page anlegt.
    new_context = browser.new_context

    def watched_context(**options) -> BrowserContext:
        context = new_context(**options)
        _watch_csp(context)
        _watch_errors(context)
        _watch_overflow(context)
        _record(context)
        return context

    def watched_page(**options) -> Page:
        return watched_context(**options).new_page()

    browser.new_context = watched_context
    browser.new_page = watched_page
    yield browser
    browser.close()


@pytest.fixture
def tool(live_server, transactional_db, settings):
    """Das Tool auf dem Port des Rauchtests (BASE), mit leerer Datenbank für jeden Test.

    Wie auf dem eigenen Rechner ist der Bausteinkatalog zu sehen (#176), auch auf GitHub.
    """
    settings.ALLOWED_HOSTS = ["localhost"]
    settings.BUILDING_BLOCKS_VISIBLE = True
    return BASE


def _context(browser: Browser, browser_name: str, device: dict, **extra) -> BrowserContext:
    options = dict(device, locale="de-DE", **extra)
    # Firefox kennt keinen Handy-Modus; dort reichen Bildschirmgröße und Berührung.
    if device is HANDY and browser_name != "firefox":
        options["is_mobile"] = True
    return browser.new_context(**options)


@pytest.fixture
def pc(browser, browser_name, tool) -> Page:
    context = _context(browser, browser_name, PC)
    yield context.new_page()
    context.close()


@pytest.fixture
def handy(browser, browser_name, tool) -> Page:
    context = _context(browser, browser_name, HANDY)
    yield context.new_page()
    context.close()


@pytest.fixture
def pc_ohne_skript(browser, browser_name, tool) -> Page:
    """Wie `pc`, aber mit abgeschaltetem Skript im Browser (#280)."""
    context = _context(browser, browser_name, PC, java_script_enabled=False)
    yield context.new_page()
    context.close()


@pytest.fixture
def handy_ohne_skript(browser, browser_name, tool) -> Page:
    """Wie `handy`, aber mit abgeschaltetem Skript im Browser (#280)."""
    context = _context(browser, browser_name, HANDY, java_script_enabled=False)
    yield context.new_page()
    context.close()


def wait_for_page_below(page: Page, address: str, button: str) -> None:
    """Wartet nach dem Schließen eines Dialogs mit Skript, bis die Seite darunter unter `address` geladen ist (#349).

    Der Dialog führt zu `address` mit Kennung (etwa `#person-aufnehmen`), damit der Knopf wieder den Fokus bekommt.
    Mit gemerkter Stelle nimmt das Skript die Kennung gleich nach dem Laden wieder aus der Adresse (#220). Gewartet
    wird deshalb auf die Adresse ohne Kennung: Mit Kennung fände ein Test, der erst danach fragt, sie nie (Firefox
    auf GitHub, aus #384). Dass die Kennung `button` ankam, prüft danach der Fokus: Das Skript gibt ihn dem Knopf
    nur, wenn seine Kennung in der Adresse stand. Ohne Skript bleibt die Kennung in der Adresse; dort wartet der
    Test weiter mit `wait_for_url` auf die Adresse mit Kennung.
    """
    page.wait_for_url(address)
    expect(page.locator(f"#{button}")).to_be_focused()


# Übliches Zeitlimit der Rauchtests: so lange wartet `expect()` von Playwright, wenn nichts anderes gesagt ist.
# Setzt ein Rauchtest das Zeitlimit von `expect()` je anders (`expect.set_options`), diese Zahl mitziehen.
EXPECT_TIMEOUT_MS = 5_000


def expect_modal(dialog: Locator) -> None:
    """Wartet bis zum üblichen Zeitlimit, bis der Dialog modal ist; danach nicht modal ist rot (#402).

    Modal heißt: Der Dialog hält den Fokus fest, die Seite dahinter ist gesperrt. Der Dialog kommt offen vom
    Server und ist damit schon sichtbar; modal macht ihn erst das Skript, das mit `defer` lädt. Eine einmalige
    Abfrage gleich nach „sichtbar“ ist deshalb in einem langsamen Browser manchmal noch falsch (Firefox auf
    GitHub). tests/test_rauchtests_modal.py meldet jede Stelle, die das wieder nur einmal abfragt.
    """
    handle = dialog.element_handle()  # fehlt der Dialog ganz, meldet das Playwright selbst
    try:
        dialog.page.wait_for_function("d => d.matches(':modal')", arg=handle, timeout=EXPECT_TIMEOUT_MS)
    except PlaywrightTimeout:
        raise AssertionError(f"Der Dialog ist nach {EXPECT_TIMEOUT_MS} ms nicht modal.") from None


def login(page: Page, account=ERIKA) -> None:
    """Meldet sich über die Login-Seite und das Formular von Keycloak an, wie eine Person mit der Maus."""
    page.goto(f"{BASE}/")
    page.get_by_role("button", name="Mit DPV-Konto anmelden").click()
    page.fill("#username", account[0])
    page.fill("#password", account[1])
    page.click("#kc-login")
    page.wait_for_url(f"{BASE}/")


def ueber_schritt_einladungstext(page: Page, keyboard: bool = False) -> None:
    """Seit #358 liegt beim Anlegen zwischen Schritt 1 „Grunddaten“ und der Zusammenfassung Schritt 2 „Einladungstext“,
    seit #360 danach Schritt 3 „Anmeldung“.

    Wartet auf Schritt 2 und geht mit leerem Text weiter (freiwillig, E2), dann über Schritt 3 ohne Fristen
    (freiwillig, #360 F4), mit der Maus oder, mit `keyboard`, nur mit der Tastatur; danach steht die Zusammenfassung da.
    Für Rauchtests, die diese Schritte nicht selbst prüfen.
    """
    page.wait_for_url(f"{BASE}/veranstaltungen/*/anlegen/einladungstext/")
    weiter_im_schritt(page, keyboard)
    page.wait_for_url(f"{BASE}/veranstaltungen/*/anlegen/anmeldung/")
    weiter_im_schritt(page, keyboard)
    page.wait_for_url(f"{BASE}/veranstaltungen/*/anlegen/zusammenfassung/")


def ueber_schritt_anmeldung(page: Page, keyboard: bool = False) -> None:
    """Seit #360: wartet auf Schritt 3 „Anmeldung“ und geht ohne Fristen weiter; danach steht die Zusammenfassung da."""
    page.wait_for_url(f"{BASE}/veranstaltungen/*/anlegen/anmeldung/")
    weiter_im_schritt(page, keyboard)
    page.wait_for_url(f"{BASE}/veranstaltungen/*/anlegen/zusammenfassung/")


def weiter_im_schritt(page: Page, keyboard: bool = False) -> None:
    """Klickt in einem Schritt beim Anlegen auf „Weiter“, mit `keyboard` nur mit der Tastatur."""
    from rauchtests.test_rauchtest import _all_visible, _stations_to_element

    submit = 'form#f-schritt .a-schritt-rechts button[type="submit"]'
    if keyboard:
        _all_visible(_stations_to_element(page, submit, steps=40))
        page.keyboard.press("Enter")
    else:
        page.locator(submit).click()


# Wartezeit der Seite, bevor eine kurze Meldung in ihren Bereich wandert (SHORT_DELAY in core/static/core/app.js)
SHORT_DELAY_MS = 100

# Wartet, bis eine kurze Meldung ganz da ist, und hält sie fest, solange axe läuft (#232):
# 1. Ein Zeitgeber gleicher Länge wie der der Seite läuft sicher nach ihrem ab; danach steckt keine Meldung
#    mehr im Warten, sondern steht im Bereich.
# 2. Die Maus „darüber“ hält alle Meldungen an. Sie beginnen während der Prüfung nicht zu verschwinden.
#    Endet dabei eine ältere, schon ausblendende Meldung, zählen die übrigen neu; volle 6 Sekunden bleiben ihnen.
# 3. Ein- und Ausblenden laufen zu Ende (Animationen bleiben an). `allSettled`, weil `finished` abgelehnt
#    wird, wenn die Meldung dabei entfernt wird.
# Danach gilt wieder die echte Lage von Maus und Fokus: Wer die Maus wirklich darauf hält, hält sie weiter.
_AXE_RUN = """async (delay) => {
    const area = document.getElementById('kurzmeldungen');
    if (area) {
        await new Promise((resolve) => setTimeout(resolve, delay));
        area.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
        await Promise.allSettled(area.getAnimations({subtree: true}).map((a) => a.finished));
    }
    try {
        return await axe.run(document, {runOnly: {type: 'tag',
            values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}});
    } finally {
        if (area) area.dispatchEvent(new MouseEvent('mouseout', {bubbles: true}));
    }
}"""


def run_axe(page: Page) -> list[str]:
    """Prüft die Seite mit axe auf Barrierefreiheit (WCAG 2.2 A und AA) und gibt die Verstöße zurück.

    Eine kurze Meldung (#186) blendet ein und aus und verschwindet nach 6 Sekunden; mitten darin ist
    sie halb durchsichtig und fällt beim Kontrast durch. Deshalb steht sie während der Prüfung still
    und ganz sichtbar (siehe oben). Ein echter Kontrastfehler der Meldung fällt weiter auf.
    """
    # Nicht als Skript in die Seite: Das wäre eingebetteter Code, den die Sicherheitsrichtlinie
    # blockiert (#278). Was der Test selbst ausführt, blockiert sie nicht.
    page.evaluate(AXE.read_text(encoding="utf-8"))
    result = page.evaluate(_AXE_RUN, SHORT_DELAY_MS)
    return [
        f"{v['id']} ({v['impact']}): {v['help']} – {[n['target'] for n in v['nodes']][:3]}" for v in result["violations"]
    ]


def focus_visible(page: Page) -> dict:
    """Beschreibt das Element, auf dem gerade der Fokus liegt, und ob man das sieht.

    Ein Fokusrahmen braucht mindestens 3 : 1 Kontrast zu dem, was um ihn herum liegt
    (WCAG 1.4.11). Liegt er mit Abstand außen, ist das der Hintergrund des nächsten Elements
    mit eigener Farbe darüber, meist die Seite selbst. Dazu kommt, wo das Element auf der
    ganzen Seite steht (oben, unten, links), für die Reihenfolge der Halte (#78).

    Manche Bausteine zeichnen den Rahmen nicht am Element selbst, sondern außen um das Ganze,
    etwa das Feld zum Antippen (#207). Hat das Element selbst keinen Rahmen, zählt deshalb der
    nächste umgebende Rahmen, aber nur in der Farbe des Fokusrahmens (`--fokus`); ein anderer
    Rahmen drumherum macht den Fokus nicht sichtbar. „rahmen“ nennt, wer ihn zeichnet
    („selbst“ oder die erste Klasse des umgebenden Elements), „innen“, ob das Element selbst
    einen Rahmen hat.
    """
    return page.evaluate(
        """() => {
            const el = document.activeElement;
            const box = el.getBoundingClientRect();
            const rgb = c => (c.match(/[\\d.]+/g) || []).slice(0, 4).map(Number);
            const lum = ([r, g, b]) => [r, g, b].map(v => v / 255)
                .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
                .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
            const strong = e => { const t = getComputedStyle(e); return t.outlineStyle !== 'none' && parseFloat(t.outlineWidth) >= 2; };
            const probe = document.body.appendChild(document.createElement('span'));
            probe.style.color = 'var(--fokus)';
            const fokus = rgb(getComputedStyle(probe).color).slice(0, 3);
            probe.remove();
            let frame = el;
            if (!strong(el)) {
                let around = el.parentElement;
                while (around && getComputedStyle(around).outlineStyle === 'none') around = around.parentElement;
                if (around && strong(around) && rgb(getComputedStyle(around).outlineColor).slice(0, 3).join() === fokus.join()) frame = around;
            }
            const s = getComputedStyle(frame);
            let behind = s.outlineOffset && parseFloat(s.outlineOffset) < 0 ? frame : frame.parentElement;
            while (behind && (rgb(getComputedStyle(behind).backgroundColor)[3] === 0)) behind = behind.parentElement;
            const ground = rgb(getComputedStyle(behind || document.body).backgroundColor);
            const [a, b] = [lum(rgb(s.outlineColor)), lum(ground)].sort((x, y) => y - x);
            return {text: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().split('\\n')[0],
                    tag: el.tagName, kontrast: Math.round((a + 0.05) / (b + 0.05) * 100) / 100,
                    sichtbar: strong(frame) && box.width > 1 && box.height > 1,
                    rahmen: frame === el ? 'selbst' : frame.classList[0],
                    innen: getComputedStyle(el).outlineStyle !== 'none',
                    oben: box.top + scrollY, unten: box.bottom + scrollY, links: box.left};
        }"""
    )
