"""Tests für Bünde auf der Seite „Verband“: die Verbandsleitung legt sie an und benennt sie um (#431, Teil 1 von #107).

Die Kennungen G1 bis G4, GV1 bis GV7, GG1 bis GG3 und U2 verweisen auf Sebastians Szenarien vom 27.11.2026
(https://github.com/sebivtt/dpv-participant-management/issues/431#issuecomment-7213306392). Personen wie in den
Tests zu #94 (`tests/test_verband.py`): Vera und Viktor Verbandsleitungen, Bruno Bundesleitung von Boreas, Mona
Bundesleitung des Mosaik, Max Admin, Tom im DPV-Veranstaltungsteam, Finn Mitglied der Sippe Falken. U1 (die Befehle
für Admins bleiben) prüft weiter `tests/test_einheiten_befehle.py`, U3 `tests/test_verband.py`. Alle Namen sind erfunden.
"""

import pytest
from django.http import Http404

from access.rights import Rights
from core.sections import to_section
from roles.models import Role
from tests import test_verband
from tests.test_benennen import _one_after_the_other, short_notices
from tests.test_einheiten_anlegen import (
    _dialog,
    edit_address,
    entries,
    field_errors,
    fresh,
    mark,
    rename,
    sent_by_browser,
)
from tests.test_gestaltung import _all, _attr, _by_tag, _classes, _one, _text, _tree, _visible_text
from tests.test_nicht_gefunden import assert_like_missing
from tests.test_organisation import ADDRESS, client_for, page_tree, unit_address
from tests.test_rollen import give
from tests.test_verband import bunds, role_of, section_of
from units.models import Kind as U
from units.models import Unit, UnitChange

R = Role.Kind
A = UnitChange.Action
pytestmark = pytest.mark.django_db

base_org = test_verband.base_org
org_189 = test_verband.org_189
org_190 = test_verband.org_190
org = test_verband.org

BOREAS_EXISTS = "Es gibt schon einen Bund ‚Pfadfinderbund Boreas‘."


def new_bund_address(org) -> str:
    """Dialog „Bund anlegen“; die Adresse trägt die Kennung des Verbands."""
    return f"/organisation/verband/{org.dpv.key}/bund-anlegen/"


def bund_address(bund) -> str:
    """Dialog „… bearbeiten“ eines Bundes auf der Seite „Verband“."""
    return f"/organisation/verband/bund/{bund.key}/bearbeiten/"


def add_bund(org, user, name: str, client=None, **more):
    """„Anlegen“ im Dialog „Bund anlegen“, wie der blaue Knopf es abschickt."""
    return (client or client_for(user)).post(new_bund_address(org), {"name": name, **more})


def rename_bund(user, bund, name: str, client=None, **more):
    """„Speichern“ im Dialog „… bearbeiten“ auf der Seite „Verband“."""
    return (client or client_for(user)).post(bund_address(bund), {"name": name, **more})


def add_button(user) -> tuple[str, str] | None:
    """Der Knopf bei der Überschrift „Bünde“, außerhalb der Flächen der einzelnen Bünde: Text und Adresse, oder None."""
    section = section_of(page_tree(user), "h-buende")
    inside = [link for bund in _all(section, lambda e: "a-bund" in _classes(e)) for link in _by_tag(bund, "a")]
    links = [link for link in _by_tag(section, "a") if link not in inside]
    return (_visible_text(_one(links)), _attr(_one(links), "href")) if links else None


def pencils(user) -> dict[str, str]:
    """Die Stifte auf der Seite „Verband“: Text für Vorleseprogramme und Adresse."""
    links = _all(page_tree(user), lambda e: "a-stift" in _classes(e))
    return {_text(_one(_all(link, lambda e: "sr-nur" in _classes(e)))).strip(): _attr(link, "href") for link in links}


def names_of_bunds() -> set[str]:
    return set(Unit.objects.filter(kind=U.ASSOCIATION).values_list("name", flat=True))


# ---------- Erlaubt ----------


