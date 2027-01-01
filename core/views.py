"""Seiten der App „core“."""

import logging
from datetime import date, datetime, time
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.db import DatabaseError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import dateformat, timezone
from django.utils.csp import CSP
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import cache_control, never_cache

from access.addresses import checks_rights, without_personal_data
from access.keys import is_key, new_key
from access.rights import (
    SUGGESTION_MIN,
    SUPPORT_REASONS,
    WILDCARDS,
    AudienceOptions,
    AudienceOutcome,
    Rights,
    alphabetical,
    audience_parts_from,
    audience_token,
    listed,
    unit_label,
)
from accounts import texts as account_texts
from accounts.forms import ScoutNameForm
from accounts.keycloak_abgleich import trimmed
from circles import texts as circle_texts
from core import address_search, address_texts, sections
from core.countries import COUNTRIES
from core.forms import (
    PLACE_PARTS,
    AccountSearchForm,
    AddressForm,
    AudienceSearchForm,
    CircleForm,
    DeadlinesForm,
    EventForm,
    FederationSearchForm,
    InvitationForm,
    ManagedPersonAddForm,
    ManagedPersonForm,
    PatternForm,
    UnitNameForm,
    address_initial,
    place_from_token,
    place_token,
)
from core.models import GERMANY, STATES
from core.notices import saved_once
from core.sections import to_section
from events import invitation
from events import texts as event_texts
from events.models import EDITABLE_FIELDS as EVENT_FIELDS
from events.models import AUDIENCE_ROLES, AudiencePart, Event, day_begins
from events.models import name_of
from persons import texts as person_texts
from persons.models import EDITABLE_FIELDS
from roles import texts as role_texts
from roles.models import Role
from units.models import Unit
from units import texts
from units.organisation import (
    FEDERATION_SLUGS,
    SLUG_OF,
    WITHOUT_LEAD_KIND,
    Federation,
    Hit,
    Lead,
    Mark,
    Node,
    Organisation,
    Page,
    add_person_back,
    admission,
    back_to_choice,
    choice_dialog,
    create_association_dialog,
    create_dialog,
    delete_dialog,
    edit_association_dialog,
    edit_dialog,
    exit_dialog,
    expulsion_dialog,
    move_dialog,
    federation_done,
    federation_section,
    hits,
    edit_anchor,
    managed_dialog,
    may_add_person,
    rings_question,
    support_dialog,
)

logger = logging.getLogger(__name__)


def _name_incomplete(user) -> bool:
    """Fehlt im DPV-Konto der Vor- oder Nachname? Dann steht ein Hinweis zum Ergänzen da (#5).

    Startseite und „Mein Profil“ fragen beide hier, damit sie dieselbe Regel haben (#96).
    Ein Name nur aus Leerzeichen ist hier schon leer: Der Login entfernt Leerzeichen am Rand (#77).
    """
    return not (user.first_name and user.last_name)


def _notices(request: HttpRequest) -> dict:
    """Die beiden Warnungen, die Startseite und „Mein Profil“ gleich zeigen: Name fehlt (#5), keiner Organisation zugeordnet (#9)."""
    return {"name_incomplete": _name_incomplete(request.user), "unassigned": not request.rights.has_roles()}


# Zeigt nur die angemeldete Person selbst (BER-01, Grund 1), nie eine andere.
@checks_rights("EP-01", "EP-02", "KR-04")
def start(request: HttpRequest) -> HttpResponse:
    """Startseite nach dem Login: Begrüßung mit dem Vornamen aus Keycloak (#5, ORG-03).

    Nur mit Login erreichbar und zeigt nur die Daten der angemeldeten Person selbst. Fehlt
    in Keycloak der Vor- oder Nachname, steht dort ein Hinweis, ihn im DPV-Konto zu ergänzen;
    ohne Mitgliedschaft und ohne Rolle der Hinweis, dass die Person noch keiner Organisation
    zugeordnet ist (#9). Name und Mail stehen seit #96 auf „Mein Profil“, nicht mehr hier. Seit #381 steht je offene
    Einladung in einen Kreis ein Hinweis mit Link zur Seite „Kreise“; das ist die Benachrichtigung nach GRP-02, eine
    Mail gibt es dazu nicht (#141 F1, F14). Ohne Zuordnung gibt es keinen (KR-02).
    """
    circle_hints = [{"text": circle_texts.START_TEXT % {"name": entry["by"], "circle": entry["circle_name"]}}
                    for entry in request.rights.own_invitations()]
    return render(request, "core/start.html", {**_notices(request), "circle_hints": circle_hints,
                                                "circle_hint_title": circle_texts.START_TITLE,
                                                "circle_hint_link": circle_texts.START_LINK,
                                                "circles_href": reverse("circles")})


# Die Adresse hat keine Kennung: Die Seite zeigt immer die angemeldete Person und liest nichts
# aus der Anfrage, auch keine angehängten Parameter oder Formularfelder (EP-02).
@checks_rights("EP-01", "EP-02", "EP-05")
def profile(request: HttpRequest) -> HttpResponse:
    """„Mein Profil“ (#96, PER-01, ORG-05): Angaben, Mitgliedschaft und Rollen.

    Grundregel (Sebastian, 22.10.2026): Die Seite zeigt alles, was das Tool über die Person
    speichert; neue Angaben kommen hier dazu. Ändern lässt sich nur der Fahrtenname (#111, W1);
    Name und Mail kommen bei jedem Login aus dem DPV-Konto (EP-05). Rollen und Einheiten liest
    die Seite bei jedem Aufruf frisch über die zentrale Rechteprüfung. Die Mitgliedschaft steht
    in einer eigenen Fläche, die übrigen Rollen als Kacheln darunter (#161).
    """
    return _profile_page(request, ScoutNameForm(initial={"scout_name": request.user.scout_name}))


# Ändert nur das Konto der Anmeldung: Die Adresse hat keine Kennung, und das Formular nimmt nur
# den Fahrtennamen an; Kennungen im Formular oder in der Adresse bleiben unbeachtet (EP-04).
@checks_rights("EP-03", "EP-04")
def profile_scout_name(request: HttpRequest) -> HttpResponse:
    """Speichert den eigenen Fahrtennamen von „Mein Profil“ (#111, EP-03).

    Gelingt es, geht es zurück zu „Mein Profil“ mit der Erfolgsmeldung; ein Neuladen schickt
    das Formular dann nicht noch einmal. Ist die Eingabe zu lang, zeigt die Seite den Fehler am
    Feld und behält die Eingabe. Scheitert das Speichern technisch, zeigt sie die
    Fehlermeldung; ins Log kommt eine Zeile ohne den Fahrtennamen und ohne Konto (#6).

    Ohne abgeschicktes Feld geht es ohne Speichern zu „Mein Profil“: Wer beim Speichern
    abgemeldet war, landet nach dem Login mit einem einfachen Aufruf hier, und ein Formular ohne
    das Feld ist kein leeres Feld, das den Fahrtennamen löschen dürfte (unabhängige Prüfung).
    """
    if request.method != "POST" or "scout_name" not in request.POST:
        return redirect("profile")
    form = ScoutNameForm(request.POST)
    if not form.is_valid():
        return _profile_page(request, form)
    value = form.cleaned_data["scout_name"]
    try:
        request.user.set_scout_name(value)
    except DatabaseError as error:
        logger.error("Fahrtenname nicht gespeichert: %s", type(error).__name__)
        return _profile_page(request, form, save_failed=True)
    text = account_texts.SCOUT_NAME_SAVED if value else account_texts.SCOUT_NAME_DELETED
    saved_once(request, text, extra_tags=SCOUT_NAME_TAG)
    return redirect("profile")


# Kennzeichen der Meldung nach dem Speichern; daran erkennt „Mein Profil“, dass das Feld den Fokus bekommt.
SCOUT_NAME_TAG = "fahrtenname"


def _scout_name_just_saved(request: HttpRequest) -> bool:
    """Kommt „Mein Profil“ gerade vom Speichern des Fahrtennamens? Dann bekommt das Feld den Fokus (#180, Szenario 9).

    Die Meldungen gelten dabei schon als gelesen; die Seite zeigt sie trotzdem, weil sie in
    derselben Anfrage dieselben bleiben, und beim nächsten Aufruf fehlen Meldung und Fokus.
    """
    return any(SCOUT_NAME_TAG in (message.extra_tags or "").split() for message in messages.get_messages(request))


# Ändert nur die eigene Mitgliedschaft: Die Adresse hat keine Kennung einer Person, und die
# Mitgliedschaft kommt nie aus dem Formular; nur die Ebene der eigenen Kette (EP-07, PG6).
@checks_rights("EP-06", "EP-07")
def profile_leave(request: HttpRequest) -> HttpResponse:
    """„Austreten“ auf „Mein Profil“: Dialog mit den Ebenen der eigenen Kette zeigen und austreten (EP-06).

    Lesend zeigt die Adresse „Mein Profil“ mit offenem Dialog; das Formular tritt aus und führt zurück
    zu „Mein Profil“ mit der kurzen Meldung. Ohne Mitgliedschaft ist die Adresse „nicht gefunden“.
    """
    rights = request.rights
    if request.method == "POST":
        messages.success(request, rights.leave_own(request.POST.get("ebene", ""), request.POST.get("von", "")))
        return redirect("profile")
    found = rights.exit_options()
    if request.method not in READING or found is None:
        raise Http404
    removal = exit_dialog(*found, action=request.path)
    return _profile_page(request, ScoutNameForm(initial={"scout_name": request.user.scout_name}), removal=removal)


def _profile_page(request: HttpRequest, form: ScoutNameForm, save_failed: bool = False, removal=None) -> HttpResponse:
    """„Mein Profil“ mit dem Formular für den Fahrtennamen, frisch oder mit der letzten Eingabe."""
    roles = request.rights.own_roles()
    membership = next((role for role in roles if role.kind == Role.Kind.MEMBER), None)
    context = {
        **_notices(request),
        "removal": removal,
        "membership": _tile(membership, label=_("Mitgliedschaft")) if membership else None,
        # Der Knopf „Austreten“ in der Fläche der Mitgliedschaft (#286, EP-06).
        "exit_href": to_section(reverse("profile_leave"), sections.ROLES) if membership else None,
        "exit_label": texts.EXIT_BUTTON,
        "tiles": [_tile(role) for role in roles if role is not membership],
        "scout_name_form": form,
        "scout_name_just_saved": _scout_name_just_saved(request),
        "save_failed": account_texts.SCOUT_NAME_FAILED if save_failed else "",
    }
    return render(request, "core/profil.html", context)


# Seite „Organisation“ (#189, Teil 1 von #93), nur Anzeige. Benennen und Entfernen haben eigene
# Adressen (#190, #191); diese Seiten nehmen deshalb nur lesende Aufrufe an. Jede
# andere Anfrage, etwa ein manipuliertes Formular an die Leseseite, zeigt „nicht gefunden“ und
# ändert nichts (AV5).
READING = ("GET", "HEAD")



# Die Adresse hat keine Kennung: Sie zeigt immer die Gliederung der angemeldeten Person (EH-01)
# oder, für Verbandsleitung und DPV-Veranstaltungsteam, die Seite „Verband“ (#94, #134).
@checks_rights("EH-01", "EH-02", "EH-03", "EH-04", "EH-05", "EH-07", "EH-08", "EH-09", "RO-01", "RO-02", "RO-03", "RO-04",
               "RO-05", "RO-07", "RO-09", "RO-21", "RO-22", "VP-02", "VP-06")
def organisation(request: HttpRequest) -> HttpResponse:
    """„Organisation“: die Gliederung des eigenen Bundes, am PC daneben die Seite der eigenen Organisation.

    Für Leitungen von Gruppe bis Bund, Mitglieder (nur lesend, #134), Verbandsleitung und
    DPV-Veranstaltungsteam (EH-08); alle anderen bekommen „kein Zugriff“ (EH-09). Am Handy steht nur die
    Gliederung; ein Tipp öffnet die Seite der Organisation. Verbandsleitung und Team sehen die Seite
    „Verband“, auch wenn sie zusätzlich Leitung oder Mitglied sind; ihre Bünde öffnen sie von dort
    (Frage 3 vom 28.10.2026; #134 MG3).
    """
    rights = request.rights
    rights.require_section(rights.sees_menu())
    if request.method not in READING:
        raise Http404
    if rights.sees_federation():
        return _federation_page(request)
    shown = Organisation(rights, request.user)
    start = shown.start_unit()
    return render(request, "core/organisation.html", {"outline": shown.outline(current=start),
                                                       "page": shown.page(start) if start else None, "start": True})


# Die Organisation kommt nur aus der Adresse, über ihre Kennung (CONTRIBUTING.md, Abschnitt 4).
@checks_rights("EH-01", "EH-02", "EH-03", "EH-07", "EH-09", "EH-28", "RO-01", "RO-02", "RO-03", "RO-04", "RO-09", "RO-21",
               "RO-22", "VP-02", "VP-03", "VP-06")
def organisation_unit(request: HttpRequest, unit: str) -> HttpResponse:
    """Seite einer Organisation: im eigenen Bereich zum Verwalten, auf der Kette nach oben nur zum Lesen (Frage C).

    Mitglieder ohne Leitungsrolle sehen ihre Kette nach oben ebenso nur lesend (RO-02, #134).

    Jede andere Organisation, auch eine erfundene oder fremde Kennung, ist „nicht gefunden“, genau
    wie eine, die es nicht gibt (RO-04, EH-03, AV1 bis AV6).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.opens_unit)
    if request.method not in READING:
        raise Http404
    shown = Organisation(rights, request.user)
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found),
                                                       "page": shown.page(found), "start": False})


# Leitung benennen (#190, Teil 2 von #93). Der Dialog hat eine eigene Adresse unter der Seite der
# Organisation, damit er auch ohne Skript geht: Der Knopf „… benennen“ führt dorthin, „Suchen“ und
# „Benennen“ schicken Formulare dorthin, und jede Antwort zeigt die Seite mit offenem Dialog. Die
# Organisation kommt immer aus der Adresse, nie aus dem Formular (BV7). Wer dort nicht benennen
# darf, bekommt auf allen drei Adressen „nicht gefunden“, auch per Skript (BV5, BV6, BV8).
APPOINT_ROWS = ("PK-09", "PK-10", "PK-11", "PK-12", "PK-13", "PK-14", "PK-15", "PK-16", "PK-24",
                "RO-10", "RO-11", "RO-12", "RO-13", "RO-14", "RO-17", "EP-08", "VP-14", "VP-15")


def _appointing(request: HttpRequest, unit: str) -> Unit:
    """Die Organisation aus der Adresse, wenn die Person dort Leitungen benennen darf; sonst „nicht gefunden“."""
    rights = request.rights
    return rights.entry(Unit.objects.all(), unit, allowed=rights.may_appoint)


def _appoint_page(request: HttpRequest, found: Unit, form: AccountSearchForm | None = None, hits=None,
                  hits_title="", notice=None) -> HttpResponse:
    """Die Seite der Organisation mit offenem Dialog „… benennen“; `notice` ist (Art, Text) einer Meldung im Dialog."""
    shown = Organisation(request.rights, request.user)
    page = shown.page(found)
    dialog = {
        "title": page.appoint_label,
        "subtitle": texts.APPOINT_FOR % {"unit": found.name},
        "close_href": to_section(reverse("organisation_unit", args=[found.key]), sections.LEADS),
        "form": form or AccountSearchForm(),
        "search_action": to_section(reverse("organisation_search", args=[found.key]), sections.LEADS),
        "suggestions_href": reverse("organisation_suggestions", args=[found.key]),
        "suggestions_failed": texts.SUGGESTIONS_FAILED,
        "help_text": texts.APPOINT_HELP,
        "appoint_action": to_section(reverse("organisation_appoint", args=[found.key]), sections.LEADS),
        "hits": hits or [],
        "hits_title": hits_title,
        "notice": notice,
    }
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found), "page": page,
                                                       "start": False, "dialog": dialog})


@checks_rights(*APPOINT_ROWS)
def organisation_appoint(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „… benennen“ öffnen und eine Person benennen (RO-10, RO-11).

    Lesend zeigt die Adresse den leeren Dialog. Ein Formular mit der Kennung einer Person
    benennt sie; die Rolle gilt sofort, ohne Zustimmung und ohne Nachricht (B2). Danach geht es
    zurück zur Seite der Organisation mit einer kurzen Meldung (B15). Lehnt die Rechteprüfung
    ab, bleibt der Dialog offen und nennt den Grund an der Stelle der Handlung.

    Mit `verwaltet=ja` ist die Kennung die einer verwalteten Person, und eingetragen wird eine angezeigte
    Leitungsrolle ohne Rechte (#99, VP-14). Das Feld wählt nur die Tabelle, in der die Kennung gesucht wird;
    eine Kennung der anderen Art findet dort nichts und ist „nicht gefunden“.
    """
    found = _appointing(request, unit)
    if request.method == "POST":
        appoint = request.rights.appoint_displayed if request.POST.get("verwaltet") == "ja" else request.rights.appoint
        done, text = appoint(found, request.POST.get("person"))
        if done:
            messages.success(request, text)
            return redirect("organisation_unit", unit=found.key)
        return _appoint_page(request, found, notice=("warning", text))
    if request.method not in READING:
        raise Http404
    return _appoint_page(request, found)


@checks_rights(*APPOINT_ROWS)
def organisation_search(request: HttpRequest, unit: str) -> HttpResponse:
    """„Suchen“ im Dialog: ein Konto über die genaue bestätigte Mail oder den genauen Benutzernamen (PK-13, PK-24).

    Jede Suche mit Begriff zählt fürs Suchlimit, auch ohne Treffer; eine abgewiesene nicht. Ein
    leeres Feld oder nur Platzhalterzeichen wie „*“ zeigen nichts und zählen nicht (PK-15).
    Lesend führt die Adresse zum leeren Dialog, etwa nach einem Login mitten im Suchen.
    """
    found = _appointing(request, unit)
    if request.method != "POST":
        if request.method not in READING:
            raise Http404
        return redirect("organisation_appoint", unit=found.key)
    form = AccountSearchForm(request.POST)
    if not form.is_valid():
        return _appoint_page(request, found, form=form)
    text = form.cleaned_data["suche"].strip()
    if not text or set(text) <= WILDCARDS:
        return _appoint_page(request, found, form=form)
    rights = request.rights
    wait = rights.count_search()
    if wait:
        return _appoint_page(request, found, form=form, notice=("error", texts.SEARCH_LIMIT % {"minutes": wait}))
    entries = rights.find_accounts(text)
    rights.record_search(entries, lambda own: own.find_accounts(text), allowed=lambda checked: checked.may_appoint(found))
    if not entries:
        return _appoint_page(request, found, form=form, notice=("warning", texts.NO_ACCOUNT))
    return _appoint_page(request, found, form=form, hits=hits(entries, found), hits_title=texts.HITS_TITLE)


@checks_rights(*APPOINT_ROWS)
def organisation_suggestions(request: HttpRequest, unit: str) -> HttpResponse:
    """Vorschläge beim Tippen, nur das Stück mit der Liste; das Skript des Dialogs fragt sie ab (PK-09, PK-10).

    Erst ab 3 Zeichen, höchstens 10, nur Personen im eigenen Bereich; sie zählen nicht als Suche. Der
    getippte Name kommt als Formular, nie in der Adresse, damit er in keinem Protokoll eines
    Webservers landet (unabhängige Prüfung).
    """
    found = _appointing(request, unit)
    if request.method != "POST":
        raise Http404
    text = request.POST.get("suche", "").strip()
    if len(text) >= SUGGESTION_MIN:
        # Vorschläge zeigen Namen von Personen; im Support-Zugang zählen sie wie eine Seite (#92).
        request.rights.record_view(found)
    # Mit der Organisation des Dialogs kommen verwaltete Personen auf ihrem Leitungspfad dazu (#99).
    entries = request.rights.suggestions(text, unit=found)
    # In der eigenen Organisation zählt nur, was erst der Zugang vorschlägt (#446).
    request.rights.record_shown(entries, lambda own: own.suggestions(text, unit=found))
    context = {"hits": hits(entries, found), "hits_title": texts.SUGGESTIONS_TITLE,
               "empty": texts.NO_SUGGESTIONS if len(text) >= SUGGESTION_MIN else "",
               "appoint_action": to_section(reverse("organisation_appoint", args=[found.key]), sections.LEADS)}
    return render(request, "core/_treffer.html", context)


# Leitung entfernen und Rolle abgeben (#191, Teil 3 von #93). Wie beim Benennen hat die Bestätigung
# eine eigene Adresse unter der Seite der Organisation, damit sie auch ohne Skript geht: „Entfernen“
# und „Rolle abgeben“ führen dorthin, der rote Knopf schickt das Formular dorthin. Die Organisation
# kommt aus der Adresse, die Rolle über ihre Kennung; eine Rolle einer anderen Organisation, eine
# Mitgliedschaft, die Verbandsleitung oder Admin sind dort „nicht gefunden“ (CV3).
REMOVE_ROWS = ("RO-10", "RO-11", "RO-13", "RO-14", "RO-17", "RO-18", "RO-19", "RO-20", "RO-21", "RO-22")


@checks_rights(*REMOVE_ROWS)
def organisation_remove(request: HttpRequest, unit: str, role: str) -> HttpResponse:
    """Bestätigung „… entfernen?“ oder „Deine Rolle … abgeben?“ zeigen und die Rolle entfernen.

    Lesend zeigt die Adresse die Seite der Organisation mit offenem Dialog; „Abbrechen“ ändert
    nichts (C9). Das Formular entfernt die Rolle; danach steht die kurze Meldung dort, wohin die
    Person noch darf: auf der Seite der Organisation, sonst in der Übersicht „Organisation“, ohne
    Leitungsrolle auf „Mein Profil“ (C13).
    """
    found = _appointing(request, unit)
    rights = request.rights
    if request.method == "POST":
        messages.success(request, rights.remove(found, role))
        return redirect(_after_removal(request, found))
    if request.method not in READING:
        raise Http404
    shown = Organisation(rights, request.user)
    removal = shown.removal(found, rights.removal(found, role), action=request.path)
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found), "page": shown.page(found),
                                                       "start": False, "removal": removal})


# Angezeigte Leitungsrollen verwalteter Personen entfernen (#99, PER-07). Eigene Adresse neben der für Rollen
# mit Konto (#191), damit eine Kennung der einen Art unter der anderen nie etwas findet.
DISPLAYED_ROWS = ("VP-14", "VP-15", "VP-16", "RO-09")


@checks_rights(*DISPLAYED_ROWS)
def organisation_remove_displayed(request: HttpRequest, unit: str, role: str) -> HttpResponse:
    """Bestätigung „… entfernen?“ zeigen und die angezeigte Leitungsrolle entfernen (VP-14, L6).

    Wie beim Entfernen einer Leitung mit Konto (#191): Lesend zeigt die Adresse die Seite der Organisation
    mit offenem Dialog, das Formular entfernt und führt zur Seite mit der kurzen Meldung. Die eigenen Rechte
    ändern sich dabei nie, weil die angezeigte Rolle keine gibt.
    """
    found = _appointing(request, unit)
    rights = request.rights
    if request.method == "POST":
        messages.success(request, rights.remove_displayed(found, role))
        return redirect("organisation_unit", unit=found.key)
    if request.method not in READING:
        raise Http404
    shown = Organisation(rights, request.user)
    return _with_dialog(request, found, shown.removal(found, rights.displayed_removal(found, role), action=request.path))


def _after_removal(request: HttpRequest, found: Unit) -> str:
    """Wohin es nach dem Entfernen geht; die Rechte frisch, weil die eigene Rolle gerade weg sein kann."""
    rights = Rights(request.user)
    if rights.opens_unit(found):
        return reverse("organisation_unit", args=[found.key])
    if rights.sees_organisation():
        return reverse("organisation")
    return reverse("profile")


# Person aufnehmen (#285, Teil 1 von #65). Wie beim Benennen hat der Dialog eine eigene Adresse unter
# der Seite der Organisation, damit er auch ohne Skript geht: „Person aufnehmen“ führt dorthin,
# „Suchen“ und „Aufnehmen“ schicken Formulare dorthin. Vorschläge beim Tippen gibt es nicht (#65 N3).
# Die Organisation kommt immer aus der Adresse, nie aus dem Formular. Wer dort nicht aufnehmen darf,
# bekommt auf beiden Adressen „nicht gefunden“, auch per Skript (PK-23, PK-26, EP-08).
ADMIT_ROWS = ("PK-13", "PK-16", "PK-17", "PK-18", "PK-23", "PK-24", "PK-26", "EP-08", "EH-18")


def _admitting(request: HttpRequest, unit: str) -> Unit:
    """Die Organisation aus der Adresse, wenn die Person dort aufnehmen darf; sonst „nicht gefunden“."""
    rights = request.rights
    return rights.entry(Unit.objects.all(), unit, allowed=rights.may_admit)


def _admit_page(request: HttpRequest, found: Unit, form: FederationSearchForm | None = None, hits_found=None,
                notice=None) -> HttpResponse:
    """Die Seite der Organisation mit offenem Dialog „Person mit Konto aufnehmen“; `notice` ist (Art, Text) einer Meldung.

    × und Escape führen zum Knopf „Person aufnehmen“, „Zurück“ zur Wahl (#298, PA7).
    """
    shown = Organisation(request.rights, request.user)
    page = shown.page(found)
    dialog = {
        "title": texts.ADMIT_TITLE,
        "subtitle": texts.ADMIT_FOR % {"unit": unit_label(found)},
        "close_href": add_person_back(found),
        **back_to_choice(found),
        "form": form or FederationSearchForm(),
        "help_text": texts.ADMIT_HELP,
        "search_action": to_section(reverse("organisation_admit_search", args=[found.key]), sections.PERSONS),
        "appoint_action": to_section(reverse("organisation_admit", args=[found.key]), sections.PERSONS),
        "action_label": texts.ADMIT_BUTTON,
        "hits": hits_found or [],
        "hits_title": texts.HITS_TITLE if hits_found else "",
        "notice": notice,
    }
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found), "page": page,
                                                       "start": False, "dialog": dialog})


