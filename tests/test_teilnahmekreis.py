"""Tests für den Teilnahmekreis: Organisationen, Rollen und „Alle“ (#387, Teil A von #361; BER-04, ROL-05, BER-03).

Die Kennungen T1 bis T8, TV1 bis TV6 und TG1 bis TG9 verweisen auf die Szenarien vom 17.11.2026 (Fassung nach dem
Zielbild, https://github.com/sebivtt/dpv-participant-management/issues/387#issuecomment-6951240676), die Wortlaute auf
den Text von #387 und das Zielbild (`docs/zielbilder/teilnahmekreis.html`). TG8 (am Handy und nur mit der Tastatur) und
das Filtern beim Tippen aus TG9 prüft der Rauchtest `rauchtests/test_teilnahmekreis.py`; hier steht TG9 ohne Skript.
„Heute“ ist der 05.01.2028. Personen wie in den Szenarien: Wanda (Stammesleitung Walhall), Fiete (Gruppenleitung
Falken), Finn (Mitglied Sippe Falken), Zora (Mitglied Stamm Zugvögel), Bruno (Bundesleitung Boreas), Vera
(Verbandsleitung), Tom (DPV-Veranstaltungsteam, Mitglied in Boreas), Otto (Konto ohne Zuordnung), Max (nur Admin).
Walhall und Zugvögel gehören zu Boreas, Stamm Leuchtturm zu Mosaik. Alle Namen sind erfunden.
"""

import io
from datetime import date

import pytest
from django.core.management import call_command

from events.models import AudiencePart, Event
from roles.models import Role
from tests.test_benennen import dialog_of, short_notices
from tests.test_gestaltung import _all, _attr, _by_tag, _classes, _one, _text, _tree, _visible_text
from tests.test_nicht_gefunden import assert_like_missing
from tests.test_organisation import client_for, unit_address
from tests.test_rollen import give, person
from tests.test_veranstaltungen import SCRIPT, build_people, event_address, event_of
from tests.test_veroeffentlichen import at, dialog_errors, dialog_text, publish_address, published

pytestmark = pytest.mark.django_db

R = Role.Kind
ALL = "alle"
NOT_POSSIBLE = "Diese Auswahl ist nicht möglich."
NOT_SET = "Noch nicht festgelegt"
PUBLISHED_EMPTY = ("Die Veranstaltung ist veröffentlicht und braucht einen Teilnahmekreis. Wähle mindestens eine "
                   "Auswahl oder nimm die Veröffentlichung zuerst zurück.")
NO_AUDIENCE = ("Sommerfahrt 2028 hat noch keinen Teilnahmekreis. Lege ihn fest, bevor du die Veranstaltung "
               "veröffentlichst.")
FOREIGN_ALL = "„Alle“ hat eine andere Leitung gewählt. Du kannst sie entfernen, aber nicht wieder hinzufügen."


@pytest.fixture(autouse=True)
def heute(monkeypatch):
    """Heute ist der 05.01.2028, mittags."""
    at(monkeypatch, 2028, 1, 5)


@pytest.fixture
def org():
    o = build_people()
    o.zora = person("zora.zugvogel", "Zora", "Zugvogel")
    give(o.zora, R.MEMBER, o.zugvoegel)
    # Tom ist im Zielbild auch Mitglied in Boreas (Ansicht 4).
    give(o.tom, R.MEMBER, o.boreas)
    return o


def pfingstlager_of(org) -> Event:
    """Wandas „Pfingstlager 2028“ als Entwurf, ohne Teilnahmekreis."""
    return event_of(org.wanda, "Pfingstlager 2028", date(2028, 6, 2), date(2028, 6, 5))


@pytest.fixture
def pfingstlager(org):
    return pfingstlager_of(org)


def creating(entry, user) -> Event:
    """Dieselbe Veranstaltung, wie während `user` sie in Schritten anlegt (#380)."""
    entry.creating_by = user
    entry.save()
    return entry


# ---------- Hilfen ----------


def token(unit) -> str:
    return f"organisation-{unit.key}"


def role_token(kind) -> str:
    return f"rolle-{kind}"


def give_parts(entry, *tokens) -> Event:
    """Legt Bausteine direkt im Datenmodell an, wie eine Leitung sie früher gewählt hat."""
    for chosen in tokens:
        if chosen == ALL:
            AudiencePart.objects.create(event=entry, kind=AudiencePart.Kind.ALL)
        elif chosen.startswith("rolle-"):
            AudiencePart.objects.create(event=entry, kind=AudiencePart.Kind.ROLE, role=chosen.removeprefix("rolle-"))
        else:
            from units.models import Unit

            unit = Unit.objects.get(key=chosen.removeprefix("organisation-"))
            AudiencePart.objects.create(event=entry, kind=AudiencePart.Kind.UNIT, unit=unit)
    entry.refresh_from_db()
    return entry


def parts_of(entry) -> set[str]:
    """Die gespeicherten Bausteine, je in der Form des Formulars."""
    return {part.token for part in AudiencePart.objects.filter(event=entry).select_related("unit")}


def version_of(entry) -> int:
    entry.refresh_from_db()
    return entry.audience_version


def dialog_address(entry) -> str:
    """Der Dialog des Stifts der Kachel „Teilnahmekreis“."""
    return f"{event_address(entry)}teilnahmekreis/"


def step_address(entry) -> str:
    """Schritt 3 „Anmeldung“ beim Anlegen."""
    return f"{event_address(entry)}anlegen/anmeldung/"


def step_dialog_address(entry) -> str:
    """Der Dialog „Teilnahmekreis festlegen“ über Schritt 3."""
    return f"{step_address(entry)}teilnahmekreis/"


def summary_address(entry) -> str:
    return f"{event_address(entry)}anlegen/zusammenfassung/"


def choose(client, address, entry, *tokens, version=None, **extra):
    """Setzt im Dialog genau diese Häkchen und klickt auf „Übernehmen“ (oder, mit `extra`, auf einen anderen Knopf)."""
    data = {"auswahl": list(tokens), "audience_version": str(version if version is not None else version_of(entry))}
    return client.post(address, {**data, **extra})


