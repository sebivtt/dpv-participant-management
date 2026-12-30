"""Tests für Mitglieder ohne Leitungsrolle und das DPV-Veranstaltungsteam unter „Organisation“ (#134).

Die Nummern M1 bis M8, MV1 bis MV8, MG1 bis MG5 und U1 bis U4 verweisen auf Sebastians Szenarien vom
27.11.2026 (https://github.com/sebivtt/dpv-participant-management/issues/134#issuecomment-7212519928).
Personen und Organisationen wie dort, gebaut aus der Fixture in `tests/test_organisation.py`: Finn
(Mitglied der Sippe Falken), Bea (direkt Mitglied von Boreas), Moritz (Mitglied der Meute Möwen im Mosaik),
Fiete „Funke“, Wanda „Wirbelwind“ und Willi „Wiesel“, Bruno „Brummbär“, Vera (Verbandsleitung), Tom
(DPV-Veranstaltungsteam) und Otto ohne Zuordnung. Alle Daten sind erfunden. Geprüft wird, was beim Browser
ankommt, und was danach in der Datenbank steht.
"""

import re
from datetime import date

import pytest

from core.sections import to_section
from persons.models import DisplayedLead
from roles.models import Role, RoleChange
from tests import test_organisation
from tests.test_gestaltung import _all, _attr, _by_tag, _classes, _one, _text, _tree, _visible_text
from tests.test_nicht_gefunden import NO_ACCESS_TEXT, answer, assert_like_missing, with_missing_keys
from tests.test_organisation import (
    ADDRESS,
    children_on_page,
    client_for,
    header,
    leads_on_page,
    lock,
    nav_labels,
    nodes,
    outline_of,
    page_tree,
    section,
    unit_address,
    unit_page,
)
from tests.test_rechtepruefung import remove
from tests.test_rollen import give, unit
from tests.test_verband import bunds, people, remove_address, section_of
from tests.test_verwaltete_personen import managed
from units.models import Unit

R = Role.Kind
U = Unit.Kind
pytestmark = pytest.mark.django_db

base_org = test_organisation.base_org
org = test_organisation.org

WITHOUT_LEAD = "ohne Leitung"
BOREAS = ("Pfadfinderbund Boreas", "Walhall", "Sippe Falken", "Meute Wölfe", "Zugvögel", "Sippe Adler")


def role_of(user, kind) -> Role:
    return Role.objects.get(user=user, kind=kind)


def label_of(element) -> str:
    """Die Beschriftung eines Knopfs wie für Vorleseprogramme, etwa „Rolle abgeben: Tom Team“."""
    return re.sub(r"\s+", " ", _text(element)).replace(" :", ":").strip()


def buttons_on(root) -> list[str]:
    """Alle Knöpfe einer Seite „Verband“ zum Benennen, Entfernen und Abgeben, mit der Beschriftung für Vorleseprogramme."""
    found = [label_of(e) for e in _all(root, lambda e: "a-leitung-knopf" in _classes(e))]
    found += [_visible_text(e) for e in _all(root, lambda e: "a-flaeche-kopf" in _classes(e))
              for e in _by_tag(e, "a") if "btn" in _classes(e)]
    return found


# ---------- M1 bis M5: Mitglieder sehen die Gliederung ihres Bundes ----------


@pytest.mark.rechtematrix("EH-02", "EH-08")
def test_m1_finn_sieht_den_menuepunkt_und_die_gliederung_von_ganz_boreas(org):
    assert "Organisation" in nav_labels(page_tree(org.falke, "/"))
    response = client_for(org.falke).get(ADDRESS)

    assert response.status_code == 200
    shown = nodes(_tree(response))
    assert set(shown) == set(BOREAS)