@checks_rights(*ADMIT_ROWS)
def organisation_admit(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „Person mit Konto aufnehmen“ öffnen und eine Person mit Konto als Mitglied aufnehmen (PK-17).

    Lesend zeigt die Adresse den leeren Dialog. Ein Formular mit der Kennung einer Person nimmt sie
    auf; die Mitgliedschaft gilt sofort, ohne Zustimmung und ohne Nachricht. Danach geht es zurück
    zur Seite der Organisation, zum Knopf „Person aufnehmen“ (#298, PA7), mit einer kurzen Meldung
    (#186). Lehnt die Rechteprüfung ab, bleibt der Dialog offen und nennt den Grund an der Stelle der Handlung.
    """
    found = _admitting(request, unit)
    if request.method == "POST":
        done, text = request.rights.admit(found, request.POST.get("person"))
        if done:
            messages.success(request, text)
            return redirect(add_person_back(found))
        return _admit_page(request, found, notice=("warning", text))
    if request.method not in READING:
        raise Http404
    return _admit_page(request, found)


@checks_rights(*ADMIT_ROWS)
def organisation_admit_search(request: HttpRequest, unit: str) -> HttpResponse:
    """„Suchen“ im Dialog „Person aufnehmen“: über die genaue bestätigte Mail oder den genauen Benutzernamen (PK-13).

    Zählt zum selben Suchlimit wie das Benennen (PK-24, PG7); leer und nur Platzhalter zeigen
    nichts und zählen nicht (PK-15). Lesend führt die Adresse zum leeren Dialog.
    """
    found = _admitting(request, unit)
    if request.method != "POST":
        if request.method not in READING:
            raise Http404
        return redirect("organisation_admit", unit=found.key)
    form = FederationSearchForm(request.POST)
    if not form.is_valid():
        return _admit_page(request, found, form=form)
    text = form.cleaned_data["suche"].strip()
    if not text or set(text) <= WILDCARDS:
        return _admit_page(request, found, form=form)
    rights = request.rights
    wait = rights.count_search()
    if wait:
        return _admit_page(request, found, form=form, notice=("error", texts.SEARCH_LIMIT % {"minutes": wait}))
    entries = rights.find_accounts(text)
    rights.record_search(entries, lambda own: own.find_accounts(text), allowed=lambda checked: checked.may_admit(found))
    if not entries:
        return _admit_page(request, found, form=form, notice=("warning", texts.NO_ACCOUNT))
    hits_found, notice = admission(entries, found)
    return _admit_page(request, found, form=form, hits_found=hits_found, notice=notice)


# Person aufnehmen (#298): Der Knopf im Kopf von „Personen“ öffnet einen Dialog mit eigener Adresse und zwei
# großen Flächen, eine je Weg; die Wege selbst bleiben auf ihren Adressen (oben und „Verwaltete Person anlegen“).
# Die Wahl gibt es nur, wo beide Wege offen sind; sonst ist sie „nicht gefunden“ wie die beiden Wege (PV1 bis PV3).
ADD_PERSON_ROWS = ("PK-17", "PK-23", "PK-26", "VP-01", "VP-06", "VP-17", "EH-18", "SZ-03")


@checks_rights(*ADD_PERSON_ROWS)
def organisation_add_person(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „Person aufnehmen“ mit der Wahl zwischen „Person mit Konto aufnehmen“ und „Verwaltete Person anlegen“.

    Nur lesend; die Wahl schickt nichts ab, ein Tipp auf eine Fläche ist ein Link zum Weg (PA2). Ob jemand
    inzwischen nicht mehr aufnehmen darf, prüft der Weg selbst beim Öffnen (PG1).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=lambda entry: may_add_person(rights, entry))
    if request.method not in READING:
        raise Http404
    return _with_dialog(request, found, choice_dialog(found))


# Austragen (#286, Teil 2 von #65). Wie beim Entfernen hat der Dialog eine eigene Adresse unter der
# Seite der Organisation, damit er auch ohne Skript geht: „Austragen“ führt dorthin, der rote Knopf
# schickt die Wahl dorthin. Die Organisation kommt immer aus der Adresse, die Person über ihre Kennung,
# nie aus dem Formular. Wer dort nicht austragen darf oder wer kein direktes Mitglied der Organisation
# ist, ist „nicht gefunden“, auch per Skript (PK-22, PK-23).
EXPEL_ROWS = ("PK-21", "PK-22", "PK-23", "EH-18", "EH-19")


@checks_rights(*EXPEL_ROWS)
def organisation_expel(request: HttpRequest, unit: str, person: str) -> HttpResponse:
    """Dialog „… austragen?“ mit der Wahl zeigen und die Person austragen (PK-21).

    Lesend zeigt die Adresse die Seite der Organisation mit offenem Dialog; „Abbrechen“ ändert nichts.
    Das Formular trägt aus; danach steht die kurze Meldung dort, wohin die Person noch darf, wie nach
    dem Entfernen (auch wer sich selbst austrägt, kann dabei die Seite verlieren).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_expel)
    if request.method == "POST":
        messages.success(request, rights.expel(found, person, request.POST.get("wahl", "")))
        return redirect(_after_removal(request, found))
    if request.method not in READING:
        raise Http404
    shown = Organisation(rights, request.user)
    removal = expulsion_dialog(found, rights.expulsion(found, person), action=request.path)
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found), "page": shown.page(found),
                                                       "start": False, "removal": removal})


# Verschieben (#287, Teil 3 von #65). Wie beim Austragen hat der Dialog eine eigene Adresse unter der
# Seite der Organisation, damit er auch ohne Skript geht. Die Organisation der Person kommt immer aus
# der Adresse, die Person über ihre Kennung, das Ziel nur aus den Organisationen direkt darunter.
MOVE_ROWS = ("PK-19", "PK-20", "PK-23", "PK-25", "EP-10", "EH-18", "EH-19")


@checks_rights(*MOVE_ROWS)
def organisation_move(request: HttpRequest, unit: str, person: str) -> HttpResponse:
    """Dialog „Verschieben“ zeigen und die Person in eine Organisation direkt darunter verschieben (PK-19).

    Lesend zeigt die Adresse die Seite der Organisation mit offenem Dialog; „Abbrechen“ ändert nichts.
    Das Formular verschiebt und führt zurück zur Seite der Organisation mit der kurzen Meldung (#186);
    die eigenen Rechte ändern sich dabei nie, weil Leitungsrollen beim Verschieben bleiben. Passt
    eine Leitungsrolle nicht zum Ziel, bleibt der Dialog offen, nennt sie und lässt das Ziel gewählt (PK-25).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_move)
    notice, chosen = "", ""
    if request.method == "POST":
        chosen = request.POST.get("ziel", "")
        done, text = rights.move(found, person, chosen)
        if done:
            messages.success(request, text)
            return redirect("organisation_unit", unit=found.key)
        notice = text
    elif request.method not in READING:
        raise Http404
    shown = Organisation(rights, request.user)
    removal = move_dialog(found, rights.moving(found, person), action=request.path, notice=notice, chosen=chosen)
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found), "page": shown.page(found),
                                                       "start": False, "removal": removal})


# Organisationen anlegen und bearbeiten (#95, ORG-06). Wie beim Verschieben hat jeder Dialog eine eigene
# Adresse unter der Seite der Organisation, damit er auch ohne Skript geht. Die Organisation darüber und die
# Art der neuen Organisation kommen immer aus der Adresse, nie aus dem Formular (OV1, OV4); das Formular
# bringt nur den Namen oder den gewählten Ring. Wer dort nicht darf, bekommt „nicht gefunden“, auch per
# Skript. Einen Löschknopf gibt es nicht (EH-21), ebenso kein Ausschalten von „hat Ringe“ (EH-25).
STRUCTURE_ROWS = ("EH-10", "EH-11", "EH-12", "EH-13", "EH-14", "EH-15", "EH-16", "EH-17", "EH-18", "EH-19",
                  "EH-20", "EH-21", "EH-23", "EH-24", "EH-25", "EH-26", "EH-27")


def _with_dialog(request: HttpRequest, found: Unit, dialog: dict) -> HttpResponse:
    """Die Seite der Organisation mit offenem Dialog, der kommt offen vom Server."""
    shown = Organisation(request.rights, request.user)
    return render(request, "core/organisation.html", {"outline": shown.outline(current=found), "page": shown.page(found),
                                                       "start": False, "removal": dialog})


@checks_rights(*STRUCTURE_ROWS)
def organisation_create(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „Gruppe anlegen“, „Stamm anlegen“ oder „Ring anlegen“ zeigen und anlegen (EH-10 bis EH-12).

    Danach steht die neue Organisation unter „Organisationen darunter“ der Seite, von der aus sie
    angelegt wurde, mit der kurzen Meldung (#186); sonst bleibt der Dialog offen, mit dem Grund als
    Fehler am Feld und der Eingabe darin.
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_create)
    if request.method == "POST":
        form = UnitNameForm(request.POST)
        if form.is_valid():
            done, text = rights.create(found, form.cleaned_data["name"])
            if done:
                messages.success(request, text)
                return redirect("organisation_unit", unit=found.key)
            form.add_error("name", text)
    elif request.method in READING:
        form = UnitNameForm()
    else:
        raise Http404
    return _with_dialog(request, found, create_dialog(found, form, action=request.path))


@checks_rights(*STRUCTURE_ROWS)
def organisation_edit(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „… bearbeiten“ zeigen und speichern: Name, Ring und „hat Ringe“ (EH-14, EH-16, EH-23).

    Den Stift und die Adresse hat, wer die Organisation umbenennen darf; Ring und Schalter zeigt
    der Dialog nur der Bundesleitung. Wird „hat Ringe“ neu eingeschaltet, kommt vor dem Speichern
    die Rückfrage aus O8. Gespeichert wird alles zusammen oder nichts; danach je Änderung eine kurze
    Meldung (#186). Bei einer Ablehnung bleibt der Dialog mit der Eingabe offen.

    Der Dialog schickt mit, was er beim Öffnen gezeigt hat (`name_vorher`, `ring_vorher`). Was die
    Person nicht geändert hat, gilt als „bleibt“, auch wenn inzwischen jemand anderes es geändert hat;
    so dreht ein veralteter Stand keine gleichzeitige Änderung zurück (OG4, unabhängige Prüfung, Befund 1).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.select_related("parent"), unit, allowed=rights.may_rename)
    ring_key = request.POST.get("ring") if request.method == "POST" else None
    rings_on = request.method == "POST" and request.POST.get("hat_ringe") == "an"
    shown_name = request.POST.get("name_vorher") if request.method == "POST" else None
    shown_ring = request.POST.get("ring_vorher") if request.method == "POST" else None
    notice = ""
    if request.method == "POST":
        form = UnitNameForm(request.POST)
        if form.is_valid():
            name = form.cleaned_data["name"]
            if rings_on and request.POST.get("bestaetigt") != "ja" and rights.may_introduce_rings(found):
                return _with_dialog(request, found, rings_question(found, action=request.path, name=name,
                                                                   shown_name=shown_name))
            result = rights.edit(found, name=None if name == shown_name else name,
                                 ring_key=None if ring_key == shown_ring else ring_key, rings_on=rings_on)
            if not result["errors"]:
                for text in result["messages"]:
                    messages.success(request, text)
                return redirect("organisation_unit", unit=found.key)
            if "name" in result["errors"]:
                form.add_error("name", result["errors"]["name"])
            notice = result["errors"].get("ring", "")
    elif request.method in READING:
        form = UnitNameForm(initial={"name": found.name})
    else:
        raise Http404
    rings = rights.rings_of(found) if rights.may_change_ring(found) else None
    # Den Schalter sieht nur die Bundesleitung des Bundes selbst, eingeschaltet gesperrt (EH-23, EH-24, EH-25).
    switch = found.kind == Unit.Kind.ASSOCIATION and rights.leads_itself(found)
    dialog = edit_dialog(found, form, action=request.path, rings=rings, rings_switch=switch, ring_key=ring_key or "",
                         rings_on=rings_on, ring_notice=notice, shown_name=shown_name, shown_ring=shown_ring)
    return _with_dialog(request, found, dialog)


# Verwaltete Personen anlegen und bearbeiten (#117, PER-02). Wie die übrigen Dialoge der Seite hat jeder eine
# eigene Adresse unter der Seite der Organisation, damit er auch ohne Skript geht. Die Organisation kommt immer
# aus der Adresse, die Person über ihre Kennung, nie aus dem Formular (MV4).
ADD_MANAGED_ROWS = ("VP-01", "VP-03", "VP-06", "VP-17", "EH-18")
EDIT_MANAGED_ROWS = ("VP-02", "VP-03", "VP-04", "VP-05", "VP-06")


@checks_rights(*ADD_MANAGED_ROWS)
@never_cache
def organisation_add_managed(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „Verwaltete Person anlegen“ zeigen und die Person in dieser Organisation anlegen (VP-01, EH-18).

    Den Knopf und die Adresse hat nur, wer dort anlegen darf (VP-17). Der Dialog bekommt beim Öffnen eine
    eigene Kennung (`creation_key`), damit ein Doppelklick niemanden zweimal anlegt (MG7). Danach geht es
    zurück zur Seite, zum Knopf, mit der kurzen Meldung (#186); bei einem Fehler bleibt der Dialog mit
    den Eingaben und dem Fehler am Feld offen. Eine Kennung des Dialogs in falscher Form ist „nicht gefunden“.
    Der Browser speichert den Dialog nicht: Nach „Zurück“ kommt er neu, mit neuer Kennung, sonst legte ein
    zweites Anlegen daraus stillschweigend niemanden an (unabhängige Prüfung, Befund 2).
    Unter den Feldern steht der Regler der Einwilligung, beim Öffnen auf „aus“ (#98, DSG-02).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_add_managed)
    if request.method == "POST":
        creation_key = request.POST.get("creation_key", "")
        if not is_key(creation_key):
            raise Http404
        form = ManagedPersonAddForm(request.POST)
        if form.is_valid():
            text = rights.add_managed(found, form.cleaned_data, creation_key)
            if text:
                messages.success(request, text)
            return redirect(add_person_back(found))
    elif request.method in READING:
        form, creation_key = ManagedPersonAddForm(), new_key()
    else:
        raise Http404
    dialog = managed_dialog(found, form, action=request.path, hidden=[("creation_key", creation_key)])
    return _with_dialog(request, found, dialog)


@checks_rights(*EDIT_MANAGED_ROWS)
def organisation_edit_managed(request: HttpRequest, unit: str, person: str) -> HttpResponse:
    """Dialog „… bearbeiten“ einer verwalteten Person zeigen und ihre Angaben speichern (VP-02).

    Die Organisation kommt aus der Adresse, die Person über ihre Kennung; gehört sie nicht direkt zu dieser
    Organisation oder darf die Person sie nicht sehen, ist das „nicht gefunden“ (VP-03, MV4, MV5), auch
    für eine gerade entfernte Leitung im schon offenen Dialog (MW1). Der Dialog schickt den Stand beim
    Öffnen mit (`version`); hat inzwischen jemand anderes gespeichert, zeigt er dessen Stand mit dem Satz
    aus MG6 und überschreibt nichts; bringt er genau die gespeicherten Angaben mit, etwa beim Doppelklick, gilt das
    als gespeichert (#391). Danach geht es zurück zur Seite, zum Knopf „Bearbeiten“. Seit #118
    steht links unten „Verwaltete Person löschen“, nur für wer löschen darf (VP-09, VP-10).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit)
    entry = rights.managed_person(found, person)
    conflict = ""
    if request.method == "POST":
        version = request.POST.get("version", "")
        form = ManagedPersonForm(request.POST)
        if form.is_valid():
            done, entry, text = rights.edit_managed(found, person, form.cleaned_data, version)
            if done:
                saved_once(request, text)
                return redirect(f"{reverse('organisation_unit', args=[found.key])}#{edit_anchor(entry)}")
            form, version, conflict = ManagedPersonForm(initial=_managed_values(entry)), entry.version, text
    elif request.method in READING:
        form, version = ManagedPersonForm(initial=_managed_values(entry)), entry.version
    else:
        raise Http404
    # Den Knopf „Verwaltete Person löschen“ hat nur, wer löschen darf, nicht jede, die bearbeiten darf (#118, N5).
    delete_href = (reverse("organisation_delete_managed", args=[found.key, entry.key])
                   if rights.may_delete_managed(found) else None)
    dialog = managed_dialog(found, form, action=request.path, entry=entry, hidden=[("version", version)],
                            conflict=conflict, delete_href=delete_href)
    return _with_dialog(request, found, dialog)


# Verschieben, Austragen und Löschen verwalteter Personen (#118, PER-02). Wie bei Personen mit Konto (#286,
# #287) hat jeder Dialog eine eigene Adresse unter der Seite der Organisation, damit er auch ohne Skript geht.
# Die Organisation der Person kommt immer aus der Adresse, die Person über ihre Kennung, das Ziel beim
# Verschieben nur aus den Organisationen direkt darunter. Wer dort nicht darf, bekommt „nicht gefunden“,
# auch per Skript; Kennungen von Personen mit Konto finden hier nie etwas (VV6).
MOVE_MANAGED_ROWS = ("VP-07", "VP-08", "EH-18", "EH-19")
EXPEL_MANAGED_ROWS = ("VP-18", "EH-18", "EH-19")
DELETE_MANAGED_ROWS = ("VP-09", "VP-10", "EH-18", "EH-19")


@checks_rights(*MOVE_MANAGED_ROWS)
def organisation_move_managed(request: HttpRequest, unit: str, person: str) -> HttpResponse:
    """Dialog „Verschieben“ einer verwalteten Person zeigen und sie in eine Organisation direkt darunter verschieben (VP-07).

    Derselbe Dialog wie bei Personen mit Konto (#287). Danach geht es zurück zur Seite mit der kurzen Meldung.
    Passt eine angezeigte Leitungsrolle nicht zum Ziel, bleibt der Dialog offen, nennt sie und lässt das Ziel
    gewählt, wie PK-25 bei Personen mit Konto (#99, LG2).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_move)
    notice, chosen = "", ""
    if request.method == "POST":
        chosen = request.POST.get("ziel", "")
        done, text = rights.move_managed(found, person, chosen)
        if done:
            messages.success(request, text)
            return redirect("organisation_unit", unit=found.key)
        notice = text
    elif request.method not in READING:
        raise Http404
    dialog = move_dialog(found, rights.moving_managed(found, person), action=request.path, notice=notice, chosen=chosen)
    return _with_dialog(request, found, dialog)


@checks_rights(*EXPEL_MANAGED_ROWS)
def organisation_expel_managed(request: HttpRequest, unit: str, person: str) -> HttpResponse:
    """Dialog „… austragen?“ einer verwalteten Person zeigen und sie eine Ebene nach oben austragen (VP-18).

    Derselbe Dialog wie bei Personen mit Konto (#286), mit der einzigen Möglichkeit „gehört danach direkt zu …“.
    Danach geht es zurück zur Seite mit der kurzen Meldung; die eigenen Rechte ändern sich dabei nicht.
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_expel_managed)
    if request.method == "POST":
        messages.success(request, rights.expel_managed(found, person, request.POST.get("wahl", "")))
        return redirect("organisation_unit", unit=found.key)
    if request.method not in READING:
        raise Http404
    removal = expulsion_dialog(found, rights.expulsion_managed(found, person), action=request.path)
    return _with_dialog(request, found, removal)


@checks_rights(*DELETE_MANAGED_ROWS)
def organisation_delete_managed(request: HttpRequest, unit: str, person: str) -> HttpResponse:
    """Rückfrage „… endgültig löschen?“ zeigen und die verwaltete Person endgültig löschen (VP-09).

    Lesend zeigt die Adresse die Rückfrage im Dialog „Bearbeiten“; „Nicht löschen“ führt zurück in ihn, × zur
    Seite. „Endgültig löschen“ löscht und führt zur Seite mit der kurzen Meldung „… wurde gelöscht.“.
    """
    rights = request.rights
    found = rights.entry(Unit.objects.all(), unit, allowed=rights.may_delete_managed)
    if request.method == "POST":
        messages.success(request, rights.delete_managed(found, person))
        return redirect("organisation_unit", unit=found.key)
    if request.method not in READING:
        raise Http404
    return _with_dialog(request, found, delete_dialog(found, rights.deleting_managed(found, person), action=request.path))


# Veranstaltungen (#100, Probe in P2; Leitungsseite seit #379, Anlegen in Schritten seit #380). Liste, Leitungsseite
# je Veranstaltung mit dem Dialog des Stifts und der Ablauf beim Anlegen, jede Seite und jeder Dialog mit eigener
# Adresse, damit sie auch ohne Skript gehen. Eine Veranstaltung kommt immer über ihre Kennung aus der zentralen
# Rechteprüfung, fremde sind „nicht gefunden“ (VA-03); die Bereiche ohne Kennung zeigen ohne Recht „kein Zugriff“
# (VA-05, #64). Löschen gibt es nur als „Entwurf löschen“ beim Abbrechen des Anlegens (VA-06); sonst nicht (VA-04):
# andere Anfragen als Lesen ergeben dort „nicht gefunden“.
EVENT_ROWS = ("VA-01", "VA-02", "VA-03", "VA-04", "VA-05")
EVENT_CREATE_ROWS = (*EVENT_ROWS, "VA-06")
# Die Leitungsseite, auch mit offenem Dialog, zeigt zusätzlich die Anmeldungen (#101, #450).
EVENT_PAGE_ROWS = (*EVENT_ROWS, "AN-01")
# Das Formular eines Schritts beim Anlegen; die Felder gehören über ihr Attribut „form“ dazu (#380).
STEP_FORM = "f-schritt"
# Die Entwürfe, die die Person in dieser Sitzung gelöscht hat: Ein zweites „Entwurf löschen“, etwa ein Doppelklick,
# führt dann ohne Fehler zur Liste (#380, BG2); alle anderen bekommen für die Adresse weiter „nicht gefunden“.
DELETED_DRAFTS = "geloeschte_entwuerfe"


def with_editor(view):
    """Seiten mit dem Baustein „Editor“ (#358): die schmale Ausnahme von der Sicherheitsrichtlinie (#278).

    Trix legt beim Start seine eigene Gestaltung als Element `<style>` in die Seite. Dafür darf auf diesen Seiten
    Gestaltung mit dem Schlüssel stehen, den die Antwort je Aufruf neu bekommt (`'nonce-…'`); Trix liest ihn aus der
    Angabe `trix-csp-nonce` im Kopf der Seite (base.html). Alles andere bleibt wie in `SECURE_CSP`, auch auf allen
    anderen Seiten. Ein Schlüssel steht nur in der Antwort, wenn die Seite ihn auch nutzt; Weiterleitungen und
    „nicht gefunden“ bleiben so unverändert streng.
    """

    @wraps(view)
    def wrapped(request: HttpRequest, *args, **kwargs) -> HttpResponse:
        response = view(request, *args, **kwargs)
        response._csp_config = {**settings.SECURE_CSP, "style-src": [*settings.SECURE_CSP["style-src"], CSP.NONCE]}
        return response

    return wrapped


def invitation_tile(entry, edit_href: str, edit_label) -> dict:
    """Was der Abschnitt „Einladungstext“ zeigt: die ersten höchstens 300 Zeichen mit Formatierung oder den Satz
    „Noch kein Einladungstext.“, dazu den Stift (#358, Frage 10, G5, G6)."""
    return {
        "title": event_texts.INVITATION,
        "excerpt": invitation.excerpt(entry.invitation_text) if entry.invitation_text else "",
        "none_yet": event_texts.NO_INVITATION,
        "edit_href": edit_href,
        "edit_label": edit_label,
    }


def invitation_form_of(entry, form_id: str) -> InvitationForm:
    """Das Formular mit dem gespeicherten Einladungstext."""
    return InvitationForm(initial={"invitation_text": entry.invitation_text}, form_id=form_id)


def period(entry) -> str:
    """Der Zeitraum ohne Uhrzeit, etwa im Kopf der Leitungsseite: „15.05.2027 bis 17.05.2027“, ein Tag nur „05.06.2027“."""
    start, end = entry.start.strftime("%d.%m.%Y"), entry.end.strftime("%d.%m.%Y")
    return start if start == end else str(event_texts.PERIOD % {"start": start, "end": end})


def _day(day, at) -> str:
    """Ein Tag, mit Uhrzeit, falls eingetragen: „02.06.2028, 18:00“ (#379, A5)."""
    shown = day.strftime("%d.%m.%Y")
    return str(event_texts.DAY_WITH_TIME % {"day": shown, "time": at.strftime("%H:%M")}) if at else shown


def period_with_times(entry) -> str:
    """Der Zeitraum in der Liste „Von mir geleitet“, mit Uhrzeiten, wo eingetragen (#379, A5).

    Ein Tag ohne Uhrzeiten steht ohne „bis“ wie bisher; mit einer Uhrzeit steht auch am selben Tag „bis“,
    damit klar bleibt, ob sie den Beginn oder das Ende meint.
    """
    if entry.start_time is None and entry.end_time is None:
        return period(entry)
    return str(event_texts.PERIOD % {"start": _day(entry.start, entry.start_time), "end": _day(entry.end, entry.end_time)})


