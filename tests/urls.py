"""Adressen nur für die Tests des Fehlerprotokolls (#6), für „nicht gefunden“ (#64), für die Suche nach Nummern (#156) und für die Schutztests mit vorhandenen Einträgen (#326). Im Tool selbst gibt es sie nicht.

Übernimmt Adressen und Fehlerseite aus config/urls.py. Fehlt dort die Fehlerseite,
schlägt schon der Import fehl, und die Tests werden rot.
"""

from allauth.socialaccount.models import SocialAccount
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import path
from django.views.decorators.csrf import csrf_exempt

from access.keys import new_key
from config.urls import handler500
from config.urls import urlpatterns as tool_urlpatterns
from roles.models import RoleChange
from units.models import Unit

__all__ = ["handler500", "kinds_with_key", "urlpatterns"]


@csrf_exempt
@login_not_required
def fail_with_personal_data(request: HttpRequest, number: int) -> HttpResponse:
    """Löst absichtlich einen Fehler aus, dessen Meldungstext Formular-, Sitzungs- und Kontodaten enthält.

    So steht im Meldungstext alles, was nie ins Log darf. Ein Log, das den Meldungstext
    übernimmt, fällt damit sofort auf. Ohne Login erreichbar, weil ein Test den Fehler auch
    ohne angemeldetes Konto auslöst; sonst leitete die Login-Pflicht (#5) vorher zum Login weiter.
    """
    raise ValueError(
        f"Testfehler mit {request.POST.get('allergie')} {request.session.get('notiz')} "
        f"Konto {request.user.pk} {request.user.get_username()} Nummer {number}"
    )


@login_not_required
def fail_with_database(request: HttpRequest) -> HttpResponse:
    """Fragt die Datenbank ab; ist sie nicht erreichbar, entsteht ein Fehler.

    Ohne Login erreichbar, weil der Test den Fehler ohne angemeldetes Konto auslöst; sonst
    leitete die Login-Pflicht (#5) zum Login weiter, bevor der Fehler entsteht.
    """
    get_user_model().objects.count()
    return HttpResponse("nicht erreicht")


def not_found(request: HttpRequest, number: int) -> HttpResponse:
    """Die Adresse gibt es, den Eintrag mit dieser Nummer nicht."""
    raise Http404


def forbidden(request: HttpRequest, number: int) -> HttpResponse:
    """Die Adresse gibt es, aber der Zugriff ist verboten."""
    raise PermissionDenied


# Seiten, wie sie ab #65, #93 und #117 kommen: Einträge nur über die zentrale Rechteprüfung (#64).


def show_person(request: HttpRequest, key: str) -> HttpResponse:
    """Zeigt eine Person, die die angemeldete Person sehen darf; auch per Formular."""
    return HttpResponse(request.rights.person(key).get_full_name())


def remove_member(request: HttpRequest, key: str) -> HttpResponse:
    """Eine Aktion an einer sichtbaren Person, die nur die Leitung ihrer Einheit darf (PK-21, PK-22)."""
    rights = request.rights
    person = rights.entry(rights.persons(), key, allowed=rights.leads_unit_of)
    return HttpResponse(f"entfernt: {person.get_full_name()}")


def lead_unit(request: HttpRequest, key: str) -> HttpResponse:
    """Eine Aktion an einer Einheit, die nur ihre Leitung darf, selbst oder einspringend (EH-18, EH-19)."""
    rights = request.rights
    found = rights.entry(Unit.objects.all(), key, allowed=rights.leads_unit)
    return HttpResponse(f"geleitet: {found.name}")


def forbidden_entry(request: HttpRequest, key: str) -> HttpResponse:
    """Eine Seite mit Kennung, die fälschlich „kein Zugriff“ meldet statt „nicht gefunden“."""
    raise PermissionDenied


def lead_unit_from_parameter(request: HttpRequest) -> HttpResponse:
    """Wählt eine Einheit über einen angehängten Parameter oder ein Formularfeld `einheit`, z. B. aus einer Auswahlliste (#156)."""
    rights = request.rights
    key = request.POST.get("einheit") if request.method == "POST" else request.GET.get("einheit")
    found = rights.entry(Unit.objects.all(), key, allowed=rights.leads_unit)
    return HttpResponse(f"geleitet: {found.name}")


# Seiten, die eine interne Nummer zeigen, und eine, die es nicht tut: Gegenproben für die Suche
# nach Nummern (#156). Sie zeigen die Nummer der Sippe Falken.


def _falken() -> Unit:
    return Unit.objects.get(name="Sippe Falken")


def number_in_link(request: HttpRequest) -> HttpResponse:
    return HttpResponse(f'<a href="/einheit/?einheit={_falken().pk}">Sippe Falken</a>')


def number_in_hidden_field(request: HttpRequest) -> HttpResponse:
    return HttpResponse(f'<form method="post"><input type="hidden" name="einheit" value="{_falken().pk}"></form>')


def number_in_hx_vals(request: HttpRequest) -> HttpResponse:
    return HttpResponse(f"<button hx-post=\"/einheit/\" hx-vals='{{\"einheit\": {_falken().pk}}}'>Wählen</button>")