def deadlines(entry) -> dict[str, str]:
    """Die Fristen in Schritt 3, wie das Formular sie zeigt, mit ihrem Stand."""
    return {"registration_opens": "", "registration_closes": "", "changes_close": "",
            "deadlines_version": str(entry.deadlines_version), "audience_version": str(version_of(entry))}


def kreisauswahl(root):
    """Der Inhalt des Dialogs „Teilnahmekreis festlegen“ (Baustein „Kreisauswahl“)."""
    return _one(_all(dialog_of(root), lambda e: "a-kreisauswahl" in _classes(e)))


def options(root) -> dict[str, dict]:
    """Die Einträge der Listen im Dialog, je Name: Kennung, Häkchen, ob „mit dabei“, ob gerade ausgeblendet."""
    found = {}
    for item in _all(kreisauswahl(root), lambda e: "a-ka-eintrag" in _classes(e)):
        box = _one(_by_tag(item, "input", type="checkbox"))
        name = _visible_text(_one(_all(item, lambda e: "a-ka-name" in _classes(e))))
        found[name] = {"token": _attr(box, "value"), "checked": _attr(box, "checked") is not None,
                       "included": "ist-mit-dabei" in _classes(item), "hidden": _attr(item, "hidden") is not None}
    return found


def lists(root) -> dict[str, list[str]]:
    """Die aufklappbaren Listen im Dialog: je Titel die Zwischenüberschriften und Namen in ihrer Reihenfolge."""
    found = {}
    for details in _by_tag(kreisauswahl(root), "details"):
        title = _visible_text(_one(_all(details, lambda e: "a-ka-titel" in _classes(e))))
        found[title] = [_visible_text(e) for e in _all(details, lambda e: "a-ka-unterkopf" in _classes(e)
                                                        or "a-ka-name" in _classes(e))]
    return found


def all_area(root):
    """Die Fläche „Alle“ im Dialog, oder None."""
    found = _all(kreisauswahl(root), lambda e: "a-ka-alle" in _classes(e))
    return _one(found) if found else None


def chosen(root) -> list[str]:
    """Die Marken unter „Gewählt:“ im Dialog, je sichtbarer Text und ob grau gestrichelt."""
    bar = _one(_all(kreisauswahl(root), lambda e: "a-ka-gewaehlt" in _classes(e)))
    return [_visible_text(mark) + (" (fremd)" if "ist-fremd" in _classes(mark) else "")
            for mark in _all(bar, lambda e: "a-kreismarke" in _classes(e))]


def field_of(root):
    """Das Feld „Teilnahmekreis“ (Baustein „Kreisauswahl“) in Schritt 3."""
    return _one(_all(root, lambda e: "a-kreisfeld" in _classes(e)))


def marks(element) -> list[str]:
    """Die Marken eines Felds oder einer Kachel, je sichtbarer Text."""
    return [_visible_text(mark) for mark in _all(element, lambda e: "a-kreismarke" in _classes(e))]


def tile(root):
    """Die Kachel „Teilnahmekreis“ (Leitungsseite) oder der Abschnitt in der Zusammenfassung."""
    return _one(_by_tag(root, "section", aria_labelledby="h-teilnahmekreis"))


def stift_href(element) -> str:
    return _attr(_one(_all(element, lambda e: "a-stift" in _classes(e))), "href")


def notes_in(root) -> list[str]:
    """Die Meldungen im Dialog (Hinweis, Fehler)."""
    return [_visible_text(e) for e in _all(dialog_of(root), lambda e: "a-meldung" in _classes(e))]


# ---------- Teil A, erlaubt ----------


@pytest.mark.rechtematrix("TK-01", "TK-04")
def test_t1_wanda_waehlt_in_schritt_3_stamm_walhall(org, pfingstlager):
    entry = creating(pfingstlager, org.wanda)
    client = client_for(org.wanda)
    field = field_of(_tree(client.get(step_address(entry))))
    assert marks(field) == []
    assert NOT_SET in _visible_text(field)

    # „Festlegen“ speichert die Fristen wie „Weiter“ und öffnet den Dialog.
    response = client.post(step_address(entry), {**deadlines(entry), "teilnahmekreis": "festlegen"})
    assert response.status_code == 302
    assert response["Location"] == step_dialog_address(entry)
    root = _tree(client.get(step_dialog_address(entry)))
    assert _text(_one(_by_tag(dialog_of(root), "h2", id="h-dialog"))) == "Teilnahmekreis festlegen"
    assert options(root)["Stamm Walhall"] == {"token": token(org.walhall), "checked": False, "included": False,
                                              "hidden": False}

    response = choose(client, step_dialog_address(entry), entry, token(org.walhall))
    assert response.status_code == 302
    assert response["Location"].startswith(step_address(entry))
    assert parts_of(entry) == {token(org.walhall)}
    assert marks(field_of(_tree(client.get(step_address(entry))))) == ["Stamm Walhall"]
    summary = tile(_tree(client.get(summary_address(entry))))
    assert marks(summary) == ["Stamm Walhall"]
    assert stift_href(summary) == step_address(entry)
    assert client.post(summary_address(entry)).status_code == 302
    page = tile(_tree(client.get(event_address(entry))))
    assert marks(page) == ["Stamm Walhall"]
    assert stift_href(page) == dialog_address(entry)


def test_schritt_3_zeigt_den_teilnahmekreis_als_eigene_flaeche_unter_den_fristen(org, pfingstlager):
    """Anmerkung aus der Vorschau (Sebastian, 28.11.2026): eigene Fläche mit Überschrift, nicht in den Fristen."""
    entry = creating(pfingstlager, org.wanda)
    root = _tree(client_for(org.wanda).get(step_address(entry)))
    deadlines_area = _one(_by_tag(root, "section", aria_labelledby="h-fristen"))
    assert _all(deadlines_area, lambda e: "a-kreisfeld" in _classes(e)) == []
    area = tile(root)
    assert _text(_one(_by_tag(area, "h2", id="h-teilnahmekreis"))) == "Teilnahmekreis"
    assert field_of(area) is field_of(root)
    sections = [_attr(e, "aria-labelledby") for e in _by_tag(root, "section")]
    assert sections.index("h-teilnahmekreis") == sections.index("h-fristen") + 1