def with_location(shown: str, entry, address: bool = False) -> str:
    """Hinter dem Zeitraum „· Ort“, ohne Ort nichts (#379, A2); mit `address` der Ort mit Adresse in einer Zeile (#163)."""
    place = place_line(entry) if address else entry.location
    return str(event_texts.WITH_LOCATION % {"period": shown, "location": place}) if place else shown


COUNTRY_NAMES = dict(COUNTRIES)
STATE_NAMES = dict(STATES)


def address_lines(entry) -> list[str]:
    """Die Adresse des Orts Zeile für Zeile: Straße und Hausnummer, PLZ und Ort, das Land nur außerhalb Deutschlands.

    Das Bundesland wird gespeichert, aber nicht angezeigt (#163, Anzeige). Ohne Adresse eine leere Liste.
    """
    if not entry.city:
        return []
    lines = [entry.street, f"{entry.postal_code} {entry.city}".strip()]
    if entry.country != GERMANY:
        lines.append(str(COUNTRY_NAMES.get(entry.country, entry.country)))
    return [line for line in lines if line]


def place_line(entry) -> str:
    """Der Ort in einer Zeile: „Burg Ludwigstein, Burgweg 1, 99999 Musterhausen“, im Ausland mit Land (#163)."""
    return ", ".join(filter(None, [entry.location, *address_lines(entry)]))


def _sheet(day, at, label) -> dict:
    """Ein Kalenderblatt: Wochentag, Tag, Monat mit Jahr und die Uhrzeit, falls eingetragen („Fr 02 Jun 2028 18:00“)."""
    return {
        "label": label,
        "weekday": dateformat.format(day, "D"),
        "day": day.strftime("%d"),
        "month": dateformat.format(day, "M Y"),
        "time": at.strftime("%H:%M") if at else "",
        "datetime": f"{day.isoformat()}T{at.strftime('%H:%M')}" if at else day.isoformat(),
    }


def calendar_sheets(entry) -> dict:
    """Was der Baustein „Kalenderblätter“ für die Kachel „Grunddaten“ zeigt: Beginn, Dauer, Ende und Ort (#379), seit
    #163 mit der Adresse des Orts Zeile für Zeile."""
    return {
        "start": _sheet(entry.start, entry.start_time, event_texts.SHEET_START),
        "end": _sheet(entry.end, entry.end_time, event_texts.SHEET_END),
        "days": event_texts.DAYS % {"count": entry.days},
        "place": entry.location,
        "address": address_lines(entry),
        "place_label": event_texts.LOCATION_LABEL,
    }


# Zustandsmarke (#359, Baustein „Marke“): je Zustand das Symbol (#356 N3); die Farbe kommt aus der Art (app.css).
STATE_SYMBOLS = {Event.Status.DRAFT: "entwurf", Event.Status.ANNOUNCED: "angekuendigt", Event.Status.OPEN: "offen",
                 Event.Status.CLOSED: "schloss", Event.Status.RUNNING: "laeuft", Event.Status.ENDED: "beendet"}
# Zeilen der Liste (#356 Nr. 1, Ansicht 1): Entwürfe gestrichelt, „noch nicht oder nicht mehr offen“ grau.
GREY_STATES = (Event.Status.ANNOUNCED, Event.Status.ENDED)
# Wohin die Rückfragen zurückführen: zum Schalter, der wieder den Fokus bekommt (Muster „Zurück aus einem Dialog“, #117).
SWITCH_ID = "schalter-veroeffentlicht"


def state_mark(state: Event.Status) -> Mark:
    """Die Zustandsmarke einer Veranstaltung: Wort, Art und Symbol (#359)."""
    return Mark(state.label, state.value, STATE_SYMBOLS[state])


def event_row(entry, now) -> dict:
    """Eine Zeile unter „Von mir geleitet“ (Baustein „Veranstaltung in einer Liste“), seit #359 mit Zustandsmarke, seit
    #360 mit der Frist klein darunter."""
    state = entry.status_at(now)
    return {"name": entry.name, "line": with_location(period_with_times(entry), entry),
            "href": reverse("event_page", args=[entry.key]), "mark": state_mark(state),
            "note": row_note(entry, state, now), "draft": state == Event.Status.DRAFT, "grey": state in GREY_STATES}


def _date(day) -> str:
    """Ein Tag wie überall im Tool: „01.02.2028“."""
    return day.strftime("%d.%m.%Y")


def signup_sentence(entry, state: Event.Status, now) -> str:
    """Der Satz zur Anmeldung nach „Die Veranstaltung ist veröffentlicht.“ (#360), vor dem Beginn; sonst leer."""
    if state == Event.Status.ANNOUNCED:
        return str(event_texts.SIGNUP_OPENS_ON % {"day": _date(entry.registration_opens)})
    if state == Event.Status.OPEN:
        if entry.registration_closes:
            return str(event_texts.SIGNUP_RUNS_UNTIL % {"day": _date(entry.registration_closes)})
        return str(event_texts.SIGNUP_RUNS_UNTIL_START)
    if state == Event.Status.CLOSED:
        if entry.changes_closed(now):
            return str(event_texts.SIGNUP_CLOSED)
        if entry.changes_close:
            return str(event_texts.SIGNUP_CLOSED_LATE_UNTIL % {"day": _date(entry.changes_close)})
        return str(event_texts.SIGNUP_CLOSED_LATE_UNTIL_START)
    return ""


def row_note(entry, state: Event.Status, now) -> str:
    """Die Frist klein unter der Zustandsmarke in der Liste „Von mir geleitet“ (#360, Ansicht 1); sonst leer."""
    if state == Event.Status.ANNOUNCED:
        return str(event_texts.NOTE_FROM % {"day": _date(entry.registration_opens)})
    if state == Event.Status.OPEN:
        if entry.registration_closes:
            return str(event_texts.NOTE_UNTIL % {"day": _date(entry.registration_closes)})
        return str(event_texts.NOTE_UNTIL_START)
    if state == Event.Status.CLOSED and not entry.changes_closed(now):
        if entry.changes_close:
            return str(event_texts.NOTE_LATE_UNTIL % {"day": _date(entry.changes_close)})
        return str(event_texts.NOTE_LATE_UNTIL_START)
    return ""


def publish_signup_text(entry, now) -> str:
    """Der Satz zur Anmeldung in der Rückfrage „… veröffentlichen?“ (#360, Ansicht 6b), zur Zeit der Rückfrage."""
    if entry.registration_closed(now):
        return str(event_texts.PUBLISH_ALREADY_CLOSED)
    closes = {"closes": _date(entry.registration_closes)} if entry.registration_closes else None
    if entry.registration_opens and now < day_begins(entry.registration_opens):
        opens = {"opens": _date(entry.registration_opens)}
        if closes:
            return str(event_texts.PUBLISH_OPENS_ON % {**opens, **closes})
        return str(event_texts.PUBLISH_OPENS_ON_UNTIL_START % opens)
    if closes:
        return str(event_texts.PUBLISH_OPENS_NOW % closes)
    return str(event_texts.PUBLISH_OPENS_NOW_UNTIL_START)


def _countdown(day, today) -> str:
    """An der nächsten künftigen Frist: „in 27 Tagen“, „morgen“ oder „heute“ (#360)."""
    days = (day - today).days
    if days == 0:
        return str(event_texts.TODAY_SMALL)
    if days == 1:
        return str(event_texts.TOMORROW)
    return str(event_texts.IN_DAYS % {"count": days})


def deadline_timeline(entry, today) -> list[dict]:
    """Was der Baustein „Zeitleiste“ in der Kachel „Anmeldung“ zeigt (#360, Ansicht 6): die drei Fristen und „Heute“.

    Je Frist der Name und der Tag mit Wochentag („Di, 01.02.2028“), ohne Frist der Satz, was dann gilt. An der nächsten
    Frist ab heute steht, wann sie ist; am Änderungsschluss „bis dahin Nachmelden“. „Heute“ steht vor der nächsten
    Frist ab heute, sonst hinter der letzten eingetragenen, ganz ohne Fristen oben. Eine Frist vor heute ist vorbei
    (Vorschau, Sebastian, 27.11.2026: abgeschlossen und bevorstehend unterscheiden).
    """
    specs = ((event_texts.REGISTRATION_OPENS, entry.registration_opens, event_texts.OPENS_NOT_SET, False),
             (event_texts.REGISTRATION_CLOSES, entry.registration_closes, event_texts.CLOSES_NOT_SET, False),
             (event_texts.CHANGES_CLOSE, entry.changes_close, event_texts.CHANGES_NOT_SET, True))
    items, days, counted = [], [], False
    for title, day, not_set, late in specs:
        days.append(day)
        if day is None:
            items.append({"title": title, "day": not_set, "datetime": "", "notes": []})
            continue
        notes = []
        if not counted and day >= today:
            counted = True
            notes.append(_countdown(day, today))
        if late:
            notes.append(event_texts.UNTIL_THEN_LATE)
        items.append({"title": title, "day": f"{dateformat.format(day, 'D')}, {_date(day)}",
                      "datetime": day.isoformat(), "notes": notes, "past": day < today})
    dated = [index for index, day in enumerate(days) if day is not None]
    upcoming = [index for index in dated if days[index] >= today]
    position = upcoming[0] if upcoming else (dated[-1] + 1 if dated else 0)
    items.insert(position, {"title": event_texts.TODAY, "day": _date(today), "datetime": today.isoformat(), "notes": [],
                            "today": True})
    return items


def state_sentence(entry, state: Event.Status, now) -> str:
    """Der Satz unter der Zustandsmarke auf der Leitungsseite (#359, Frage 5), seit #360 mit dem Satz zur Anmeldung."""
    if state == Event.Status.DRAFT:
        return str(event_texts.START_PASSED if entry.starts_before(now) else event_texts.ONLY_LEADS_SEE)
    if state in (Event.Status.ANNOUNCED, Event.Status.OPEN, Event.Status.CLOSED):
        return f"{event_texts.IS_PUBLISHED} {signup_sentence(entry, state, now)}"
    if state == Event.Status.RUNNING:
        return str(event_texts.RUNS_UNTIL % {"end": _day(entry.end, entry.end_time)})
    return str(event_texts.ENDED_ON % {"end": entry.end.strftime("%d.%m.%Y")})


def publish_switch(entry, now) -> dict:
    """Der Schalter „Veröffentlicht“ (Baustein „Schalter mit Rückfrage“, #359).

    Er führt zur Rückfrage in die Richtung, die er umschaltet. Gesperrt steht er da, wenn sich das nicht umschalten
    lässt: aus mit Beginn vor heute (ZV1), an ab Beginn (ZV2). Der Server prüft beim Bestätigen trotzdem erneut.
    """
    if entry.published:
        locked, href = entry.has_begun(now), reverse("event_withdraw", args=[entry.key])
    else:
        locked, href = entry.starts_before(now), reverse("event_publish", args=[entry.key])
    return {"id": SWITCH_ID, "title": event_texts.PUBLISHED_SWITCH, "checked": entry.published,
            "href": None if locked else href}


def _events_page(request: HttpRequest) -> HttpResponse:
    """Die Liste „Veranstaltungen“ mit dem Abschnitt „Von mir geleitet“ (#379, A5), seit #359 mit Zustandsmarken."""
    rights = request.rights
    now = timezone.now()
    rows = [event_row(entry, now) for entry in rights.own_events()]
    return render(request, "core/veranstaltungen.html", {
        "rows": rows,
        # Den Knopf gibt es nur mit Zuordnung, ohne auch keinen Ersatztext (#100).
        "create_href": reverse("event_create") if rights.may_create_event() else None,
        "create_label": event_texts.CREATE_TITLE,
        "list_title": event_texts.LIST_TITLE,
        "none_yet": event_texts.NONE_YET,
    })


def _event_page(request: HttpRequest, entry, dialog: dict | None = None) -> HttpResponse:
    """Die Leitungsseite einer Veranstaltung (#379): Kopf, Zustand (#359), Kachel „Grunddaten“ und „Anmeldungen“ (#101).

    Unter dem Kopf die Zustandsmarke mit ihrem Satz und dem Schalter „Veröffentlicht“ (#359). Im Kopf Name und Zeitraum ohne Uhrzeit, mit Ort; die Kachel zeigt Beginn und Ende als Kalenderblätter mit
    Uhrzeit, dazwischen die Dauer, darunter den Ort, und oben rechts den Stift. Im Abschnitt je Anmeldung die
    Ansprechperson als Link zur Anmeldung und die Namen der angemeldeten Personen, die älteste zuerst (S1);
    ohne Anmeldungen ein Satz (S2). Seit #358 unter den Kacheln die Kachel „Einladungstext“ über die ganze Breite
    (Zielbild von #356, Ansicht 6). Seit #360 neben „Grunddaten“ die Kachel „Anmeldung“ mit der Zeitleiste der Fristen.
    Auf Wunsch mit offenem Dialog; mit dem Editor im Dialog lädt die Seite Trix.
    """
    registrations = [{
        "contact": name_of(registration.contact),
        "names": ", ".join(person.shown_name for person in registration.shown_persons),
        "href": reverse("registration_page", args=[registration.key]),
    } for registration in request.rights.event_registrations(entry)]
    now = timezone.now()
    state = entry.status_at(now)
    parts = request.rights.audience_of(entry)
    return render(request, "core/veranstaltung.html", {
        "event": entry,
        "head_line": with_location(period(entry), entry, address=True),
        "state_label": event_texts.STATE_LABEL,
        "state_mark": state_mark(state),
        "state_sentence": state_sentence(entry, state, now),
        "publish_switch": publish_switch(entry, now),
        "calendar": calendar_sheets(entry),
        "basics_title": event_texts.BASICS,
        "basics_edit": event_texts.BASICS_EDIT,
        "edit_href": reverse("event_edit", args=[entry.key]),
        "invitation": invitation_tile(entry, reverse("event_edit_invitation", args=[entry.key]),
                                      event_texts.INVITATION_EDIT),
        "signup_title": event_texts.SIGNUP,
        "signup_edit": event_texts.SIGNUP_EDIT,
        "signup_href": reverse("event_edit_deadlines", args=[entry.key]),
        "timeline": deadline_timeline(entry, timezone.localtime(now).date()),
        "audience": audience_tile(parts, reverse("event_edit_audience", args=[entry.key]), event_texts.AUDIENCE_CHANGE,
                                  published=entry.published, warn=entry.lacks_audience(now, parts)),
        "registrations": registrations,
        "registrations_title": event_texts.REGISTRATIONS,
        "no_registrations": event_texts.NO_REGISTRATIONS,
        "dialog": dialog,
        "editor_page": bool(dialog and dialog.get("invitation_form")),
    })


def _event_dialog(form: EventForm, action: str, close_href: str, entry, hidden: tuple = (),
                  conflict: str = "", search_action: str | None = None, found: dict | None = None) -> dict:
    """Der Dialog des Stifts „… bearbeiten“: Name, Beginn, Ende, Ort und der blaue Knopf „Speichern“.

    Fragt das Formular nach der Dauer, steht unter Beginn und Ende der Schalter „Ja, die Dauer stimmt“ (#379,
    AG4). `conflict` ist der Satz, wenn inzwischen jemand anderes gespeichert hat; er steht oben im Dialog (AG7). Unter
    dem Ort steht das Adressfeld (#163), mit `search_action` mit „Adresse suchen“ und `found` dem Ergebnis der Suche.
    Bis #380 gab es denselben Dialog auch zum Erstellen; seitdem ist das Schritt 1 des Ablaufs.
    """
    return {
        "title": event_texts.EDIT_TITLE % {"event": entry.name},
        "close_href": close_href,
        "confirm_action": action,
        "confirm_label": event_texts.SAVE_BUTTON,
        "confirm_primary": True,
        "form_id": "f-dialog",
        # Die Meldungen am Feld kommen vom Tool, nicht als Blase des Browsers (wie #117 und #296).
        "novalidate": True,
        "event_form": form,
        "asks_duration": bool(form.duration_question),
        "conflict": conflict,
        "hidden": list(hidden),
        "address": address_field("f-dialog", search_action, found),
        "place_title": event_texts.PLACE,
    }


@checks_rights(*EVENT_ROWS)
def events(request: HttpRequest) -> HttpResponse:
    """Die Liste „Veranstaltungen“: unter „Von mir geleitet“ die Veranstaltungen, die die Person leitet, nach Beginn (V5).

    Den Bereich hat, wer eine Zuordnung hat oder mindestens eine Veranstaltung leitet; sonst „kein Zugriff“.
    Ohne eigene Veranstaltung steht dort „Du leitest noch keine Veranstaltung.“
    """
    request.rights.require_section(request.rights.sees_events())
    if request.method not in READING:
        raise Http404
    return _events_page(request)


@checks_rights(*EVENT_CREATE_ROWS)
# Wie `never_cache`, aber ohne die Kopfzeile „Expires“ mit der Uhrzeit: Seiten ohne Kennung antworten sonst je nach
# Sekunde anders, und der Vergleich echter mit erfundenen Kennungen in tests/test_nicht_gefunden.py schlüge fehl.
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
def event_create(request: HttpRequest) -> HttpResponse:
    """„Veranstaltung erstellen“: Schritt 1 „Grunddaten“ einer neuen Veranstaltung; „Weiter“ speichert den Entwurf.

    Wer anlegt, leitet sie (VA-01, TEAM-01). Nur mit Zuordnung, sonst „kein Zugriff“, lesend wie beim Abschicken,
    auch wenn die Zuordnung endet, während Schritt 1 offen ist (VA-05, VG9, #380 BG5). Das Formular bekommt beim
    Öffnen eine eigene Kennung (`creation_key`), damit ein Doppelklick auf „Weiter“ nur einen Entwurf anlegt (VG8,
    BG1); eine in falscher Form ist „nicht gefunden“. Der Browser speichert die Seite nicht, sonst legte ein
    zweites Anlegen nach „Zurück“ im Browser stillschweigend nichts an. Die Uhrzeiten sind beim Öffnen mit 18:00
    und 12:00 vorausgefüllt (#379, A4). Danach geht es ohne Meldung zur Zusammenfassung (#380, B1); bei einem
    Fehler bleibt Schritt 1 mit den Eingaben und dem Fehler am Feld stehen, und nichts wird gespeichert (BG3).
    """
    rights = request.rights
    rights.require_section(rights.may_create_event())
    if request.method == "POST":
        creation_key = request.POST.get("creation_key", "")
        if not is_key(creation_key):
            raise Http404
        form = EventForm(request.POST, form_id=STEP_FORM)
        if form.is_valid():
            entry = rights.create_event(form.cleaned_data, creation_key)
            return redirect("event_create_invitation", event=entry.key)
    elif request.method in READING:
        form, creation_key = EventForm.for_create(form_id=STEP_FORM), new_key()
    else:
        raise Http404
    return _create_page(request, 1, form=form, hidden=[("creation_key", creation_key)])


@checks_rights(*EVENT_PAGE_ROWS)
def event_page(request: HttpRequest, event: str) -> HttpResponse:
    """Die Leitungsseite einer Veranstaltung, nur für ihre Veranstaltungsleitung (VA-02, VA-03, #379).

    Eine Zuordnung braucht es zum Ansehen in P2 nicht (V4). Einen Knopf zum Löschen gibt es nicht (VA-04).
    """
    entry = request.rights.event(event)
    if request.method not in READING:
        raise Http404
    return _event_page(request, entry)


@checks_rights(*EVENT_PAGE_ROWS)
def event_edit(request: HttpRequest, event: str) -> HttpResponse:
    """Dialog des Stifts der Kachel „Grunddaten“ zeigen und die Grunddaten speichern, mit denselben Prüfungen (VA-02).

    Nur die Veranstaltungsleitung, auch ohne Zuordnung (V4); sonst „nicht gefunden“ (VA-03). Der Dialog schickt
    den Stand beim Öffnen mit (`version`); hat inzwischen jemand gespeichert, auch in einem zweiten Fenster,
    zeigt er den neuen Stand mit dem Satz aus AG7 und überschreibt nichts (#379); mit genau den gespeicherten
    Angaben, etwa beim Doppelklick, gilt das als gespeichert (#391). Danach geht es zur
    Leitungsseite mit der kurzen Meldung; bei einem Fehler bleibt der Dialog mit den Eingaben offen, und nichts
    wird gespeichert.
    """
    rights = request.rights
    entry = rights.event(event)
    conflict = ""
    if request.method == "POST":
        version = request.POST.get("version", "")
        form = EventForm(request.POST, before=entry)
        if form.is_valid():
            done, entry, text = rights.edit_event(event, form.cleaned_data, version)
            if done:
                saved_once(request, text)
                return redirect("event_page", event=entry.key)
            form, version, conflict = _event_form_of(entry), entry.version, text
    elif request.method in READING:
        form, version = _event_form_of(entry), entry.version
    else:
        raise Http404
    dialog = _event_dialog(form, action=request.path, close_href=reverse("event_page", args=[entry.key]), entry=entry,
                           hidden=[("version", version)], conflict=conflict, search_action=_edit_search(rights, entry))
    return _event_page(request, entry, dialog)


def _invitation_dialog(entry, form: InvitationForm, version, conflict: str = "") -> dict:
    """Der Dialog „Einladungstext bearbeiten“ (#358, Frage 8): in der breiten Form des Bausteins „Dialog“ (N2).

    Darunter der Name der Veranstaltung, darin der Editor mit dem ganzen Text, unten „Abbrechen“ und der dunkelblaue
    Knopf „Speichern“. Hat inzwischen jemand anderes gespeichert, steht der Satz aus G2 als Warnung oben im Dialog,
    und der eigene Text bleibt im Editor (Nachklärung, „Hinweis inzwischen geändert“).
    """
    return {
        "title": event_texts.INVITATION_EDIT,
        "subtitle": entry.name,
        "close_href": reverse("event_page", args=[entry.key]),
        "confirm_action": reverse("event_edit_invitation", args=[entry.key]),
        "confirm_label": event_texts.SAVE_BUTTON,
        "confirm_primary": True,
        "form_id": "f-dialog",
        "novalidate": True,
        "wide": True,
        "invitation_form": form,
        "conflict": conflict,
        "hidden": [("invitation_version", version)],
    }


@checks_rights(*EVENT_PAGE_ROWS)
@with_editor
def event_edit_invitation(request: HttpRequest, event: str) -> HttpResponse:
    """Dialog des Stifts der Kachel „Einladungstext“ zeigen und den Einladungstext speichern (VA-02 seit #358).

    Nur die Veranstaltungsleitung, auch während die Veranstaltung läuft: Die Prüfung „Beginn in der Vergangenheit“
    gehört zu den Grunddaten und greift hier nicht (G8). Alle anderen bekommen „nicht gefunden“ (VA-03, V2 bis V4).
    Danach geht es zur Leitungsseite mit der kurzen Meldung (#186); bei einem Fehler oder wenn inzwischen jemand
    anderes gespeichert hat (G2), bleibt der Dialog mit dem eigenen, bereinigten Text offen, und nichts wird
    gespeichert. Abbrechen, × und Escape führen ohne Änderung zur Leitungsseite (G7).
    """
    rights = request.rights
    entry = rights.event(event)
    conflict = ""
    if request.method == "POST":
        version = request.POST.get("invitation_version", "")
        form = InvitationForm(request.POST, form_id="f-dialog")
        if form.is_valid():
            done, entry, text = rights.edit_invitation(event, form.cleaned_data["invitation_text"], version)
            if done:
                saved_once(request, text)
                return redirect("event_page", event=entry.key)
            version, conflict = entry.invitation_version, text
    elif request.method in READING:
        form, version = invitation_form_of(entry, "f-dialog"), entry.invitation_version
    else:
        raise Http404
    return _event_page(request, entry, _invitation_dialog(entry, form, version, conflict))


def _deadlines_dialog(entry, form: DeadlinesForm, version, conflict: str = "") -> dict:
    """Der Dialog „Anmeldung bearbeiten“ (#360): darunter der Name, darin die drei Fristen, unten „Speichern“.

    Hat inzwischen jemand gespeichert, steht der Satz aus #379 (AG7) als Fehler oben, und der Dialog zeigt den neuen
    Stand (FG7).
    """
    return {
        "title": event_texts.SIGNUP_EDIT,
        "subtitle": entry.name,
        "close_href": reverse("event_page", args=[entry.key]),
        "confirm_action": reverse("event_edit_deadlines", args=[entry.key]),
        "confirm_label": event_texts.SAVE_BUTTON,
        "confirm_primary": True,
        "form_id": "f-dialog",
        "novalidate": True,
        "deadlines_form": form,
        "conflict": conflict,
        "hidden": [("deadlines_version", version)],
    }


@checks_rights(*EVENT_PAGE_ROWS)
def event_edit_deadlines(request: HttpRequest, event: str) -> HttpResponse:
    """Dialog des Stifts der Kachel „Anmeldung“ zeigen und die Fristen speichern (VA-02 seit #360).

    Jede Veranstaltungsleitung, auch nach dem Veröffentlichen (VER-09); alle anderen bekommen „nicht gefunden“ (VA-03,
    FV1). Danach geht es zur Leitungsseite mit „Die Fristen von … sind gespeichert.“; bei einem Fehler bleibt der
    Dialog mit den Eingaben und dem Fehler am Feld offen, und nichts wird gespeichert. Hat inzwischen jemand gespeichert
    (FG7), zeigt er den neuen Stand mit dem Satz aus #379 (AG7).
    """
    rights = request.rights
    entry = rights.event(event)
    conflict = ""
    if request.method == "POST":
        version = request.POST.get("deadlines_version", "")
        form = DeadlinesForm(request.POST, start=entry.start, form_id="f-dialog")
        if form.is_valid():
            done, entry, text = rights.edit_deadlines(event, form.cleaned_data, version)
            if done:
                saved_once(request, text)
                return redirect("event_page", event=entry.key)
            form, version, conflict = DeadlinesForm.of(entry, "f-dialog"), entry.deadlines_version, text
    elif request.method in READING:
        form, version = DeadlinesForm.of(entry, "f-dialog"), entry.deadlines_version
    else:
        raise Http404
    return _event_page(request, entry, _deadlines_dialog(entry, form, version, conflict))