def number_in_redirect(request: HttpRequest) -> HttpResponse:
    return HttpResponseRedirect(f"/einheit/?einheit={_falken().pk}")


def number_in_cookie(request: HttpRequest) -> HttpResponse:
    response = HttpResponse("Sippe Falken")
    response.set_cookie("einheit", str(_falken().pk))
    return response


def number_of_person(request: HttpRequest, key: str) -> HttpResponse:
    """Eine Seite mit Kennung, die die Nummer der gezeigten Person verrät."""
    return HttpResponse(f'<a href="/person/?id={request.rights.person(key).pk}">Person</a>')


def without_number(request: HttpRequest) -> HttpResponse:
    """Kennung, Jahreszahl und andere Zahlen, aber keine interne Nummer."""
    falken = _falken()
    return HttpResponse(
        f'<a href="/test/einheit/{falken.key}/">{falken.name}</a> Sommerlager 2026, 12 Plätze, 1. Juli'
        f'<input type="hidden" name="einheit" value="{falken.key}">'
    )


# Seiten, die nur bei einem vorhandenen Eintrag etwas Verbotenes tun: Gegenproben zu den Schutztests mit
# Kennungen vorhandener Einträge (#326, S5; #476).


def kinds_with_key() -> list:
    """Jede Art von Eintrag mit zufälliger Kennung (`access.keys.key_field()`), etwa Konto, Organisation, Rolle."""
    return [
        model for model in apps.get_models()
        if any(field.name == "key" and field.default is new_key for field in model._meta.concrete_fields)
    ]


def _require_entry(key: str) -> None:
    """„Nicht gefunden“, wenn es keinen Eintrag mit dieser Kennung gibt, gleich welcher Art."""
    if not any(model.objects.filter(key=key).exists() for model in kinds_with_key()):
        raise Http404


def account_for_existing_entry(request: HttpRequest, key: str) -> HttpResponse:
    """Legt ein Konto an, aber nur, wenn es einen Eintrag mit dieser Kennung gibt, gleich welcher Art (EP-09).

    Die Antwort ist immer „nicht gefunden“, genau wie bei einer erfundenen Kennung; wer nur die Antworten
    vergleicht, sieht nichts. Auffallen muss das neue Konto in der Datenbank.
    """
    _require_entry(key)
    get_user_model().objects.get_or_create(username=f"gekapert-{key}")
    raise Http404


def log_for_one_person(request: HttpRequest, key: str) -> HttpResponse:
    """Zeigt die Namen aus dem Protokoll der Rollenänderungen, aber nur Max und nur beim Lesen (PR-01, #476).

    Alle anderen und jedes Formular bekommen „nicht gefunden“. So fällt auch ein Schutztest auf, der je Adresse
    nur die letzte Antwort durchsucht.
    """
    _require_entry(key)
    if request.method != "GET" or request.user.get_username() != "max.testmann":
        raise Http404
    return HttpResponse(", ".join(RoleChange.objects.values_list("person_name", flat=True)))


def login_data_in_cookie(request: HttpRequest, key: str) -> HttpResponse:
    """Zeigt nichts, legt aber etwas aus den Daten des Logins in einem Cookie ab (TD-01, #476); gibt es keine solchen Daten, „nicht gefunden“."""
    _require_entry(key)
    account = get_object_or_404(SocialAccount)
    response = HttpResponse()
    response.set_cookie("login", account.uid)
    return response


def lead_section(request: HttpRequest) -> HttpResponse:
    """Ein ganzer Bereich ohne Kennung, nur für Leitungen; im Tool kommt so „Organisation“ (#93)."""
    request.rights.require_section(bool(request.rights.area))
    return HttpResponse("Bereich für Leitungen")


urlpatterns = [
    *tool_urlpatterns,
    path("test/<int:number>/", fail_with_personal_data),
    path("test/datenbank/", fail_with_database),
    path("test/<int:number>/nicht-da/", not_found),
    path("test/<int:number>/verboten/", forbidden),
    path("test/person/<key:key>/", show_person),
    path("test/person/<key:key>/entfernen/", remove_member),
    path("test/person/<key:key>/kein-zugriff/", forbidden_entry),
    path("test/einheit/<key:key>/", lead_unit),
    path("test/einheit/", lead_unit_from_parameter),
    path("test/leitungen/", lead_section),
    path("test/nummer/link/", number_in_link, name="number_in_link"),
    path("test/nummer/verstecktes-feld/", number_in_hidden_field, name="number_in_hidden_field"),
    path("test/nummer/hx-vals/", number_in_hx_vals, name="number_in_hx_vals"),
    path("test/nummer/weiterleitung/", number_in_redirect, name="number_in_redirect"),
    path("test/nummer/cookie/", number_in_cookie, name="number_in_cookie"),
    path("test/nummer/keine/", without_number, name="without_number"),
    path("test/nummer/<key:key>/", number_of_person, name="number_of_person"),
    path("test/vorhanden/<key:key>/", account_for_existing_entry, name="account_for_existing_entry"),
    path("test/protokoll/<key:key>/", log_for_one_person, name="log_for_one_person"),
    path("test/login-daten/<key:key>/", login_data_in_cookie, name="login_data_in_cookie"),
]