@pytest.mark.rechtematrix("RO-02", "EH-28")
def test_m2_finn_oeffnet_falken_walhall_und_boreas_nur_lesend(org):
    expected = {org.falken: ["Funke"], org.walhall: ["Wirbelwind", "Wiesel"], org.boreas: ["Brummbär"]}
    roles = {org.falken: "Gruppenleitung", org.walhall: "Stammesleitung", org.boreas: "Bundesleitung"}

    for where, names in expected.items():
        root = page_tree(org.falke, unit_address(where))
        assert header(root)["mark"] == "nur lesen", where.name
        shown = leads_on_page(root)
        assert [entry["name"] for entry in shown] == names, where.name
        assert all(entry["mail"] is None and roles[where] in entry["text"] for entry in shown)
        page = unit_page(root)
        assert "@example.org" not in _text(page)
        assert _by_tag(page, "form") == [] and _by_tag(page, "button") == []
        assert not _all(page, lambda e: "a-leitung-knopf" in _classes(e))
        assert section(root, "h-personen") is None
    assert "Fiete Falke" in leads_on_page(page_tree(org.falke, unit_address(org.falken)))[0]["text"]


@pytest.mark.rechtematrix("RO-02", "RO-04", "EH-28")
def test_m3_bea_sieht_nur_bruno_und_walhall_nur_mit_namen(org):
    root = page_tree(org.boreas_mitglied, unit_address(org.boreas))

    assert header(root)["mark"] == "nur lesen"
    assert [entry["name"] for entry in leads_on_page(root)] == ["Brummbär"]
    shown = nodes(root)
    assert shown["Pfadfinderbund Boreas"]["href"] == unit_address(org.boreas)
    assert all(shown[name]["href"] is None for name in BOREAS[1:])
    assert children_on_page(root) == {"Walhall": None, "Zugvögel": None}
    assert_like_missing(org.boreas_mitglied, unit_address(org.walhall))


@pytest.mark.rechtematrix("RO-09", "RO-02")
def test_m4_finn_sieht_tim_als_angezeigte_gruppenleitung_der_falken(org):
    tim = managed("Tim", "Probe", org.falken, born=date(2016, 6, 6))
    DisplayedLead.objects.create(person=tim, kind=R.GROUP_LEAD, unit=org.falken)

    shown = {entry["name"]: entry for entry in leads_on_page(page_tree(org.falke, unit_address(org.falken)))}

    assert set(shown) == {"Funke", "Tim Probe"}
    assert "Tim Probe · ohne Konto, nur Anzeige" in shown["Tim Probe"]["text"]
    assert "Gruppenleitung" in shown["Tim Probe"]["text"] and shown["Tim Probe"]["mail"] is None


@pytest.mark.rechtematrix("EH-02", "EH-01", "RO-21")
def test_m5_ohne_leitung_steht_bei_den_kranichen_fuer_finn_und_wanda(org):
    unit(U.GROUP, "Sippe Kraniche", org.walhall)

    for user in (org.falke, org.walhall_leitung):
        shown = nodes(page_tree(user))
        assert shown["Sippe Kraniche"]["status"] == WITHOUT_LEAD, user.username
        assert {name for name, entry in shown.items() if entry.get("status")} == {"Sippe Kraniche"}, user.username


@pytest.mark.rechtematrix("EH-02", "RO-21", "RO-22")
def test_m5_eine_gesperrte_leitung_zaehlt_nicht_als_leitung(org):
    lock(org.falken_leitung)

    for user in (org.falke, org.walhall_leitung):
        shown = nodes(page_tree(user))
        assert shown["Sippe Falken"]["status"] == WITHOUT_LEAD, user.username
    assert "Funke" not in shown["Sippe Falken"]["leads"] or "gesperrt" in shown["Sippe Falken"]["leads"]


# ---------- M6 bis M8: das DPV-Veranstaltungsteam auf der Seite „Verband“ ----------