# Teilnahmekreis (#387, Teil A von #361): wer die Kachel, Schritt 3 und den Dialog „Teilnahmekreis festlegen“ sieht und
# was darin wählbar ist (TK-01 bis TK-05, TK-07). Alles kommt über `Rights.audience_options()` und
# `Rights.edit_audience()`; Seiten lesen keine Organisationen selbst aus der Datenbank.
AUDIENCE_ROWS = ("TK-01", "TK-02", "TK-03", "TK-04", "TK-05", "TK-07")


AUDIENCE_SYMBOLS = {AudiencePart.Kind.ALL: "welt", AudiencePart.Kind.UNIT: "organisation", AudiencePart.Kind.ROLE: "rolle"}
# Die Stelle von Schritt 3 und der Kachel, wohin „Übernehmen“ und × zurückführen (Muster „Zurück aus einem Dialog“).
AUDIENCE_ID = "teilnahmekreis"


def audience_mark(part: AudiencePart, options: AudienceOptions | None = None) -> dict:
    """Eine Marke des Bausteins „Kreisauswahl“: Symbol, Name, bei Gruppen die Organisation darüber (Zielbild, Ansicht 3).

    Mit `options` ist sie grau gestrichelt, wenn die Person sie selbst nicht hinzufügen dürfte (#361, Frage 6).
    """
    if part.kind == AudiencePart.Kind.UNIT:
        label = unit_label(part.unit)
        parent = part.unit.parent if part.unit.kind == Unit.Kind.GROUP else None
        note = unit_label(parent) if parent is not None else ""
    elif part.kind == AudiencePart.Kind.ROLE:
        label, note = str(event_texts.AUDIENCE_ROLE_NAMES[part.role]), ""
    else:
        label, note = str(event_texts.AUDIENCE_ALL), ""
    token = part.token
    return {"token": token, "label": label, "note": note, "symbol": AUDIENCE_SYMBOLS[part.kind],
            "foreign": options is not None and token not in options.tokens,
            "remove_label": event_texts.AUDIENCE_REMOVE % {"part": label}}


def audience_marks(parts, options: AudienceOptions | None = None) -> list[dict]:
    """Die Marken in fester Reihenfolge: „Alle“, dann Organisationen nach dem Alphabet, dann Rollen wie im Dialog."""
    order = {AudiencePart.Kind.ALL: 0, AudiencePart.Kind.UNIT: 1, AudiencePart.Kind.ROLE: 2}
    roles = list(AUDIENCE_ROLES)

    def key(part):
        return (order[part.kind], roles.index(part.role) if part.role in roles else 0,
                alphabetical(unit_label(part.unit)) if part.unit_id else "")

    return [audience_mark(part, options) for part in sorted(parts, key=key)]


def audience_tile(parts, edit_href: str, edit_label, published: bool = False, warn: bool = False) -> dict:
    """Was die Kachel „Teilnahmekreis“ (Leitungsseite, Zusammenfassung) zeigt: Marken ohne × oder „Noch nicht festgelegt“
    mit „Zum Veröffentlichen nötig.“ (Zielbild, Ansicht 5; TG1, TG2); den Satz nicht bei einer Veranstaltung, die schon
    vor #387 veröffentlicht war (Befund G3). Mit `warn` steht darüber die Warnung, dass er leer ist (#451)."""
    warning = {"title": event_texts.AUDIENCE_EMPTY_TITLE, "text": event_texts.AUDIENCE_EMPTY_TEXT} if warn else None
    return {"title": event_texts.AUDIENCE, "heading_id": "h-teilnahmekreis", "anchor": AUDIENCE_ID,
            "edit_href": edit_href, "edit_label": edit_label, "warning": warning,
            "field": {"sentence": event_texts.AUDIENCE_TILE_TEXT, "parts": audience_marks(parts),
                      "empty": event_texts.AUDIENCE_NOT_SET, "needed": "" if published else event_texts.AUDIENCE_NEEDED}}


def audience_step_area(parts, form_id: str = STEP_FORM) -> dict:
    """Die Fläche „Teilnahmekreis“ in Schritt 3 unter den Fristen (Zielbild, Ansichten 1 und 3; eigene Fläche seit der
    Vorschau, Sebastian, 28.11.2026): „Festlegen“ oder „Ändern“ und die Marken mit ×; beide Knöpfe speichern zuerst die
    Fristen wie „Weiter“."""
    return {"title": event_texts.AUDIENCE, "heading_id": "h-teilnahmekreis", "anchor": AUDIENCE_ID,
            "field": {"sentence": event_texts.AUDIENCE_STEP_TEXT, "parts": audience_marks(parts), "removable": True,
                      "form_id": form_id, "empty": event_texts.AUDIENCE_NOT_SET,
                      "action_label": event_texts.AUDIENCE_CHANGE_SHORT if parts else event_texts.AUDIENCE_SET,
                      "action_symbol": "stift" if parts else "plus"}}


def _audience_choice(options: AudienceOptions, selected: dict, search: str, notes: list[tuple[str, str]],
                     form_id: str = "f-dialog", auto_id: str = "id_%s") -> dict:
    """Was der Dialog „Teilnahmekreis festlegen“ zeigt (Baustein „Kreisauswahl“, Zielbild Ansichten 2, 4, 4b und 6).

    `selected` sind die gewählten Bausteine je Kennung, `search` der Text aus „Organisation suchen“: Ohne Skript blendet
    er aus, was nicht passt, außer den Organisationen darüber zur Orientierung; ausgeblendete Häkchen bleiben (TG9).
    Unter einer gewählten Organisation steht alles als „mit dabei“. Listen und die Fläche „Alle“ gibt es nur, wenn die
    Person dort etwas wählen darf; Gewähltes, das sie nicht wählen dürfte, steht als verstecktes Feld und als graue Marke.
    """
    chosen_units = {part.unit_id for part in selected.values() if part.kind == AudiencePart.Kind.UNIT}
    needle = alphabetical(search.strip())

    def item(unit, depth, above, matching, tokens) -> dict:
        token = audience_token(unit)
        included = token not in selected and any(pk in chosen_units for pk in above)
        label = unit_label(unit)
        parent = tokens.get(unit.parent_id) if unit.kind == Unit.Kind.GROUP else None
        return {"token": token, "label": label, "level": min(depth, 4), "checked": token in selected,
                "included": included, "hidden": bool(needle) and unit.pk not in matching,
                "above": " ".join(tokens[pk][0] for pk in above if pk in tokens),
                "note": parent[1] if parent else "", "symbol": "organisation",
                "remove_label": event_texts.AUDIENCE_REMOVE % {"part": label}}

    groups = []
    for association, entries in options.trees:
        matching = set()
        tokens = {unit.pk: (audience_token(unit), unit_label(unit)) for unit, _depth, _above in entries}
        for unit, _depth, above in entries:
            if needle in alphabetical(unit_label(unit)):
                matching |= {unit.pk, *above}
        groups.append({"title": event_texts.AUDIENCE_OWN_ASSOCIATION % {"association": association.name},
                       "items": [item(unit, depth, above, matching, tokens) for unit, depth, above in entries]})
    if options.others:
        matching = {unit.pk for unit in options.others if needle in alphabetical(unit_label(unit))}
        groups.append({"title": event_texts.AUDIENCE_OTHER_ASSOCIATIONS,
                       "items": [item(unit, 0, (), matching, {}) for unit in options.others]})
    # Gezählt wird nur, was ein Kästchen hat, wie im Skript (Befund G1); Fremdes steht nur als verstecktes Feld da.
    count = {kind: sum(part.kind == kind and token in options.tokens for token, part in selected.items())
             for kind in AudiencePart.Kind}
    marks = audience_marks(selected.values(), options)
    foreign = [mark for mark in marks if mark["foreign"]]
    if foreign:
        names = listed([f"„{mark['label']}“" for mark in foreign])
        notes = [*notes, ("info", str(event_texts.AUDIENCE_FOREIGN % {"parts": names}))]
    roles = [{"token": f"{AudiencePart.Kind.ROLE}-{kind}", "label": event_texts.AUDIENCE_ROLE_NAMES[kind],
              "checked": f"{AudiencePart.Kind.ROLE}-{kind}" in selected, "symbol": "rolle",
              "remove_label": event_texts.AUDIENCE_REMOVE % {"part": event_texts.AUDIENCE_ROLE_NAMES[kind]}}
             for kind in options.role_kinds]
    return {
        "intro": event_texts.AUDIENCE_INTRO,
        "notes": notes,
        "form_id": form_id,
        "all": {"token": str(AudiencePart.Kind.ALL), "label": event_texts.AUDIENCE_ALL,
                "text": event_texts.AUDIENCE_ALL_TEXT,
                "remove_label": event_texts.AUDIENCE_REMOVE % {"part": event_texts.AUDIENCE_ALL},
                "checked": str(AudiencePart.Kind.ALL) in selected} if options.everyone else None,
        "units": {"title": event_texts.AUDIENCE_UNITS, "groups": groups,
                  "count": event_texts.AUDIENCE_COUNT % {"count": count[AudiencePart.Kind.UNIT]},
                  "counted": count[AudiencePart.Kind.UNIT],
                  "search": AudienceSearchForm(initial={"suche": search}, form_id=form_id, auto_id=auto_id),
                  "search_button": event_texts.AUDIENCE_SEARCH_BUTTON,
                  "no_hits": event_texts.AUDIENCE_NO_HITS,
                  "nothing_found": bool(needle) and all(entry["hidden"] for group in groups for entry in group["items"]),
                  } if groups else None,
        "roles": {"title": event_texts.AUDIENCE_ROLES, "subtitle": event_texts.AUDIENCE_ROLES_EVERYWHERE,
                  "items": roles, "count": event_texts.AUDIENCE_COUNT % {"count": count[AudiencePart.Kind.ROLE]},
                  "counted": count[AudiencePart.Kind.ROLE]} if roles else None,
        "included_label": event_texts.AUDIENCE_INCLUDED,
        "chosen_label": event_texts.AUDIENCE_CHOSEN,
        "nothing_chosen": event_texts.AUDIENCE_NOTHING_CHOSEN,
        "chosen": marks,
        "hidden_tokens": [mark["token"] for mark in marks if mark["foreign"]],
    }


def _audience_dialog(entry, options, selected: dict, stored: bool, version, close_href: str, action: str,
                     search: str = "", notes: tuple = (), form_id: str = "f-dialog", auto_id: str = "id_%s") -> dict:
    """Der Dialog „Teilnahmekreis festlegen“ in der breiten Form des Bausteins „Dialog“ (N2), unten „Übernehmen“.

    Mit gespeichertem Teilnahmekreis heißt er „Teilnahmekreis ändern“ (Zielbild, Ansicht 6). `notes` sind Meldungen
    oben im Dialog als Paare aus Art und Satz, etwa eine Ablehnung des Servers.
    """
    return {
        "title": event_texts.AUDIENCE_CHANGE if stored else event_texts.AUDIENCE_DIALOG,
        "subtitle": entry.name,
        "close_href": close_href,
        "confirm_action": action,
        "confirm_label": event_texts.AUDIENCE_APPLY,
        "confirm_primary": True,
        "form_id": form_id,
        "novalidate": True,
        "wide": True,
        "hidden": [("audience_version", version)],
        "choice": _audience_choice(options, selected, search, list(notes), form_id, auto_id),
    }


def _audience_confirm(entry, outcome, tokens: list[str], version, close_href: str, action: str) -> dict:
    """Die Rückfrage „Teilnahmekreis jetzt ändern?“ bei einer veröffentlichten Veranstaltung (Frage 5, T7, Ansicht 7).

    Sie nennt, was neu dazukommt und was wegfällt, als Bausteine, nie als Personen; „Ändern“ schickt dieselbe Auswahl
    mit dem Stand beim Öffnen und „bestaetigt“ ab.
    """
    return {
        "title": event_texts.AUDIENCE_CONFIRM_QUESTION,
        "text": event_texts.AUDIENCE_CONFIRM_TEXT % {"event": entry.name},
        "close_href": close_href,
        "confirm_action": action,
        "confirm_label": event_texts.AUDIENCE_CONFIRM_BUTTON,
        "confirm_primary": True,
        "hidden": [*[("auswahl", token) for token in tokens], ("audience_version", version), ("bestaetigt", "1")],
        "audience_confirm": {
            "added_label": event_texts.AUDIENCE_ADDED, "added": audience_marks(outcome.added),
            "removed_label": event_texts.AUDIENCE_REMOVED, "removed": audience_marks(outcome.removed),
            "nobody": event_texts.AUDIENCE_NOBODY,
        },
    }


def _audience_request(request: HttpRequest, event: str, entry, close_href: str, done_href: str, show):
    """Dialog „Teilnahmekreis festlegen“ zeigen, suchen, Marken entfernen und speichern, für Kachel und Schritt 3 (#387).

    Lesend der gespeicherte Stand. Abgeschickt mit „Suchen“ oder einem × unter „Gewählt:“ kommt derselbe Dialog mit den
    Häkchen aus dem Formular, ohne zu speichern (TG9, ohne Skript). „Übernehmen“ speichert über
    `Rights.edit_audience()`: danach zu `done_href`; ist die Veranstaltung veröffentlicht und ändert sich etwas, kommt
    zuerst die Rückfrage (T7); lehnt der Server ab, kommt der Dialog mit dem gespeicherten Stand und dem Satz dazu
    (TV1 bis TV3, TV6), hat inzwischen jemand gespeichert, mit dem neuen Stand (TG5). `show` zeigt die Seite mit dem
    Dialog.
    """
    rights = request.rights
    options = rights.audience_options()

    def stored_parts():
        return {part.token: part for part in rights.audience_of(entry)}

    def dialog(stored, selected, version, search="", notes=()):
        return show(_audience_dialog(entry, options, selected, bool(stored), version, close_href, request.path, search,
                                     notes))

    if request.method in READING:
        stored = stored_parts()
        return dialog(stored, stored, entry.audience_version)
    if request.method != "POST":
        raise Http404
    tokens = request.POST.getlist("auswahl")
    version = request.POST.get("audience_version", "")
    if "suchen" in request.POST or "weg" in request.POST:
        # Nur, was die Person wählen darf oder was schon gespeichert ist; alles andere fällt still weg, auch eine
        # Kennung, die es nicht gibt, damit die Antwort keine fremden Namen zeigt und nichts verrät (Befund H1).
        stored = stored_parts()
        removed = request.POST.get("weg")
        kept = [token for token in tokens if token != removed and (token in options.tokens or token in stored)]
        return dialog(stored, audience_parts_from(kept) or {}, version, request.POST.get("suche", "")[:100])
    outcome = rights.edit_audience(event, tokens, version, confirmed=request.POST.get("bestaetigt") == "1")
    if outcome.outcome == "saved":
        return redirect(done_href(outcome.text))
    if outcome.outcome == "confirm":
        return show(_audience_confirm(outcome.entry, outcome, tokens, version, close_href, request.path))
    stored = stored_parts()
    if outcome.outcome == "conflict":
        return dialog(stored, stored, outcome.entry.audience_version, notes=[("error", outcome.text)])
    return dialog(stored, stored, version, notes=[("error", outcome.text)])


@checks_rights(*EVENT_PAGE_ROWS, *AUDIENCE_ROWS)
def event_edit_audience(request: HttpRequest, event: str) -> HttpResponse:
    """Dialog des Stifts der Kachel „Teilnahmekreis“ (#387, TK-04): festlegen und ändern, auch nach dem Veröffentlichen.

    Jede Veranstaltungsleitung, auch ohne Zuordnung (dann nur entfernen, TG4); alle anderen bekommen „nicht gefunden“
    (TK-05, TV4). Danach geht es zur Kachel mit „Der Teilnahmekreis von … ist gespeichert.“
    """
    entry = request.rights.event(event)
    page = reverse("event_page", args=[entry.key])

    def done(text):
        saved_once(request, text)
        return f"{page}#{AUDIENCE_ID}"

    return _audience_request(request, event, entry, f"{page}#{AUDIENCE_ID}", done,
                             lambda dialog: _event_page(request, entry, dialog))


def _publish_dialog(entry, publish: bool, error: str = "", without_audience: bool = False) -> dict:
    """Die Rückfrage des Schalters „Veröffentlicht“ (#359, Ansichten 6b und 6d; Baustein „Dialog“).

    Veröffentlichen mit dunkelblauem Knopf, Zurücknehmen mit rotem, weil es etwas wegnimmt. × und „Abbrechen“
    führen zum Schalter zurück. `error` ist die Ablehnung des Servers; sie steht oben im Dialog (ZV1, ZV2, ZG4).
    """
    names = {"event": entry.name}
    if publish and without_audience:
        # Ohne Teilnahmekreis statt „Veröffentlichen“ der Knopf „Teilnahmekreis festlegen“ (#387, TV5, Ansicht 8).
        return {
            "title": event_texts.PUBLISH_QUESTION % names,
            "error": error or str(event_texts.NO_AUDIENCE % names),
            "close_href": f"{reverse('event_page', args=[entry.key])}#{SWITCH_ID}",
            "confirm_action": reverse("event_publish", args=[entry.key]),
            "confirm_label": event_texts.AUDIENCE_DIALOG,
            "confirm_primary": True,
            "hidden": [("teilnahmekreis", "festlegen")],
            "publish_question": True,
        }
    question, text, label, target = (
        (event_texts.PUBLISH_QUESTION, event_texts.PUBLISH_TEXT, event_texts.PUBLISH_BUTTON, "event_publish")
        if publish else
        (event_texts.WITHDRAW_QUESTION, event_texts.WITHDRAW_TEXT, event_texts.WITHDRAW_BUTTON, "event_withdraw"))
    return {
        "title": question % names,
        "text": text,
        # Seit #360 nennt die Rückfrage beim Veröffentlichen, wann die Anmeldung öffnet und bis wann sie läuft.
        "signup_text": publish_signup_text(entry, timezone.now()) if publish else "",
        "error": error,
        "close_href": f"{reverse('event_page', args=[entry.key])}#{SWITCH_ID}",
        "confirm_action": reverse(target, args=[entry.key]),
        "confirm_label": label,
        "confirm_primary": publish,
        "publish_question": True,
    }


def _set_published(request: HttpRequest, event: str, publish: bool) -> HttpResponse:
    """Rückfrage zeigen und nach dem Bestätigen veröffentlichen oder zurücknehmen (VA-08, #359).

    Lesend zeigt sie die Leitungsseite mit der Rückfrage; abgeschickt schaltet sie in die Richtung der Adresse um,
    nie bloß um (ZG3). Danach geht es zum Schalter mit der kurzen Meldung, auch wenn es schon so war („schon …“, als
    Information). Lehnt der Server ab, bleibt die Rückfrage mit dem Satz als Fehler offen, und nichts ändert sich.
    Nur die Veranstaltungsleitung, sonst „nicht gefunden“ (VA-03); andere Anfragen ebenso.
    """
    rights = request.rights
    entry = rights.event(event)
    error = ""
    if request.method == "POST" and publish and "teilnahmekreis" in request.POST:
        return redirect("event_edit_audience", event=entry.key)
    if request.method == "POST":
        outcome, entry, text = rights.set_published(event, publish)
        if outcome != "refused":
            (messages.success if outcome == "done" else messages.info)(request, text)
            return redirect(f"{reverse('event_page', args=[entry.key])}#{SWITCH_ID}")
        error = text
    elif request.method not in READING:
        raise Http404
    without_audience = publish and not rights.audience_of(entry)
    return _event_page(request, entry, _publish_dialog(entry, publish, error, without_audience))


@checks_rights(*EVENT_PAGE_ROWS, "VA-08")
def event_publish(request: HttpRequest, event: str) -> HttpResponse:
    """Rückfrage „… veröffentlichen?“ und Veröffentlichen einer eigenen Veranstaltung (VA-08, #359)."""
    return _set_published(request, event, publish=True)


@checks_rights(*EVENT_PAGE_ROWS, "VA-08")
def event_withdraw(request: HttpRequest, event: str) -> HttpResponse:
    """Rückfrage „Veröffentlichung von … zurücknehmen?“ und Zurücknehmen (VA-08, #359)."""
    return _set_published(request, event, publish=False)


def _edit_search(rights, entry) -> str | None:
    """Wohin „Adresse suchen“ im Dialog des Stifts schickt; ohne Zuordnung gibt es den Knopf nicht (VA-07)."""
    return reverse("event_edit_address", args=[entry.key]) if rights.may_search_address() else None


def _steps(current: int) -> list[dict]:
    """Die Fortschrittsanzeige beim Anlegen (#380): je Schritt Nummer, Name und ob er erledigt oder der aktuelle ist.

    Spätere Issues fügen ihre Schritte zwischen „Grunddaten“ und „Zusammenfassung“ ein (#356, Tabelle); seit #358
    steht dort „Einladungstext“, seit #360 danach „Anmeldung“.
    """
    names = (event_texts.BASICS, event_texts.INVITATION, event_texts.SIGNUP, event_texts.STEP_SUMMARY)
    return [{"number": event_texts.STEP % {"number": number}, "name": name, "done": number < current,
             "current": number == current} for number, name in enumerate(names, start=1)]


# Die Schritte beim Anlegen (#380), seit #358 mit „Einladungstext“ und seit #360 mit „Anmeldung“ zwischen Grunddaten
# und Zusammenfassung.
BASICS_STEP, INVITATION_STEP, SIGNUP_STEP, SUMMARY_STEP = 1, 2, 3, 4


def _create_page(request: HttpRequest, step: int, entry=None, form=None, hidden: tuple = (),
                 conflict: str = "", dialog: dict | None = None, found: dict | None = None) -> HttpResponse:
    """Ein Schritt beim Anlegen (#380): Kopf, Fortschrittsanzeige, Inhalt und unten „Abbrechen“, „Zurück“ und „Weiter“.

    Schritt 1 „Grunddaten“ zeigt die Felder aus #379; ohne `entry` für eine neue Veranstaltung, sonst für den
    gespeicherten Entwurf (Ziel von „Zurück“ und dem Stift). „Abbrechen“ führt dort ohne Rückfrage zur Liste
    (B5). Schritt 2 „Einladungstext“ (#358) zeigt den Editor mit `form` (`InvitationForm`); „Zurück“ führt zu
    Schritt 1, „Abbrechen“ öffnet den Dialog „Anlegen abbrechen?“. Schritt 3 „Anmeldung“ (#360) zeigt die Gruppe
    „Fristen“ mit `form` (`DeadlinesForm`); „Zurück“ führt zu Schritt 2. Schritt 4 „Zusammenfassung“ zeigt die
    Grunddaten wie die Kachel der Leitungsseite, daneben die Anmeldung und darunter den Einladungstext, je mit dem
    Stift zu ihrem Schritt; „Abbrechen“ öffnet den Dialog „Anlegen abbrechen?“, „Zurück“ führt zu Schritt 3 (#29, Frage 4).
    In Schritt 1 steht unter dem Ort das Adressfeld (#163); `found` ist das Ergebnis von „Adresse suchen“. Das Formular
    geht immer an die Adresse des Schritts, auch wenn die Seite von der Suche kommt. `conflict` ist der Satz, wenn
    inzwischen ein zweites Fenster gespeichert hat: in Schritt 1 als Fehler (#379, AG7), in Schritt 2 als Warnung (G2).
    """
    context = {
        "title": entry.name if entry else event_texts.CREATE_TITLE,
        "head_line": event_texts.DRAFT_HEAD if entry else "",
        "steps": _steps(step),
        "step": step,
        "form_id": STEP_FORM,
        "cancel_label": event_texts.CANCEL,
        "back_label": event_texts.BACK,
        "dialog": dialog,
    }
    if step == BASICS_STEP:
        rights = request.rights
        action = reverse("event_create_basics", args=[entry.key]) if entry else reverse("event_create")
        search = None
        if rights.may_search_address():
            search = reverse("event_create_basics_address", args=[entry.key]) if entry else reverse("event_create_address")
        context.update({
            "action": action, "event_form": form, "asks_duration": bool(form.duration_question),
            "address": address_field(STEP_FORM, search, found), "place_title": event_texts.PLACE,
            "hidden": list(hidden), "conflict": conflict, "cancel_href": reverse("events"), "back_href": None,
            "submit_label": event_texts.NEXT,
        })
    elif step == SIGNUP_STEP:
        context.update({
            "action": reverse("event_create_registration", args=[entry.key]), "deadlines_form": form,
            "audience_area": audience_step_area(request.rights.audience_of(entry)),
            "deadlines_title": event_texts.DEADLINES, "hidden": list(hidden), "conflict": conflict,
            "cancel_href": reverse("event_create_cancel", args=[entry.key]),
            "back_href": reverse("event_create_invitation", args=[entry.key]), "submit_label": event_texts.NEXT,
        })
    elif step == INVITATION_STEP:
        context.update({
            "action": reverse("event_create_invitation", args=[entry.key]), "invitation_form": form,
            "hidden": list(hidden), "conflict": conflict, "editor_page": True,
            "cancel_href": reverse("event_create_cancel", args=[entry.key]),
            "back_href": reverse("event_create_basics", args=[entry.key]), "submit_label": event_texts.NEXT,
        })
    else:
        basics = reverse("event_create_basics", args=[entry.key])
        step_two = reverse("event_create_invitation", args=[entry.key])
        step_three = reverse("event_create_registration", args=[entry.key])
        context.update({
            "action": reverse("event_create_summary", args=[entry.key]), "calendar": calendar_sheets(entry),
            "basics_title": event_texts.BASICS, "basics_change": event_texts.BASICS_CHANGE, "basics_href": basics,
            "invitation": invitation_tile(entry, step_two, event_texts.INVITATION_CHANGE),
            "signup_title": event_texts.SIGNUP, "signup_change": event_texts.SIGNUP_CHANGE, "signup_href": step_three,
            "timeline": deadline_timeline(entry, timezone.localdate()),
            "audience": audience_tile(request.rights.audience_of(entry), step_three,
                                      event_texts.AUDIENCE_CHANGE),
            "cancel_href": reverse("event_create_cancel", args=[entry.key]), "back_href": step_three,
            "submit_label": event_texts.SAVE_EVENT,
        })
    return render(request, "core/veranstaltung_anlegen.html", context)