@pytest.mark.rechtematrix("TK-01")
def test_t2_wanda_waehlt_sippe_falken_und_meute_woelfe(org, pfingstlager):
    client = client_for(org.wanda)

    assert choose(client, dialog_address(pfingstlager), pfingstlager, token(org.falken), token(org.woelfe)).status_code == 302

    assert parts_of(pfingstlager) == {token(org.falken), token(org.woelfe)}
    page = client.get(event_address(pfingstlager))
    assert short_notices(page) == ["Der Teilnahmekreis von Pfingstlager 2028 ist gespeichert."]
    # Gruppen nennen die Organisation darüber, weil Gruppen gleich heißen dürfen (Zielbild, Ansicht 3).
    assert marks(tile(_tree(page))) == ["Meute Wölfe Stamm Walhall", "Sippe Falken Stamm Walhall"]


@pytest.mark.rechtematrix("TK-01")
def test_t3_finn_als_mitglied_waehlt_stamm_zugvoegel(org):
    fahrt = event_of(org.finn, "Fahrt", date(2028, 3, 3), date(2028, 3, 5))
    client = client_for(org.finn)
    root = _tree(client.get(dialog_address(fahrt)))
    assert lists(root) == {"Organisationen": ["Mein Bund: Pfadfinderbund Boreas", "Pfadfinderbund Boreas",
                                              "Stamm Walhall", "Meute Wölfe", "Sippe Falken", "Stamm Zugvögel",
                                              "Sippe Adler"]}
    assert all_area(root) is None

    assert choose(client, dialog_address(fahrt), fahrt, token(org.zugvoegel)).status_code == 302
    assert parts_of(fahrt) == {token(org.zugvoegel)}


@pytest.mark.rechtematrix("TK-02")
def test_t4_tom_waehlt_alle_fuer_das_vorbereitungstreffen(org):
    treffen = event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12))
    client = client_for(org.tom)
    root = _tree(client.get(dialog_address(treffen)))
    area = all_area(root)
    assert "Alle" in _visible_text(area)
    assert "Jede Person mit Zuordnung im Verband." in _visible_text(area)
    assert _attr(_one(_by_tag(area, "input", type="checkbox")), "value") == ALL

    assert choose(client, dialog_address(treffen), treffen, ALL).status_code == 302
    assert parts_of(treffen) == {ALL}
    assert marks(tile(_tree(client.get(event_address(treffen))))) == ["Alle"]


@pytest.mark.rechtematrix("TK-02")
def test_t5_vera_waehlt_die_rolle_bundesleitungen(org):
    mv = event_of(org.vera, "MV", date(2028, 3, 18), date(2028, 3, 18))
    client = client_for(org.vera)
    root = _tree(client.get(dialog_address(mv)))
    assert lists(root)["Rollen"] == ["Rollen im ganzen Verband", "Gruppenleitungen", "Stammesleitungen",
                                     "Ringleitungen", "Bundesleitungen", "Verbandsleitung", "DPV-Veranstaltungsteam"]

    assert choose(client, dialog_address(mv), mv, role_token(R.ASSOCIATION_LEAD)).status_code == 302
    assert parts_of(mv) == {role_token(R.ASSOCIATION_LEAD)}
    assert marks(tile(_tree(client.get(event_address(mv))))) == ["Bundesleitungen"]


@pytest.mark.rechtematrix("TK-02", "TK-07")
def test_t6_bruno_sieht_alle_buende_und_waehlt_walhall_und_ganz_mosaik(org):
    leitertreffen = event_of(org.bruno, "Leitertreffen", date(2028, 4, 8), date(2028, 4, 9))
    client = client_for(org.bruno)
    found = lists(_tree(client.get(dialog_address(leitertreffen))))["Organisationen"]
    assert found[:2] == ["Mein Bund: Pfadfinderbund Boreas", "Pfadfinderbund Boreas"]
    # Andere Bünde nur mit ihrem Namen, ohne die Organisationen darunter (TK-07, EH-03).
    assert found[-2:] == ["Andere Bünde", "DPBM Mosaik"]
    assert "Stamm Leuchtturm" not in found

    assert choose(client, dialog_address(leitertreffen), leitertreffen, token(org.walhall),
                  token(org.mosaik)).status_code == 302
    assert parts_of(leitertreffen) == {token(org.walhall), token(org.mosaik)}


@pytest.mark.rechtematrix("TK-04")
def test_t7_wanda_ergaenzt_beim_veroeffentlichten_pfingstlager_stamm_zugvoegel(org, pfingstlager):
    published(give_parts(pfingstlager, token(org.walhall)))
    client = client_for(org.wanda)

    asked = choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall), token(org.zugvoegel))
    title, line, buttons, targets = dialog_text(asked)
    assert title == "Teilnahmekreis jetzt ändern?"
    assert line == "Pfingstlager 2028 ist veröffentlicht. Die Änderung wirkt sofort:"
    changes = _one(_by_tag(dialog_of(_tree(asked)), "dl"))
    assert [_visible_text(e) for e in _all(changes, lambda e: e.name in ("dt", "dd"))] == [
        "Neu dabei", "Stamm Zugvögel", "Nicht mehr dabei", "niemand"]
    assert buttons == ["Abbrechen", "Ändern"]
    assert targets["Ändern (dunkelblau)"] == dialog_address(pfingstlager)
    # Erst „Ändern“ speichert.
    assert parts_of(pfingstlager) == {token(org.walhall)}

    confirmed = choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall), token(org.zugvoegel),
                       bestaetigt="1")
    assert confirmed.status_code == 302
    assert parts_of(pfingstlager) == {token(org.walhall), token(org.zugvoegel)}