@pytest.mark.rechtematrix("EH-04", "EH-08", "RO-07", "RO-05")
def test_m6_tom_sieht_die_seite_verband_mit_vera_dem_team_und_den_bundesleitungen(org):
    root = page_tree(org.team, "/")
    assert "Organisation" in nav_labels(root)
    response = client_for(org.team).get(ADDRESS)
    assert response.status_code == 200
    root = _tree(response)

    assert _visible_text(_one(_by_tag(root, "h1"))) == "Verband"
    assert [entry for entry in people(root, "h-verbandsleitung") if "Vera Verband" in entry and "Verbandsleitung" in entry]
    assert [entry for entry in people(root, "h-team") if "Tom Team" in entry and "das bist du" in entry]
    shown = bunds(root)
    assert list(shown) == ["DPBM Mosaik", "Pfadfinderbund Boreas"]
    assert any("Brummbär" in e and "Bruno Bund" in e and "Bundesleitung" in e for e in shown["Pfadfinderbund Boreas"]["leads"])
    assert any("Möwe" in e and "Mona Mosaik" in e for e in shown["DPBM Mosaik"]["leads"])


@pytest.mark.rechtematrix("RO-20", "EH-08")
def test_m7_tom_gibt_seine_rolle_auf_verband_ab_und_der_menuepunkt_fehlt(org):
    tom = role_of(org.team, R.EVENT_TEAM)
    root = page_tree(org.team)
    found = [e for e in _all(section_of(root, "h-team"), lambda e: "a-leitung-knopf" in _classes(e))]
    assert [(label_of(e), _attr(e, "href")) for e in found] == [
        ("Rolle abgeben: Tom Team", to_section(remove_address(tom), "team"))]

    dialog = _tree(client_for(org.team).get(remove_address(tom)))
    assert "Deine Rolle im DPV-Veranstaltungsteam abgeben?" in _visible_text(dialog)
    client = client_for(org.team)
    response = client.post(remove_address(tom), follow=True)

    assert "Du bist nicht mehr im DPV-Veranstaltungsteam." in _visible_text(_tree(response))
    assert not Role.objects.filter(user=org.team).exists()
    assert RoleChange.objects.filter(person_id=org.team.pk, action="removed", actor_id=org.team.pk).exists()
    assert "Organisation" not in nav_labels(_tree(client.get("/")))
    assert client.get(ADDRESS).status_code == 403


@pytest.mark.rechtematrix("EH-04", "EH-27")
def test_m8_ohne_bundesleitung_sieht_tom_den_satz_dazu(org):
    unit(U.ASSOCIATION, "Pfadfinderbund Nordlicht", org.dpv)

    shown = bunds(page_tree(org.team))

    assert shown["Pfadfinderbund Nordlicht"]["notices"] == ["Pfadfinderbund Nordlicht hat keine Bundesleitung."]
    assert shown["Pfadfinderbund Nordlicht"]["leads"] == []


# ---------- MV1 bis MV4: was Mitglieder nicht sehen ----------


@pytest.mark.rechtematrix("RO-04", "EH-02")
def test_mv1_finn_oeffnet_die_woelfe_und_die_zugvoegel_nicht(org):
    shown = nodes(page_tree(org.falke))

    for name, where in (("Meute Wölfe", org.woelfe), ("Zugvögel", org.zugvoegel), ("Sippe Adler", org.adler)):
        assert shown[name]["href"] is None and shown[name]["leads"] == "", name
        assert_like_missing(org.falke, unit_address(where))
    root = page_tree(org.falke, unit_address(org.walhall))
    assert children_on_page(root) == {"Meute Wölfe": None, "Sippe Falken": unit_address(org.falken)}
    assert "Wim" not in _text(unit_page(root))


@pytest.mark.rechtematrix("EH-03", "RO-04")
def test_mv2_finn_sieht_mosaik_nirgends(org):
    for address in (ADDRESS, unit_address(org.walhall), unit_address(org.falken)):
        content = client_for(org.falke).get(address).content.decode()
        for hidden in ("Mosaik", "Küste", "Nord", "Leuchtturm", "Möwen", "Mona"):
            assert hidden not in content, (address, hidden)
    for where in (org.mosaik, org.kueste, org.nord, org.leuchtturm, org.moewen, org.dpv):
        assert_like_missing(org.falke, unit_address(where))