@pytest.mark.rechtematrix("EH-22", "PR-04")
def test_g1_vera_legt_den_pfadfinderbund_nordlicht_ohne_ringe_an(org):
    start, client = mark(), client_for(org.verbandsleitung)

    response = add_bund(org, org.verbandsleitung, "Pfadfinderbund Nordlicht", client=client)

    assert (response.status_code, response["Location"]) == (302, ADDRESS)
    page = client.get(ADDRESS)
    assert short_notices(page) == ["Pfadfinderbund Nordlicht ist angelegt."]
    shown = bunds(_tree(page))
    assert list(shown) == ["DPBM Mosaik", "Pfadfinderbund Boreas", "Pfadfinderbund Nordlicht"]
    assert shown["Pfadfinderbund Nordlicht"]["notices"] == ["Pfadfinderbund Nordlicht hat keine Bundesleitung."]
    created = Unit.objects.get(name="Pfadfinderbund Nordlicht")
    assert (created.kind, created.parent_id, created.has_rings) == (U.ASSOCIATION, org.dpv.pk, False)
    assert entries(start) == [(org.verbandsleitung.pk, "Pfadfinderbund Nordlicht", A.CREATED, "", "DPV")]


@pytest.mark.rechtematrix("EH-22", "EH-24")
def test_g2_vera_legt_den_pfadfinderbund_polarlicht_mit_ringen_an(org):
    start, client = mark(), client_for(org.verbandsleitung)

    response = add_bund(org, org.verbandsleitung, "Pfadfinderbund Polarlicht", client=client, hat_ringe="an")

    assert response.status_code == 302
    assert short_notices(client.get(ADDRESS)) == ["Pfadfinderbund Polarlicht ist angelegt und hat Ringe."]
    assert Unit.objects.get(name="Pfadfinderbund Polarlicht").has_rings is True
    assert entries(start) == [
        (org.verbandsleitung.pk, "Pfadfinderbund Polarlicht", A.CREATED, "", "DPV"),
        (org.verbandsleitung.pk, "Pfadfinderbund Polarlicht", A.HAS_RINGS, "aus", "ein"),
    ]


@pytest.mark.rechtematrix("EH-22")
def test_g3_vera_benennt_boreas_um_und_bruno_sieht_den_neuen_namen(org):
    start, client = mark(), client_for(org.verbandsleitung)

    response = rename_bund(org.verbandsleitung, org.boreas, "Pfadfinderbund Nordwind", client=client)

    assert (response.status_code, response["Location"]) == (302, ADDRESS)
    assert short_notices(client.get(ADDRESS)) == ["Pfadfinderbund Boreas heißt jetzt Pfadfinderbund Nordwind."]
    assert "Pfadfinderbund Nordwind" in _visible_text(page_tree(org.bundesleitung, unit_address(org.boreas)))
    assert entries(start) == [(org.verbandsleitung.pk, "Pfadfinderbund Boreas", A.RENAMED, "Pfadfinderbund Boreas",
                               "Pfadfinderbund Nordwind")]


@pytest.mark.rechtematrix("EH-22")
def test_g4_viktor_darf_das_ebenso(org):
    assert add_bund(org, org.viktor, "Pfadfinderbund Nordlicht").status_code == 302
    assert rename_bund(org.viktor, org.mosaik, "Mosaikbund").status_code == 302

    assert names_of_bunds() == {"Pfadfinderbund Boreas", "Pfadfinderbund Nordlicht", "Mosaikbund"}


# ---------- Verboten: Namen ----------


@pytest.mark.rechtematrix("EH-22")
def test_gv1_ein_doppelter_name_nennt_den_vorhandenen_bund_in_seiner_schreibweise(org):
    start = mark()

    assert field_errors(add_bund(org, org.verbandsleitung, "pfadfinderbund boreas ")) == [BOREAS_EXISTS]
    assert field_errors(rename_bund(org.verbandsleitung, org.mosaik, " PFADFINDERBUND BOREAS")) == [BOREAS_EXISTS]

    assert names_of_bunds() == {"DPBM Mosaik", "Pfadfinderbund Boreas"}
    assert entries(start) == []


@pytest.mark.rechtematrix("EH-22")
@pytest.mark.parametrize(("name", "reason"), [
    ("   ", "Der Name darf nicht leer sein."),
    ("N" * 101, "Der Name darf höchstens 100 Zeichen haben."),
])
def test_gv2_leere_und_zu_lange_namen_ergeben_einen_fehler_am_feld(org, name, reason):
    start = mark()

    assert field_errors(add_bund(org, org.verbandsleitung, name)) == [reason]
    assert field_errors(rename_bund(org.verbandsleitung, org.boreas, name)) == [reason]

    assert names_of_bunds() == {"DPBM Mosaik", "Pfadfinderbund Boreas"}
    assert entries(start) == []