@pytest.mark.rechtematrix("TK-04")
def test_t8_fiete_als_mitleitung_entfernt_alle_und_waehlt_sippe_falken(org):
    treffen = give_parts(event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12)), ALL)
    treffen.leads.add(org.fiete)
    client = client_for(org.fiete)
    root = _tree(client.get(dialog_address(treffen)))
    assert _text(_one(_by_tag(dialog_of(root), "h2", id="h-dialog"))) == "Teilnahmekreis ändern"
    assert chosen(root) == ["Alle (fremd)"]
    assert FOREIGN_ALL in notes_in(root)
    assert all_area(root) is None
    assert "Rollen" not in lists(root)

    assert choose(client, dialog_address(treffen), treffen, token(org.falken)).status_code == 302
    assert parts_of(treffen) == {token(org.falken)}


def test_fremd_gewaehltes_zaehlt_nicht_mit_und_bleibt_beim_suchen(org):
    """Befund G1 der unabhängigen Prüfung: „1 gewählt“ zählt nur die eigenen Kästchen, wie das Skript. Mehrere fremde
    Bausteine stehen in einem Satz mit „eine andere Leitung“ als Subjekt; wer sie gewählt hat, speichert das Tool nicht.
    Gegenprobe zu H1 (zweite Prüfung, G-B): Gespeichertes einer anderen Leitung bleibt beim Suchen stehen."""
    treffen = give_parts(event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12)), ALL,
                         token(org.mosaik))
    treffen.leads.add(org.fiete)
    root = _tree(client_for(org.fiete).get(dialog_address(treffen)))
    assert chosen(root) == ["Alle (fremd)", "DPBM Mosaik (fremd)"]
    assert "„Alle“ und „DPBM Mosaik“ hat eine andere Leitung gewählt. Du kannst sie entfernen, aber nicht wieder " \
           "hinzufügen." in notes_in(root)
    counts = [e for e in _all(dialog_of(root), lambda e: "a-ka-zahl" in _classes(e))]
    assert [_attr(e, "hidden") is not None for e in counts] == [True]

    searched = _tree(choose(client_for(org.fiete), dialog_address(treffen), treffen, ALL, token(org.mosaik),
                            token(org.falken), suchen="1", suche="Fal"))
    assert chosen(searched) == ["Alle (fremd)", "DPBM Mosaik (fremd)", "Sippe Falken Stamm Walhall"]
    hidden = [_attr(e, "value") for e in _all(searched, lambda e: e.name == "input" and _attr(e, "type") == "hidden"
                                               and _attr(e, "name") == "auswahl")]
    assert hidden == [ALL, token(org.mosaik)]


def test_veroeffentlichte_veranstaltung_aus_p2_ohne_teilnahmekreis_nennt_ihn_nicht_als_noetig(org, pfingstlager):
    """Befund G3 der unabhängigen Prüfung: Ist sie schon veröffentlicht (vor #387), ist „Zum Veröffentlichen nötig.“
    irreführend; „Noch nicht festgelegt“ bleibt (TG2)."""
    found = tile(_tree(client_for(org.wanda).get(event_address(published(pfingstlager)))))
    assert _visible_text(found).endswith("Noch nicht festgelegt")


# ---------- Teil A, verboten ----------


@pytest.mark.rechtematrix("TK-03")
@pytest.mark.parametrize("extra", ["alle", "rolle-association_lead", "mosaik", "leuchtturm"])
def test_tv1_wanda_sieht_nichts_davon_und_ein_manipuliertes_formular_speichert_nichts(org, pfingstlager, extra):
    client = client_for(org.wanda)
    root = _tree(client.get(dialog_address(pfingstlager)))
    assert all_area(root) is None
    assert list(lists(root)) == ["Organisationen"]
    assert not {"DPBM Mosaik", "Stamm Leuchtturm", "Andere Bünde"} & set(lists(root)["Organisationen"])
    extra_token = {"mosaik": token(org.mosaik), "leuchtturm": token(org.leuchtturm)}.get(extra, extra)

    response = choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall), extra_token)

    assert response.status_code == 200
    assert NOT_POSSIBLE in notes_in(_tree(response))
    assert parts_of(pfingstlager) == set()
    assert version_of(pfingstlager) == 1


@pytest.mark.rechtematrix("TK-01", "TK-03")
def test_tv1_auch_aus_dem_skript_und_mit_unbekannter_kennung_speichert_nichts(org, pfingstlager):
    client = client_for(org.wanda)
    for chosen_token in ("organisation-" + "a" * 24, "rolle-admin", "rolle-member", "kreis-x", ALL):
        response = client.post(dialog_address(pfingstlager), {"auswahl": [chosen_token], "audience_version": "1"},
                               **SCRIPT)
        assert response.status_code == 200, chosen_token
        assert NOT_POSSIBLE in notes_in(_tree(response)), chosen_token
    assert parts_of(pfingstlager) == set()
    # Gegenprobe: Organisationen im eigenen Bund gehen.
    assert choose(client, dialog_address(pfingstlager), pfingstlager, token(org.zugvoegel)).status_code == 302


@pytest.mark.rechtematrix("TK-03", "TK-07")
@pytest.mark.parametrize("button", [{"suchen": "1", "suche": ""}, {"weg": "rolle-member"}])
def test_tv1_suchen_und_kreuz_zeigen_keine_fremden_organisationen(org, pfingstlager, button):
    """Befund H1 der unabhängigen Prüfung: „Suchen“ und × speichern nicht, zeigen aber das Gewählte als Marken; ein
    manipuliertes Formular darf dabei keine Namen aus fremden Bünden zeigen und nicht verraten, ob es eine Kennung gibt."""
    client = client_for(org.wanda)
    give_parts(pfingstlager, token(org.zugvoegel))

    foreign = _tree(choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall),
                           token(org.leuchtturm), token(org.mosaik), ALL, **button))
    unknown = _tree(choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall),
                           "organisation-" + "a" * 24, **button))

    for root in (foreign, unknown):
        assert chosen(root) == ["Stamm Walhall"]
        assert not any("andere Leitung" in note for note in notes_in(root))
        assert "Leuchtturm" not in _visible_text(root) and "Mosaik" not in _visible_text(root)
    assert parts_of(pfingstlager) == {token(org.zugvoegel)}