def _draft(request: HttpRequest, event: str):
    """Der Entwurf aus der Adresse, solange die Person ihn anlegt: (Entwurf, None).

    Ist das Anlegen beendet, (None, Weiterleitung zur Leitungsseite) (BV2). Ohne Leitung oder wenn eine andere
    Person anlegt, etwa für eine Mitleitung, „nicht gefunden“ (VA-06, BV1).
    """
    rights = request.rights
    entry = rights.event(event)
    if entry.creating_by_id is None:
        return None, redirect("event_page", event=entry.key)
    if not rights.is_creating(entry):
        raise Http404
    return entry, None


def _cancel_dialog(entry, deletable: bool) -> dict:
    """Der Dialog „Anlegen abbrechen?“ (#380, Zielbild Ansicht 5b) über der Zusammenfassung.

    Statt „Abbrechen“ unten „Entwurf löschen“ (rot) neben „Entwurf speichern“ (dunkelblau); darf die Person nicht
    löschen (Mitleitung, Anmeldung; BV3), nur „Entwurf speichern“. × und Esc führen zurück zur Zusammenfassung.
    """
    text = event_texts.CANCEL_TEXT if deletable else event_texts.CANCEL_TEXT_KEEP
    return {
        "title": event_texts.CANCEL_QUESTION,
        "text": text % {"event": entry.name},
        "close_href": reverse("event_create_summary", args=[entry.key]),
        "confirm_action": reverse("event_create_cancel", args=[entry.key]),
        "confirm_label": event_texts.SAVE_DRAFT,
        "confirm_primary": True,
        "no_cancel": True,
        "second_action": reverse("event_create_delete", args=[entry.key]) if deletable else None,
        "second_label": event_texts.DELETE_DRAFT,
    }


@checks_rights(*EVENT_CREATE_ROWS)
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
def event_create_basics(request: HttpRequest, event: str) -> HttpResponse:
    """Schritt 1 „Grunddaten“ eines gespeicherten Entwurfs, Ziel von „Zurück“ und dem Stift (#380, B2).

    Zeigt die gespeicherten Angaben; „Weiter“ speichert sie mit denselben Prüfungen wie der Stift der Leitungsseite
    und führt zur Zusammenfassung. Bei einem Fehler bleibt der Schritt mit den Eingaben stehen, und der Entwurf
    behält seine Angaben (BG4); hat inzwischen ein zweites Fenster gespeichert, zeigt er den neuen Stand mit dem
    Satz aus AG7 (#379), außer mit genau den gespeicherten Angaben (#391). Nur für die Person, die anlegt (`_draft()`).
    """
    entry, finished = _draft(request, event)
    if finished:
        return finished
    conflict = ""
    if request.method == "POST":
        version = request.POST.get("version", "")
        form = EventForm(request.POST, before=entry, form_id=STEP_FORM)
        if form.is_valid():
            done, entry, text = request.rights.edit_event(event, form.cleaned_data, version)
            if done:
                return redirect("event_create_invitation", event=entry.key)
            form, version, conflict = _event_form_of(entry, STEP_FORM), entry.version, text
    elif request.method in READING:
        form, version = _event_form_of(entry, STEP_FORM), entry.version
    else:
        raise Http404
    return _create_page(request, 1, entry=entry, form=form, hidden=[("version", version)], conflict=conflict)


@checks_rights(*EVENT_CREATE_ROWS)
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
@with_editor
def event_create_invitation(request: HttpRequest, event: str) -> HttpResponse:
    """Schritt 2 „Einladungstext“ beim Anlegen (#358): „Weiter“ speichert den Text und führt seit #360 zu Schritt 3.

    Freiwillig, auch leer (E2). Nur für die Person, die anlegt (`_draft()`), sonst „nicht gefunden“ (VA-06, #380 BV1);
    ist das Anlegen beendet, zur Leitungsseite (BV2). Gespeichert wird wie im Dialog des Stifts
    (`Rights.edit_invitation()`): bereinigt, höchstens 10.000 Zeichen, ohne ein zweites Fenster zu überschreiben (G2).
    Bei einem Fehler bleibt der Schritt mit dem bereinigten Text stehen. Der Browser speichert die Seite nicht, damit
    „Zurück“ im Browser nie einen alten Text zeigt.
    """
    entry, finished = _draft(request, event)
    if finished:
        return finished
    conflict = ""
    if request.method == "POST":
        version = request.POST.get("invitation_version", "")
        form = InvitationForm(request.POST)
        if form.is_valid():
            done, entry, text = request.rights.edit_invitation(event, form.cleaned_data["invitation_text"], version)
            if done:
                return redirect("event_create_registration", event=entry.key)
            version, conflict = entry.invitation_version, text
    elif request.method in READING:
        form, version = invitation_form_of(entry, STEP_FORM), entry.invitation_version
    else:
        raise Http404
    return _create_page(request, INVITATION_STEP, entry=entry, form=form,
                        hidden=[("invitation_version", version)], conflict=conflict)


@checks_rights(*EVENT_CREATE_ROWS)
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
def event_create_registration(request: HttpRequest, event: str) -> HttpResponse:
    """Schritt 3 „Anmeldung“ beim Anlegen (#360, Ansicht 4): „Weiter“ speichert die Fristen und führt zur Zusammenfassung.

    Die Fristen sind freiwillig; gespeichert wird wie im Dialog des Stifts (`Rights.edit_deadlines()`), mit denselben
    Prüfungen und ohne ein zweites Fenster zu überschreiben (FG7). Nur für die Person, die anlegt (`_draft()`), sonst
    „nicht gefunden“ (VA-06, #380 BV1); ist das Anlegen beendet, zur Leitungsseite (BV2). Bei einem Fehler bleibt der
    Schritt mit den Eingaben und dem Fehler am Feld stehen. Seit #387 steht darunter der Teilnahmekreis; „Festlegen“, „Ändern“
    und × speichern zuerst die Fristen wie „Weiter“ (`_after_step_three()`). Den Benachrichtigungskreis bringt #151.
    """
    entry, finished = _draft(request, event)
    if finished:
        return finished
    conflict = ""
    rights = request.rights
    audience_version = entry.audience_version
    if request.method == "POST":
        version = request.POST.get("deadlines_version", "")
        audience_version = request.POST.get("audience_version", "")
        form = DeadlinesForm(request.POST, start=entry.start, form_id=STEP_FORM)
        if form.is_valid():
            done, entry, text = rights.edit_deadlines(event, form.cleaned_data, version)
            if done:
                return _after_step_three(request, event, entry, audience_version)
            form, version, conflict = DeadlinesForm.of(entry, STEP_FORM), entry.deadlines_version, text
    elif request.method in READING:
        form, version = DeadlinesForm.of(entry, STEP_FORM), entry.deadlines_version
    else:
        raise Http404
    return _create_page(request, SIGNUP_STEP, entry=entry, form=form, conflict=conflict,
                        hidden=[("deadlines_version", version), ("audience_version", audience_version)])


def _after_step_three(request: HttpRequest, event: str, entry, audience_version) -> HttpResponse:
    """Wohin Schritt 3 nach dem Speichern der Fristen führt (#360, #387).

    „Festlegen“ oder „Ändern“ am Teilnahmekreis öffnet den Dialog, ein × an einer Marke entfernt sie gleich und zeigt
    Schritt 3 wieder (Zielbild, Ansicht 3); sonst, mit „Weiter“, zur Zusammenfassung. Lehnt der Server das Entfernen
    ab, etwa weil ein zweites Fenster inzwischen gespeichert hat, steht der Satz dazu über dem Schritt.
    """
    if "teilnahmekreis" in request.POST:
        return redirect("event_create_audience", event=entry.key)
    removal = request.POST.get("teilnahmekreis_weg")
    if removal is None:
        return redirect("event_create_summary", event=entry.key)
    rights = request.rights
    tokens = [part.token for part in rights.audience_of(entry) if part.token != removal]
    outcome = rights.edit_audience(event, tokens, audience_version)
    if outcome.outcome == "saved":
        return redirect(f"{reverse('event_create_registration', args=[entry.key])}#{AUDIENCE_ID}")
    entry = outcome.entry
    return _create_page(request, SIGNUP_STEP, entry=entry, form=DeadlinesForm.of(entry, STEP_FORM),
                        hidden=[("deadlines_version", entry.deadlines_version),
                                ("audience_version", entry.audience_version)],
                        conflict=outcome.text or str(event_texts.AUDIENCE_NOT_POSSIBLE))


@checks_rights(*EVENT_CREATE_ROWS, *AUDIENCE_ROWS)
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
def event_create_audience(request: HttpRequest, event: str) -> HttpResponse:
    """Dialog „Teilnahmekreis festlegen“ über Schritt 3 beim Anlegen (#387, Zielbild Ansichten 2 und 4).

    Nur für die Person, die anlegt (`_draft()`), sonst „nicht gefunden“ (VA-06, TV4); ist das Anlegen beendet, zur
    Leitungsseite. „Übernehmen“ speichert wie der Stift der Kachel und führt zurück zu Schritt 3, ohne Meldung wie die
    übrigen Schritte. Der Browser speichert die Seite nicht.
    """
    entry, finished = _draft(request, event)
    if finished:
        return finished
    step = f"{reverse('event_create_registration', args=[entry.key])}#{AUDIENCE_ID}"

    def show(dialog):
        return _create_page(request, SIGNUP_STEP, entry=entry, form=DeadlinesForm.of(entry, STEP_FORM),
                            hidden=[("deadlines_version", entry.deadlines_version),
                                    ("audience_version", entry.audience_version)], dialog=dialog)

    return _audience_request(request, event, entry, step, lambda _text: step, show)


@checks_rights(*EVENT_CREATE_ROWS)
def event_create_summary(request: HttpRequest, event: str) -> HttpResponse:
    """Die Zusammenfassung beim Anlegen; „Veranstaltung speichern“ beendet das Anlegen (#380, B1).

    Danach geht es zur Leitungsseite mit „… ist als Entwurf gespeichert. Nur die Leitung sieht die Veranstaltung.“;
    veröffentlicht wird nur dort (#359). Nur für die Person, die anlegt (`_draft()`), auch ohne Zuordnung (BG5).
    """
    entry, finished = _draft(request, event)
    if finished:
        return finished
    if request.method == "POST":
        entry, now = request.rights.finish_creating(event)
        if now:
            messages.success(request, event_texts.SAVED_AS_DRAFT % {"event": entry.name})
        return redirect("event_page", event=entry.key)
    if request.method not in READING:
        raise Http404
    return _create_page(request, SUMMARY_STEP, entry=entry)


@checks_rights(*EVENT_CREATE_ROWS)
def event_create_cancel(request: HttpRequest, event: str) -> HttpResponse:
    """Dialog „Anlegen abbrechen?“ über der Zusammenfassung; „Entwurf speichern“ beendet das Anlegen (#380, B4).

    Danach geht es zur Liste mit „… ist als Entwurf gespeichert. …“. „Entwurf löschen“ schickt an
    `event_create_delete()`. Nur für die Person, die anlegt (`_draft()`).
    """
    entry, finished = _draft(request, event)
    if finished:
        return finished
    rights = request.rights
    if request.method == "POST":
        entry, now = rights.finish_creating(event)
        if now:
            messages.success(request, event_texts.SAVED_AS_DRAFT % {"event": entry.name})
        return redirect("events")
    if request.method not in READING:
        raise Http404
    return _create_page(request, SUMMARY_STEP, entry=entry, dialog=_cancel_dialog(entry, rights.may_delete_draft(entry)))


@checks_rights(*EVENT_CREATE_ROWS)
def event_create_delete(request: HttpRequest, event: str) -> HttpResponse:
    """„Entwurf löschen“ im Dialog „Anlegen abbrechen?“: löscht den Entwurf und führt zur Liste (VA-06, #380, B3).

    Nur als Formular; lesend „nicht gefunden“. Nur die Person, die anlegt, als einzige Leitung und ohne Anmeldung
    (`Rights.delete_draft()`); sonst löscht die Anfrage nichts und führt zurück in den Dialog, der dann nur
    „Entwurf speichern“ bietet (BV3). Ist das Anlegen beendet, führt sie zur Leitungsseite (BV2). Ein zweites
    Abschicken, etwa ein Doppelklick, auch gleichzeitig, führt ohne Fehler zur Liste (BG2). Ohne Zuordnung und ohne
    weitere geleitete Veranstaltung gibt es die Liste danach nicht; dann führt es zur Startseite (BG5).
    """
    if request.method != "POST":
        raise Http404
    if event in request.session.get(DELETED_DRAFTS, []):
        return redirect(_after_deleting(request.rights))
    entry, finished = _draft(request, event)
    if finished:
        return finished
    rights = request.rights
    try:
        name = rights.delete_draft(event)
    except Http404:
        # Die Person hat sich eben über `_draft()` als die ausgewiesen, die anlegt; fehlt der Entwurf jetzt, hat ihn
        # ein gleichzeitiger zweiter Klick schon gelöscht (BG2, Befund B1 der unabhängigen Prüfung).
        return redirect(_after_deleting(rights))
    if name is None:
        return redirect("event_create_cancel", event=entry.key)
    messages.success(request, event_texts.DRAFT_DELETED % {"event": name})
    # Nur die letzten Kennungen; mehr braucht ein Doppelklick nicht.
    request.session[DELETED_DRAFTS] = [*request.session.get(DELETED_DRAFTS, [])[-9:], event]
    return redirect(_after_deleting(rights))


def _after_deleting(rights) -> str:
    """Wohin „Entwurf löschen“ führt: zur Liste; ohne Zuordnung und ohne geleitete Veranstaltung gibt es sie nicht mehr,
    dann zur Startseite, damit die kurze Meldung dort steht statt „kein Zugriff“ (BG5, Befund B2)."""
    return reverse("events") if rights.sees_events() else reverse("start")


# Adresse suchen (#163, VA-07). Je Formular mit Adressfeld eine eigene Adresse: Sie nimmt das ganze Formular an, sucht
# mit der Bezeichnung des Orts und den Adressfeldern oder übernimmt einen Treffer und zeigt dieselbe Seite wieder, mit
# allen Eingaben, ohne etwas zu prüfen oder zu speichern. So geht es auch ohne Skript (A9). Erlaubt nur mit Zuordnung
# und nur dort, wo die Person das Formular selbst öffnen darf; der Suchtext kommt nur per Formular (V4).
ADDRESS_SEARCH_ROWS = ("VA-07",)


def address_field(form_id: str, search_action: str | None, found: dict | None = None) -> dict:
    """Was der Baustein „Adressfeld“ (#163) neben den Feldern zeigt: „Adresse suchen“, Treffer und Meldung.

    `search_action` ist die Adresse der Suche; ohne sie fehlt der Knopf (ohne Zuordnung, VA-07). Nach der Suche bringt
    der Fokus auf Treffern oder Meldung die Seite dorthin (`autofocus`); eine Stelle „#…“ in der Adresse ginge nicht,
    weil der Browser dann keinen Fokus setzt. Am Handy stellt app.js die Seite genauer (#400, „Adressfeld am Handy“).
    """
    found = found or {}
    return {
        "form_id": form_id,
        "search_action": search_action or "",
        "hits": found.get("hits", []),
        "notice": found.get("notice"),
        "focus_results": found.get("focus_results", False),
    }


def _search_text(values: dict) -> str:
    """Der Suchtext aus der Bezeichnung des Orts und den Adressfeldern; leer, wenn er nicht reicht (#163, G3).

    Gesucht wird mit der Bezeichnung oder mit einer Straße und dazu PLZ oder Ort; mehr geht immer (Frage 6).
    """
    location, street, postal_code, city = (trimmed(values.get(name, "")) for name in
                                           ("location", "street", "postal_code", "city"))
    if not (location or (street and (postal_code or city))):
        return ""
    return ", ".join(filter(None, [location, street, " ".join(filter(None, [postal_code, city]))]))


def _hit(place) -> dict:
    """Ein Treffer für die Trefferliste in der Form „Ort“: Bezeichnung, Adresse in einer Zeile und der Treffer zum
    Übernehmen; dahinter das Bundesland, im Ausland das Land (Zielbild, Ansicht 2)."""
    region = STATE_NAMES.get(place.state, "") if place.country == GERMANY else COUNTRY_NAMES.get(place.country, "")
    line = ", ".join(filter(None, [place.street, f"{place.postal_code} {place.city}".strip(), str(region)]))
    return {"name": place.title, "line": line, "token": place_token(vars(place))}


def _searched_form(request: HttpRequest, form_id: str, before=None) -> tuple[EventForm, dict]:
    """„Adresse suchen“, „Übernehmen“ (#163) oder „Adresse leeren“ (#410): das Formular mit allen Eingaben und das
    Ergebnis für das Adressfeld.

    Mit `treffer` übernimmt es die Adresse des Treffers in die Adressfelder und merkt sich versteckt seine
    Koordinaten; die Bezeichnung bleibt, wie sie war (G6). Ein veränderter Treffer ändert nichts. Sonst sucht es, wenn
    die Angaben reichen (G3), bei OpenStreetMap und zeigt bis zu 5 Treffer, „Keine Adresse gefunden …“ (G1) oder
    „… nicht erreichbar …“ (G2). Danach liegt der Fokus bei Treffer oder Meldung, nach „Übernehmen“ auf der Straße.
    Mit `leeren` leert es die Adresse (ohne Skript; mit Skript leert app.js sie im Browser) und setzt den Fokus auf
    die Straße. `before` ist beim Bearbeiten die gespeicherte Veranstaltung: Mit ihr prüft das Skript beim Verlassen
    der Datumsfelder wie der Server nur Geändertes (#411, CA6).
    """
    values = {name: request.POST.get(name, "") for name in EventForm.base_fields if name != "duration_ok"}
    found = {}
    focus = ""
    if "leeren" in request.POST:
        # „Adresse leeren“ ohne Skript (#410, BA8): Straße, PLZ, Ort und Bundesland leer, das Land Deutschland, ohne
        # Koordinaten; die Bezeichnung bleibt. Es fragt OpenStreetMap nicht (BV3, BG5).
        values.update({name: "" for name in PLACE_PARTS}, country=GERMANY, coordinates="")
        focus = "street"
    elif "treffer" in request.POST:
        taken = place_from_token(request.POST["treffer"])
        if taken is not None:
            values.update({name: taken[name] for name in PLACE_PARTS}, coordinates=request.POST["treffer"])
            if taken["country"] not in COUNTRY_NAMES:
                values["country"] = request.POST.get("country", GERMANY)
            focus = "street"
    else:
        text = _search_text(values)
        country = values.get("country", "")
        if not text:
            found["notice"] = ("warning", address_texts.TOO_LITTLE)
        else:
            try:
                places = address_search.search(text, country if country in COUNTRY_NAMES and country != GERMANY else "")
            except address_search.Unavailable:
                found["notice"] = ("error", address_texts.UNAVAILABLE)
            else:
                found["hits"] = [_hit(place) for place in places]
                if not places:
                    found["notice"] = ("info", address_texts.NOTHING_FOUND)
        focus = "results"
    form = EventForm(initial=values, before=before, form_id=form_id)
    # Eine schon bestätigte Dauer bleibt bestätigt (A9, Befund B4 der unabhängigen Prüfung); geprüft wird sie erst beim
    # Speichern, mit derselben Regel wie sonst.
    confirmed = request.POST.get("duration_ok", "")
    if confirmed.isdigit():
        form.duration_question = int(confirmed)
        form.fields["duration_ok"].widget.attrs["value"] = confirmed
        form.initial["duration_ok"] = True
    form.fields["name"].widget.attrs.pop("autofocus", None)
    if focus == "street":
        form.fields["street"].widget.attrs["autofocus"] = True
    found["focus_results"] = focus == "results"
    return form, found


def _version(request: HttpRequest) -> str:
    """Der Stand, den das Formular beim Öffnen gezeigt hat, unverändert weitergereicht (#379, AG7)."""
    version = request.POST.get("version", "")
    return version if version.isdigit() else ""


@checks_rights(*EVENT_CREATE_ROWS, *ADDRESS_SEARCH_ROWS)
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
def event_create_address(request: HttpRequest) -> HttpResponse:
    """„Adresse suchen“ in Schritt 1 einer neuen Veranstaltung (#163, VA-07); nur mit Zuordnung, sonst „kein Zugriff“.

    Die Kennung des Formulars geht mit, damit „Weiter“ danach nur einen Entwurf anlegt (VG8). Lesend führt die Adresse
    zu Schritt 1 zurück, ohne zu suchen: Der Suchtext kommt nur per Formular, nie in der Adresse (V4).
    """
    rights = request.rights
    rights.require_section(rights.may_create_event())
    rights.require_section(rights.may_search_address())
    if request.method != "POST":
        return redirect("event_create")
    creation_key = request.POST.get("creation_key", "")
    if not is_key(creation_key):
        raise Http404
    form, found = _searched_form(request, STEP_FORM)
    return _create_page(request, 1, form=form, hidden=[("creation_key", creation_key)], found=found)


@checks_rights(*EVENT_CREATE_ROWS, *ADDRESS_SEARCH_ROWS)
@cache_control(max_age=0, no_cache=True, no_store=True, must_revalidate=True, private=True)
def event_create_basics_address(request: HttpRequest, event: str) -> HttpResponse:
    """„Adresse suchen“ in Schritt 1 eines gespeicherten Entwurfs (#163, VA-07); nur für die Person, die anlegt, mit
    Zuordnung, sonst „nicht gefunden“ (`_draft()`, VA-06). Lesend zurück zu Schritt 1 (V4)."""
    entry, finished = _draft(request, event)
    if finished:
        return finished
    request.rights.require_section(request.rights.may_search_address())
    if request.method != "POST":
        return redirect("event_create_basics", event=entry.key)
    form, found = _searched_form(request, STEP_FORM, before=entry)
    return _create_page(request, 1, entry=entry, form=form, hidden=[("version", _version(request))], found=found)


@checks_rights(*EVENT_PAGE_ROWS, *ADDRESS_SEARCH_ROWS)
def event_edit_address(request: HttpRequest, event: str) -> HttpResponse:
    """„Adresse suchen“ im Dialog des Stifts der Kachel „Grunddaten“ (#163, A7, VA-07).

    Nur die Veranstaltungsleitung mit Zuordnung; sonst „nicht gefunden“ wie ohne Eintrag (VA-03, V1). Lesend zurück
    zum Dialog (V4). Gespeichert wird erst mit „Speichern“ im Dialog, mit dem Stand beim Öffnen.
    """
    rights = request.rights
    entry = rights.event(event)
    rights.require_section(rights.may_search_address())
    if request.method != "POST":
        return redirect("event_edit", event=entry.key)
    form, found = _searched_form(request, "f-dialog", before=entry)
    dialog = _event_dialog(form, action=reverse("event_edit", args=[entry.key]),
                           close_href=reverse("event_page", args=[entry.key]), entry=entry,
                           hidden=[("version", _version(request))], search_action=_edit_search(rights, entry),
                           found=found)
    return _event_page(request, entry, dialog)


def _event_form_of(entry, form_id: str = "f-dialog") -> EventForm:
    """Die Felder mit den gespeicherten Grunddaten einer Veranstaltung, im Dialog des Stifts oder in Schritt 1 (#380).

    Seit #163 mit der Adresse; hat sie Koordinaten aus einem Treffer, gehen sie versteckt mit (`address_initial()`).
    """
    initial = {name: getattr(entry, name) for name in EVENT_FIELDS if name not in ("latitude", "longitude")}
    return EventForm(initial={**initial, **address_initial(entry)}, before=entry, form_id=form_id)


@checks_rights("AN-01", "AN-02", "AN-03", "AN-06")
def registration_page(request: HttpRequest, registration: str) -> HttpResponse:
    """Die Seite einer Anmeldung: Veranstaltung mit Zeitraum, Ansprechperson und die angemeldeten Personen (#101, S3).

    Nur für die Veranstaltungsleitung und die Ansprechperson, sonst „nicht gefunden“ (AN-01 bis AN-03); beide sehen
    dasselbe, nur führt der Name der Veranstaltung allein die Leitung zu deren Seite. Die Personen stehen mit Namen
    und Geburtsdatum aus der Kopie, bei Personen mit Konto ohne. Ändern, anlegen und löschen gibt es in P2 nicht
    (AN-06): Andere Anfragen als Lesen ergeben „nicht gefunden“.
    """
    rights = request.rights
    entry = rights.registration(registration)
    if request.method not in READING:
        raise Http404
    event = entry.event
    return render(request, "core/anmeldung.html", {
        "title": event_texts.REGISTRATION_TITLE,
        "event": event,
        "period": period(event),
        "event_href": reverse("event_page", args=[event.key]) if rights.leads_event(event) else None,
        "contact": event_texts.CONTACT % {"person": name_of(entry.contact)},
        "persons_title": event_texts.REGISTERED_PERSONS,
        "persons": [{"name": person.shown_name, "born": person.birth_date.strftime("%d.%m.%Y")
                     if person.birth_date else ""} for person in entry.shown_persons],
    })


