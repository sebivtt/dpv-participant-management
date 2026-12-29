"""Eine Meldung nach einer Handlung gehört zur Sitzung, in der sie entstand (#448).

Die Kennungen M1 bis M4, U1 und U2 verweisen auf die Szenarien vom 03.12.2026
(https://github.com/sebivtt/dpv-participant-management/issues/448#issuecomment-7376674060). Alma ist Admin und
Gruppenleitung der Sippe Adler, Ole Probe dort verwaltete Person. Keycloak ist nachgestellt
(tests/keycloak_fake.py); „die Seite danach lädt nicht mehr“ heißt hier: Der Test ruft sie nicht auf.
Alle Namen sind erfunden.
"""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.utils import timezone

from accounts.session import LOGIN_TIME_SESSION_KEY
from persons.models import ManagedPerson
from roles.models import Role
from tests.keycloak_fake import ERIKA, RETURN, keycloak_parameters, login, start_login
from tests.test_benennen import short_notices
from tests.test_gestaltung import _tree
from tests.test_kreise import CREATE, open_create
from tests.test_meldungen import notices, visible
from tests.test_organisation import unit_address
from tests.test_rollen import build_org, give
from tests.test_verwaltete_personen import managed
from tests.test_verwaltete_personen_verschieben import delete_address

R = Role.Kind
pytestmark = pytest.mark.django_db

DELETED = "Ole Probe wurde gelöscht."
HINT_EXPIRED = "Deine Sitzung ist abgelaufen. Bitte melde dich neu an."
HINT_LOGGED_OUT = "Du bist abgemeldet."
HINT_CANCELLED = "Die Anmeldung wurde abgebrochen. Du kannst es noch einmal versuchen."
HINT_UNREACHABLE = "Die Anmeldung ist gerade nicht möglich. Versuche es später noch einmal."


@pytest.fixture
def adler(client, keycloak):
    """Alma ist über Keycloak angemeldet, mit ihren Rollen; Ole Probe gehört zur Sippe Adler."""
    keycloak.person = {**ERIKA, "preferred_username": "alma.admin", "email": "alma.admin@example.org",
                       "given_name": "Alma", "family_name": "Admin"}
    org = build_org()
    login(client)
    alma = get_user_model().objects.get(username="alma.admin")
    give(alma, R.ADMIN)
    give(alma, R.GROUP_LEAD, org.adler)
    managed("Ole", "Probe", org.adler, born=date(2016, 2, 29))
    return org.adler


def _delete_ole(client, adler) -> str:
    """Alma löscht Ole endgültig; gibt die Adresse der Seite danach zurück, ohne sie aufzurufen."""
    response = client.post(delete_address(adler, ManagedPerson.objects.get()))
    assert response.status_code == 302
    assert not ManagedPerson.objects.exists()
    return response.url


def _login_page_notices(client) -> list[str]:
    """Alle Meldungen auf der Login-Seite, ohne das vorgelesene Wort davor."""
    response = client.get("/anmelden/")
    assert response.status_code == 200
    return [visible(notice) for notice in notices(_tree(response))]


def _idle_too_long(client) -> None:
    Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))


def _logged_in_too_long(client) -> None:
    session = client.session
    session[LOGIN_TIME_SESSION_KEY] = (timezone.now() - timedelta(hours=13)).timestamp()
    session.save()


# M1, auf beiden Wegen, auf denen eine Sitzung abläuft: 2 Stunden ohne Klick und 12 Stunden nach dem Login (#8).
@pytest.mark.parametrize("expire", [_idle_too_long, _logged_in_too_long])
def test_m1_nach_ablauf_der_sitzung_zeigt_die_login_seite_keine_alte_meldung(client, adler, expire):
    _delete_ole(client, adler)
    expire(client)

    assert client.get("/").status_code == 302
    assert _login_page_notices(client) == [HINT_EXPIRED]


def test_m2_nach_dem_abmelden_zeigt_die_login_seite_nur_abgemeldet(client, adler):
    _delete_ole(client, adler)

    client.post("/abmelden/")

    assert _login_page_notices(client) == [HINT_LOGGED_OUT]


def test_m3_nach_abmelden_und_neuem_login_erscheint_die_alte_meldung_nicht(client, adler):
    after = _delete_ole(client, adler)
    client.post("/abmelden/")

    # Ohne die Login-Seite dazwischen: Sie zeigte die Meldung sonst schon und räumte sie dabei weg.
    login(client)

    for address in ("/", after):
        page = client.get(address)
        assert page.status_code == 200
        assert DELETED not in page.content.decode(), address


def test_m4_im_normalfall_steht_die_meldung_genau_einmal_auf_der_naechsten_seite(client, adler):
    after = _delete_ole(client, adler)
    assert after.startswith(unit_address(adler))

    assert short_notices(client.get(after)) == [DELETED]
    assert short_notices(client.get(after)) == []


@pytest.mark.parametrize("hint", [HINT_CANCELLED, HINT_UNREACHABLE])
def test_u1_meldungen_beim_login_stehen_wie_bisher_einmal_auf_der_login_seite(client, keycloak, hint):
    if hint == HINT_UNREACHABLE:
        keycloak.unreachable = True
        response = start_login(client)
    else:
        state = keycloak_parameters(start_login(client))["state"]
        response = client.get(RETURN, {"error": "access_denied", "state": state})
    assert response.status_code == 302 and response.url == "/anmelden/"

    assert _login_page_notices(client) == [hint]
    assert _login_page_notices(client) == []


# U2: Den Normalfall je Handlung prüfen die Tests der Seiten. Hier der Doppelklick auf die beiden Handlungen, die
# auch beim zweiten Abschicken gelingen: Die Meldung der ersten Anfrage wartet jetzt immer in der Sitzung, auch wenn
# der Browser deren Antwort verwirft. Ohne Schutz stünde sie auf der nächsten Seite zweimal.
def test_u2_doppelklick_auf_fahrtenname_speichern_zeigt_die_meldung_einmal(client, adler):
    for _click in range(2):
        response = client.post("/profil/fahrtenname/", {"scout_name": "Kiwi"})

    assert short_notices(client.get(response.url)) == ["Dein Fahrtenname ist gespeichert."]


def test_u2_doppelklick_auf_kreis_anlegen_zeigt_die_meldung_einmal(client, adler):
    alma = get_user_model().objects.get(username="alma.admin")
    _found, creation_key = open_create(alma, client=client)
    for _click in range(2):
        response = client.post(CREATE, {"name": "Planungsteam", "description": "", "creation_key": creation_key})

    shown = short_notices(client.get(response.url))
    assert len(shown) == 1 and "Planungsteam" in shown[0], shown