@pytest.mark.rechtematrix("TK-03", "TK-07")
def test_tv1_speichern_verraet_nicht_ob_es_eine_kennung_gibt(org, pfingstlager):
    """Befund M-A der zweiten unabhängigen Prüfung: Eine fremde, aber vorhandene Kennung bekommt dieselbe Antwort wie
    eine, die es nicht gibt, auch mit veraltetem Stand und auch zusammen mit „Alle“."""
    unknown = "organisation-" + "a" * 24
    wanda = client_for(org.wanda)
    for extra in (token(org.leuchtturm), unknown):
        response = choose(wanda, dialog_address(pfingstlager), pfingstlager, token(org.walhall), extra, version=99)
        assert response.status_code == 200, extra
        assert NOT_POSSIBLE in notes_in(_tree(response)), extra
    treffen = event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12))
    tom = client_for(org.tom)
    for extra in (token(org.leuchtturm), unknown):
        response = choose(tom, dialog_address(treffen), treffen, ALL, extra)
        assert response.status_code == 200, extra
        assert NOT_POSSIBLE in notes_in(_tree(response)), extra
    assert parts_of(pfingstlager) == set() and parts_of(treffen) == set()


@pytest.mark.rechtematrix("TK-02", "TK-03", "TK-07")
@pytest.mark.parametrize("who", ["bruno", "vera"])
def test_tv2_ueber_die_bundesgrenze_nur_ganze_buende(org, who):
    user = getattr(org, who)
    entry = event_of(user, "Treffen", date(2028, 4, 8), date(2028, 4, 9))
    client = client_for(user)
    found = lists(_tree(client.get(dialog_address(entry))))["Organisationen"]
    assert "Stamm Leuchtturm" not in found and "Ring Küste" not in found
    if who == "vera":
        # Vera hat keinen eigenen Bund: unter „Organisationen“ nur „Andere Bünde“, dort alle Bünde (Zielbild, Ansicht 4).
        assert found == ["Andere Bünde", "DPBM Mosaik", "Pfadfinderbund Boreas"]

    response = choose(client, dialog_address(entry), entry, token(org.leuchtturm))

    assert NOT_POSSIBLE in notes_in(_tree(response))
    assert parts_of(entry) == set()
    assert choose(client, dialog_address(entry), entry, token(org.mosaik)).status_code == 302


@pytest.mark.rechtematrix("TK-03", "TK-04")
def test_tv3_fiete_fuegt_alle_nicht_hinzu_und_toms_alle_bleibt(org):
    treffen = event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12))
    treffen.leads.add(org.fiete)
    client = client_for(org.fiete)

    refused = choose(client, dialog_address(treffen), treffen, ALL)
    assert NOT_POSSIBLE in notes_in(_tree(refused))
    assert parts_of(treffen) == set()

    give_parts(treffen, ALL)
    # Ändert Fiete anderes, bleibt Toms „Alle“; neben „Alle“ entfällt der Rest (TG6).
    assert choose(client, dialog_address(treffen), treffen, ALL, token(org.falken)).status_code == 302
    assert parts_of(treffen) == {ALL}


@pytest.mark.rechtematrix("TK-05")
@pytest.mark.wie_nicht_vorhanden("veranstaltungen/<key:event>/teilnahmekreis/")
def test_tv4_niemand_ausser_der_leitung_sieht_oder_aendert_den_teilnahmekreis(org, pfingstlager):
    give_parts(pfingstlager, token(org.walhall))
    for user in (org.finn, org.zora, org.otto, org.max, org.fiete, org.bruno, org.vera, org.tom):
        client = client_for(user)
        assert client.get(dialog_address(pfingstlager)).status_code == 404, user.username
        assert client.get(dialog_address(pfingstlager), **SCRIPT).status_code == 404, user.username
        assert choose(client, dialog_address(pfingstlager), pfingstlager, ALL).status_code == 404, user.username
        assert choose(client, dialog_address(pfingstlager), pfingstlager, token(org.zugvoegel),
                      suchen="1", suche="Zug").status_code == 404, user.username
    for user in (org.finn, org.zora, org.otto):
        assert_like_missing(user, dialog_address(pfingstlager))

    assert parts_of(pfingstlager) == {token(org.walhall)}


@pytest.mark.rechtematrix("TK-05")
@pytest.mark.wie_nicht_vorhanden("veranstaltungen/<key:event>/teilnahmekreis/")
def test_tv4_auch_im_support_zugang_fuer_walhall_sieht_max_nichts(org, pfingstlager):
    client = client_for(org.max)
    assert client.post(f"{unit_address(org.walhall)}support-zugang/", {"anlass": "lead_request"}).status_code == 302

    assert client.get(dialog_address(pfingstlager)).status_code == 404
    assert choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall)).status_code == 404
    assert_like_missing(org.max, dialog_address(pfingstlager))
    assert parts_of(pfingstlager) == set()


@pytest.mark.rechtematrix("TK-05")
@pytest.mark.wie_nicht_vorhanden("veranstaltungen/<key:event>/teilnahmekreis/")
@pytest.mark.wie_nicht_vorhanden("veranstaltungen/<key:event>/anlegen/anmeldung/teilnahmekreis/")
def test_tv4_fremde_kennung_und_schritt_3_nur_fuer_die_person_die_anlegt(org, pfingstlager):
    eigene = event_of(org.finn, "Fahrt", date(2028, 3, 3), date(2028, 3, 5))
    client = client_for(org.finn)
    assert client.get(dialog_address(eigene)).status_code == 200
    assert choose(client, dialog_address(pfingstlager), pfingstlager, token(org.falken)).status_code == 404
    assert_like_missing(org.finn, dialog_address(pfingstlager))

    entwurf = creating(pfingstlager, org.wanda)
    assert client_for(org.wanda).get(step_dialog_address(entwurf)).status_code == 200
    entwurf.leads.add(org.fiete)
    for user in (org.fiete, org.finn, org.otto):
        assert choose(client_for(user), step_dialog_address(entwurf), entwurf, token(org.falken)).status_code == 404
        assert_like_missing(user, step_dialog_address(entwurf))
    assert parts_of(entwurf) == set()