def _managed_values(entry) -> dict:
    """Die gespeicherten Angaben einer verwalteten Person für den Dialog „… bearbeiten“."""
    return {name: getattr(entry, name) for name in EDITABLE_FIELDS}


# Seite „Verband“ der Verbandsleitung (#94). Benennen und Entfernen haben wie auf der Seite einer
# Organisation eigene Adressen, damit die Dialoge ohne Skript gehen; sie liegen unter
# „/organisation/verband/“, weil die Verbandsleitung die Seite eines Bundes nicht öffnet (EH-05).
# Rolle und Organisation kommen immer aus der Adresse, nie aus dem Formular. Ohne Rolle
# Verbandsleitung sind alle diese Adressen „nicht gefunden“, auch per Skript (RO-18, VV7).
FEDERATION_ROWS = ("PK-12", "PK-13", "PK-14", "PK-15", "PK-16", "PK-24", "RO-12", "RO-14", "RO-15", "RO-16",
                   "RO-17", "RO-18", "RO-19", "RO-20", "EH-27")


def _federation_page(request: HttpRequest, dialog=None, removal=None, status=200) -> HttpResponse:
    """Die Seite „Verband“, auf Wunsch mit offenem Dialog zum Benennen oder Bearbeiten (`dialog`), zur Bestätigung oder zum Anlegen (`removal`)."""
    shown = Federation(request.rights, request.user)
    # Benennen nur für die Verbandsleitung; das Team sieht die Seite ohne diese Knöpfe (RO-18, #134).
    federation_key = [shown.federation.key] if shown.federation and shown.manages else None
    context = {
        "federation_leads": shown.federation_leads(),
        "team": shown.team(),
        "associations": shown.associations(),
        "create_association": federation_key and to_section(
            reverse("federation_create_association", args=federation_key), sections.ASSOCIATIONS),
        "appoint_federation_lead": federation_key and to_section(
            reverse(f"federation_appoint_{SLUG_OF[Role.Kind.FEDERATION_LEAD]}", args=federation_key), sections.FEDERATION_LEADS),
        "appoint_team": federation_key and to_section(
            reverse(f"federation_appoint_{SLUG_OF[Role.Kind.EVENT_TEAM]}", args=federation_key), sections.TEAM),
        # Dieselben Wortlaute wie die Titel der Dialoge, damit Knopf und Dialog gleich heißen.
        "labels": {"federation_lead": texts.APPOINT_FEDERATION_LEAD, "team": texts.APPOINT_TEAM,
                   "create_association": texts.CREATE_ASSOCIATION_TITLE},
        "dialog": dialog,
        "removal": removal,
    }
    return render(request, "core/verband.html", context, status=status)


def _federation_target(request: HttpRequest, unit: str, slug: str | None = None) -> tuple[str, Unit]:
    """Rolle und Organisation des Dialogs aus der Adresse: ohne `slug` ein Bund, sonst der Verband; ohne Recht „nicht gefunden“ (VV7)."""
    rights = request.rights
    if not rights.is_federation_lead():
        raise Http404
    if slug is None:
        found = rights.entry(Unit.objects.filter(kind=Unit.Kind.ASSOCIATION), unit)
        return Role.Kind.ASSOCIATION_LEAD, found
    kind = FEDERATION_SLUGS.get(slug)
    if kind is None:
        raise Http404
    return kind, rights.entry(Unit.objects.filter(kind=Unit.Kind.FEDERATION), unit)


def _unsaved_name(request: HttpRequest, bund: Unit) -> str:
    """Der getippte, nicht gespeicherte Name aus dem Dialog „… bearbeiten“ eines Bundes, sonst leer (#431, S3, S4).

    Das vorbelegte Feld geht immer mit. Unverändert ist es kein neuer Name, auch wenn die Bundesleitung den Bund
    inzwischen umbenannt hat; deshalb zählt auch der Name vom Öffnen des Dialogs.
    """
    typed = request.POST.get("name", "").strip()
    return "" if typed in (request.POST.get("name_vorher"), bund.name) else typed


def _association_dialog(request: HttpRequest, bund: Unit, name_form: UnitNameForm | None = None) -> dict:
    """Der Dialog „… bearbeiten“ eines Bundes auf der Seite „Verband“ (#431): der Name, darunter „Bundesleitung benennen“.

    `name_form` ist der abgelehnte Name nach „Speichern“. Nach „Suchen“ und „Benennen“ bleibt ein getippter,
    nicht gespeicherter Name im Feld stehen, und der Dialog beginnt im Suchfeld statt im Namen.
    """
    typed = _unsaved_name(request, bund)
    searching = request.method == "POST" and name_form is None
    name_form = name_form or UnitNameForm(initial={"name": typed or bund.name})
    if searching:
        del name_form.fields["name"].widget.attrs["autofocus"]
    shown_name = request.POST.get("name_vorher", bund.name) if typed or name_form.is_bound else bund.name
    return {**edit_association_dialog(bund, name_form, shown_name=shown_name), "searching": searching}


def _federation_dialog(request: HttpRequest, kind: str, found: Unit, form=None, hits_found=None, notice=None, name_form=None):
    """Der Dialog „… benennen“ der Verbandsleitung: nur „Suchen“ über Mail oder Benutzernamen, keine Vorschläge (PK-12).

    Für eine Bundesleitung ist es seit #431 der Dialog „… bearbeiten“ des Bundes, mit dem Namen darüber.
    """
    form = form or FederationSearchForm(initial={"suche": request.POST.get("suche", "")})
    if kind == Role.Kind.ASSOCIATION_LEAD:
        head = _association_dialog(request, found, name_form)
        if not head["searching"]:
            del form.fields["suche"].widget.attrs["autofocus"]
        search_action = reverse("federation_search_lead", args=[found.key])
        appoint_action = reverse("federation_appoint_lead", args=[found.key])
    else:
        head = {
            "title": texts.APPOINT_FEDERATION_LEAD if kind == Role.Kind.FEDERATION_LEAD else texts.APPOINT_TEAM,
            "subtitle": texts.APPOINT_FOR_FEDERATION if kind == Role.Kind.FEDERATION_LEAD else texts.APPOINT_FOR_TEAM,
        }
        search_action = reverse(f"federation_search_{SLUG_OF[kind]}", args=[found.key])
        appoint_action = reverse(f"federation_appoint_{SLUG_OF[kind]}", args=[found.key])
    section = federation_section(kind, found)
    dialog = {
        "close_href": to_section(reverse("organisation"), section),
        **head,
        "form": form,
        "search_action": to_section(search_action, section),
        "appoint_action": to_section(appoint_action, section),
        "hits": hits_found or [],
        "hits_title": texts.HITS_TITLE if hits_found else "",
        "notice": notice,
    }
    return _federation_page(request, dialog=dialog)


def _federation_appoint(request: HttpRequest, kind: str, found: Unit) -> HttpResponse:
    if request.method == "POST":
        done, text, _values = request.rights.appoint_in_federation(kind, found, request.POST.get("person"))
        if done:
            if kind == Role.Kind.ASSOCIATION_LEAD and _unsaved_name(request, found):
                text = f"{text} {texts.NAME_NOT_SAVED}"
            messages.success(request, text)
            return redirect("organisation")
        return _federation_dialog(request, kind, found, notice=("warning", text))
    if request.method not in READING:
        raise Http404
    return _federation_dialog(request, kind, found)


def _federation_search(request: HttpRequest, kind: str, found: Unit, again: str) -> HttpResponse:
    """„Suchen“ wie bei `organisation_search()`: zählt fürs Suchlimit, leer und nur Platzhalter zählen nicht."""
    if request.method != "POST":
        if request.method not in READING:
            raise Http404
        return redirect(again)
    form = FederationSearchForm(request.POST)
    if not form.is_valid():
        return _federation_dialog(request, kind, found, form=form)
    text = form.cleaned_data["suche"].strip()
    if not text or set(text) <= WILDCARDS:
        return _federation_dialog(request, kind, found, form=form)
    rights = request.rights
    wait = rights.count_search()
    if wait:
        return _federation_dialog(request, kind, found, form=form, notice=("error", texts.SEARCH_LIMIT % {"minutes": wait}))
    entries = rights.find_accounts(text)
    # Wer hier sucht, darf es als Verbandsleitung; mehr zeigen kann im Support-Zugang nur der Treffer (#446).
    rights.record_search(entries, lambda own: own.find_accounts(text), allowed=Rights.is_federation_lead)
    if not entries:
        return _federation_dialog(request, kind, found, form=form, notice=("warning", texts.NO_ACCOUNT))
    return _federation_dialog(request, kind, found, form=form, hits_found=hits(entries, found, kind=kind))


@checks_rights(*FEDERATION_ROWS)
def federation_appoint(request: HttpRequest, unit: str, role: str) -> HttpResponse:
    """Dialog „Verbandsleitung benennen“ oder „Teammitglied benennen“ öffnen und benennen (RO-15, V6)."""
    kind, found = _federation_target(request, slug=role, unit=unit)
    return _federation_appoint(request, kind, found)


@checks_rights(*FEDERATION_ROWS)
def federation_search(request: HttpRequest, unit: str, role: str) -> HttpResponse:
    """„Suchen“ im Dialog für Verbandsleitung oder Team (PK-13, PK-24)."""
    kind, found = _federation_target(request, slug=role, unit=unit)
    return _federation_search(request, kind, found, reverse(f"federation_appoint_{role}", args=[found.key]))


@checks_rights(*FEDERATION_ROWS)
def federation_appoint_lead(request: HttpRequest, unit: str) -> HttpResponse:
    """„Benennen“ im Dialog „… bearbeiten“ eines Bundes (RO-15, V4, V5, #431); zeigt sonst denselben Dialog."""
    kind, found = _federation_target(request, unit=unit)
    return _federation_appoint(request, kind, found)


@checks_rights(*FEDERATION_ROWS)
def federation_search_lead(request: HttpRequest, unit: str) -> HttpResponse:
    """„Suchen“ unter „Bundesleitung benennen“ im Dialog „… bearbeiten“ eines Bundes (PK-13, PK-24, #431)."""
    kind, found = _federation_target(request, unit=unit)
    return _federation_search(request, kind, found, reverse("federation_appoint_lead", args=[found.key]))


@checks_rights(*FEDERATION_ROWS)
def federation_remove(request: HttpRequest, role: str) -> HttpResponse:
    """Bestätigung zum Entfernen oder Abgeben auf der Seite „Verband“ zeigen und die Rolle entfernen (V7 bis V9).

    Nur Bundesleitungen, Verbandsleitungen und Teammitglieder; jede andere Kennung, etwa die einer
    Stammesleitung, einer Mitgliedschaft oder von Admin, ist „nicht gefunden“ (VV5, VV9). Nach dem
    Entfernen steht die kurze Meldung auf der Seite „Verband“, ohne Rolle mehr dort auf „Mein Profil“.
    """
    rights = request.rights
    if request.method == "POST":
        removed, shown = rights.remove_in_federation(role)
        messages.success(request, federation_done(removed, shown))
        return redirect("organisation" if Rights(request.user).sees_menu() else "profile")
    if request.method not in READING:
        raise Http404
    found, shown = rights.removal_in_federation(role)
    removal = Federation(rights, request.user).removal(found, shown, action=request.path)
    return _federation_page(request, removal=removal)


# Bünde anlegen und umbenennen (#431, Teil 1 von #107). Wie beim Benennen hat jeder Dialog eine eigene Adresse
# unter „/organisation/verband/“ und geht ohne Skript. Verband und Bund kommen aus der Adresse, nie aus dem
# Formular. Ohne Rolle Verbandsleitung „nicht gefunden“, auch per Skript und im Support-Zugang (EH-20).
ASSOCIATION_ROWS = ("EH-15", "EH-20", "EH-22", "EH-24")