def test_nach_einem_fehler_bleiben_name_und_schalter_im_dialog_stehen(org):
    """Fehlermechanismus: Fiele der Schalter beim Fehler still auf „aus“, entstünde der Bund danach ohne Ringe."""
    response = add_bund(org, org.verbandsleitung, "Pfadfinderbund Boreas", hat_ringe="an")

    again = sent_by_browser(response)
    assert (again["name"], again.get("hat_ringe")) == ("Pfadfinderbund Boreas", "an")


# ---------- Verboten: Rechte ----------


@pytest.mark.rechtematrix("EH-20", "EH-15", "EH-22")
@pytest.mark.wie_nicht_vorhanden("organisation/verband/<key:unit>/bund-anlegen/")
@pytest.mark.wie_nicht_vorhanden("organisation/verband/bund/<key:unit>/bearbeiten/")
def test_gv3_gv4_bruno_tom_max_und_finn_legen_keinen_bund_an_und_benennen_keinen_um(org):
    start = mark()

    for user in (org.bundesleitung, org.team, org.max, org.falke, org.ohne):
        assert_like_missing(user, new_bund_address(org))
        assert_like_missing(user, bund_address(org.boreas))
        assert_like_missing(user, bund_address(org.mosaik))
        assert add_bund(org, user, "Gekapert", hat_ringe="an").status_code == 404
        assert rename_bund(user, org.mosaik, "Gekapert").status_code == 404
    # Bruno benennt den Mosaik auch über dessen Seite nicht um (EH-15).
    assert rename(org.bundesleitung, org.mosaik, "Gekapert").status_code == 404

    assert names_of_bunds() == {"DPBM Mosaik", "Pfadfinderbund Boreas"}
    assert entries(start) == []
    # Gegenprobe: Vera öffnet beide Dialoge.
    for address in (new_bund_address(org), bund_address(org.boreas), bund_address(org.mosaik)):
        assert client_for(org.verbandsleitung).get(address).status_code == 200


@pytest.mark.rechtematrix("EH-20", "EH-22")
def test_gv4_nur_die_verbandsleitung_hat_knopf_und_stifte(org):
    assert add_button(org.verbandsleitung) == ("Bund anlegen", to_section(new_bund_address(org), "buende"))
    assert pencils(org.verbandsleitung) == {
        f"{bund.name} bearbeiten": to_section(bund_address(bund), f"bund-{bund.key}") for bund in (org.boreas, org.mosaik)}

    # Tom sieht „Verband“ nur lesend; Bruno, Max und Finn sehen diese Seite nicht.
    assert add_button(org.team) is None
    assert pencils(org.team) == {}
    for user in (org.bundesleitung, org.max, org.falke):
        assert "Bund anlegen" not in _visible_text(page_tree(user)), user.username


@pytest.mark.rechtematrix("EH-24", "EH-22")
def test_gv5_bei_bestehenden_buenden_aendert_vera_hat_ringe_nicht(org):
    client, start = client_for(org.verbandsleitung), mark()
    shown = _dialog(client.get(bund_address(org.boreas)))
    assert (shown["title"], shown["names"]) == ("Pfadfinderbund Boreas bearbeiten", ["name"])
    assert "Hat Ringe" not in _visible_text(shown["dialog"])

    for more in ({"hat_ringe": "an"}, {"hat_ringe": "an", "bestaetigt": "ja", "has_rings": "on"}):
        client.post(bund_address(org.boreas), {"name": "Pfadfinderbund Boreas", **more})
    client.post(bund_address(org.mosaik), {"name": "DPBM Mosaik", "hat_ringe": "", "has_rings": ""})

    assert (fresh(org.boreas).has_rings, fresh(org.mosaik).has_rings) == (False, True)
    assert entries(start) == []