@pytest.mark.rechtematrix("VA-08")
def test_tv5_sommerfahrt_ohne_teilnahmekreis_laesst_sich_nicht_veroeffentlichen(org):
    fahrt = event_of(org.wanda, "Sommerfahrt 2028", date(2028, 7, 20), date(2028, 7, 30))
    client = client_for(org.wanda)

    asked = client.get(publish_address(fahrt))
    assert dialog_errors(asked) == [NO_AUDIENCE]
    _title, _line, buttons, targets = dialog_text(asked)
    assert buttons == ["Abbrechen", "Teilnahmekreis festlegen"]
    assert "Veröffentlichen" not in buttons
    opened = client.post(targets["Teilnahmekreis festlegen (dunkelblau)"], {"teilnahmekreis": "festlegen"})
    assert opened.status_code == 302
    assert opened["Location"] == dialog_address(fahrt)

    refused = client.post(publish_address(fahrt))
    assert refused.status_code == 200
    assert dialog_errors(refused) == [NO_AUDIENCE]
    fahrt.refresh_from_db()
    assert fahrt.published is False
    # Gegenprobe: mit Teilnahmekreis geht es.
    give_parts(fahrt, token(org.walhall))
    assert client.post(publish_address(fahrt)).status_code == 302
    fahrt.refresh_from_db()
    assert fahrt.published is True


@pytest.mark.rechtematrix("TK-04")
def test_tv6_den_teilnahmekreis_einer_veroeffentlichten_veranstaltung_leeren_geht_nicht(org, pfingstlager):
    published(give_parts(pfingstlager, token(org.walhall)))
    client = client_for(org.wanda)

    for extra in ({}, {"bestaetigt": "1"}):
        response = choose(client, dialog_address(pfingstlager), pfingstlager, **extra)
        assert response.status_code == 200
        assert PUBLISHED_EMPTY in notes_in(_tree(response))
    assert parts_of(pfingstlager) == {token(org.walhall)}


# ---------- Teil A, Grenzfälle ----------


@pytest.mark.rechtematrix("TK-04")
def test_tg1_schritt_3_ohne_auswahl_zusammenfassung_zeigt_noch_nicht_festgelegt(org, pfingstlager):
    entry = creating(pfingstlager, org.wanda)
    client = client_for(org.wanda)

    response = client.post(step_address(entry), deadlines(entry))
    assert response.status_code == 302
    assert response["Location"] == summary_address(entry)
    summary = tile(_tree(client.get(summary_address(entry))))
    assert marks(summary) == []
    assert NOT_SET in _visible_text(summary)
    assert client.post(summary_address(entry)).status_code == 302
    entry.refresh_from_db()
    assert entry.creating_by is None


def test_tg2_veranstaltungen_aus_p2_zeigen_noch_nicht_festgelegt(org, pfingstlager):
    found = tile(_tree(client_for(org.wanda).get(event_address(pfingstlager))))
    assert marks(found) == []
    assert _visible_text(found).endswith("Noch nicht festgelegt Zum Veröffentlichen nötig.")
    assert stift_href(found) == dialog_address(pfingstlager)
    # Nichts ist vorausgewählt.
    assert not [name for name, item in options(_tree(client_for(org.wanda).get(dialog_address(pfingstlager)))).items()
                if item["checked"]]


@pytest.mark.rechtematrix("TK-03", "TK-04")
def test_tg3_tom_ist_nicht_mehr_im_team_sein_alle_bleibt(org):
    treffen = give_parts(event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12)), ALL)
    Role.objects.filter(user=org.tom, kind=R.EVENT_TEAM).delete()
    client = client_for(org.tom)
    root = _tree(client.get(dialog_address(treffen)))
    assert chosen(root) == ["Alle (fremd)"]
    assert all_area(root) is None
    assert parts_of(treffen) == {ALL}

    assert choose(client, dialog_address(treffen), treffen).status_code == 302
    assert parts_of(treffen) == set()
    assert NOT_POSSIBLE in notes_in(_tree(choose(client, dialog_address(treffen), treffen, ALL)))
    assert parts_of(treffen) == set()


@pytest.mark.rechtematrix("TK-03", "TK-04")
def test_tg4_finn_ohne_zuordnung_entfernt_aber_fuegt_nichts_hinzu(org):
    fahrt = give_parts(event_of(org.finn, "Fahrt", date(2028, 3, 3), date(2028, 3, 5)), token(org.zugvoegel))
    Role.objects.filter(user=org.finn).delete()
    client = client_for(org.finn)
    root = _tree(client.get(dialog_address(fahrt)))
    assert lists(root) == {}
    assert chosen(root) == ["Stamm Zugvögel (fremd)"]

    assert choose(client, dialog_address(fahrt), fahrt).status_code == 302
    assert parts_of(fahrt) == set()
    assert NOT_POSSIBLE in notes_in(_tree(choose(client, dialog_address(fahrt), fahrt, token(org.zugvoegel))))
    assert parts_of(fahrt) == set()


@pytest.mark.rechtematrix("TK-04")
def test_tg5_wanda_und_fiete_speichern_gleichzeitig_der_zweite_bekommt_einen_hinweis(org, pfingstlager):
    pfingstlager.leads.add(org.fiete)
    opened = version_of(pfingstlager)
    assert choose(client_for(org.wanda), dialog_address(pfingstlager), pfingstlager, token(org.walhall),
                  version=opened).status_code == 302

    second = choose(client_for(org.fiete), dialog_address(pfingstlager), pfingstlager, token(org.falken),
                    version=opened)

    assert second.status_code == 200
    assert ("Pfingstlager 2028 wurde inzwischen geändert. Bitte prüfe die Angaben und speichere erneut."
            in notes_in(_tree(second)))
    assert parts_of(pfingstlager) == {token(org.walhall)}
    # Der Dialog zeigt den neuen Stand.
    assert options(_tree(second))["Stamm Walhall"]["checked"] is True
    # Ein Doppelklick mit genau dem Gespeicherten ist kein Konflikt (wie #391).
    again = choose(client_for(org.wanda), dialog_address(pfingstlager), pfingstlager, token(org.walhall),
                   version=opened)
    assert again.status_code == 302