@checks_rights(*ASSOCIATION_ROWS)
def federation_create_association(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „Bund anlegen“ zeigen und den Bund mit Name und „Hat Ringe“ anlegen (EH-22).

    Danach steht der Bund auf der Seite „Verband“, mit der kurzen Meldung; bei einer Ablehnung bleibt der
    Dialog mit Name und Schalter offen, der Grund steht am Feld.
    """
    rights = request.rights
    rights.entry(Unit.objects.filter(kind=Unit.Kind.FEDERATION), unit, allowed=lambda _found: rights.is_federation_lead())
    rings_on = False
    if request.method == "POST":
        form = UnitNameForm(request.POST)
        rings_on = request.POST.get("hat_ringe") == "an"
        if form.is_valid():
            done, text = rights.create_association(form.cleaned_data["name"], has_rings=rings_on)
            if done:
                messages.success(request, text)
                return redirect("organisation")
            form.add_error("name", text)
    elif request.method in READING:
        form = UnitNameForm()
    else:
        raise Http404
    return _federation_page(request, removal=create_association_dialog(form, action=request.path, rings_on=rings_on))


@checks_rights(*ASSOCIATION_ROWS, "PK-13", "PK-24", "RO-15")
def federation_edit_association(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „… bearbeiten“ eines Bundes auf der Seite „Verband“ zeigen und den Namen speichern (EH-22).

    Im selben Dialog steht „Bundesleitung benennen“ mit eigenen Adressen zum Suchen und Benennen. Drückt jemand
    ohne Skript Enter, kommt alles hier an: Mit Suchtext wird gesucht und nichts gespeichert.

    Gespeichert wird nur der Name: „Hat Ringe“ liest die Adresse nicht, das entscheidet die Bundesleitung (EH-24). Wie bei
    `organisation_edit()` schickt der Dialog den Namen vom Öffnen mit; ein unveränderter Name gilt als
    „bleibt“ und dreht keine gleichzeitige Änderung zurück.
    """
    rights = request.rights
    found = rights.entry(Unit.objects.select_related("parent"), unit, allowed=rights.may_rename_association)
    name_form = None
    if request.method == "POST":
        if "enter" in request.POST and request.POST.get("suche", "").strip():
            return _federation_search(request, Role.Kind.ASSOCIATION_LEAD, found, again=request.path)
        name_form = UnitNameForm(request.POST)
        if name_form.is_valid():
            name = name_form.cleaned_data["name"]
            done, text = rights.rename_association(found, None if name == request.POST.get("name_vorher") else name)
            if done:
                if text:
                    messages.success(request, text)
                return redirect("organisation")
            name_form.add_error("name", text)
    elif request.method not in READING:
        raise Http404
    return _federation_dialog(request, Role.Kind.ASSOCIATION_LEAD, found, name_form=name_form)


# Support-Zugang der Admins (#92, BER-02). Der Dialog hat wie die übrigen eine eigene Adresse unter der Seite der
# Organisation, damit er auch ohne Skript geht; die Organisation kommt nur aus der Adresse. „beenden“ im Balken
# schickt ein Formular an eine Adresse ohne Kennung. Wer nicht Admin ist, bekommt beim Starten „nicht gefunden“
# und beim Beenden „kein Zugriff“, auch per Skript (SZ-02, SV3).
SUPPORT_ROWS = ("SZ-01", "SZ-02", "SZ-03", "SZ-04", "SZ-05", "SZ-06", "PR-05", "PR-06")


@checks_rights(*SUPPORT_ROWS)
def organisation_support(request: HttpRequest, unit: str) -> HttpResponse:
    """Dialog „Support-Zugang für … starten“ zeigen und den Zugang mit Anlass starten (SZ-01).

    Ohne gewählten Anlass oder mit einem Wert außerhalb der festen Liste bleibt der Dialog offen und
    sagt „Bitte wähle einen Anlass.“; es startet nichts (SV6). Danach geht es zur Seite der
    Organisation mit der kurzen Meldung, bei einem Wechsel mit beiden Sätzen (S7).
    """
    rights = request.rights
    found = rights.entry(Unit.objects.select_related("parent"), unit, allowed=rights.may_support)
    notice = ""
    if request.method == "POST":
        reason = request.POST.get("anlass", "")
        if reason in SUPPORT_REASONS:
            text = rights.start_support(found, reason)
            if text:
                messages.success(request, text)
            return redirect("organisation_unit", unit=found.key)
        notice = role_texts.SUPPORT_CHOOSE_REASON
    elif request.method not in READING:
        raise Http404
    return _with_dialog(request, found, support_dialog(found, action=request.path, notice=notice))


@checks_rights(*SUPPORT_ROWS)
def support_end(request: HttpRequest) -> HttpResponse:
    """„beenden“ im Balken: den laufenden Support-Zugang beenden; danach zur Seite seiner Organisation (S6).

    Nur per Formular. Läuft keiner mehr, etwa nach „beenden“ in einem zweiten Fenster, geht es ohne
    Meldung zu „Organisation“.
    """
    rights = request.rights
    rights.require_section(rights.is_admin())
    if request.method != "POST":
        raise Http404
    support = rights.support
    text = rights.end_support()
    if text:
        messages.success(request, text)
    # Ohne Organisation, etwa nach dem Notfall-Löschen, geht es zu „Organisation“ (Befund 3).
    if not text or support is None:
        return redirect("organisation")
    return redirect("organisation_unit", unit=support.unit.key)


def _tile(role: Role, label=None) -> dict:
    """Was eine Kachel unter „Organisation und Rollen“ zeigt: klein die Rolle, groß die Organisation (#161).

    Nur die Mitgliedschaft zeigt darunter den Weg nach oben (ORG-05); die Rollen zeigen keine
    zweite Zeile (#219). Admin hängt an keiner Organisation; dort steht groß „DPV Anmeldetool“.
    Ihre Rolle im DPV-Veranstaltungsteam gibt die Person seit #134 auf der Seite „Verband“ ab, nicht hier.
    """
    return {
        "label": label or role.get_kind_display(),
        "org": role.unit.name if role.unit else _("DPV Anmeldetool"),
        "way": " › ".join(role.unit.names_above()) if role.kind == Role.Kind.MEMBER else "",
    }


# Einträge des Bausteinkatalogs (#176): nur Bausteine, die Sebastian an einem Zielbild oder in einer
# Klärung ausdrücklich freigegeben hat. Je Baustein das Vorlagenstück, das Seiten und Katalog
# einbinden, ein Satz zum Zweck, die Issues, die ihn entschieden haben, und die echten Seiten,
# die ihn nutzen. Ohne Seite zeigt der Katalog „noch auf keiner Seite“; ob das stimmt, prüft
# tests/test_bausteinkatalog.py an den Vorlagen.
BUILDING_BLOCKS = {
    "meldungen": {
        "name": _("Meldungen"), "template": "core/_meldung.html", "issues": [165, 381],
        "purpose": _("Sagt in einer von vier Arten, was los ist: Information, wenn nichts zu tun ist; Warnung, "
                     "wenn man selbst etwas tun muss; Fehler, wenn etwas nicht geklappt hat; Erfolg, wenn es "
                     "geklappt hat. Rechts neben dem Text darf ein zarter Knopf stehen, etwa „Zur Einladung“ (letztes Beispiel)."),
        "pages": [_("Login-Seite"), _("Startseite"), _("Mein Profil"), _("Organisation"), _("Veranstaltungen")],
    },
    "textfeld": {
        "name": _("Textfeld"), "template": "core/_textfeld.html", "issues": [111, 190, 215, 381, 387, 431],
        "purpose": _("Eine Eingabe mit Beschriftung, bei Pflichtfeldern „(Pflicht)“, und dem Fehler rot direkt "
                     "darunter; jedes Formular bindet es ein, statt sein Feld selbst zu schreiben. Das Feld zum "
                     "Antippen nutzt dieselbe Eingabe und denselben Fehler. Als Suchfeld steht der Knopf zum "
                     "Abschicken rechts daneben und ein Satz darunter, ebenso „Speichern“ neben dem Namen eines Bundes "
                     "auf der Seite „Verband“; in der Spielart „Filter“ für eine Liste, die "
                     "schon ganz auf der Seite steht, filtert sie beim Tippen, und der Knopf „Suchen“ bleibt nur ohne "
                     "JavaScript (im Dialog der Kreisauswahl). Hat das Feld eine fachliche Grenze, "
                     "steht beim Tippen rechts darunter die Zahl der Zeichen, etwa „12/30“, rot mit Meldung, "
                     "sobald der Text zu lang ist. Für längeren Text gibt es eine mehrzeilige Form mit derselben "
                     "Zahl der Zeichen, etwa die Beschreibung eines Kreises (letztes Beispiel)."),
        "pages": [_("Organisation"), _("Veranstaltungen"), _("Kreise")],
    },
    "datumsfeld": {
        "name": _("Datumsfeld"), "template": "core/_datumsfeld.html", "issues": [117, 379],
        "purpose": _("Ein Datum über das Feld des Browsers, mit Beschriftung, bei Pflichtfeldern „(Pflicht)“, und "
                     "dem Fehler rot direkt darunter, wie beim Textfeld. Der Browser zeigt das Datum in seiner "
                     "Schreibweise und bietet seinen Kalender an, am Handy die Drehräder; Tage in der Zukunft lässt "
                     "er nicht wählen, wo das Formular es so festlegt. Mit Uhrzeit (zweites Beispiel) steht rechts "
                     "daneben eine freiwillige Uhrzeit unter derselben Beschriftung, „(Pflicht, Uhrzeit "
                     "freiwillig)“; die Fehler beider stehen zusammen darunter."),
        "pages": [_("Organisation"), _("Veranstaltungen")],
    },
    "kurzmeldung": {
        "name": _("Kurze Meldung"), "template": "core/_kurzmeldung.html", "issues": [186],
        "purpose": _("Bestätigt eine eigene Handlung, etwa „gespeichert“: erscheint als Erfolg oder Information "
                     "unten über dem Inhalt, mit Schatten und ×, und verschwindet nach rund 6 Sekunden. Was einen "
                     "Zustand beschreibt, steht fest auf der Seite; eine Fehlermeldung steht fest an der Stelle "
                     "der Handlung."),
        "pages": [_("Mein Profil"), _("Veranstaltungen"), _("Kreise")],
    },
    "antippfeld": {
        "name": _("Feld zum Antippen"), "template": "core/_antippfeld.html", "issues": [180, 207, 215],
        "purpose": _("Ein einzelnes Feld auf einer Seite mit Angaben: in Ruhe wie eine Angabe, angetippt eine "
                     "Eingabe mit „Verwerfen“ und „Speichern“."),
        "pages": [_("Mein Profil")],
    },
    "angabe": {
        "name": _("Gesperrte Angabe"), "template": "core/_angabe.html", "issues": [161],
        "purpose": _("Zeigt eine Angabe, die sich im Tool nicht ändern lässt: grau, mit Symbol und Schloss."),
        "pages": [_("Mein Profil")],
    },
    "kopfzeile": {
        "name": _("Kopfzeile mit Name"), "template": "core/_kopfzeile.html", "issues": [161, 180],
        "purpose": _("Steht oben auf einer Seite zu einer Person: der Kreis mit dem Anfangsbuchstaben, der "
                     "Fahrtenname groß und der Name kleiner und grauer dahinter."),
        "pages": [_("Mein Profil")],
    },
    "flaechenkopf": {
        "name": _("Überschrift einer Fläche"), "template": "core/_flaechenkopf.html",
        "issues": [161, 190, 94, 218, 285, 117, 298, 431],
        "purpose": _("Überschrift einer Fläche mit einem Symbol im Kästchen davor; rechts darf ein Knopf mit Plus "
                     "stehen, etwa „Gruppenleitung benennen“ oder „Person aufnehmen“; am Handy zeigt er nur das Plus. Der Titel darf ein Link sein, etwa der eigene Bund "
                     "auf der Seite „Verband“. Hinter dem Titel darf klein und grau eine Zahl stehen, etwa "
                     "„4 Personen“. Groß und ohne Symbol steht sie über mehreren Flächen, etwa „Bünde“ auf der "
                     "Seite „Verband“ mit „Bund anlegen“."),
        "pages": [_("Mein Profil"), _("Organisation"), _("Veranstaltungen"), _("Kreise")],
    },
    "flaechenuntereinander": {
        "name": _("Flächen untereinander"), "template": "core/_flaechen_auf.html", "issues": [381, 434],
        "purpose": _("Stehen auf einer Seite mehrere Flächen untereinander, sind zwischen ihnen 20 Pixel Abstand, am "
                     "PC und am Handy, so viel wie zwischen den Kacheln einer Veranstaltung. Jede Seite mit mehreren "
                     "Flächen untereinander bindet diesen Baustein ein, statt einen eigenen Abstand zu setzen."),
        "pages": [_("Mein Profil"), _("Organisation"), _("Veranstaltungen"), _("Kreise")],
    },
    "rollenkachel": {
        "name": _("Rollenkachel"), "template": "core/_rollenkachel.html", "issues": [161, 189, 94, 219, 134],
        "purpose": _("Zeigt eine Rolle mit ihrer Organisation; die Mitgliedschaft als eigene Fläche mit dem Weg "
                     "darüber, die übrigen Rollen als Kacheln ohne zweite Zeile. Unter „Organisationen darunter“ "
                     "ist die Kachel anklickbar und zeigt ihre Leitungen, ohne Zugriff grau ohne blauen Streifen."),
        "pages": [_("Mein Profil"), _("Organisation")],
    },
    "gliederungsbaum": {
        "name": _("Gliederung"), "template": "core/_gliederung.html", "issues": [189, 134],
        "purpose": _("Zeigt einen Bund als Baum: je Organisation Art, Name, Marke und Leitungen; anklickbar nur mit "
                     "Zugriff, alle ohne Zugriff zugeklappt unter „… weitere ohne Zugriff“. Hinter dem Namen einer "
                     "Organisation ohne Leitung mit Konto steht die Marke „ohne Leitung“."),
        "pages": [_("Organisation")],
    },
    "kennmarke": {
        "name": _("Marke"), "template": "core/_kennmarke.html", "issues": [189, 94, 218, 117, 359, 360, 134],
        "purpose": _("Kleine runde Pille mit Wort an einer Organisation oder Person: „Du springst ein“, „nur "
                     "lesen“, „gesperrt“, „verwaltet“ oder „ohne Leitung“. An einer Veranstaltung zeigt sie ihren Zustand, je mit "
                     "eigenem Symbol: „Entwurf“ weiß und gestrichelt, „Angekündigt“ zart blau, „Anmeldung offen“ zart "
                     "grün, „Geschlossen“ zart gelblich, „Läuft“ dunkelblau, „Beendet“ grau (zweite Reihe)."),
        "pages": [_("Organisation"), _("Veranstaltungen")],
    },
    "leitung": {
        "name": _("Person in einer Liste"), "template": "core/_leitung.html", "issues": [189, 191, 285, 286, 287, 117, 99],
        "purpose": _("Eine Leitung oder Person mit Kreis: oben Fahrtenname, Name und bei sich selbst „das bist du“, "
                     "darunter links die Rollen und rechts die Mail, wo die Seite sie zeigen darf. Eine Leitung hat "
                     "genau eine Rolle, eine Person im Abschnitt „Personen“ keine, eine oder mehrere "
                     "Leitungsrollen. Ganz rechts ist Platz für Knöpfe; wo man Leitungen entfernen darf, steht dort "
                     "„Entfernen“, beim eigenen Eintrag „Rolle abgeben“; wo man Personen verschieben oder "
                     "austragen darf, „Verschieben“ und „Austragen“. Eine verwaltete Person hat einen grauen Kreis, "
                     "die Marke „verwaltet“ statt der Mail und rechts „Bearbeiten“. Eine angezeigte Leitungsrolle "
                     "einer verwalteten Person hat einen grauen Kreis und hinter dem Namen „ohne Konto, nur "
                     "Anzeige“; im Abschnitt „Personen“ steht sie als Rolle mit „(nur Anzeige)“."),
        "pages": [_("Organisation"), _("Kreise")],
    },
    "knopfentfernen": {
        "name": _("Knopf „Entfernen“"), "template": "core/_knopf_entfernen.html", "issues": [191, 286],
        "purpose": _("Für Handlungen, die etwas wegnehmen, etwa „Entfernen“ bei einer Leitung, „Austragen“ bei einer "
                     "Person oder „Austreten“: zarte rote Fläche mit roter Schrift, die Farben der Fehlermeldung. "
                     "Er führt zur Bestätigung, nie gleich zur Handlung."),
        "pages": [_("Mein Profil"), _("Organisation")],
    },
    "knopfverschieben": {
        "name": _("Zart blauer Knopf"), "template": "core/_knopf_verschieben.html", "issues": [287, 117, 92, 163, 410],
        "purpose": _("Für Handlungen, die etwas umstellen oder öffnen, ohne etwas wegzunehmen, etwa „Verschieben“ bei "
                     "einer Person oder „Bearbeiten“ bei einer verwalteten Person: Knopf mit zarter blauer Fläche und "
                     "blauer Schrift, die Farben der Informationsmeldung, meist klein. Beschriftung und Symbol sind "
                     "wählbar; groß und mit Schild steht er als „Support-Zugang starten“ im Kopf einer Organisation. "
                     "Er führt zum Dialog, nie gleich zur Handlung. Im Adressfeld schickt er als „Adresse suchen“ "
                     "und als „Adresse leeren“ das Formular an die Suche, ohne etwas zu speichern."),
        "pages": [_("Organisation"), _("Veranstaltungen")],
    },
    "wahlflaechen": {
        "name": _("Wahl mit großen Flächen"), "template": "core/_wahlflaechen.html", "issues": [298],
        "purpose": _("Im Dialog die Wahl zwischen wenigen Wegen: je Weg eine große Fläche mit Symbol, fettem Titel "
                     "und einem Satz, rechts ein Pfeil, am Handy ohne. Ein Tipp führt direkt zum Weg, nichts ist "
                     "vorgewählt; die erste Fläche bekommt beim Öffnen den Fokus."),
        "pages": [_("Organisation")],
    },
    "stift": {
        "name": _("Bearbeiten-Symbol"), "template": "core/_stift.html", "issues": [95, 380],
        "purpose": _("Ein Stift oben rechts in einer Fläche, dort, wo ein Dialog sein × hat. Er öffnet den Dialog "
                     "„… bearbeiten“, in dem alle Einstellungen dieser Sache an einem Ort stehen, etwa Name und "
                     "Ring einer Organisation, oder auf der Zusammenfassung beim Anlegen den Schritt mit diesen "
                     "Angaben. Er steht nur, wo man bearbeiten darf."),
        "pages": [_("Organisation"), _("Veranstaltungen")],
    },
    "eintragoeffnen": {
        "name": _("Eintrag zum Öffnen"), "template": "core/_eintrag_oeffnen.html", "issues": [381],
        "purpose": _("Eine weiße Zeile mit feinem Rand, die ganz ein Link ist: links ein Symbol im zart blauen Kreis, "
                     "daneben fett der Titel und klein und grau eine Zeile darunter, rechts eine Marke und der Pfeil "
                     "„›“. Anklickbares ist weiß mit Rand, nie grau. Unter „Meine Kreise“ mit der Zahl der Mitglieder "
                     "und der Marke „Verwaltend“; für spätere Listen wiederverwendbar."),
        "pages": [_("Kreise")],
    },
    "einladung": {
        "name": _("Einladung"), "template": "core/_einladung.html", "issues": [381],
        "purpose": _("Ein weißer Kasten mit feinem Rand für eine Anfrage zum Annehmen oder Ablehnen: fett der "
                     "Titel, darunter grau, wer einlädt, und, wo es eine gibt, die Beschreibung; rechts „Ablehnen“ und "
                     "„Annehmen“. Für Einladungen in einen Kreis, später auch für andere Anfragen."),
        "pages": [_("Kreise")],
    },
    "zurueckzeile": {
        "name": _("Zurück-Zeile über dem Seitenkopf"), "template": "core/_zurueckzeile.html", "issues": [381],
        "purpose": _("Klein und grau über der Überschrift einer Unterseite: fett der Link zur Seite darüber, etwa "
                     "„Kreise“, dahinter „›“ und der Name der Seite selbst. Sieht aus wie die Zeile im Kopf der Seite "
                     "„Organisation“."),
        "pages": [_("Kreise")],
    },
    "veranstaltungszeile": {
        "name": _("Veranstaltung in einer Liste"), "template": "core/_veranstaltungszeile.html", "issues": [379, 359, 360],
        "purpose": _("Eine Veranstaltung als breite, flache Zeile mit feinem Rand: der Name fett als Link zu ihrer "
                     "Seite, darunter grau Zeitraum, mit Uhrzeiten, wo eingetragen, und Ort. Keine Lilie, solange es "
                     "keine Bilder gibt. Rechts die Zustandsmarke; ein Entwurf ist gestrichelt umrandet, "
                     "„Angekündigt“ und „Beendet“ stehen grau, die übrigen hell. Klein unter der Marke die Frist, "
                     "etwa „bis 09.01.2028“. Die Anmeldezahl kommt später dazu."),
        "pages": [_("Veranstaltungen")],
    },
    "zeitleiste": {
        "name": _("Zeitleiste"), "template": "core/_zeitleiste.html", "issues": [360],
        "purpose": _("Tage untereinander, etwa die Fristen der Anmeldung: je ein dunkelblau umrandeter Punkt, ein feiner "
                     "Strich zum nächsten, daneben fett der Name und darunter der Tag mit Wochentag, grau dahinter, was "
                     "dazu gilt, etwa „· in 27 Tagen“. „Heute“ hat einen sonnengelben Punkt ohne Text darauf und steht "
                     "vor der nächsten Frist; ein vergangener Tag hat einen zart grünen Punkt mit "
                     "dunkelgrünem Haken. Ohne Tag steht grau, "
                     "was dann gilt (zweites Beispiel)."),
        "pages": [_("Veranstaltungen")],
    },
    "kreisauswahl": {
        "name": _("Kreisauswahl"), "template": "core/_kreisauswahl_feld.html", "issues": [387],
        "purpose": _("Wählt, wer zu einem Kreis von Personen gehört, etwa zum Teilnahmekreis einer Veranstaltung. Das "
                     "Feld zeigt die gewählten Bausteine als zart blaue Marken, die Art am Symbol (Organisation, Rolle, "
                     "„Alle“), bei Gruppen klein die Organisation darüber, mit × zum Entfernen; in einer Kachel ruhig "
                     "ohne ×, sonst „Noch nicht festgelegt“. Was eine andere Leitung gewählt hat und man selbst nicht "
                     "wählen dürfte, ist grau gestrichelt. Der Dialog im breiten Baustein „Dialog“ hat die Fläche "
                     "„Alle“ und aufklappbare Listen mit Kästchen, zugeklappt mit der Zahl des Gewählten; unter einer "
                     "gewählten Organisation steht alles „mit dabei“ in zartem Grün. „Gewählt:“ zeigt immer alles. "
                     "Dazu die Rückfrage, was neu dazukommt und was wegfällt (letztes Beispiel)."),
        "pages": [_("Veranstaltungen")],
    },
    "fortschritt": {
        "name": _("Fortschrittsanzeige"), "template": "core/_fortschritt.html", "issues": [380],
        "purpose": _("Zeigt in einem Ablauf mit Schritten, etwa beim Anlegen einer Veranstaltung, alle Schritte "
                     "nebeneinander, am Handy untereinander: je „Schritt 1“ klein und darunter der Name. Der aktuelle "
                     "ist fett mit sonnengelbem Strich, erledigte haben einen dunkelblauen, spätere einen grauen. Die "
                     "Schritte sind keine Links; zurück geht es mit „Zurück“ und dem Stift."),
        "pages": [_("Veranstaltungen")],
    },
    "kalenderblaetter": {
        "name": _("Kalenderblätter"), "template": "core/_kalenderblaetter.html", "issues": [379, 163],
        "purpose": _("Beginn und Ende einer Veranstaltung als zart blaue Kalenderblätter mit Wochentag, Tag, Monat "
                     "und Jahr, darunter die Uhrzeit, falls eingetragen; dazwischen die Dauer in Tagen. Darunter auf "
                     "grauer Fläche mit dem Ortssymbol der Ort, falls eingetragen: fett die Bezeichnung, darunter Zeile "
                     "für Zeile die Adresse, im Ausland mit dem Land (zweites Beispiel ohne Uhrzeit und Ort)."),
        "pages": [_("Veranstaltungen")],
    },
    "adressfeld": {
        "name": _("Adressfeld"), "template": "core/_adressfeld.html", "issues": [163, 410],
        "purpose": _("Eine freiwillige Adresse ohne eigene Überschrift (Vorleseprogramme hören „Adresse“): Straße und "
                     "Hausnummer, PLZ und Ort "
                     "nebeneinander, Bundesland und Land als Auswahl, „Deutschland“ vorgewählt; das Bundesland nur bei "
                     "Deutschland. Sobald etwas eingetragen ist, sind PLZ und Ort Pflicht, in Deutschland mit 5 "
                     "Ziffern; die Fehler stehen am Feld. Darunter „Adresse suchen“: sucht bei OpenStreetMap mit der "
                     "Bezeichnung des Orts und den ausgefüllten Feldern und zeigt bis zu 5 Treffer, die „Übernehmen“ in "
                     "die Felder schreibt; Enter in Bezeichnung, Straße, PLZ oder Ort sucht ebenso. Daneben „Adresse "
                     "leeren“, sobald etwas in der Adresse steht: leert sie, die Bezeichnung bleibt. Die Suche lässt "
                     "sich abschalten. Am Handy liegen alle Felder untereinander."),
        "pages": [_("Veranstaltungen")],
    },
    "schalter": {
        "name": _("Schalter"), "template": "core/_schalter.html", "issues": [95, 98],
        "purpose": _("Schaltet etwas ein oder aus, nach dem Zielbild „Mein Profil“: links ein fetter Titel und ein "
                     "Satz, rechts der runde Schalter, eingeschaltet blau. Gesperrt steht er grau da, etwa wenn "
                     "sich etwas nicht zurücknehmen lässt (zweites Beispiel). Gespeichert wird erst mit dem Knopf "
                     "des Dialogs. Als Regler der Einwilligung (drittes Beispiel) steht er ohne Satz beim Öffnen "
                     "auf „aus“, Vorleseprogramme sagen ihn als Ankreuzfeld an, und fehlt die Bestätigung, steht "
                     "der Fehler rot darunter, wie beim Textfeld."),
        "pages": [_("Organisation"), _("Veranstaltungen")],
    },
    "schalterrueckfrage": {
        "name": _("Schalter mit Rückfrage"), "template": "core/_schalter_rueckfrage.html", "issues": [359],
        "purpose": _("Schaltet etwas um, das erst eine Rückfrage bestätigt, etwa „Veröffentlicht“ auf der "
                     "Leitungsseite einer Veranstaltung: der runde Schalter wie beim Baustein „Schalter“, eingeschaltet "
                     "blau, rechts daneben der fette Titel. Ein Klick, Tippen, Enter oder die Leertaste öffnet die "
                     "Rückfrage als Dialog mit eigener Adresse, auch ohne Skript; erst sie schaltet um. Gesperrt steht er "
                     "grau da und lässt sich nicht bedienen, etwa wenn der Beginn vorbei ist (drittes und viertes "
                     "Beispiel)."),
        "pages": [_("Veranstaltungen")],
    },
    "orgakopf": {
        "name": _("Kopf einer Organisationsseite"), "template": "core/_orgakopf.html", "issues": [189, 218, 95, 92],
        "purpose": _("Steht oben auf der Seite einer Organisation: der Pfad nach oben, der Name groß, darunter "
                     "Art und Organisation darüber, rechts die Marke. Wo man die Organisation bearbeiten darf, "
                     "steht oben rechts der Stift. Für die Verbandsleitung steht der Verband als erste Ebene im "
                     "Pfad und führt zur Seite „Verband“ (zweites Beispiel). Für Admins steht rechts neben dem "
                     "Titel „Support-Zugang starten“, am Handy unter dem Namen (drittes Beispiel)."),
        "pages": [_("Organisation")],
    },
    "dialog": {
        "name": _("Dialog"), "template": "core/_dialog_auf.html", "issues": [190, 191, 94, 286, 287, 95, 117, 118, 220, 331, 380, 358],
        "purpose": _("Ein Fenster über der Seite mit Titel, Zeile darunter und × oben rechts, unten „Abbrechen“; "
                     "mit Escape oder Tippen daneben zurück zur Seite. Er hat eine eigene Adresse und geht so "
                     "auch ohne Skript. Zum Bestätigen steht unten neben „Abbrechen“ ein roter Knopf, etwa "
                     "„Entfernen“, oder, wo nichts weggenommen wird, ein dunkelblauer, etwa „Verschieben“; er "
                     "schickt eine Wahl aus der „Auswahl im Dialog“ oder Felder mit, etwa den Namen beim Anlegen. "
                     "Danach bekommt der Knopf, der den Dialog geöffnet hat, wieder den Fokus, wo die Seite ihm eine "
                     "Kennung gibt, etwa bei verwalteten Personen. Links unten kann ein zart roter Knopf stehen, etwa "
                     "„Verwaltete Person löschen“ (drittes Beispiel), und „Abbrechen“ kann anders heißen und "
                     "woandershin führen, etwa „Nicht löschen“ zurück in den Dialog „Bearbeiten“ (viertes Beispiel). "
                     "Nach Öffnen, Schließen und Speichern steht die Seite dahinter an derselben Stelle wie vorher; "
                     "ohne Skript springt sie zum Abschnitt mit dem Knopf, der den Dialog geöffnet hat (#220). "
                     "Jeder Text im Dialog bricht um wie überall im Tool: mit Trennstrich, wo der Browser das Wort "
                     "trennen kann, sonst notfalls mitten im Wort; der Dialog bleibt so breit wie sonst und rollt "
                     "nie seitlich (#331, #327). Statt „Abbrechen“ kann ein zweiter, "
                     "roter Knopf stehen, der etwas abschickt, etwa „Entwurf löschen“ neben „Entwurf speichern“ "
                     "(fünftes Beispiel); geschlossen wird er dann mit × und Escape (#380). In der breiten Form ist er "
                     "bis etwa 860 Pixel breit und am Handy bildschirmfüllend, etwa für den Editor im Dialog "
                     "„Einladungstext bearbeiten“ (sechstes Beispiel, #358)."),
        "pages": [_("Mein Profil"), _("Organisation"), _("Veranstaltungen"), _("Kreise")],
    },
    "editor": {
        "name": _("Editor"), "template": "core/_editor.html", "issues": [358],
        "purpose": _("Ein Feld für formatierten Text mit Beschriftung und Knopfleiste in drei Gruppen: fett, kursiv, "
                     "durchgestrichen und Link; Überschrift, Zitat, Aufzählung und nummerierte Liste; Rückgängig und "
                     "Wiederholen. Die Knopfleiste ist ein Halt der Tab-Taste, darin wechseln die Pfeiltasten. Rechts "
                     "darunter steht beim Tippen die Zahl der Zeichen ohne Formatierung, rot über der Grenze; "
                     "abgeschnitten wird nichts. Gespeichert wird nur erlaubte Formatierung. Ohne Skript ist es ein "
                     "Textfeld mit der Formatierung als Zeichen. Darunter, wie Zusammenfassung und Kachel den Text "
                     "zeigen: die ersten höchstens 300 Zeichen mit Formatierung."),
        "pages": [_("Veranstaltungen")],
    },
    "auswahl": {
        "name": _("Auswahl im Dialog"), "template": "core/_auswahl.html", "issues": [286, 287, 95, 92, 329],
        "purpose": _("Wahlmöglichkeiten in einem Dialog als Optionsfelder untereinander, die erste gewählt oder, etwa "
                     "beim Anlass eines Support-Zugangs, keine; darunter "
                     "die Vorschau der gewählten Möglichkeit, die mit der Wahl wechselt, auch ohne Skript. Die "
                     "Vorschau ist freiwillig, beim Verschieben gibt es keine. Die Überschrift darf sichtbar sein, etwa "
                     "„Ring“ im Dialog „… bearbeiten“. Ein Klick irgendwo in den Kasten einer Möglichkeit wählt sie (#329). "
                     "Nach einer Ablehnung bleibt die "
                     "abgelehnte Möglichkeit gewählt. Der Knopf des Dialogs schickt die Wahl mit, etwa beim "
                     "Austragen, beim Austreten und beim Verschieben."),
        "pages": [_("Mein Profil"), _("Organisation")],
    },
    "trefferliste": {
        "name": _("Trefferliste"), "template": "core/_treffer.html", "issues": [190, 285, 99, 163, 431],
        "purpose": _("Vorschläge oder Treffer einer Suche: Kreis, Fahrtenname und Name, darunter die Organisation, "
                     "rechts „Benennen“. Bei sich selbst steht statt des Knopfs ein Satz, bei jemandem, der woanders "
                     "Mitglied ist, eine Warnung. Im Dialog „Person aufnehmen“ ohne Organisation darunter, mit dem "
                     "Knopf „Aufnehmen“. Eine verwaltete Person hat die Marke „verwaltet“ und darunter den Satz, "
                     "dass die Rolle nur angezeigt wird und keine Rechte gibt. In der Form „Ort“ (Adresssuche, "
                     "letztes Beispiel) steht das Ortssymbol statt des Kreises, die Bezeichnung und darunter die "
                     "Adresse, rechts „Übernehmen“."),
        "pages": [_("Organisation"), _("Veranstaltungen"), _("Kreise")],
    },
    "profilkreis": {
        "name": _("Profilkreis"), "template": "core/_profilkreis.html", "issues": [7, 13],
        "purpose": _("Führt zu „Mein Profil“: der Kreis mit dem Anfangsbuchstaben, in der Seitenleiste mit dem "
                     "Vornamen; ohne Namen ein Personensymbol."),
        "pages": [_("jede Seite mit Login")],
    },
    "supportbalken": {
        "name": _("Balken Support-Zugang"), "template": "core/_supportbalken.html", "issues": [92],
        "purpose": _("Steht auf jeder Seite, solange ein Admin im Support-Zugang ist: dunkelblau mit weißer Schrift "
                     "und Schild, die Organisation und bis wann der Zugang läuft, rechts der weiße Knopf „beenden“. "
                     "Am PC bleibt er beim Scrollen oben im Inhalt, am Handy steht er oben auf der Seite und bricht "
                     "um. Er ist weder Sonnengelb wie das Band der Testumgebung noch eine der vier Meldungsarten."),
        "pages": [_("jede Seite mit Login im Support-Zugang")],
    },
    "testband": {
        "name": _("Band der Testumgebung"), "template": "core/_testband.html", "issues": [58, 165],
        "purpose": _("Steht in der Testumgebung oben auf jeder Seite, damit niemand sie für das echte Tool "
                     "hält."),
        "pages": [_("jede Seite in der Testumgebung")],
    },
    "fehlerseite": {
        "name": _("Knöpfe der Fehlerseite"), "template": "core/_fehler_knoepfe.html", "issues": [21],
        "purpose": _("Führen von einer Fehlerseite zurück oder zur Startseite; „Zurück“ erscheint nur, wenn man "
                     "von einer Seite des Tools kam."),
        "pages": [_("Fehlerseiten")],
    },
}


def _organisation_examples() -> dict:
    """Erfundene Beispiele für die Bausteine der Seite „Organisation“ (#189), ohne Datenbank."""
    kind = Unit.Kind
    boreas = Unit(kind=kind.ASSOCIATION, name="Pfadfinderbund Boreas")
    walhall = Unit(kind=kind.TROOP, name="Walhall")
    covers, read = Mark(_("Du springst ein"), "ein"), Mark(_("nur lesen"), "lesen")
    without_lead = Mark(_("ohne Leitung"), WITHOUT_LEAD_KIND)

    def node(unit, kind_label, mark=None, leads="", href="#h-gliederung", access="manage", **more):
        return Node(unit=unit, kind=kind_label, access=access, href=href, mark=mark, leads=leads, current=False, **more)

    falken = node(Unit(name="Sippe Falken"), kind.GROUP.label, covers, "keine Gruppenleitung", status=without_lead)
    woelfe = node(Unit(name="Meute Wölfe"), kind.GROUP.label, leads="Gruppenleitung: Wolke")
    adler = node(Unit(name="Sippe Adler"), kind.GROUP.label, href=None, access="name")
    zugvoegel = node(Unit(name="Zugvögel"), kind.TROOP.label, href=None, access="name", children=[adler])
    troop = node(walhall, kind.TROOP.label, leads="Stammesleitung: Wirbelwind, Wiesel", children=[woelfe, falken])
    troop.current = True
    outline = [node(boreas, kind.ASSOCIATION.label, read, "Bundesleitung: Brummbär", access="read",
                    children=[troop], folded=[zugvoegel])]
    leads = [
        Lead(name="Wirbelwind", extra="Wanda Beispiel", role="Stammesleitung", mail="wanda.beispiel@example.org",
             locked=False, is_self=True, remove_href="#h-dialog", remove_label=texts.GIVE_UP_BUTTON),
        Lead(name="Funke", extra="Fiete Muster", role="Gruppenleitung", mail="", locked=True, is_self=False,
             remove_href="#h-dialog", remove_label=texts.REMOVE_BUTTON),
        Lead(name="kim.ohne.namen", extra="", role="Stammesleitung", mail="", locked=False, is_self=False,
             remove_href="#h-dialog", remove_label=texts.REMOVE_BUTTON),
        # Eine angezeigte Leitungsrolle einer verwalteten Person (#99): grauer Kreis, „ohne Konto, nur Anzeige“; hier
        # wie auf der Leseseite ohne Knopf, „Entfernen“ sieht dort aus wie bei den Leitungen darüber.
        Lead(name="Tim Probe", extra="", role="Stammesleitung", mail="", locked=False, is_self=False, display_only=True),
    ]
    page = Page(unit=walhall, access="manage", path=[("Pfadfinderbund Boreas", "#h-orgakopf")],
                kind_line="Stamm in Pfadfinderbund Boreas", mark=covers, leads=leads, notice="", tiles=None, empty="",
                edit_href="#h-orgakopf", edit_label="Stamm Walhall bearbeiten")
    # Wie die Verbandsleitung den Kopf sieht, wenn sie zugleich Leitung in Boreas ist (#218).
    federation_page = Page(unit=Unit(kind=kind.TROOP, name="Zugvögel"), access="manage",
                           path=[("DPV", "#h-orgakopf"), ("Pfadfinderbund Boreas", "#h-orgakopf")],
                           kind_line="Stamm in Pfadfinderbund Boreas", mark=None, leads=leads, notice="", tiles=None,
                           empty="")
    tiles = [
        {"label": kind.GROUP.label, "org": "Meute Wölfe", "way": "Gruppenleitung: Wolke", "href": "#h-rollenkachel"},
        {"label": kind.GROUP.label, "org": "Sippe Falken", "href": "#h-rollenkachel", "mark": covers},
        {"label": kind.TROOP.label, "org": "Zugvögel", "no_access": True},
    ]
    hit_list = [
        Hit(key="", name="Flink", extra="Finn Muster", place="Sippe Falken", note="", warning="", hint=""),
        Hit(key="", name="Wirbelwind", extra="Wanda Beispiel", place="Walhall", warning="", hint="",
            note=texts.NOT_YOURSELF % {"unit": "Walhall"}),
        Hit(key="", name="Ameise", extra="Anton Muster", place=texts.ELSEWHERE, note="", hint="",
            warning=texts.MEMBER_ELSEWHERE),
        Hit(key="", name="Otter", extra="Otto Ohne", place=texts.NOWHERE, note="", warning="",
            hint=texts.BECOMES_MEMBER % {"unit": "Sippe Falken"}),
        # Eine verwaltete Person (#99): Marke „verwaltet“ und der Satz, dass die Rolle nur angezeigt wird.
        Hit(key="", name="Kiwi", extra="Lena Probe", place="Sippe Falken", note="", warning="", managed=True,
            hint=person_texts.DISPLAYED_HINT % {"person": "Kiwi (Lena Probe)"}),
    ]
    dialog = {"title": texts.APPOINT_TITLE % {"role": "Gruppenleitung"},
              "subtitle": texts.APPOINT_FOR % {"unit": "Sippe Falken"}, "close_href": "#h-dialog-beispiel",
              "form": AccountSearchForm(auto_id="katalog_%s")}
    removal = {"title": texts.REMOVE_QUESTION % {"person": "Funke (Fiete Muster)", "role": "Gruppenleitung", "unit": "Sippe Falken"},
               "lines": [f"{texts.LAST_LEAD_COVERED % {'unit': 'Sippe Falken', 'role': 'Gruppenleitung', 'cover': 'Stamm Walhall'}} "
                         f"{texts.ANYWAY_REMOVE}"],
               "close_href": "#h-dialog", "confirm_action": "#h-dialog", "confirm_label": texts.REMOVE_BUTTON,
               "preview_id": "h-dialog-entfernen"}
    # Der Dialog „Person aufnehmen“ mit der Wahl (#298); die Flächen führen hier nur zum Eintrag selbst.
    choosing = {"title": texts.ADD_PERSON_TITLE, "subtitle": texts.ADMIT_FOR % {"unit": "Sippe Falken"},
                "close_href": "#h-wahlflaechen", "preview_id": "h-dialog-wahl",
                "tiles": [{"href": "#h-wahlflaechen", "symbol": "at", "title": texts.ADMIT_TITLE,
                           "text": texts.ADMIT_CHOICE_TEXT},
                          {"href": "#h-wahlflaechen", "symbol": "plus", "title": person_texts.ADD_TITLE,
                           "text": person_texts.ADD_CHOICE_TEXT}]}
    # Löschen einer verwalteten Person (#118): der Knopf links unten im Dialog „Bearbeiten“ und die Rückfrage danach.
    managed_edit = {"title": person_texts.EDIT_TITLE % {"person": "Kiwi (Lena Probe)"},
                    "subtitle": person_texts.IN_UNIT % {"unit": "Sippe Falken"}, "close_href": "#h-dialog",
                    "side_href": "#h-dialog", "side_label": person_texts.DELETE_BUTTON, "confirm_action": "#h-dialog",
                    "confirm_label": person_texts.SAVE_BUTTON, "confirm_primary": True,
                    "preview_id": "h-dialog-bearbeiten"}
    deleting = {"title": person_texts.DELETE_QUESTION % {"person": "Kiwi (Lena Probe)"},
                "subtitle": person_texts.IN_UNIT % {"unit": "Sippe Falken"}, "lines": [person_texts.DELETE_CANNOT_UNDO],
                "close_href": "#h-dialog", "cancel_href": "#h-dialog", "cancel_label": person_texts.DELETE_KEEP,
                "confirm_action": "#h-dialog", "confirm_label": person_texts.DELETE_CONFIRM,
                "preview_id": "h-dialog-loeschen"}
    # Austragen mit Wahl und Vorschau (#286), erfunden wie im Beispiel des Issues.
    person = "Flink (Finn Muster)"
    expulsion = {
        "title": texts.EXPEL_QUESTION % {"person": person, "unit": "Sippe Falken"},
        "close_href": "#h-auswahl", "confirm_action": "#h-auswahl", "confirm_label": texts.EXPEL_BUTTON,
        "form_id": "katalog-auswahl", "preview_id": "h-dialog-austragen",
        "choice": {"name": "katalog-wahl", "legend": texts.EXPEL_LEGEND % {"person": person}, "options": [
            {"value": "hoch", "label": texts.EXPEL_UP % {"person": person, "target": "Stamm Walhall"},
             "lines": [texts.EXPEL_PREVIEW_UP % {"person": person, "unit": "Sippe Falken", "target": "Stamm Walhall"},
                       texts.ENDING_ROLES % {"roles": texts.ROLE_OF % {"role": "Gruppenleitung", "unit": "Sippe Falken"}},
                       texts.LAST_LEAD_COVERED % {"unit": "Sippe Falken", "role": "Gruppenleitung",
                                                  "cover": "Stamm Walhall"},
                       texts.REGISTRATIONS_STAY]},
            {"value": "ganz", "label": texts.EXPEL_NONE % {"person": person},
             "lines": [texts.EXPEL_PREVIEW_NONE % {"person": person, "unit": "Sippe Falken"},
                       texts.ENDING_ROLES % {"roles": texts.ROLE_OF % {"role": "Gruppenleitung", "unit": "Sippe Falken"}},
                       texts.LAST_LEAD_COVERED % {"unit": "Sippe Falken", "role": "Gruppenleitung",
                                                  "cover": "Stamm Walhall"},
                       texts.REGISTRATIONS_STAY]},
        ]},
    }
    # Personen im Abschnitt „Personen“ (#285): mit zwei Rollen, mit einer und ohne Rolle.
    persons = [
        Lead(name="Wirbelwind", extra="Wanda Beispiel", role="", mail="wanda.beispiel@example.org", locked=False,
             is_self=True, role_names=["Stammesleitung Stamm Walhall", "Gruppenleitung Sippe Falken"]),
        Lead(name="Wolke", extra="Wim Muster", role="", mail="wim.muster@example.org", locked=False, is_self=False,
             role_names=["Gruppenleitung Meute Wölfe"]),
        Lead(name="Wilma Muster", extra="", role="", mail="wilma.muster@example.org", locked=False, is_self=False,
             move_href="#h-leitung", expel_href="#h-leitung"),
        # Eine verwaltete Person (#117): grauer Kreis, Marke „verwaltet“, ohne Mail, mit „Bearbeiten“; seit #118
        # dahinter „Verschieben“ und „Austragen“ wie bei Personen mit Konto.
        Lead(name="Kiwi", extra="Lena Probe", role="", mail="", locked=False, is_self=False, managed=True,
             edit_href="#h-leitung", move_href="#h-leitung", expel_href="#h-leitung",
             # Seit #99 mit ihrer angezeigten Leitungsrolle.
             role_names=[person_texts.DISPLAYED_ROLE_AT % {"role": "Gruppenleitung", "unit": "Sippe Falken"}]),
    ]
    # Verschieben mit Wahl ohne Vorschau und blauem Knopf (#287), erfunden wie im Beispiel des Issues.
    moving = {
        "title": texts.MOVE_TITLE, "subtitle": texts.MOVE_FROM % {"person": "Flink (Finn Muster)", "unit": "Stamm Walhall"},
        "lines": [texts.MOVE_QUESTION], "close_href": "#h-auswahl", "confirm_action": "#h-auswahl",
        "confirm_label": texts.MOVE_BUTTON, "confirm_primary": True, "form_id": "katalog-verschieben",
        "preview_id": "h-dialog-verschieben",
        "choice": {"name": "katalog-ziel", "legend": texts.MOVE_QUESTION, "options": [
            {"value": "woelfe", "label": "Meute Wölfe", "lines": []},
            {"value": "falken", "label": "Sippe Falken", "lines": []},
        ]},
    }
    admit_hits = [Hit(key="", name="Otter", extra="Otto Ohne", place="", note="", warning="", hint="")]
    # Schalter (#95): wie beim Bund Boreas vor dem Einschalten und wie bei Mosaik, wo er gesperrt ist.
    switches = [
        {"name": "katalog-ringe", "value": "an", "title": texts.HAS_RINGS_TITLE, "text": texts.HAS_RINGS_OFF,
         "checked": False, "locked": False},
        {"name": "katalog-ringe-an", "value": "an", "title": texts.HAS_RINGS_TITLE, "text": texts.HAS_RINGS_LOCKED,
         "checked": True, "locked": True},
        # Der Regler der Einwilligung (#98) beim Öffnen, ohne Satz, als Ankreuzfeld angesagt. Ohne Fehler: Der Katalog
        # zeigt nur ein Feld mit Fehler (Textfeld); den Fehler am Regler zeigt der Dialog selbst.
        {"name": "katalog-einwilligung", "value": "an", "title": person_texts.CONSENT, "checkbox": True},
    ]
    edit_example = {"name": "Sippe Falken", "label": texts.EDIT_TITLE % {"unit": "Sippe Falken"}}
    # Wie ein Admin ohne Support-Zugang den Kopf sieht (#92): nur Pfad, Name und Art, rechts der zart blaue Knopf.
    support_page = Page(unit=Unit(kind=kind.TROOP, name="Zugvögel"), access="head",
                        path=[("Pfadfinderbund Boreas", "#h-orgakopf")], kind_line="Stamm in Pfadfinderbund Boreas",
                        mark=None, leads=[], notice="", tiles=None, empty="", support_href="#h-orgakopf")
    return {"switches": switches, "edit_example": edit_example, "persons": persons, "persons_count": texts.PERSONS_COUNT % {"count": 4}, "admit_hits": admit_hits,
            "outline": outline, "org_page": page, "org_federation_page": federation_page, "org_support_page": support_page,
            "support_bar": {"label": "Stamm Walhall", "until": "14:35", "end_action": "#h-supportbalken"}, "org_leads": leads, "org_tiles": tiles,
            "org_marks": [covers, read, Mark(_("gesperrt"), "gesperrt"), Mark(_("verwaltet"), "verwaltet"),
                          without_lead], "dialog": dialog, "removal": removal, "managed_edit": managed_edit, "choosing": choosing, "deleting": deleting, "expulsion": expulsion, "moving": moving, "hits": hit_list,
            "no_account": ("warning", texts.NO_ACCOUNT)}


# Erfundener Einladungstext für den Bausteinkatalog (#358), wie Trix ihn speichert.
KATALOG_INVITATION = (
    "<div>Liebe Walhallerinnen und Walhaller, liebe Eltern,</div><div>zu Pfingsten fahren wir gemeinsam ins "
    "<strong>Pfingstlager 2028</strong> auf die Burg.</div><h3>Packliste</h3><ul><li>Kluft und Halstuch</li>"
    "<li>Schlafsack und <em>Isomatte</em></li></ul><blockquote>Wir achten aufeinander.</blockquote>"
    '<div>Die <a href="https://example.org/anfahrt" target="_blank" rel="noopener noreferrer">Anfahrt</a> findet '
    "ihr hier.</div>")


def _audience_examples() -> dict:
    """Erfundene Bausteine des Teilnahmekreises für den Bausteinkatalog (#387), wie im Zielbild, Ansichten 3 bis 7."""
    kind = Unit.Kind

    def org(pk, unit_kind, name, parent=None):
        return Unit(pk=pk, key=f"katalog{pk}", kind=unit_kind, name=name, parent=parent)

    boreas = org(9001, kind.ASSOCIATION, "Pfadfinderbund Boreas")
    walhall = org(9002, kind.TROOP, "Walhall", boreas)
    woelfe, falken = org(9003, kind.GROUP, "Meute Wölfe", walhall), org(9004, kind.GROUP, "Sippe Falken", walhall)
    zugvoegel = org(9005, kind.TROOP, "Zugvögel", boreas)
    adler = org(9006, kind.GROUP, "Sippe Adler", zugvoegel)
    mosaik = org(9007, kind.ASSOCIATION, "DPBM Mosaik")
    entries = ((boreas, 0, ()), (walhall, 1, (9001,)), (woelfe, 2, (9001, 9002)), (falken, 2, (9001, 9002)),
               (zugvoegel, 1, (9001,)), (adler, 2, (9001, 9005)))
    tokens = {audience_token(unit) for unit, _depth, _above in entries} | {audience_token(mosaik)}
    tokens |= {f"{AudiencePart.Kind.ROLE}-{role}" for role in AUDIENCE_ROLES} | {str(AudiencePart.Kind.ALL)}
    options = AudienceOptions(everyone=True, role_kinds=AUDIENCE_ROLES, trees=((boreas, entries),), others=(mosaik,),
                              tokens=frozenset(tokens))

    def unit_part(unit):
        return AudiencePart(kind=AudiencePart.Kind.UNIT, unit=unit)

    camp = Event(name="Pfingstlager 2028")
    selected = {audience_token(walhall): unit_part(walhall),
                f"{AudiencePart.Kind.ROLE}-{Role.Kind.ASSOCIATION_LEAD}": AudiencePart(
                    kind=AudiencePart.Kind.ROLE, role=Role.Kind.ASSOCIATION_LEAD)}
    dialog = _audience_dialog(camp, options, selected, stored=False, version=1, close_href="#h-kreisauswahl",
                              action="#h-kreisauswahl", form_id="katalog-kreisauswahl", auto_id="katalog_ka_%s")
    confirm = _audience_confirm(camp, AudienceOutcome("confirm", camp, "", added=[unit_part(zugvoegel)]), [], 1,
                                "#h-kreisauswahl", "#h-kreisauswahl")

    def area(parts, heading_id):
        return dict(audience_step_area(parts, form_id="katalog-schritt"), anchor="", heading_id=heading_id)
    field = area([unit_part(falken), unit_part(woelfe)], "h-kreisauswahl-feld")
    foreign = area([AudiencePart(kind=AudiencePart.Kind.ALL)], "h-kreisauswahl-fremd")
    foreign["field"]["parts"] = [dict(part, foreign=True) for part in foreign["field"]["parts"]]
    empty = area([], "h-kreisauswahl-leer")
    return {
        "audience_areas": [field, foreign, empty],
        "audience_tile": dict(audience_tile([unit_part(walhall)], "#h-kreisauswahl", event_texts.AUDIENCE_CHANGE),
                              anchor="", heading_id="h-kreisauswahl-kachel"),
        "audience_dialog": dict(dialog, preview_id="h-kreisauswahl-dialog"),
        "audience_confirm": dict(confirm, preview_id="h-kreisauswahl-rueckfrage"),
    }


def _event_examples() -> dict:
    """Erfundene Veranstaltungen für den Bausteinkatalog (#379): Zeilen der Liste und Kalenderblätter."""
    camp = Event(name="Pfingstlager 2028", start=date(2028, 6, 2), start_time=time(18, 0), end=date(2028, 6, 5),
                 end_time=time(12, 0), location="Burg Ludwigstein")
    thing = Event(name="Stammesthing Walhall", start=date(2028, 1, 14), end=date(2028, 1, 16))
    long_name = Event(name="Sommerfahrt der Sippe Falken an die Ostsee mit Zwischenhalt am Beispielsee",
                      start=date(2028, 7, 20), end=date(2028, 7, 30), location="Zeltplatz Musterwiese bei Musterhausen")
    # Der Dialog „Anlegen abbrechen?“ (#380) an seinem Platz im Katalog; die Knöpfe schicken nichts ab.
    cancel = dict(_cancel_dialog(long_name, deletable=True), close_href="#h-dialog", confirm_action="#h-dialog",
                  second_action="#h-dialog", preview_id="h-dialog-abbrechen",
                  text=event_texts.CANCEL_TEXT % {"event": "Sommerfahrt 2028"})
    status = Event.Status
    # Zustände wie in Ansicht 1 des Zielbilds (#359, seit #360 mit Fristen): je eine Zeile offen, geschlossen, als
    # Entwurf, angekündigt und laufend, mit der Frist klein unter der Marke.
    thing.registration_closes = date(2028, 1, 9)
    falken = Event(name="Sippenaktion Falken", start=date(2028, 1, 21), end=date(2028, 1, 23),
                   location="Hütte am Beispielsee", registration_closes=date(2028, 1, 4), changes_close=date(2028, 1, 14))
    meeting = Event(name="Vorbereitungstreffen 2028", start=date(2028, 7, 7), start_time=time(18, 0),
                    end=date(2028, 7, 9), end_time=time(12, 0), registration_opens=date(2028, 3, 1))
    shown_at = timezone.make_aware(datetime(2028, 1, 5, 12, 0))
    rows = ((thing, status.OPEN), (falken, status.CLOSED), (camp, status.DRAFT), (meeting, status.ANNOUNCED),
            (long_name, status.RUNNING))
    # Zeitleiste (#360) wie in Ansicht 6 des Zielbilds am 05.01.2028.
    planned = Event(name=camp.name, start=camp.start, end=camp.end, registration_opens=date(2028, 2, 1),
                    registration_closes=date(2028, 4, 30), changes_close=date(2028, 5, 7))
    return {
        "event_rows": [{"name": entry.name, "line": with_location(period_with_times(entry), entry),
                        "href": "#h-veranstaltungszeile", "mark": state_mark(shown),
                        "note": row_note(entry, shown, shown_at),
                        "draft": shown == status.DRAFT, "grey": shown in GREY_STATES} for entry, shown in rows],
        # Dazu die Sippenaktion mit vergangenem Anmeldeschluss (grün mit Haken) und ohne Anmeldestart.
        "timelines": [deadline_timeline(planned, shown_at.date()), deadline_timeline(falken, shown_at.date())],
        # Zustandsmarken (#359) im Eintrag „Marke“, nach den Marken an Organisationen und Personen.
        "state_marks": [state_mark(shown) for shown in status],
        # Schalter mit Rückfrage (#359): aus, an, an und gesperrt (ab Beginn), aus und gesperrt (Beginn vorbei).
        "publish_switches": [
            {"id": f"katalog-schalter-{number}", "title": event_texts.PUBLISHED_SWITCH, "checked": checked,
             "href": None if locked else "#h-schalterrueckfrage"}
            for number, (checked, locked) in enumerate(((False, False), (True, False), (True, True), (False, True)),
                                                        start=1)],
        "calendars": [calendar_sheets(camp), calendar_sheets(thing)],
        # Fortschrittsanzeige (#380): Schritt 1 erledigt, Schritt 2 der aktuelle, seit #358 „Einladungstext“, seit #360
        # vier Schritte.
        "steps": _steps(2),
        # Editor (#358) mit erfundenem Text wie im Zielbild, Ansicht 1; das Formular schickt nichts ab.
        "invitation_form": InvitationForm(initial={"invitation_text": KATALOG_INVITATION}, form_id="katalog-editor",
                                          auto_id="katalog_einladung_%s"),
        "invitation": invitation_tile(Event(name=camp.name, invitation_text=KATALOG_INVITATION), "#h-editor",
                                      event_texts.INVITATION_EDIT),
        # Die breite Form des Dialogs (#358, N2) an ihrem Platz im Katalog; der Knopf schickt nichts ab.
        "wide_dialog": {"title": event_texts.INVITATION_EDIT, "subtitle": camp.name, "close_href": "#h-dialog",
                        "confirm_action": "#h-dialog", "confirm_label": event_texts.SAVE_BUTTON,
                        "confirm_primary": True, "wide": True, "preview_id": "h-dialog-breit"},
        "cancel_dialog": cancel,
        # Adressfeld (#163) wie nach „Übernehmen“ (Zielbild, Ansicht 3); der Knopf schickt im Katalog nichts ab.
        "address_form": AddressForm(initial={"street": "Burgweg 1", "postal_code": "99999", "city": "Musterhausen",
                                             "state": "HE", "country": GERMANY}, auto_id="katalog_adresse_%s"),
        "address": {"form_id": "katalog-adresse", "search_action": "#h-adressfeld", "hits": [], "notice": None},
        # Trefferliste in der Form „Ort“ (#163, Zielbild, Ansicht 2), erfunden wie in den Szenarien.
        "place_hits": [_hit(place) for place in (
            address_search.Place("Burg Ludwigstein", "Burgweg 1", "99999", "Musterhausen", "HE", GERMANY, "51.326", "9.904"),
            address_search.Place("Zeltplatz am Exempelsee", "", "123 45", "Exempelby", "", "SE", "59.3", "18.0"),
        )],
    }


def _stacked_examples() -> dict:
    """Erfundene Beispiele für den Baustein „Flächen untereinander“ (#434): zwei Flächen wie auf der Seite einer
    Anmeldung."""
    return {"stacked": {"event": "Probelager 2027", "period": "15.05.2027 bis 17.05.2027",
                        "persons_title": event_texts.REGISTERED_PERSONS, "persons": ["Wanda Walhall", "Paul Probe"]}}


def _circle_examples() -> dict:
    """Erfundene Beispiele für die Bausteine der Kreise (#381): Meldung mit Link, mehrzeiliges Textfeld, Eintrag zum
    Öffnen, Einladung und Zurück-Zeile, wie im Zielbild docs/zielbilder/kreise.html."""
    count = circle_texts.MEMBER_COUNT
    return {
        "circle_hint": {"title": circle_texts.START_TITLE, "link": circle_texts.START_LINK,
                        "text": circle_texts.START_TEXT % {"name": "Rabe (Tom Probst)",
                                                            "circle": "Planungsteam Vorbereitungstreffen"}},
        "circle_form": CircleForm(initial={"description": "Wir planen das Vorbereitungstreffen des DPV im Frühjahr "
                                                          "2028."}, auto_id="katalog_kreis_%s"),
        "circle_entries": [
            {"href": "#h-eintragoeffnen", "symbol": "kreis", "title": "Planungsteam Vorbereitungstreffen",
             "line": count % {"count": 3}, "mark": circle_texts.MANAGING},
            {"href": "#h-eintragoeffnen", "symbol": "kreis", "title": "Singekreis Boreas", "line": count % {"count": 1},
             "mark": ""},
        ],
        "circle_invitations": [
            {"title": "Planungsteam Vorbereitungstreffen", "by_line": circle_texts.INVITES_YOU % {"name": "Rabe (Tom Probst)"},
             "text": "Wir planen das Vorbereitungstreffen des DPV im Frühjahr 2028.", "accept_action": "#h-einladung",
             "decline_action": "#h-einladung"},
            {"title": "Arbeitskreis Bundesfahrt", "by_line": circle_texts.INVITES_YOU % {"name": "Möwe (Svea Beispiel)"},
             "text": "", "accept_action": "#h-einladung", "decline_action": "#h-einladung"},
        ],
        "circle_back": {"href": "#h-zurueckzeile", "label": circle_texts.NAV, "current": "Planungsteam Vorbereitungstreffen"},
    }


@without_personal_data("Bausteinkatalog: nur erfundene Beispiele (#176).")
@with_editor
def building_blocks(request: HttpRequest) -> HttpResponse:
    """Bausteinkatalog (#176): jeder entschiedene Baustein mit erfundenen Beispielen.

    Jeder Baustein steht hier über dasselbe Vorlagenstück, das die echten Seiten einbinden,
    damit der Katalog nie vom echten Aussehen abweicht. Nur auf dem eigenen Rechner und in der
    Testumgebung; im Betrieb antwortet die Adresse wie eine, die es nicht gibt, für alle.
    """
    if not settings.BUILDING_BLOCKS_VISIBLE:
        raise Http404
    role = Role.Kind
    examples = {
        # Feld zum Antippen (#180) mit erfundenem Fahrtennamen; eigene Kennungen, damit nichts mit
        # anderen Feldern der Seite zusammenfällt. Das Formular hier schickt nichts ab.
        "scout_name_form": ScoutNameForm(initial={"scout_name": "Kiwi"}, auto_id="katalog_%s"),
        # Datumsfeld (#117) mit erfundenem Datum; der Fehler am Feld sieht aus wie beim Textfeld darüber.
        "date_form": ManagedPersonForm(initial={"birth_date": date(2015, 5, 14)}, auto_id="katalog_datum_%s"),
        # Datumsfeld mit Uhrzeit (#379): Beginn wie beim Anlegen vorausgefüllt, mit erfundenem Tag.
        "event_form": EventForm(initial={"start": date(2028, 6, 2), "start_time": time(18, 0)},
                                auto_id="katalog_va_%s"),
        # Veranstaltung in einer Liste und Kalenderblätter (#379), erfunden wie in den Szenarien; nichts aus der Datenbank.
        **_event_examples(),
        "membership": {"label": _("Mitgliedschaft"), "org": "Sippe Falken", "way": "Pfadfinderbund Boreas › Stamm Walhall"},
        # Rollen ohne zweite Zeile (#219); die lange Organisation zeigt den Umbruch.
        "tiles": [
            {"label": label, "org": org} for label, org in [
                (role.GROUP_LEAD.label, "Meute Wölfe"),
                (role.TROOP_LEAD.label, "Stamm Walhall vom Nordseestrand"),
                (role.ADMIN.label, _("DPV Anmeldetool")),
            ]
        ] + [{"label": role.EVENT_TEAM.label, "org": "DPV"}],
        # Vier kurze Meldungen nacheinander zeigen den Stapel (#186, Szenarien 12 und 13).
        "short_stack": ["Leitung Sippe Falken ist benannt.", "Leitung Sippe Eulen ist benannt.",
                        "Leitung Meute Wölfe ist benannt.", "Leitung Sippe Biber ist benannt."],
        # Seite „Organisation“ (#189), erfunden wie in den Szenarien; nichts kommt aus der Datenbank.
        **_organisation_examples(),
        # Kreise (#381), erfunden wie im Zielbild; nichts aus der Datenbank.
        **_circle_examples(),
        **_stacked_examples(),
        # Kreisauswahl (#387), erfunden wie im Zielbild des Teilnahmekreises; nichts aus der Datenbank.
        **_audience_examples(),
        # Der Profilkreis liest nur den kurzen Namen; hier erfunden, nicht der der angemeldeten Person.
        "named": {"short_name": "Kim"},
        "unnamed": {"short_name": ""},
    }
    blocks = {key: dict(block, id=f"h-{key}") for key, block in BUILDING_BLOCKS.items()}
    # Der Katalog zeigt den Editor (#358) und lädt dafür Trix.
    context = {"blocks": blocks, "examples": examples, "pattern_form": PatternForm.example(), "editor_page": True}
    return render(request, "core/bausteine.html", context)