@pytest.mark.rechtematrix("EH-15", "EH-20", "EH-22")
def test_gv6_vera_benennt_weder_ringe_staemme_gruppen_noch_den_verband_um(org):
    start = mark()

    for where in (org.kueste, org.walhall, org.falken, org.dpv):
        assert_like_missing(org.verbandsleitung, bund_address(where))
        assert rename_bund(org.verbandsleitung, where, "Von oben").status_code == 404
        assert rename(org.verbandsleitung, where, "Von oben").status_code == 404
    # „Bund anlegen“ geht nur mit der Kennung des Verbands, nicht mit der eines Bundes oder Stammes.
    for where in (org.boreas, org.walhall):
        address = f"/organisation/verband/{where.key}/bund-anlegen/"
        assert client_for(org.verbandsleitung).post(address, {"name": "Von oben"}).status_code == 404

    assert not Unit.objects.filter(name="Von oben").exists()
    assert entries(start) == []
    assert rename_bund(org.verbandsleitung, org.boreas, "Pfadfinderbund Nordwind").status_code == 302


@pytest.mark.rechtematrix("EH-20", "SZ-04", "EH-22")
def test_gv7_max_legt_auch_im_support_zugang_fuer_boreas_keinen_bund_an(org):
    client, start = client_for(org.max), mark()
    client.post(f"{unit_address(org.boreas)}support-zugang/", {"anlass": "lead_request"})
    # Der Zugang läuft: Max öffnet damit „… bearbeiten“ auf der Seite von Boreas (SZ-03).
    assert client.get(edit_address(org.boreas)).status_code == 200

    assert add_bund(org, org.max, "Gekapert", client=client).status_code == 404
    assert client.get(new_bund_address(org)).status_code == 404
    assert rename_bund(org.max, org.boreas, "Gekapert", client=client).status_code == 404

    assert names_of_bunds() == {"DPBM Mosaik", "Pfadfinderbund Boreas"}
    assert entries(start) == []
    assert add_bund(org, org.verbandsleitung, "Pfadfinderbund Nordlicht").status_code == 302


# ---------- Grenzfälle ----------


def _or_not_found(work):
    """Eine Anfrage, deren Ergebnis „nicht gefunden“ sein darf, wie die Seite es als 404 zeigt."""
    def run():
        try:
            return work()
        except Http404:
            return "nicht gefunden"
    return run


@pytest.mark.django_db(transaction=True)
def test_gg1_vera_und_viktor_legen_gleichzeitig_nordlicht_an(transactional_db, org):
    start = mark()

    results = _one_after_the_other(
        _or_not_found(lambda: Rights(org.verbandsleitung).create_association("Pfadfinderbund Nordlicht")),
        _or_not_found(lambda: Rights(org.viktor).create_association("pfadfinderbund nordlicht")))

    assert results == [(True, "Pfadfinderbund Nordlicht ist angelegt."),
                       (False, "Es gibt schon einen Bund ‚Pfadfinderbund Nordlicht‘.")]
    assert Unit.objects.filter(name__iexact="pfadfinderbund nordlicht").count() == 1
    assert len(entries(start)) == 1


@pytest.mark.django_db(transaction=True)
def test_gg2_vera_und_bruno_benennen_boreas_gleichzeitig_um(transactional_db, org):
    start, stale = mark(), Unit.objects.get(pk=org.boreas.pk)

    results = _one_after_the_other(
        _or_not_found(lambda: Rights(org.bundesleitung).rename(org.boreas, "Bund Boreas")),
        _or_not_found(lambda: Rights(org.verbandsleitung).rename_association(stale, "Pfadfinderbund Nordwind")))

    assert results == [(True, "Pfadfinderbund Boreas heißt jetzt Bund Boreas."),
                       (True, "Bund Boreas heißt jetzt Pfadfinderbund Nordwind.")]
    assert entries(start) == [
        (org.bundesleitung.pk, "Pfadfinderbund Boreas", A.RENAMED, "Pfadfinderbund Boreas", "Bund Boreas"),
        (org.verbandsleitung.pk, "Bund Boreas", A.RENAMED, "Bund Boreas", "Pfadfinderbund Nordwind"),
    ]


def test_gg2_ein_laenger_offener_dialog_dreht_brunos_namen_nicht_zurueck(org):
    """Risikovariante zu GG2: Das vorbelegte Feld „Name“ geht immer mit; unverändert ist es keine Änderung."""
    vera, start = client_for(org.verbandsleitung), mark()
    opened = vera.get(bund_address(org.boreas))
    assert rename(org.bundesleitung, org.boreas, "Bund Boreas").status_code == 302

    response = vera.post(bund_address(org.boreas), sent_by_browser(opened))

    assert response.status_code == 302
    assert short_notices(vera.get(ADDRESS)) == []
    assert fresh(org.boreas).name == "Bund Boreas"
    assert len(entries(start)) == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("action", ["anlegen", "umbenennen"])