@pytest.mark.rechtematrix("TK-02")
def test_tg6_wer_alle_waehlt_fuer_den_entfallen_die_anderen_bausteine(org):
    treffen = event_of(org.tom, "Vorbereitungstreffen", date(2028, 2, 12), date(2028, 2, 12))

    assert choose(client_for(org.tom), dialog_address(treffen), treffen, ALL, token(org.walhall),
                  role_token(R.TROOP_LEAD)).status_code == 302

    assert parts_of(treffen) == {ALL}


@pytest.mark.rechtematrix("TK-01")
def test_tg7_ueberschneidungen_sind_erlaubt(org, pfingstlager):
    assert choose(client_for(org.wanda), dialog_address(pfingstlager), pfingstlager, token(org.walhall),
                  token(org.falken)).status_code == 302

    assert parts_of(pfingstlager) == {token(org.walhall), token(org.falken)}
    root = _tree(client_for(org.wanda).get(dialog_address(pfingstlager)))
    assert options(root)["Sippe Falken"]["checked"] is True
    # Was unter einer gewählten Organisation liegt, ist „mit dabei“.
    assert options(root)["Meute Wölfe"] == {"token": token(org.woelfe), "checked": True, "included": True,
                                            "hidden": False}


@pytest.mark.rechtematrix("TK-01")
def test_tg9_ohne_skript_zeigt_suchen_dasselbe_und_gewaehltes_bleibt_gewaehlt(org, pfingstlager):
    client = client_for(org.wanda)
    search = _one(_all(kreisauswahl(_tree(client.get(dialog_address(pfingstlager)))),
                       lambda e: "a-textfeld" in _classes(e)))
    assert "ist-filter" in _classes(search)
    assert _visible_text(_one(_by_tag(search, "label"))) == "Organisation suchen"
    assert _visible_text(_one(_by_tag(search, "button"))) == "Suchen"

    response = choose(client, dialog_address(pfingstlager), pfingstlager, token(org.zugvoegel), suchen="1",
                      suche="Fal")

    assert response.status_code == 200
    shown = {name for name, item in options(_tree(response)).items() if not item["hidden"]}
    assert shown == {"Pfadfinderbund Boreas", "Stamm Walhall", "Sippe Falken"}
    assert options(_tree(response))["Stamm Zugvögel"] == {"token": token(org.zugvoegel), "checked": True,
                                                         "included": False, "hidden": True}
    assert chosen(_tree(response)) == ["Stamm Zugvögel"]
    # Gesucht ist nichts gespeichert.
    assert parts_of(pfingstlager) == set()


# ---------- Weitere Fälle aus Text und Zielbild ----------


@pytest.mark.rechtematrix("TK-04")
def test_kreuz_an_der_marke_in_schritt_3_entfernt_sie_direkt(org, pfingstlager):
    entry = creating(give_parts(pfingstlager, token(org.falken), token(org.woelfe)), org.wanda)
    client = client_for(org.wanda)
    field = field_of(_tree(client.get(step_address(entry))))
    buttons = {_text(b): _attr(b, "value") for b in _by_tag(field, "button") if _attr(b, "name") == "teilnahmekreis_weg"}
    assert buttons == {"Meute Wölfe entfernen": token(org.woelfe), "Sippe Falken entfernen": token(org.falken)}

    response = client.post(step_address(entry), {**deadlines(entry), "teilnahmekreis_weg": token(org.falken)})

    assert response.status_code == 302
    assert response["Location"].startswith(step_address(entry))
    assert parts_of(entry) == {token(org.woelfe)}


def test_ohne_teilnahmekreis_nennt_die_kachel_ihn_als_noetig_und_mit_dem_veroeffentlichen(org, pfingstlager):
    """Die Ablehnung beim Veröffentlichen geschieht unter Sperre der Veranstaltung (#359, ZG4)."""
    give_parts(pfingstlager, token(org.walhall))
    AudiencePart.objects.filter(event=pfingstlager).delete()
    client = client_for(org.wanda)
    assert dialog_errors(client.post(publish_address(pfingstlager))) == [
        "Pfingstlager 2028 hat noch keinen Teilnahmekreis. Lege ihn fest, bevor du die Veranstaltung veröffentlichst."]


@pytest.mark.rechtematrix("TK-01")
def test_die_auswahl_waechst_nicht_mit_den_abfragen(org, pfingstlager, django_assert_max_num_queries):
    """Risiko: Die Listen lesen je Organisation aus der Datenbank (wie „Personen“, #117)."""
    from tests.test_rollen import unit as new_unit
    from units.models import Unit

    client = client_for(org.wanda)
    client.get(dialog_address(pfingstlager))
    for number in range(30):
        new_unit(Unit.Kind.GROUP, f"Sippe {number:02d}", org.zugvoegel)
    give_parts(pfingstlager, token(org.walhall))
    with django_assert_max_num_queries(25):
        assert client.get(dialog_address(pfingstlager)).status_code == 200


# ---------- Leerer Teilnahmekreis nach dem Veröffentlichen (#451) ----------
#
# Die Kennungen L1 bis L3 und LG1 bis LG5 verweisen auf die Szenarien vom 01.01.2027
# (https://github.com/sebivtt/dpv-participant-management/issues/451#issuecomment-8283870281).

EMPTY_WARNING = ["Der Teilnahmekreis ist leer.",
                 "Die Veranstaltung ist veröffentlicht, richtet sich aber an niemanden. Lege den Teilnahmekreis neu fest."]


@pytest.fixture
def sippe_leer(org):
    """„Sippe Leer“: eine Gruppe ohne Personen im Stamm Walhall."""
    from tests.test_rollen import unit as new_unit
    from units.models import Unit

    return new_unit(Unit.Kind.GROUP, "Sippe Leer", org.walhall)


def emergency_delete(unit) -> None:
    """Max löscht die Organisation mit dem Befehl auf dem Server (#92)."""
    from units.models import Unit

    call_command("emergency_delete", unit.key, stdout=io.StringIO())
    assert not Unit.objects.filter(pk=unit.pk).exists()