@pytest.mark.rechtematrix("EH-28", "RO-14")
def test_mv3_aenderungen_an_den_falken_zeigen_fuer_finn_nicht_gefunden(org):
    roles_before = set(Role.objects.values_list("user__username", "kind", "unit__name"))
    units_before = set(Unit.objects.values_list("name", "parent__name"))
    fiete = role_of(org.falken_leitung, R.GROUP_LEAD)
    falken = unit_address(org.falken)
    form = {"person": org.falke.key, "suche": "Finn", "name": "Gekapert", "unit": org.walhall.key,
            "verwaltet": "ja", "vorname": "Gekapert", "nachname": "Probe"}

    for suffix in ("benennen/", "benennen/suchen/", "benennen/vorschlaege/?q=Fie", "aufnehmen/", "aufnehmen/suchen/",
                   "person-aufnehmen/", "anlegen/", "bearbeiten/", f"entfernen/{fiete.key}/",
                   f"austragen/{org.falke.key}/", f"verschieben/{org.falke.key}/", "verwaltete-person/anlegen/"):
        address = falken + suffix
        for headers in ({}, {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest", "HTTP_ACCEPT": "application/json"}):
            for method in ("get", "post"):
                shown = answer(getattr(client_for(org.falke), method)(address, form, **headers))
                missing = answer(getattr(client_for(org.falke), method)(with_missing_keys(address), form, **headers))
                assert shown == missing, (address, method)
                assert shown[0] == 404, (address, method)
    shown = answer(client_for(org.falke).post(falken, form))
    assert shown[0] == 404
    assert set(Role.objects.values_list("user__username", "kind", "unit__name")) == roles_before
    assert set(Unit.objects.values_list("name", "parent__name")) == units_before


@pytest.mark.rechtematrix("RO-22")
def test_mv4_finn_sieht_die_gesperrte_leitung_nicht(org):
    lock(org.falken_leitung)

    root = page_tree(org.falke, unit_address(org.falken))
    assert leads_on_page(root) == []
    assert "gesperrt" not in _visible_text(unit_page(root))
    assert "Funke" not in _text(outline_of(root)) and "Fiete" not in _text(outline_of(root))
    assert "Funke" not in _text(unit_page(page_tree(org.falke, unit_address(org.walhall))))


# ---------- MV5 bis MV8: was das Team und Konten ohne Zuordnung nicht sehen ----------


@pytest.mark.rechtematrix("RO-18", "RO-22", "PK-07", "EH-04")
def test_mv5_tom_sieht_keine_mails_keine_gesperrten_und_nur_den_eigenen_knopf(org):
    viktor = test_organisation.lead("viktor.verband", R.FEDERATION_LEAD, org.dpv)
    tina = test_organisation.lead("tina.team", R.EVENT_TEAM, org.dpv)
    lock(viktor)
    lock(org.mosaik_leitung)
    response = client_for(org.team).get(ADDRESS)
    content = response.content.decode()
    root = _tree(response)

    assert "@example.org" not in content
    assert "gesperrt" not in _visible_text(root)
    assert "Viktor" not in content and "Mona" not in content
    assert buttons_on(root) == ["Rolle abgeben: Tom Team"]
    assert bunds(root)["DPBM Mosaik"]["notices"] == ["DPBM Mosaik hat keine Bundesleitung."]

    before = set(Role.objects.values_list("user__username", "kind", "unit__name"))
    for address in (f"/organisation/verband/{org.dpv.key}/team/benennen/",
                    f"/organisation/verband/{org.dpv.key}/team/benennen/suchen/",
                    f"/organisation/verband/{org.dpv.key}/verbandsleitung/benennen/",
                    f"/organisation/verband/bund/{org.boreas.key}/benennen/",
                    remove_address(role_of(org.verbandsleitung, R.FEDERATION_LEAD)),
                    remove_address(role_of(org.bundesleitung, R.ASSOCIATION_LEAD)),
                    remove_address(role_of(viktor, R.FEDERATION_LEAD)),
                    remove_address(role_of(tina, R.EVENT_TEAM))):
        assert_like_missing(org.team, address)
        assert client_for(org.team).post(address, {"person": org.ohne.key}).status_code == 404
    assert set(Role.objects.values_list("user__username", "kind", "unit__name")) == before


@pytest.mark.rechtematrix("EH-05", "RO-07")
def test_mv6_tom_oeffnet_keinen_bund_und_sieht_nichts_darunter(org):
    response = client_for(org.team).get(ADDRESS)
    content = response.content.decode()

    assert all(entry["href"] is None for entry in bunds(_tree(response)).values())
    for hidden in ("Walhall", "Zugvögel", "Falken", "Küste", "Nord", "Leuchtturm", "Möwen", "Wanda", "Fiete",
                   "Kai", "Lars", "Mia", "Gliederung"):
        assert hidden not in content, hidden
    for where in (org.boreas, org.walhall, org.falken, org.mosaik, org.kueste):
        assert_like_missing(org.team, unit_address(where))


@pytest.mark.rechtematrix("RO-20")
def test_mv7_auf_mein_profil_gibt_es_fuer_tom_kein_rolle_abgeben_mehr(org):
    profile = page_tree(org.team, "/profil/")

    assert not [e for e in _by_tag(profile, "a") if "Rolle abgeben" in _visible_text(e)]
    assert _all(profile, lambda e: "a-kachel-knopf" in _classes(e)) == []
    for method in ("get", "post"):
        assert getattr(client_for(org.team), method)("/profil/team-abgeben/").status_code == 404
    assert role_of(org.team, R.EVENT_TEAM)


@pytest.mark.rechtematrix("EH-09", "EH-07", "RO-08")
def test_mv8_otto_sieht_weiter_keinen_menuepunkt(org):
    assert "Organisation" not in nav_labels(page_tree(org.ohne, "/"))
    for method in ("get", "post"):
        response = getattr(client_for(org.ohne), method)(ADDRESS)
        assert response.status_code == 403
        assert NO_ACCESS_TEXT in response.content.decode()
    assert_like_missing(org.ohne, unit_address(org.boreas))


# ---------- MG1 bis MG5: Grenzfälle ----------


@pytest.mark.rechtematrix("EH-09", "EH-08")
def test_mg1_nach_dem_austritt_fehlt_der_menuepunkt_beim_naechsten_klick(org):
    client = client_for(org.falke)
    assert client.get(ADDRESS).status_code == 200

    remove(org.falke, R.MEMBER, org.falken)

    assert "Organisation" not in nav_labels(_tree(client.get("/")))
    assert client.get(ADDRESS).status_code == 403
    assert_like_missing(org.falke, unit_address(org.falken))


@pytest.mark.rechtematrix("EH-08", "RO-03")
def test_mg2_als_gruppenleitung_sieht_finn_alles_wie_eine_leitung(org):
    client = client_for(org.falke)
    assert header(_tree(client.get(unit_address(org.falken))))["mark"] == "nur lesen"

    give(org.falke, R.GROUP_LEAD, org.falken)

    root = _tree(client.get(unit_address(org.falken)))
    assert header(root)["mark"] == ""
    assert section(root, "h-personen") is not None
    assert any(entry["mail"] == "fiete.falke@example.org" for entry in leads_on_page(root))


@pytest.mark.rechtematrix("EH-08", "EH-28", "RO-02")
def test_mg3_tom_als_mitglied_der_falken_oeffnet_boreas_von_verband_aus(org):
    give(org.team, R.MEMBER, org.falken)

    root = page_tree(org.team)
    assert _visible_text(_one(_by_tag(root, "h1"))) == "Verband"
    shown = bunds(root)
    assert shown["Pfadfinderbund Boreas"]["href"] == unit_address(org.boreas)
    assert shown["DPBM Mosaik"]["href"] is None

    root = page_tree(org.team, unit_address(org.boreas))
    assert header(root)["mark"] == "nur lesen"
    assert header(root)["path"][0] == ("DPV", ADDRESS)
    assert set(nodes(root)) == set(BOREAS)
    assert nodes(root)["Sippe Falken"]["href"] == unit_address(org.falken)
    assert nodes(root)["Meute Wölfe"]["href"] is None


@pytest.mark.rechtematrix("RO-02", "RO-04", "EH-02")
def test_mg4_moritz_sieht_mia_lars_kai_und_mona_aber_nord_nur_mit_namen(org):
    expected = {org.moewen: ["Muschel"], org.leuchtturm: ["Laterne"], org.kueste: ["Kompass"], org.mosaik: ["Möwe"]}
    for where, names in expected.items():
        root = page_tree(org.moewe, unit_address(where))
        assert header(root)["mark"] == "nur lesen", where.name
        assert [entry["name"] for entry in leads_on_page(root)] == names, where.name

    shown = nodes(page_tree(org.moewe))
    assert shown["Nord"]["href"] is None and shown["Nord"]["leads"] == ""
    assert_like_missing(org.moewe, unit_address(org.nord))
    assert "Pfadfinderbund Boreas" not in shown


def test_mg5_die_gliederung_eines_mitglieds_braucht_bei_grossem_bund_nicht_mehr_abfragen(org):
    """CONTRIBUTING.md, Abschnitt 5: bei 1 und bei 10 Gruppen gleich viele Abfragen, mit und ohne Leitung."""
    from tests.query_limit import assert_queries_do_not_grow

    for round_, address in enumerate((ADDRESS, unit_address(org.walhall))):

        def add(number: int, round_=round_) -> None:
            group = unit(U.GROUP, f"Gruppe {round_}-{number}", org.walhall)
            if number % 2:
                test_organisation.lead(f"gl{round_}{number}.walhall", R.GROUP_LEAD, group)

        assert_queries_do_not_grow(add, lambda address=address: client_for(org.falke).get(address))


def test_mg5_die_seite_verband_des_teams_braucht_bei_vielen_buenden_nicht_mehr_abfragen(org):
    from tests.query_limit import assert_queries_do_not_grow

    def add(number: int) -> None:
        bund = unit(U.ASSOCIATION, f"Bund {number}", org.dpv)
        if number % 2:
            test_organisation.lead(f"bl{number}.bund", R.ASSOCIATION_LEAD, bund)

    assert_queries_do_not_grow(add, lambda: client_for(org.team).get(ADDRESS))


# ---------- U1, U2: was bleibt ----------


@pytest.mark.rechtematrix("EH-01", "RO-03")
def test_u1_wanda_sieht_alles_wie_bisher_neu_nur_die_marke(org):
    kraniche = unit(U.GROUP, "Sippe Kraniche", org.walhall)

    root = page_tree(org.walhall_leitung)
    shown = nodes(root)
    assert shown["Sippe Kraniche"]["mark"] == "Du springst ein"
    assert shown["Sippe Kraniche"]["status"] == WITHOUT_LEAD
    assert shown["Sippe Falken"]["leads"] == "Gruppenleitung: Funke"
    walhall = page_tree(org.walhall_leitung, unit_address(org.walhall))
    assert [entry["mail"] for entry in leads_on_page(walhall)] == ["wanda.walhall@example.org", "willi.walhall@example.org"]
    assert nodes(page_tree(org.walhall_leitung, unit_address(kraniche)))["Sippe Kraniche"]["status"] == WITHOUT_LEAD


@pytest.mark.rechtematrix("RO-05", "RO-21", "RO-15")
def test_u2_vera_sieht_verband_wie_bisher_mit_gesperrten_und_knoepfen(org):
    lock(org.bundesleitung)

    root = page_tree(org.verbandsleitung)
    shown = bunds(root)

    assert any("Brummbär" in entry and "gesperrt" in entry for entry in shown["Pfadfinderbund Boreas"]["leads"])
    found = buttons_on(root)
    assert "Rolle abgeben: Vera Verband" in found and "Entfernen: Tom Team" in found
    assert "Entfernen: Brummbär" in found
    # Seit #431 (S1) benennt Vera Bundesleitungen über den Stift des Bundes, ohne eigenen Knopf je Bund.
    assert [text for text in found if "benennen" in text] == ["Verbandsleitung benennen", "Teammitglied benennen"]