def test_wer_gerade_als_verbandsleitung_entfernt_wird_aendert_nichts_mehr(transactional_db, org, action):
    """Fehlermechanismus aus #303: Das Recht gilt für den Stand nach der Sperre, nicht davor."""
    start, vera, role = mark(), Rights(org.verbandsleitung), role_of(org.verbandsleitung, R.FEDERATION_LEAD)
    assert vera.is_federation_lead()
    work = {"anlegen": lambda: vera.create_association("Zu spät"),
            "umbenennen": lambda: vera.rename_association(org.boreas, "Zu spät")}[action]

    results = _one_after_the_other(lambda: bool(Rights(org.viktor).remove_in_federation(role.key)), _or_not_found(work))

    assert results == [True, "nicht gefunden"]
    assert names_of_bunds() == {"DPBM Mosaik", "Pfadfinderbund Boreas"}
    assert entries(start) == []
    assert Rights(org.viktor).create_association("Pfadfinderbund Nordlicht")[0] is True


@pytest.mark.rechtematrix("EH-22", "EH-14")
def test_gg3_ist_vera_zugleich_bundesleitung_des_mosaik_geht_beides(org):
    give(org.verbandsleitung, R.ASSOCIATION_LEAD, org.mosaik)

    assert rename_bund(org.verbandsleitung, org.mosaik, "Mosaikbund").status_code == 302
    assert fresh(org.mosaik).name == "Mosaikbund"
    assert rename(org.verbandsleitung, org.mosaik, "DPBM Mosaik").status_code == 302
    assert fresh(org.mosaik).name == "DPBM Mosaik"


@pytest.mark.rechtematrix("EH-14", "EH-22")
def test_u2_bruno_benennt_boreas_weiter_auf_dessen_seite_um_ohne_fremde_buende_zu_erfahren(org):
    """U2; dazu EH-03: Seine Meldung bei einem doppelten Namen nennt weiter nur, was er selbst eingegeben hat."""
    assert rename(org.bundesleitung, org.boreas, "Bund Boreas").status_code == 302
    assert fresh(org.boreas).name == "Bund Boreas"

    assert field_errors(rename(org.bundesleitung, org.boreas, "dpbm mosaik")) == ["Den Bund ‚dpbm mosaik‘ gibt es schon."]
    assert field_errors(rename_bund(org.verbandsleitung, org.boreas, "dpbm mosaik")) == [
        "Es gibt schon einen Bund ‚DPBM Mosaik‘."]


# ---------- Was beim Browser ankommt ----------


def test_dialog_bund_anlegen_mit_name_und_schalter_hat_ringe_auf_aus(org):
    shown = _dialog(client_for(org.verbandsleitung).get(new_bund_address(org)))

    assert (shown["title"], shown["names"]) == ("Bund anlegen", ["hat_ringe", "name"])
    switch = _one(_by_tag(shown["dialog"], "input", name="hat_ringe"))
    assert _attr(switch, "checked") is None and _attr(switch, "disabled") is None
    assert _attr(switch, "form") == _attr(shown["form"], "id")
    assert "Hat Ringe" in _visible_text(shown["dialog"])
    assert _visible_text(shown["button"]) == "Anlegen"
    assert "btn-primary" in _classes(shown["button"])


def test_ohne_bund_steht_der_knopf_trotzdem_da(org):
    """Risikovariante: Den ersten Bund legt die Verbandsleitung an, wenn noch keine Fläche eines Bundes da ist."""
    Role.objects.filter(unit__kind__in=(U.ASSOCIATION, U.RING, U.TROOP, U.GROUP)).delete()  # nur für die Ausgangslage
    for kind in (U.GROUP, U.TROOP, U.RING, U.ASSOCIATION):
        Unit.objects.filter(kind=kind).delete()

    assert "Es gibt noch keinen Bund." in _visible_text(page_tree(org.verbandsleitung))
    assert add_button(org.verbandsleitung) == ("Bund anlegen", to_section(new_bund_address(org), "buende"))