def tile_for(user, entry):
    """Die Kachel „Teilnahmekreis“ auf der Leitungsseite, wie `user` sie sieht."""
    return tile(_tree(client_for(user).get(event_address(entry))))


def warnings_in(element) -> list[list[str]]:
    """Die Warnmeldungen in der Kachel, je fetter erster Satz und Rest."""
    found = []
    for box in _all(element, lambda e: {"a-meldung", "ist-warnung"} <= set(_classes(e))):
        title = _visible_text(_one(_by_tag(box, "strong")))
        found.append([title, _visible_text(box).split(title, 1)[1].strip()])
    return found


@pytest.mark.rechtematrix("TK-04")
def test_451_l1_nach_dem_notfall_loeschen_warnt_die_kachel_und_die_veranstaltung_bleibt_veroeffentlicht(
        org, pfingstlager, sippe_leer):
    published(give_parts(pfingstlager, token(sippe_leer)))
    assert warnings_in(tile_for(org.wanda, pfingstlager)) == []

    emergency_delete(sippe_leer)

    pfingstlager.refresh_from_db()
    assert pfingstlager.published is True
    found = tile_for(org.wanda, pfingstlager)
    assert marks(found) == []
    assert NOT_SET in _visible_text(found)
    assert warnings_in(found) == [EMPTY_WARNING]


@pytest.mark.rechtematrix("TK-04")
def test_451_l2_fiete_als_mitleitung_sieht_dieselbe_warnung(org, pfingstlager, sippe_leer):
    pfingstlager.leads.add(org.fiete)
    published(give_parts(pfingstlager, token(sippe_leer)))
    emergency_delete(sippe_leer)
    assert warnings_in(tile_for(org.fiete, pfingstlager)) == [EMPTY_WARNING]


@pytest.mark.rechtematrix("TK-04")
def test_451_l3_mit_neuem_teilnahmekreis_ist_die_warnung_weg(org, pfingstlager, sippe_leer):
    published(give_parts(pfingstlager, token(sippe_leer)))
    emergency_delete(sippe_leer)
    assert warnings_in(tile_for(org.wanda, pfingstlager)) == [EMPTY_WARNING]
    client = client_for(org.wanda)

    asked = choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall))
    assert dialog_text(asked)[0] == "Teilnahmekreis jetzt ändern?"
    saved = choose(client, dialog_address(pfingstlager), pfingstlager, token(org.walhall), bestaetigt="1")
    assert saved.status_code == 302

    found = tile_for(org.wanda, pfingstlager)
    assert marks(found) == ["Stamm Walhall"]
    assert warnings_in(found) == []


def test_451_lg1_bleibt_eine_andere_auswahl_gibt_es_keine_warnung(org, pfingstlager, sippe_leer):
    published(give_parts(pfingstlager, token(sippe_leer), token(org.falken)))
    emergency_delete(sippe_leer)
    found = tile_for(org.wanda, pfingstlager)
    assert marks(found) == ["Sippe Falken Stamm Walhall"]
    assert warnings_in(found) == []


def test_451_lg2_ein_entwurf_bleibt_wie_bisher_ohne_warnung(org, pfingstlager, sippe_leer):
    give_parts(pfingstlager, token(sippe_leer))
    emergency_delete(sippe_leer)
    found = tile_for(org.wanda, pfingstlager)
    assert _visible_text(found).endswith("Noch nicht festgelegt Zum Veröffentlichen nötig.")
    assert warnings_in(found) == []


def test_451_lg3_waehrend_die_veranstaltung_laeuft_erscheint_die_warnung(org, pfingstlager, sippe_leer, monkeypatch):
    published(give_parts(pfingstlager, token(sippe_leer)))
    at(monkeypatch, 2028, 6, 3)
    emergency_delete(sippe_leer)
    assert warnings_in(tile_for(org.wanda, pfingstlager)) == [EMPTY_WARNING]


def test_451_lg4_nach_dem_ende_laesst_sich_loeschen_und_es_gibt_keine_warnung(org, pfingstlager, sippe_leer, monkeypatch):
    published(give_parts(pfingstlager, token(sippe_leer)))
    at(monkeypatch, 2028, 6, 6)
    emergency_delete(sippe_leer)
    found = tile_for(org.wanda, pfingstlager)
    assert _visible_text(found).endswith(NOT_SET)
    assert warnings_in(found) == []


def test_451_lg5_vor_387_ohne_teilnahmekreis_veroeffentlicht_warnt_bis_zum_ende(org, pfingstlager, monkeypatch):
    published(pfingstlager)
    assert warnings_in(tile_for(org.wanda, pfingstlager)) == [EMPTY_WARNING]
    at(monkeypatch, 2028, 6, 5, 23, 59)
    assert warnings_in(tile_for(org.wanda, pfingstlager)) == [EMPTY_WARNING]
    at(monkeypatch, 2028, 6, 6, 0, 0)
    assert warnings_in(tile_for(org.wanda, pfingstlager)) == []


@pytest.mark.rechtematrix("TK-04")
def test_451_offener_dialog_mit_der_geloeschten_sippe_speichert_nichts(org, pfingstlager, sippe_leer):
    """Letzter Punkt unter „Was bleibt unverändert?“ (Befund 1 der unabhängigen Prüfung): Wandas Dialog ist noch offen,
    während Max die schon gewählte Sippe löscht; auch neben einer erlaubten Auswahl wird nichts gespeichert."""
    published(give_parts(pfingstlager, token(sippe_leer)))
    opened_version = version_of(pfingstlager)
    emergency_delete(sippe_leer)
    for chosen_parts in ([token(sippe_leer)], [token(sippe_leer), token(org.walhall)]):
        response = choose(client_for(org.wanda), dialog_address(pfingstlager), pfingstlager, *chosen_parts,
                          version=opened_version, bestaetigt="1")
        assert response.status_code == 200
        assert NOT_POSSIBLE in notes_in(_tree(response))
        assert parts_of(pfingstlager) == set()
