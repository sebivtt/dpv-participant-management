"""Die zentrale Rechteprüfung: wer welche Personen und Leitungen sieht und wo jemand Leitung ist (#90).

Grundlage sind BER-01 (geschlossene Liste der Gründe, Personendaten zu sehen), ROL-02
(einspringende Leitung) und `docs/rechtematrix.md`. Jede Seite fragt `request.rights`; keine
Seite liest Personen- oder Anmeldedaten selbst aus der Datenbank (`CONTRIBUTING.md`,
Abschnitt 4; der Rundumtest meldet Verstöße).

Was gebaut ist, zeigt die Spalte „Stand“ der Einträge je Kennung in `docs/rechtematrix.md`. Weitere Gründe und Aktionen
kommen mit ihren Seiten an diese Stelle (Protokoll der Nachklärung von #90 vom 25.10.2026).

Rollen und Einheiten werden beim ersten Bedarf einer Anfrage einmal geladen und mit der Anfrage
verworfen. Einen Zwischenspeicher über Anfragen hinweg gibt es nicht: Wer eine Rolle verliert
oder nicht mehr einspringt, verliert die Rechte beim nächsten Klick (Entscheidung vom 24.10.2026,
F4.6). Fehlt eine Angabe (kein Login, keine Mitgliedschaft, keine Einheit), ist das Ergebnis
immer „verboten“ (F4.3).

Wie eine Seite „verboten“ zeigt, regelt diese Stelle für alle Seiten (#64, Auslegung von BER-01):
Einträge holt eine Seite mit ihrer zufälligen Kennung über `entry()` oder `person()`; ohne Recht
ist der Eintrag „nicht gefunden“ (404), genau wie einer, den es nicht gibt. Einen ganzen Bereich
ohne Kennung in der Adresse öffnet sie über `require_section()`; ohne Recht heißt es „kein
Zugriff“ (403). Meldet eine Seite an einer Adresse mit Kennung trotzdem „kein Zugriff“, macht
`RightsMiddleware` „nicht gefunden“ daraus.
"""

import math
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from functools import cached_property

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import (
    BooleanField,
    CharField,
    Count,
    Exists,
    ExpressionWrapper,
    F,
    Model,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Value,
)
from django.db.models.functions import Concat
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import SimpleLazyObject

from access.keys import has_key, is_key
from accounts.models import AccountSearch, display_name
from circles import texts as circle_texts
from circles.models import Circle, CircleInvitation, CircleMember
from events import invitation
from events import texts as event_texts
from events.models import DEADLINE_FIELDS, deadline_problems
from events.models import EDITABLE_FIELDS as EVENT_FIELDS
from events.models import AUDIENCE_ROLES, AudiencePart, Event, RegisteredPerson, Registration
from persons import texts as person_texts
from persons.models import EDITABLE_FIELDS, DisplayedLead, ManagedPerson, displayed_off_path, roles_blocking
from roles import texts as role_texts
from roles.models import (
    LEAD_ROLE,
    LEADS_IN_UNITS,
    AdminAccess,
    Role,
    RoleChange,
    after_leaving,
    leads_off_path,
    on_path,
)
from units import texts as unit_texts
from units.models import Kind as UnitKind
from units.models import Unit

R = Role.Kind
# Wen die Verbandsleitung als Leitung sieht (RO-05): Bundesleitungen, Verbandsleitungen und das
# DPV-Veranstaltungsteam, im ganzen Verband.
SEEN_BY_FEDERATION_LEAD = (R.ASSOCIATION_LEAD, R.FEDERATION_LEAD, R.EVENT_TEAM)
# Was über eine Leitung nach BER-01, Grund 3 sichtbar ist: Name, Fahrtenname und Rolle, nie die
# Mail (#136, B2; #111). Den vollen Namen daraus bildet `accounts.models.display_name()`; ohne Namen
# zeigen Seiten den Benutzernamen wie „Mein Profil“ (#189, A12). Interne Nummern von Konto und
# Einheit gibt die Liste nicht heraus, damit keine auf eine Seite gerät (#156); Seiten ordnen die
# Leitungen über die Kennungen von Konto und Einheit zu (#189), die Knöpfe zum Entfernen nennen die
# Kennung der Rolle (#191). `locked` kennzeichnet ein im Tool gesperrtes Konto; solche Leitungen
# stehen nur in der Liste, wer sie entfernen darf (#189, Frage B).
LEAD_FIELDS = ("kind",)
LEAD_NAMES = {
    "first_name": F("user__first_name"),
    "last_name": F("user__last_name"),
    "scout_name": F("user__scout_name"),
    "username": F("user__username"),
    "user_key": F("user__key"),
    "unit_name": F("unit__name"),
    "unit_key": F("unit__key"),
    "role_key": F("key"),
    "locked": ExpressionWrapper(Q(user__is_active=False), output_field=BooleanField()),
}
# Vorschläge beim Tippen erst ab so vielen Zeichen und höchstens so viele (PK-09, Frage 10 aus #93).
SUGGESTION_MIN = 3
SUGGESTION_MOST = 10
# Zeichen, die in anderen Suchen für „beliebig“ stehen; allein gesucht zeigen sie nichts (PK-15).
WILDCARDS = frozenset("*%_")
# Suchlimit für „Suchen“ über die genaue Mail oder den Benutzernamen (PK-24, Frage D aus #93).
SEARCH_LIMIT = 20
SEARCH_WINDOW = timedelta(minutes=60)
# Wie weit eine Leitung eine Einheit auf der Seite „Organisation“ sieht (#189).
MANAGE = "manage"  # im eigenen Bereich: Seite mit Mails, wo sie die Person sieht
READ = "read"  # auf der Kette nach oben: Seite nur lesen
NAME_ONLY = "name"  # sonst im eigenen Bund: nur der Name in der Gliederung
HEAD = "head"  # Admins (#92): jede Organisation außer dem Verband, ihre Seite nur mit dem Kopf zum Starten
# Wie viel eine Stufe zeigt, für das Protokoll im Support-Zugang (`record_view()`); Name und Kopf zeigen keine Personen.
_DEPTH = {MANAGE: 2, READ: 1}
# Die Anlässe eines Support-Zugangs, in der Reihenfolge des Dialogs; freien Text gibt es nicht (#92, Frage 4).
SUPPORT_REASONS = (AdminAccess.Detail.LEAD_REQUEST, AdminAccess.Detail.DEBUGGING, AdminAccess.Detail.DATA_SUBJECT,
                   AdminAccess.Detail.OTHER)
# Die Wahl beim Austragen (#286, #65 Frage 17): „hoch“ heißt danach direkt zur Organisation darüber,
# „ganz“ heißt danach keiner Organisation mehr; der Wert sagt, ob die Person ganz ausgetragen wird.
EXPEL_CHOICES = {"hoch": False, "ganz": True}
# Verwaltete Personen gehören immer zu einer Organisation: Beim Austragen gibt es nur „hoch“ (#118, Frage 1).
MANAGED_EXPEL_CHOICE = "hoch"
# Was als Zuordnung zählt (BER-03): Mitgliedschaft in Gruppe, Stamm, Ring oder Bund, auch mit Leitungsrolle, dazu
# Verbandsleitung und DPV-Veranstaltungsteam. Admin zählt nicht (VA-05).
ASSIGNMENT = (R.MEMBER, *LEADS_IN_UNITS, R.FEDERATION_LEAD, R.EVENT_TEAM)
# Wer im Teilnahmekreis über den eigenen Bund hinaus wählt: andere Bünde als Ganzes, Rollen und „Alle“ (TK-02, ROL-05).
WIDE_AUDIENCE = (R.ASSOCIATION_LEAD, R.FEDERATION_LEAD, R.EVENT_TEAM)
# Wo die Meldung nach Ablauf eines Support-Zugangs bis zur nächsten Seite wartet (#92, SA1, SA2).
SUPPORT_EXPIRED_SESSION_KEY = "support_abgelaufen"


class Rights:
    """Was eine Person sehen darf und wo sie Leitung ist, für genau eine Anfrage.

    Für jede Anfrage entsteht ein neues Objekt (`RightsMiddleware`); es merkt sich die Rollen
    nur für diese Anfrage. Mehrere Rollen zählen zusammen: Die Person darf alles, was eine davon
    erlaubt (#90). Die Rolle Admin gibt keine Rechte einer Leitung (#89); ihr Weg ist der
    Support-Zugang (#92): Solange er läuft, zählt seine Organisation wie eine selbst geleitete,
    mit allen Rechten ihrer Leitung über dieselben Prüfungen. Was ein Admin allein dadurch sieht
    oder ändert, kommt ins Protokoll der Admin-Zugriffe (`record_view()`, `record_shown()`,
    `record_search()`, `_record_change()`).
    """

    def __init__(self, user, support: bool = True) -> None:
        # Ohne gespeichertes, aktives Konto gibt es keine Rechte, auch nicht auf sich selbst.
        valid = user is not None and getattr(user, "pk", None) is not None and getattr(user, "is_active", False)
        self.user = user if valid else None
        # Mit `support=False` zählen nur die eigenen Rollen; so erkennt das Protokoll, was nur der Zugang erlaubt.
        self._with_support = support
        # Je Anfrage höchstens ein Eintrag „ansehen“: eine Suche zählt schon als Ansehen der Seite (#92).
        self._viewed = False

    # Was einmal pro Anfrage aus der Datenbank kommt

    @cached_property
    def _own_roles(self) -> list[tuple[str, int | None]]:
        if self.user is None:
            return []
        return list(Role.objects.filter(user_id=self.user.pk).values_list("kind", "unit_id"))

    @cached_property
    def _tree(self) -> dict[int, tuple[int | None, str]]:
        """Jede Einheit mit der Einheit darüber und ihrer Ebene."""
        return {pk: (parent, kind) for pk, parent, kind in Unit.objects.values_list("pk", "parent_id", "kind")}

    @cached_property
    def _children(self) -> dict[int, list[int]]:
        children: dict[int, list[int]] = {}
        for pk, (parent, _kind) in self._tree.items():
            if parent is not None:
                children.setdefault(parent, []).append(pk)
        return children

    @cached_property
    def _units_with_lead(self) -> frozenset[int]:
        """Einheiten mit mindestens einer Leitung mit Konto (ROL-02).

        Jede Rolle gehört zu einem Konto; angezeigte Leitungsrollen verwalteter Personen
        (#99) stehen nicht in dieser Tabelle und zählen deshalb nie (VP-16). Ein im Tool
        gesperrtes Konto zählt nicht, sonst hätte niemand in der Einheit Rechte (Sebastian,
        25.10.2026, Kommentar in #90).
        """
        leads = Role.objects.filter(kind__in=LEADS_IN_UNITS, user__is_active=True)
        return frozenset(leads.values_list("unit_id", flat=True))

    # Bausteine

    @cached_property
    def _led(self) -> frozenset[int]:
        """Die Einheiten, die die Person leitet (Gruppe, Stamm, Ring oder Bund), dazu die eines laufenden Support-Zugangs (#92)."""
        led = {unit for kind, unit in self._own_roles if kind in LEADS_IN_UNITS and unit is not None}
        if self.support is not None:
            led.add(self.support.unit.pk)
        return frozenset(led)

    @cached_property
    def _membership(self) -> int | None:
        return next((unit for kind, unit in self._own_roles if kind == R.MEMBER), None)

    @cached_property
    def area(self) -> frozenset[int]:
        """Der Bereich: die geleiteten Einheiten mit allen Einheiten darunter (BER-01, Grund 2)."""
        found: set[int] = set()
        for unit in self._led:
            found |= self._below(unit)
        return frozenset(found)

    @cached_property
    def chain(self) -> frozenset[int]:
        """Die Kette nach oben: ab der Mitgliedschaft und ab jeder geleiteten Einheit bis zum Bund (#150, C3)."""
        starts = set(self._led)
        if self._membership is not None:
            starts.add(self._membership)
        found: set[int] = set()
        for unit in starts:
            found |= self._above(unit)
        return frozenset(found)

    @cached_property
    def _covered(self) -> frozenset[int]:
        """Einheiten ohne Leitung mit Konto, für die die Person einspringt (ROL-02, EH-18).

        Von jeder geleiteten Einheit nach unten: Jede Einheit ohne Leitung gehört dazu und
        ebenso, was darunter wieder ohne Leitung ist. Eine Einheit mit Leitung beendet den Weg;
        für die Einheiten darunter springt dann diese Leitung ein. Nach oben springt niemand
        ein: Für einen Bund ohne Bundesleitung gibt es keine einspringende Leitung, auch nicht
        die Verbandsleitung, deren Rolle nicht zu den Leitungen in Einheiten zählt (EH-27).
        """
        found: set[int] = set()
        pending = [child for unit in self._led for child in self._children.get(unit, [])]
        while pending:
            unit = pending.pop()
            if unit in self._units_with_lead or unit in found:
                continue
            found.add(unit)
            pending.extend(self._children.get(unit, []))
        return frozenset(found)

    def _below(self, unit: int) -> set[int]:
        found = {unit}
        pending = list(self._children.get(unit, []))
        while pending:
            child = pending.pop()
            found.add(child)
            pending.extend(self._children.get(child, []))
        return found

    def _above(self, unit: int | None) -> set[int]:
        """Die Einheit und alle darüber, ohne den Verband."""
        found = set()
        while unit is not None and unit in self._tree:
            parent, kind = self._tree[unit]
            if kind == UnitKind.FEDERATION:
                break
            found.add(unit)
            unit = parent
        return found

    # Personen (BER-01, Grund 1 und 2)

    def persons(self) -> QuerySet:
        """Die Konten, deren Personendaten die Person sieht: sich selbst und die Mitglieder ihres Bereichs.

        Gefiltert wird in der Datenbank, damit auch große Bünde schnell bleiben (#104). Leitungen,
        die außerhalb des Bereichs Mitglied sind, gehören nicht dazu; von ihnen sieht man nur, was
        `leads()` zeigt (RO-03, Beispiel Berta).
        """
        users = get_user_model().objects
        if self.user is None:
            return users.none()
        members = Role.objects.filter(kind=R.MEMBER, unit_id__in=self.area).values("user_id")
        return users.filter(Q(pk=self.user.pk) | Q(pk__in=members))

    def person(self, key) -> object:
        """Ein Konto aus `persons()` über seine Kennung; ohne Recht „nicht gefunden“ wie bei einer Kennung ohne Eintrag (#64)."""
        return self.entry(self.persons(), key)

    # Wie Seiten „verboten“ zeigen (#64)

    def entry(self, entries: QuerySet, key, allowed: Callable[[Model], bool] | None = None) -> Model:
        """Der Eintrag mit dieser Kennung aus `entries`, den Einträgen, die die Person sehen darf.

        Ohne Recht ist das Ergebnis immer „nicht gefunden“ (404), genau wie bei einer Kennung, zu
        der es keinen Eintrag gibt, und bei einer Kennung in falscher Form: Gibt es den Eintrag,
        aber nicht in `entries`, oder sagt `allowed` für die gewünschte Aktion „nein“, erfährt
        niemand, dass es ihn gibt. Laufende Nummern nimmt die Stelle nicht an. Das gilt auch, wenn
        eine Seite einen Eintrag über einen angehängten Parameter oder ein Formularfeld wählt, z. B.
        aus einer Auswahlliste (#156); die Zugehörigkeit eines neuen Eintrags kommt trotzdem aus der
        Adresse (`CONTRIBUTING.md`, Abschnitt 4).
        """
        if self.user is None or not is_key(key):
            raise Http404
        found = entries.filter(key=key).first()
        if found is None or (allowed is not None and not allowed(found)):
            raise Http404
        return found

    def require_section(self, allowed: bool) -> None:
        """Öffnet einen ganzen Bereich des Tools ohne Kennung in der Adresse, z. B. „Organisation“ (#93).

        Ohne Recht „kein Zugriff“ (403): Welche Bereiche es gibt, ist kein Geheimnis, der Code ist
        öffentlich. Adressen mit Kennung prüfen über `entry()`; meldet eine von ihnen trotzdem
        „kein Zugriff“, zeigt `RightsMiddleware` „nicht gefunden“.

        Seiten melden „kein Zugriff“ nur so oder mit `PermissionDenied`, nie mit einer selbst
        gebauten Antwort mit Status 403: Die erkennt `RightsMiddleware` nicht, und an einer
        Adresse mit Kennung verriete sie, dass es den Eintrag gibt.
        """
        if self.user is None or not allowed:
            raise PermissionDenied

    # Seite „Organisation“ (#189)

    def sees_organisation(self) -> bool:
        """Hat die Person als Leitung von Gruppe bis Bund einen Bereich unter „Organisation“ (EH-08)?

        Nur dann verwaltet sie dort etwas. Mitglieder ohne Leitungsrolle lesen nur (`reads_organisation()`,
        #134); Konten ohne Zuordnung, das DPV-Veranstaltungsteam und die Verbandsleitung ohne weitere Rolle
        öffnen keine Einheit (EH-09, EH-05). Den Menüpunkt haben zusätzlich Mitglieder, Verbandsleitung und
        Team (`sees_menu()`, #94, #134) und Admins; Admins
        öffnen ohne Support-Zugang jede Seite nur mit dem Kopf (`unit_access()`, #92), im Zugang
        zählt seine Organisation wie eine geleitete (`_led`). Endet die letzte Leitungsrolle oder der
        Zugang, fehlt das beim nächsten Klick.
        """
        return bool(self._led)

    def reads_organisation(self) -> bool:
        """Gliederung des eigenen Bundes und Seiten auf der Kette nach oben, nur lesend: Leitungen und Mitglieder (EH-02, #134).

        Mitglieder ohne Leitungsrolle öffnen die Seiten ihrer Kette nach oben nur lesend, wie die
        Leseseite der Leitungen (EH-28, RO-02, #134 Frage 1); einen Bereich haben sie nicht. Endet die
        Mitgliedschaft, fehlt das beim nächsten Klick (#134 MG1).
        """
        return self.sees_organisation() or self._membership is not None

    @cached_property
    def associations(self) -> frozenset[int]:
        """Die eigenen Bünde: die Bünde auf der Kette nach oben (EH-01). Andere Bünde erscheinen nie (EH-03).

        Admins sehen alle Bünde, nur mit Namen, damit sie eine Organisation für den Support-Zugang wählen (#92, S1).
        """
        if self.is_admin():
            return frozenset(unit for unit, (_parent, kind) in self._tree.items() if kind == UnitKind.ASSOCIATION)
        return frozenset(unit for unit in self.chain if self._tree[unit][1] == UnitKind.ASSOCIATION)

    def unit_access(self, unit: Unit | None) -> str | None:
        """Wie weit die Person eine Einheit auf der Seite „Organisation“ sieht, oder None (#189).

        `MANAGE` im eigenen Bereich (RO-03), `READ` auf der Kette nach oben (RO-01, RO-02, Frage C),
        `NAME_ONLY` für den Rest des eigenen Bundes (EH-01, EH-02, RO-04), sonst nichts: andere Bünde
        und der Verband (EH-03, N7). Mitglieder ohne Leitungsrolle haben keinen Bereich, sehen ihre
        Kette also nur lesend (#134); ohne Leitungsrolle und Mitgliedschaft immer nichts (EH-09). Admins haben überall sonst `HEAD`, außer im Verband: die Seite nur mit dem
        Kopf und dem Knopf „Support-Zugang starten“ (#92, S1, SV5); im Support-Zugang und mit eigener
        Leitungsrolle zählen Bereich und Kette wie bei jeder Leitung.
        """
        if unit is None or unit.pk not in self._tree:
            return None
        reads = self.reads_organisation()
        if self.sees_organisation() and unit.pk in self.area:
            return MANAGE
        if reads and unit.pk in self.chain:
            return READ
        if self.is_admin():
            return HEAD if self._tree[unit.pk][1] != UnitKind.FEDERATION else None
        if reads and self._association_of(unit.pk) in self.associations:
            return NAME_ONLY
        return None

    def opens_unit(self, unit: Unit | None) -> bool:
        """Öffnet sich die Seite dieser Einheit, zum Verwalten, nur zum Lesen oder für Admins nur mit dem Kopf (#189, #92)?"""
        return self.unit_access(unit) in (MANAGE, READ, HEAD)

    def leads_itself(self, unit: Unit | None) -> bool:
        """Leitet die Person diese Einheit selbst? Die Übersicht zeigt am PC die oberste solche Einheit (#189)."""
        return unit is not None and unit.pk in self._led

    def sees_lead_status(self, unit: Unit | None) -> bool:
        """Steht in der Gliederung „ohne Leitung“ an dieser Einheit? Für Leitungen und Mitglieder im eigenen Bund (EH-01, EH-02, #134).

        Admins ohne eigene Rolle dort sehen nur Namen (EH-06); im Support-Zugang zählt sein Bund wie ein eigener.
        """
        return (unit is not None and self.reads_organisation() and unit.pk in self._tree
                and self._association_of(unit.pk) in self._own_associations)

    @cached_property
    def _own_associations(self) -> frozenset[int]:
        """Die Bünde auf der eigenen Kette nach oben, auch für Admins nur diese (anders als `associations`)."""
        return frozenset(unit for unit in self.chain if self._tree[unit][1] == UnitKind.ASSOCIATION)

    def has_lead(self, unit: Unit | None) -> bool:
        """Hat die Einheit eine Leitung mit Konto? Gesperrte Konten zählen nicht (EH-18, #189, A16)."""
        return unit is not None and unit.pk in self._units_with_lead

    def covering_unit(self, unit: Unit | None) -> int | None:
        """Die nächste Einheit darüber mit Leitung, deren Leitung für `unit` einspringt; sonst None (ROL-02).

        Für einen Bund springt niemand ein (EH-27), ebenso nicht, wenn bis zum Bund keine
        Einheit eine Leitung hat. Gibt die interne Nummer zurück; Seiten zeigen nur den Namen.
        """
        if unit is None or self.has_lead(unit) or unit.pk not in self._tree:
            return None
        return self._lead_above(unit.pk)

    def _lead_above(self, unit: int, without: frozenset[int] = frozenset()) -> int | None:
        """Die nächste Einheit über `unit` mit Leitung mit Konto, ohne den Verband; sonst None.

        Einheiten in `without` zählen als ohne Leitung, etwa weil ihre letzte Leitung gerade endet (#286).
        """
        parent = self._tree[unit][0]
        while parent is not None and self._tree[parent][1] != UnitKind.FEDERATION:
            if parent in self._units_with_lead and parent not in without:
                return parent
            parent = self._tree[parent][0]
        return None

    def _association_of(self, unit: int) -> int | None:
        while unit is not None and unit in self._tree:
            parent, kind = self._tree[unit]
            if kind == UnitKind.ASSOCIATION:
                return unit
            unit = parent
        return None

    def own_roles(self) -> list[Role]:
        """Die eigenen Rollen der Person für „Mein Profil“, mit ihren Einheiten (EP-01, ORG-05).

        Zuerst die Mitgliedschaft, dann die Leitungsrollen von der Gruppe bis zum Bund, danach
        Verbandsleitung, DPV-Veranstaltungsteam und Admin; dieselbe Rolle mehrmals nach dem
        Namen der Einheit (Szenarien vom 25.10.2026 in #96). Die Einheiten darüber bis zum
        Verband sind vorab geladen, damit `Unit.names_above()` keine eigenen Abfragen braucht.
        Jeder Aufruf liest frisch: Eine geänderte Rolle erscheint beim nächsten Klick.
        """
        if self.user is None:
            return []
        roles = Role.objects.filter(user_id=self.user.pk).select_related("unit__parent__parent__parent__parent")
        order = list(R)
        return sorted(roles, key=lambda role: (order.index(role.kind), alphabetical(role.unit.name if role.unit else "")))

    def is_federation_lead(self) -> bool:
        """Ist die Person Verbandsleitung? Dann öffnet „Organisation“ die Seite „Verband“ (EH-08, #94)."""
        return any(kind == R.FEDERATION_LEAD for kind, _unit in self._own_roles)

    def is_event_team(self) -> bool:
        """Ist die Person im DPV-Veranstaltungsteam? Dann öffnet „Organisation“ die Seite „Verband“ nur lesend (EH-04, #134)."""
        return any(kind == R.EVENT_TEAM for kind, _unit in self._own_roles)

    def sees_federation(self) -> bool:
        """Öffnet „Organisation“ die Seite „Verband“? Für Verbandsleitung und DPV-Veranstaltungsteam (#94, #134).

        Auch wenn die Person zusätzlich Leitung oder Mitglied ist; ihren Bund öffnet sie von dort (#94, Nr. 5; #134 MG3).
        Ändern darf dort nur die Verbandsleitung, das Team gibt nur die eigene Rolle ab (RO-18, RO-20).
        """
        return self.is_federation_lead() or self.is_event_team()

    def sees_menu(self) -> bool:
        """Menüpunkt und Bereich „Organisation“: Leitungen, Mitglieder, Verbandsleitung, DPV-Veranstaltungsteam (EH-08) und Admins (#92)."""
        return self.reads_organisation() or self.sees_federation() or self.is_admin()

    def is_admin(self) -> bool:
        """Hat die Person die Rolle Admin? Nur Admins starten einen Support-Zugang (SZ-01, SZ-02)."""
        return any(kind == R.ADMIN for kind, _unit in self._own_roles)

    def has_roles(self) -> bool:
        """Hat die Person eine Mitgliedschaft oder irgendeine Rolle? Ohne beides steht der Hinweis „keiner Organisation zugeordnet“ (#9).

        Der Hinweis richtet sich bewusst nicht nach „Zuordnung“ (BER-03): Admins ohne
        Mitgliedschaft wissen, warum sie keiner Organisation angehören (Klärung von #9 vom
        27.10.2026, Frage 2). Nutzt die Rollen, die die Anfrage ohnehin einmal lädt.
        """
        return bool(self._own_roles)

    # Leitungen benennen (#190)

    def may_appoint(self, unit: Unit | None) -> bool:
        """Darf die Person in dieser Einheit Leitungen benennen (RO-10, RO-11, EH-18)?

        Das ist genau ihr Bereich: die Bundesleitung im ganzen Bund, die Ringleitung in ihrem
        Ring, die Stammesleitung in ihrem Stamm und dessen Gruppen, weitere Leitungen derselben
        Einheit. Wo sie einspringt, liegt ohnehin in ihrem Bereich. Auf der Kette nach oben sieht sie
        nur lesend (EH-28); Verbandsleitung, Mitglieder und Admins ohne Leitungsrolle haben keinen
        Bereich (RO-14, RO-17).
        """
        return unit is not None and self.sees_organisation() and unit.pk in self.area

    def suggestions(self, text: str, unit: Unit | None = None) -> list[dict]:
        """Vorschläge beim Tippen: Personen mit Konto im eigenen Bereich nach Namen (PK-09, PK-10).

        Erst ab `SUGGESTION_MIN` Zeichen, höchstens `SUGGESTION_MOST`, gesucht in Vorname,
        Nachname, beidem zusammen und Fahrtenname, ohne Groß- und Kleinschreibung. Konten ohne
        Zuordnung und Personen außerhalb des Bereichs findet niemand über den Namen (PK-10 bis
        PK-12), gesperrte Konten erscheinen nicht (BV11). „%“ und „_“ stehen hier für sich selbst.

        Mit `unit`, der Organisation des Dialogs „… benennen“, kommen verwaltete Personen dazu, bei denen
        die Rolle auf dem Leitungspfad läge, mit `managed` gekennzeichnet (#99). Dann stehen alle nach
        Nachname und Vorname gemischt; ohne solche Treffer bleibt die Liste, wie sie vor #99 war.
        """
        text = text.strip()
        if not self.sees_organisation() or len(text) < SUGGESTION_MIN:
            return []
        named = self.persons().filter(is_active=True).annotate(
            full_name=Concat("first_name", Value(" "), "last_name", output_field=CharField())
        )
        matches = (Q(first_name__icontains=text) | Q(last_name__icontains=text) | Q(full_name__icontains=text)
                   | Q(scout_name__icontains=text))
        found = named.filter(matches).order_by("last_name", "first_name", "username")[:SUGGESTION_MOST]
        accounts = self._hits(list(found))
        managed = self._managed_suggestions(unit, text) if unit is not None and self.may_appoint(unit) else []
        if not managed:
            return accounts
        mixed = sorted([*accounts, *managed], key=lambda entry: (alphabetical(entry["last_name"]),
                                                                 alphabetical(entry["first_name"])))
        return mixed[:SUGGESTION_MOST]

    def find_accounts(self, text: str) -> list[dict]:
        """Konten über die genaue bestätigte Mail oder den genauen Benutzernamen, ohne Groß- und Kleinschreibung (PK-13).

        Bestätigt heißt: Keycloak hat die Mail beim letzten Login des Kontos als bestätigt gemeldet
        (`EmailAddress.verified`, #251). Eine unbestätigte Mail zeigt dasselbe wie kein Konto. Ein
        Suchbegriff mit @ zählt nur als Mail, nie als Benutzername; sonst fände ein Benutzername, der
        wie eine fremde Mail aussieht, das Konto an der Mail vorbei.

        Für Leitungen von Gruppe bis Bund und für die Verbandsleitung (#94); eine Namenssuche hat
        die Verbandsleitung nicht, `suggestions()` gibt ihr nichts (PK-12).

        Nur Konten, die sich schon einmal angemeldet haben und nicht gesperrt sind; ein gesperrtes
        Konto zeigt dasselbe wie keines, damit die Suche keine Sperre verrät (BV11). Ein Teil einer
        Mail findet nichts, und eine Liste aller Konten gibt es nicht (PK-15): Verglichen wird auf
        Gleichheit, Platzhalter wie „%“ gelten als Zeichen. Den Treffer zeigt die Seite ohne die
        Organisation, wenn er außerhalb des eigenen Bereichs liegt (PK-16). Das Suchlimit zählt
        `count_search()`, nicht diese Stelle.
        """
        # Admins ohne Support-Zugang und ohne Leitungsrolle suchen nicht (SZ-06); im Zugang wie die Leitung (#92).
        if not (self.sees_organisation() or self.is_federation_lead()):
            return []
        return self._hits(_exact_accounts(text))

    def _hits(self, users: list) -> list[dict]:
        """Was Vorschläge und Treffer zeigen dürfen: Kennung, Namen und wo die Person Mitglied ist (PK-16).

        `unit_name` und `unit_label` stehen nur bei Mitgliedern des eigenen Bereichs und bei der Person selbst;
        sonst sagt `elsewhere` nur, dass sie schon woanders Mitglied ist. Interne Nummern gibt die
        Liste nicht heraus (#156).
        """
        memberships = dict(
            Role.objects.filter(kind=R.MEMBER, user_id__in=[user.pk for user in users]).values_list("user_id", "unit_id")
        )
        units = {entry.pk: entry for entry in Unit.objects.filter(pk__in=memberships.values())}
        found = []
        for user in users:
            unit = memberships.get(user.pk)
            is_self = user.pk == self.user.pk
            shown = unit is not None and (unit in self.area or is_self)
            found.append({
                "key": user.key,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "scout_name": user.scout_name,
                "username": user.username,
                "unit_name": units[unit].name if shown else "",
                # Mit der Art davor wie beim Aufnehmen, z. B. „Stamm Walhall“ (#285); nur, wo auch der Name steht.
                "unit_label": unit_label(units[unit]) if shown else "",
                "elsewhere": unit is not None and not shown,
                "is_self": is_self,
                "managed": False,
            })
        return found

    def count_search(self) -> int:
        """Zählt eine Suche fürs Suchlimit; 0 heißt erlaubt und gezählt, sonst die Minuten bis zur nächsten (PK-24).

        Höchstens `SEARCH_LIMIT` Suchen in `SEARCH_WINDOW`, Mail und Benutzername zusammen. Eine
        abgewiesene Suche zählt nicht. Die Minuten reichen, bis die älteste gezählte Suche aus der
        Zeitspanne fällt, aufgerundet und mindestens 1; dann geht genau eine Suche wieder. Gleichzeitige
        Suchen derselben Person laufen nacheinander, weil das Konto bis zum Ende gesperrt ist (BV13).
        Einträge, die älter als die Zeitspanne sind, löscht jede Suche für alle Personen, damit nicht mehr
        gespeichert ist als nötig.
        """
        if self.user is None:
            return 0
        with transaction.atomic():
            list(get_user_model().objects.select_for_update().filter(pk=self.user.pk).values_list("pk"))
            now = timezone.now()
            # Alte Einträge aller Personen, damit auch von jemandem, der nie wieder sucht, nichts liegen bleibt.
            AccountSearch.objects.filter(searched_at__lte=now - SEARCH_WINDOW).delete()
            searches = AccountSearch.objects.filter(user_id=self.user.pk)
            times = list(searches.order_by("-searched_at").values_list("searched_at", flat=True)[:SEARCH_LIMIT])
            if len(times) >= SEARCH_LIMIT:
                wait = times[-1] + SEARCH_WINDOW - now
                return max(1, math.ceil(wait.total_seconds() / 60))
            AccountSearch.objects.create(user_id=self.user.pk, searched_at=now)
            return 0

    def appoint(self, unit: Unit, person_key) -> tuple[bool, str]:
        """Benennt eine Person als Leitung der Einheit; gibt zurück, ob es geklappt hat, und die Meldung.

        Ohne Recht in dieser Einheit oder mit einer Kennung, die keine erreichbare Person nennt
        (gesperrt, nie angemeldet und nicht im eigenen Bereich), ist das Ergebnis „nicht gefunden“.
        Abgelehnt mit Meldung wird, wer sich selbst benennen will (RO-12), wer dort schon Leitung
        ist (BV3), wer außerhalb des eigenen Bereichs schon Mitglied ist (BV1, ohne die
        Organisation zu nennen) und wer die Rolle danach nicht auf seinem Leitungspfad hätte (BV2,
        #89). Wer noch nirgends Mitglied ist, wird Mitglied der Einheit (B7, B8). Die Rolle gilt
        sofort und steht im Protokoll (#91). Gleichzeitige Benennungen derselben Person laufen
        nacheinander, weil ihr Konto bis zum Ende gesperrt ist; die zweite sieht „schon …“ (BV12).
        Gesperrt ist auch das eigene Konto, dann der Bund, und das Recht wird unter der Sperre noch einmal
        geprüft: Wer gerade als Leitung entfernt wird, benennt danach niemanden mehr (#191), und wer nur
        über einen Ring Recht hatte, aus dem die Einheit gleichzeitig wechselt, auch nicht (#295).
        """
        if not self.may_appoint(unit) or not is_key(person_key):
            raise Http404
        users = get_user_model().objects
        kind = LEAD_ROLE[unit.kind]
        with transaction.atomic():
            found = users.filter(key=person_key).values_list("pk", flat=True).first()
            if found is None:
                raise Http404
            me = self._lock_with(found)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            if not fresh.may_appoint(unit):
                raise Http404
            reachable = Q(last_login__isnull=False) | Q(pk__in=fresh.persons().values("pk"))
            target = users.filter(reachable, pk=found, is_active=True).first()
            if target is None:
                raise Http404
            values = {"person": display_name(target.first_name, target.last_name, target.scout_name) or target.username,
                      "role": kind.label, "unit": unit.name}
            roles = Role.objects.filter(user_id=target.pk)
            membership = roles.filter(kind=R.MEMBER).select_related("unit").first()
            if target.pk == me.pk and fresh._only_via_support(lambda rights: rights.may_appoint(unit)):
                return False, str(role_texts.SUPPORT_NOT_YOURSELF)
            if target.pk == me.pk:
                own = membership.unit.name if membership else unit.name
                return False, str(unit_texts.NOT_YOURSELF % {"unit": own})
            if roles.filter(kind=kind, unit_id=unit.pk).exists():
                return False, str(unit_texts.ALREADY_LEAD % values)
            if membership is not None and membership.unit_id not in fresh.area:
                return False, str(unit_texts.MEMBER_ELSEWHERE)
            only_via_support = fresh._only_via_support(lambda rights: rights.may_appoint(unit) and (
                membership is None or membership.unit_id in rights.area))
            try:
                Role(user=target, kind=kind, unit=unit).save(by=me)
            except ValidationError as error:
                if error.error_list[0].code != "outside_path":
                    raise
                target_name = unit_texts.KIND_AND_NAME[unit.kind] % {"unit": unit.name}
                return False, str(unit_texts.NOT_ON_PATH % {**values, "unit": membership.unit.name, "target": target_name})
            fresh._record_change(only_via_support)
        return True, str(unit_texts.APPOINTED % values)

    def _lock_with(self, other: int):
        """Sperrt das eigene Konto und das Konto `other` bis zum Ende der Transaktion, immer nach Nummer geordnet.

        Die feste Reihenfolge verhindert, dass sich zwei Anfragen gegenseitig blockieren, etwa wenn
        Wanda und Willi sich gleichzeitig entfernen (CV5). Gibt das eigene Konto frisch aus der
        Datenbank zurück, also auch eine inzwischen gesetzte Sperre: Für ein gesperrtes Konto gibt
        `Rights` keine Rechte. Gibt es das Konto nicht mehr, ist das Ergebnis None, ebenso ohne Rechte.
        """
        users = get_user_model().objects.select_for_update().filter(pk__in={self.user.pk, other}).order_by("pk")
        return {user.pk: user for user in users}.get(self.user.pk)

    # Personen einer Organisation und „Person aufnehmen“ (#285, Teil 1 von #65)

    def members(self, unit: Unit | None) -> list:
        """Die direkten Mitglieder einer Organisation im eigenen Bereich, mit ihren Leitungsrollen (#65, Frage 8).

        Nur Personen, deren Daten die Person ohnehin sieht (`persons()`, BER-01, Grund 2); außerhalb
        des eigenen Bereichs, auch auf der Kette nach oben, ist die Liste leer. Mitglieder der
        Organisationen darunter stehen auf deren Seite. Die Leitungsrollen jeder Person stehen in
        `lead_roles`, mit ihren Organisationen vorab geladen, damit die Liste nicht je Person die
        Datenbank fragt (PG8). Gesperrte Konten stehen dabei, wie gesperrte Leitungen (#189, Frage B).
        """
        if unit is None or not self.sees_organisation() or unit.pk not in self.area:
            return []
        direct = Role.objects.filter(kind=R.MEMBER, unit_id=unit.pk).values("user_id")
        leads = Prefetch("roles", queryset=Role.objects.filter(kind__in=LEADS_IN_UNITS).select_related("unit"),
                         to_attr="lead_roles")
        return list(self.persons().filter(pk__in=direct).prefetch_related(leads))

    def may_admit(self, unit: Unit | None) -> bool:
        """Darf die Person in diese Organisation Personen mit Konto aufnehmen (PK-17, PK-26, EH-18)?

        Nur die Leitung der Organisation selbst und, solange dort keine Leitung mit Konto ist, die
        einspringende Leitung darüber (`leads_unit()`); in Organisationen darunter nicht. Die
        Verbandsleitung, das DPV-Veranstaltungsteam, Mitglieder und Admins leiten keine
        Organisation und nehmen niemanden auf (PK-23). Die automatische Mitgliedschaft beim
        Benennen als Leitung (#89) läuft über `appoint()`, nicht hier.
        """
        return unit is not None and self.leads_unit(unit)

    def admit(self, unit: Unit, person_key) -> tuple[bool, str]:
        """Nimmt eine Person mit Konto als Mitglied der Organisation auf; gibt zurück, ob es geklappt hat, und die Meldung.

        Ohne Recht in dieser Organisation oder mit einer Kennung, die keine erreichbare Person nennt
        (gesperrt, nie angemeldet und nicht im eigenen Bereich), ist das Ergebnis „nicht gefunden“.
        Wer schon Mitglied ist, bekommt im eigenen Bereich „… ist schon Mitglied in …“ (PG5),
        außerhalb einen Satz ohne die Organisation (PK-18, PK-16). Die Person muss nicht zustimmen;
        die Mitgliedschaft gilt sofort und steht im Protokoll (#91). Niemand nimmt sich selbst auf
        (EP-08); eine Leitung ist ohnehin schon Mitglied. Gleichzeitige Aufnahmen derselben Person
        laufen nacheinander, weil ihr Konto bis zum Ende gesperrt ist: Die zweite sieht die erste
        Mitgliedschaft (PG4). Das Recht wird unter der Sperre des Bundes noch einmal geprüft, wie bei
        `appoint()` (#295).
        """
        if not self.may_admit(unit) or not is_key(person_key):
            raise Http404
        users = get_user_model().objects
        with transaction.atomic():
            found = users.filter(key=person_key).values_list("pk", flat=True).first()
            if found is None:
                raise Http404
            me = self._lock_with(found)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            if not fresh.may_admit(unit):
                raise Http404
            reachable = Q(last_login__isnull=False) | Q(pk__in=fresh.persons().values("pk"))
            target = users.filter(reachable, pk=found, is_active=True).first()
            if target is None:
                raise Http404
            name = display_name(target.first_name, target.last_name, target.scout_name) or target.username
            if target.pk == me.pk and fresh._only_via_support(lambda rights: rights.may_admit(unit)):
                return False, str(role_texts.SUPPORT_NOT_YOURSELF)
            membership = Role.objects.filter(user_id=target.pk, kind=R.MEMBER).select_related("unit").first()
            if membership is not None:
                if membership.unit_id in fresh.area or target.pk == me.pk:
                    if target.pk != me.pk:
                        # Nennt erst der Support-Zugang die Organisation, zählt die Meldung als „ansehen“ (#446).
                        self.record_shown([membership.unit_id], lambda own: list(own.area))
                    return False, str(unit_texts.ALREADY_MEMBER % {"person": name, "unit": unit_label(membership.unit)})
                return False, str(unit_texts.OTHER_ORGANISATION)
            if target.pk == me.pk:
                raise Http404
            only_via_support = fresh._only_via_support(lambda rights: rights.may_admit(unit))
            Role(user=target, kind=R.MEMBER, unit=unit).save(by=me)
            fresh._record_change(only_via_support)
        return True, str(unit_texts.ADMITTED % {"person": name, "unit": unit_label(unit)})

    # Austragen und Austreten (#286, Teil 2 von #65)

    def may_expel(self, unit: Unit | None) -> bool:
        """Darf die Person Mitglieder dieser Organisation austragen (PK-21, PK-22, EH-18, EH-19)?

        Wie beim Aufnehmen nur die Leitung der Organisation selbst und, solange dort keine Leitung
        mit Konto ist, die einspringende Leitung darüber; in Organisationen darunter mit eigener
        Leitung nicht. Verbandsleitung, DPV-Veranstaltungsteam, Mitglieder und Admins leiten keine
        Organisation und tragen niemanden aus (PK-23). Auch sich selbst darf die Leitung austragen
        (Sebastian bei der Umsetzung von #286, 10.11.2026).
        """
        return unit is not None and self.leads_unit(unit)

    def _expellable(self, unit: Unit, person_key) -> Role:
        """Die Mitgliedschaft der Person mit dieser Kennung direkt in `unit`, wenn die Person dort austragen darf.

        Sonst „nicht gefunden“, auch für ein Mitglied einer Organisation darunter und für eine Person,
        die gerade ausgetragen wurde oder ausgetreten ist (PG3).
        """
        if not self.may_expel(unit) or not is_key(person_key):
            raise Http404
        found = self.person(person_key)
        membership = Role.objects.filter(user_id=found.pk, kind=R.MEMBER, unit_id=unit.pk).select_related(
            "user", "unit__parent").first()
        if membership is None:
            raise Http404
        return membership

    def expulsion(self, unit: Unit, person_key) -> dict:
        """Was der Dialog „Austragen“ zeigt; ohne Recht „nicht gefunden“ (PK-21, #65 Frage 11 und 17).

        `person` ist der Name wie in der Liste, `options` die Wahlmöglichkeiten in der Reihenfolge des
        Dialogs: „hoch“ (direkt zur Organisation darüber, nicht beim Bund) und „ganz“ (keiner
        Organisation mehr). Je Möglichkeit `target`, die Organisation danach oder None, und `endings`,
        die Leitungsrollen, die dabei enden (`_endings()`). Ändert nichts.
        """
        membership = self._expellable(unit, person_key)
        user = membership.user
        options = []
        for choice, entirely in EXPEL_CHOICES.items():
            if not entirely and unit.kind == UnitKind.ASSOCIATION:
                continue
            options.append({"value": choice, "target": after_leaving(unit, entirely),
                            "endings": self._endings(membership, unit, entirely)})
        return {"person": display_name(user.first_name, user.last_name, user.scout_name) or user.username,
                "options": options}

    def expel(self, unit: Unit, person_key, choice: str) -> str:
        """Trägt ein Mitglied der Organisation aus; gibt die kurze Meldung zurück (PK-21).

        `choice` ist „hoch“ oder „ganz“ aus `EXPEL_CHOICES`; beim Bund gibt es nur „ganz“. Jede andere
        Wahl, ohne Recht, mit einer fremden Kennung oder wenn die Mitgliedschaft schon nicht mehr in
        dieser Organisation besteht, ist das Ergebnis „nicht gefunden“, und nichts ändert sich. Es enden
        die Leitungsrollen aus `Role.ending_leads()`, jede mit Eintrag im Protokoll (#91); eine Nachricht
        gibt es nicht. Gesperrt sind das eigene Konto und das der Person, dann der Bund, und das Recht wird
        unter der Sperre noch einmal geprüft: Von gleichzeitigen Änderungen an derselben Mitgliedschaft
        gelingt genau eine, die zweite sieht „nicht gefunden“ (PG3); wechselt die Organisation gleichzeitig
        den Ring, gilt der Stand danach, auch für das Ziel von „hoch“ (#295).
        """
        if self.user is None or choice not in EXPEL_CHOICES or not is_key(person_key):
            raise Http404
        entirely = EXPEL_CHOICES[choice]
        if not entirely and unit.kind == UnitKind.ASSOCIATION:
            raise Http404
        with transaction.atomic():
            owner = get_user_model().objects.filter(key=person_key).values_list("pk", flat=True).first()
            if owner is None:
                raise Http404
            me = self._lock_with(owner)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            membership = fresh._expellable(unit, person_key)
            user = membership.user
            name = display_name(user.first_name, user.last_name, user.scout_name) or user.username
            only_via_support = fresh._only_via_support(lambda rights: rights.may_expel(unit))
            if not membership.leave(unit, by=me, entirely=entirely):
                raise Http404
            fresh._record_change(only_via_support)
        return str(unit_texts.EXPELLED % {"person": name, "unit": unit_label(unit)})

    # Verschieben (#287, Teil 3 von #65)

    def may_move(self, unit: Unit | None) -> bool:
        """Darf die Person Mitglieder dieser Organisation in eine Organisation direkt darunter verschieben (PK-19)?

        Wie beim Austragen nur die Leitung der Organisation selbst und, solange dort keine Leitung mit
        Konto ist, die einspringende Leitung darüber (PK-20, EH-18, EH-19); nur dort, wo es eine
        Organisation darunter gibt, also nie bei einer Gruppe (PV5). Auch sich selbst darf die Leitung
        so verschieben (EP-10, #65 Frage 6). Alle ohne Leitungsrolle verschieben niemanden (PK-23).
        """
        return unit is not None and self.leads_unit(unit) and bool(self._children.get(unit.pk))

    def _movable(self, unit: Unit, person_key) -> Role:
        """Die Mitgliedschaft der Person mit dieser Kennung direkt in `unit`, wenn die Person dort verschieben darf.

        Sonst „nicht gefunden“, auch für ein Mitglied einer Organisation darunter oder darüber und für
        eine Person, die gerade verschoben oder ausgetragen wurde.
        """
        if not self.may_move(unit) or not is_key(person_key):
            raise Http404
        found = self.person(person_key)
        membership = Role.objects.filter(user_id=found.pk, kind=R.MEMBER, unit_id=unit.pk).select_related(
            "user", "unit__parent").first()
        if membership is None:
            raise Http404
        return membership

    @staticmethod
    def move_targets(unit: Unit) -> list[Unit]:
        """Die Organisationen direkt unter `unit`, nach dem Alphabet: die einzigen Ziele beim Verschieben (PK-20)."""
        return sorted(Unit.objects.filter(parent_id=unit.pk).select_related("parent"),
                      key=lambda entry: alphabetical(unit_label(entry)))

    def moving(self, unit: Unit, person_key) -> dict:
        """Was der Dialog „Verschieben“ zeigt; ohne Recht „nicht gefunden“ (PK-19, PK-20).

        `person` ist der Name wie in der Liste, `targets` die Organisationen direkt darunter. Ändert nichts.
        """
        user = self._movable(unit, person_key).user
        return {"person": display_name(user.first_name, user.last_name, user.scout_name) or user.username,
                "targets": self.move_targets(unit)}

    def move(self, unit: Unit, person_key, target_key) -> tuple[bool, str]:
        """Verschiebt ein Mitglied von `unit` in eine Organisation direkt darunter; gibt zurück, ob es geklappt hat, und die Meldung.

        Das Ziel kommt nur aus den Organisationen direkt unter `unit` (PK-20, PV9); jedes andere Ziel,
        ohne Recht, mit einer fremden Kennung oder wenn die Mitgliedschaft schon nicht mehr in `unit`
        besteht, ist „nicht gefunden“, und nichts ändert sich. Läge danach eine Leitungsrolle der
        Person nicht mehr auf ihrem Pfad, lehnt das Tool ab und nennt die Rollen (PK-25, #65 N4);
        Leitungsrollen enden beim Verschieben nie. Der Wechsel steht im Protokoll (#91). Gesperrt sind
        das eigene Konto und das der Person, dann der Bund, und das Recht wird unter der Sperre noch
        einmal geprüft: Von gleichzeitigen Änderungen an derselben Mitgliedschaft gelingt genau eine, und
        ein gleichzeitiger Ringwechsel ist entweder schon gespeichert oder wartet (#295).
        """
        if self.user is None or not is_key(person_key) or not is_key(target_key):
            raise Http404
        with transaction.atomic():
            owner = get_user_model().objects.filter(key=person_key).values_list("pk", flat=True).first()
            if owner is None:
                raise Http404
            me = self._lock_with(owner)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            membership = fresh._movable(unit, person_key)
            target = next((entry for entry in self.move_targets(unit) if entry.key == target_key), None)
            if target is None:
                raise Http404
            user = membership.user
            name = display_name(user.first_name, user.last_name, user.scout_name) or user.username
            blocking = membership.leads_outside(target)
            if blocking:
                roles = [str(unit_texts.ROLE_OF % {"role": lead.get_kind_display(), "unit": unit_label(lead.unit)})
                         for lead in blocking]
                text = unit_texts.MOVE_ROLE_DOES_NOT_FIT if len(roles) == 1 else unit_texts.MOVE_ROLES_DO_NOT_FIT
                return False, str(text % {"person": name, "roles": listed(roles), "target": unit_label(target)})
            only_via_support = fresh._only_via_support(lambda rights: rights.may_move(unit))
            membership.unit = target
            membership.save(by=me)
            fresh._record_change(only_via_support)
        return True, str(unit_texts.MOVED % {"person": name, "unit": unit_label(target)})

    def own_membership(self) -> Role | None:
        """Die eigene Mitgliedschaft, frisch gelesen, mit den Organisationen darüber; sonst None (EP-06)."""
        if self.user is None:
            return None
        return Role.objects.filter(user_id=self.user.pk, kind=R.MEMBER).select_related(
            "unit__parent__parent__parent__parent").first()

    def exit_options(self) -> tuple[Role, list[dict]] | None:
        """Was der Dialog „Austreten“ zeigt: die eigene Mitgliedschaft und die Ebenen der eigenen Kette (EP-06).

        Von der eigenen Organisation bis zum Bund, je mit `level`, `target` (die Organisation danach
        oder None) und `endings` wie beim Austragen. Ohne Mitgliedschaft None. Ändert nichts.
        """
        membership = self.own_membership()
        if membership is None:
            return None
        return membership, [{"level": level, "target": after_leaving(level, False),
                             "endings": self._endings(membership, level, False)} for level in _chain_of(membership)]

    def leave_own(self, level_key, from_key) -> str:
        """Tritt aus `level_key` aus, einer Organisation der eigenen Kette; gibt die kurze Meldung zurück (EP-06).

        Austreten gilt nur für die angemeldete Person: Die Mitgliedschaft kommt nie aus der Anfrage
        (EP-07). `from_key` ist die Organisation der Mitgliedschaft, wie der Dialog sie gezeigt hat;
        hat sie sich inzwischen geändert, etwa weil eine Leitung die Person gerade ausgetragen hat, ist
        das Ergebnis „nicht gefunden“, und nichts ändert sich (PG3). Eine Ebene außerhalb der eigenen
        Kette, auch eine manipulierte, ist ebenso „nicht gefunden“ (PG6). Urheber im Protokoll ist die
        Person selbst.
        """
        if self.user is None or not is_key(level_key) or not is_key(from_key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            membership = Rights(me).own_membership()
            if membership is None or membership.unit.key != from_key:
                raise Http404
            level = next((entry for entry in _chain_of(membership) if entry.key == level_key), None)
            if level is None or not membership.leave(level, by=me):
                raise Http404
        return str(unit_texts.LEFT % {"unit": unit_label(level)})

    def _endings(self, membership: Role, left: Unit, entirely: bool) -> list[dict]:
        """Die Leitungsrollen, die enden, wenn `membership` `left` verlässt, für die Vorschau (ROL-01, #191).

        Je Rolle `role` (die Rolle selbst) und `last`: Danach hat ihre Organisation keine Leitung mit
        Konto mehr; gesperrte Leitungen zählen dabei nicht, wie beim Entfernen (C12). Dann nennt
        `cover` die Organisation, deren Leitung einspringt, oder None (EH-18, EH-27); Organisationen,
        die durch dieselbe Änderung ihre letzte Leitung verlieren, springen dabei nicht ein.
        """
        ending = membership.ending_leads(left, entirely)
        found = []
        for role in ending:
            others = Role.objects.filter(unit_id=role.unit_id, kind=role.kind, user__is_active=True)
            found.append({"role": role, "last": not others.exclude(pk=role.pk).exists()})
        emptied = frozenset(entry["role"].unit_id for entry in found if entry["last"])
        for entry in found:
            cover = self._lead_above(entry["role"].unit_id, without=emptied) if entry["last"] else None
            entry["cover"] = Unit.objects.get(pk=cover) if cover is not None else None
        return found

    # Verwaltete Personen (#117, PER-02)

    def _managed_entries(self) -> QuerySet:
        """Die verwalteten Personen, die die Person sieht und bearbeiten darf: alle im eigenen Bereich (VP-02).

        Wie bei Personen mit Konto (BER-01, Grund 2): die Gruppenleitung in ihrer Gruppe, die
        Stammesleitung im ganzen Stamm, Ring- und Bundesleitung alles darunter. Ohne Leitungsrolle von
        Gruppe bis Bund keine, also auch nicht die Verbandsleitung, das DPV-Veranstaltungsteam,
        Mitglieder, Konten ohne Zuordnung und Admins (VP-06). Wer eine Person angelegt hat, zählt nicht
        (VP-05, #89). Gefiltert wird in der Datenbank, wie bei `persons()`.
        """
        if not self.sees_organisation():
            return ManagedPerson.objects.none()
        return ManagedPerson.objects.filter(unit_id__in=self.area)

    def managed_in(self, unit: Unit | None) -> list[ManagedPerson]:
        """Die direkten verwalteten Personen einer Organisation im eigenen Bereich; sonst keine (#117, Frage 1).

        Die einer Organisation darunter stehen auf deren Seite. Ihre angezeigten Leitungsrollen (#99) stehen
        in `shown_leads`, mit ihren Organisationen vorab geladen; so bleiben es zwei Abfragen, egal wie viele
        Personen und Rollen es sind (MG9).
        """
        if unit is None:
            return []
        shown = Prefetch("displayed_leads", queryset=DisplayedLead.objects.select_related("unit"), to_attr="shown_leads")
        return list(self._managed_entries().filter(unit_id=unit.pk).prefetch_related(shown))

    def may_add_managed(self, unit: Unit | None) -> bool:
        """Darf die Person in dieser Organisation eine verwaltete Person anlegen (VP-01, VP-17, EH-18)?

        Wie beim Aufnehmen nur die Leitung der Organisation selbst und, solange dort keine Leitung mit
        Konto ist, die einspringende Leitung darüber (`leads_unit()`); in Organisationen darunter nicht.
        Im Verband nie (#88); dort leitet ohnehin niemand eine Organisation.
        """
        return unit is not None and unit.kind != UnitKind.FEDERATION and self.leads_unit(unit)

    def managed_person(self, unit: Unit, person_key) -> ManagedPerson:
        """Eine verwaltete Person direkt in `unit` über ihre Kennung; ohne Recht „nicht gefunden“ (VP-03).

        Eine Person, die zu einer anderen Organisation gehört, ist hier ebenso „nicht gefunden“, auch
        im eigenen Bereich: Die Organisation der Adresse muss stimmen (MV4). Kennungen von Personen mit
        Konto finden hier nie etwas (MV5).
        """
        return self.entry(self._managed_entries().filter(unit_id=unit.pk), person_key)

    def add_managed(self, unit: Unit, values: dict, creation_key) -> str:
        """Legt eine verwaltete Person in `unit` an; gibt die kurze Meldung zurück, leer, wenn es sie schon gibt (VP-01).

        `values` sind die geprüften Angaben aus `ManagedPersonAddForm`; die Organisation kommt nur aus der
        Adresse (MV4). `creation_key` ist die Kennung des Dialogs: Schickt jemand denselben Dialog zweimal
        ab, etwa mit einem Doppelklick, auch gleichzeitig, bleibt es bei einer Person, und die zweite
        Antwort hat keine Meldung (MG7). Ohne Recht oder mit einer Kennung in falscher Form „nicht
        gefunden“. Gesperrt sind das eigene Konto und der Bund, und das Recht wird darunter frisch geprüft:
        Endet das Einspringen, während der Dialog offen ist, wird niemand angelegt (MW3), auch nicht, weil
        die Organisation gleichzeitig den Ring wechselt (#295).

        Ohne `values["consent"]` legt es niemanden an (DSG-02, #98). Die Bestätigung trägt das eigene Konto
        und die Uhrzeit des Servers, nie Angaben aus dem Formular (VP-11), und steht in derselben Zeile wie
        die Person: Beides wird zusammen gespeichert oder gar nicht (EG1).
        """
        if not self.may_add_managed(unit) or not is_key(creation_key):
            raise Http404
        if values.get("consent") is not True:
            raise ValidationError(person_texts.CONSENT_MISSING, code="consent")
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            if not fresh.may_add_managed(unit):
                raise Http404
            if ManagedPerson.objects.filter(creation_key=creation_key).exists():
                return ""
            only_via_support = fresh._only_via_support(lambda rights: rights.may_add_managed(unit))
            created = ManagedPerson(unit=unit, creation_key=creation_key, consent_by=me, consent_at=timezone.now(),
                                    **{name: values[name] for name in EDITABLE_FIELDS})
            try:
                with transaction.atomic():
                    created.save()
            except IntegrityError:
                # Derselbe Dialog wurde gleichzeitig ein zweites Mal abgeschickt (MG7).
                if ManagedPerson.objects.filter(creation_key=creation_key).exists():
                    return ""
                raise
            # Seit #118 steht das Anlegen als „vergeben“ im Protokoll der Rollenänderungen; scheitert der
            # Eintrag, wird niemand angelegt (VG4).
            RoleChange.record_managed(me, created, unit, RoleChange.Action.GRANTED)
            fresh._record_change(only_via_support)
        return str(person_texts.ADDED % {"person": created.display_name, "unit": unit_label(unit)})

    def edit_managed(self, unit: Unit, person_key, values: dict, version) -> tuple[bool, ManagedPerson, str]:
        """Speichert die Angaben einer verwalteten Person; gibt zurück, ob es geklappt hat, die Person und die Meldung (VP-02).

        `version` ist der Stand, den der Dialog beim Öffnen gezeigt hat. Hat inzwischen jemand anderes
        gespeichert, wird nichts überschrieben: Das Ergebnis ist „nicht geklappt“ mit der Person, wie sie
        jetzt ist, und dem Satz „… wurde inzwischen von jemand anderem geändert. …“ (MG6). Stimmen die Angaben
        genau mit dem Gespeicherten überein (Doppelklick, oder jemand anderes hat dasselbe gespeichert), ist das
        „geklappt“, ohne erneut zu speichern und ohne Eintrag „ändern“ im Protokoll (#391). Ohne Recht, mit
        einer fremden Kennung oder einer Person einer anderen Organisation „nicht gefunden“ (VP-03, MV4,
        MV5). Gesperrt sind das eigene Konto, der Bund und die Person, und das Recht wird darunter frisch
        geprüft: Wer gerade als Leitung entfernt wurde, speichert nichts mehr, auch im schon offenen Dialog
        (MW1, VP-04), ebenso wer nur über einen Ring Recht hatte, aus dem die Organisation gleichzeitig
        wechselt (#295); von zwei gleichzeitigen Änderungen gelingt genau eine.
        """
        if self.user is None or not is_key(person_key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            entry = fresh.entry(fresh._managed_entries().filter(unit_id=unit.pk).select_for_update(), person_key)
            if str(entry.version) != str(version):
                if _same_as_stored(entry, values, EDITABLE_FIELDS):
                    # Doppelklick oder dieselben Angaben von jemand anderem: schon gespeichert (#391).
                    return True, entry, str(person_texts.SAVED % {"person": entry.display_name})
                return False, entry, str(person_texts.CHANGED_MEANWHILE % {"person": entry.display_name})
            only_via_support = fresh._only_via_support(lambda rights: entry.unit_id in rights.area)
            for name in EDITABLE_FIELDS:
                setattr(entry, name, values[name])
            entry.version += 1
            entry.save()
            fresh._record_change(only_via_support)
        return True, entry, str(person_texts.SAVED % {"person": entry.display_name})

    # Veranstaltungen (#100, TEAM-01; Probe in P2)
    #
    # Eigene Rechte hat die Veranstaltungsleitung, nicht die Leitungen der Organisationen (Rechtematrix, „So liest
    # man die Matrix“): Sehen und bearbeiten darf eine Veranstaltung in P2 nur, wer sie leitet (VA-02, VA-03), auch
    # Admins im Support-Zugang nicht. Anlegen darf nur, wer eine Zuordnung hat (BER-03, VA-01, VA-05); wer sie
    # anlegt, leitet sie. Eine Veranstaltung kommt immer über ihre Kennung aus `events()`, sonst „nicht gefunden“.

    def has_assignment(self) -> bool:
        """Hat die Person eine Zuordnung (BER-03)? Mitgliedschaft oder Leitung in Gruppe, Stamm, Ring oder Bund,
        Verbandsleitung oder DPV-Veranstaltungsteam.

        Admin, Veranstaltungsleitung und Ansprechperson allein zählen nicht (VA-05), ebenso nicht ein laufender
        Support-Zugang: Er gibt die Rechte einer Leitung, aber keine Rolle. Nutzt die Rollen, die die Anfrage
        ohnehin einmal lädt.
        """
        return any(kind in ASSIGNMENT for kind, _unit in self._own_roles)

    def events(self) -> QuerySet:
        """Die Veranstaltungen, die die Person leitet (VA-02); andere sieht in P2 niemand (VA-03)."""
        if self.user is None:
            return Event.objects.none()
        return Event.objects.filter(leads=self.user.pk)

    def own_events(self) -> list[Event]:
        """Die eigenen Veranstaltungen für die Liste „Veranstaltungen“, nach Beginn, die früheste zuerst (V5)."""
        return list(self.events().order_by("start", "end", "name", "pk"))

    def event(self, key) -> Event:
        """Eine eigene Veranstaltung über ihre Kennung; sonst „nicht gefunden“ wie ohne Eintrag (VA-03, #64)."""
        return self.entry(self.events(), key)

    def sees_events(self) -> bool:
        """Punkt und Bereich „Veranstaltungen“: mit Zuordnung immer, ohne nur, solange die Person eine leitet (#100)."""
        return self.has_assignment() or self.events().exists()

    def may_create_event(self) -> bool:
        """Darf die Person eine Veranstaltung anlegen? Nur mit Zuordnung (BER-03, VA-01, VA-05)."""
        return self.has_assignment()

    def may_search_address(self) -> bool:
        """Darf die Person die Adresssuche von OpenStreetMap nutzen? Wie beim Anlegen nur mit Zuordnung (VA-07, #163).

        Ein Support-Zugang zählt nicht (`has_assignment()`); eine Veranstaltungsleitung ohne Zuordnung trägt die Adresse
        von Hand ein.
        """
        return self.has_assignment()

    def create_event(self, values: dict, creation_key) -> Event:
        """Legt eine Veranstaltung als Entwurf an; die Person ist danach ihre Veranstaltungsleitung (VA-01, TEAM-01).

        Das ist „Weiter“ in Schritt 1 beim Anlegen (#380): Danach läuft das Anlegen, bis die Person es mit
        `finish_creating()` beendet oder den Entwurf mit `delete_draft()` löscht. `values` sind die geprüften Angaben
        aus `EventForm`; die Leitung kommt nur aus der Anmeldung, nie aus dem Formular (VV3). Ohne Zuordnung „kein
        Zugriff“ (VA-05).
        Gesperrt ist das eigene Konto, und die Zuordnung wird darunter frisch geprüft: Endet die Mitgliedschaft,
        während das Formular offen ist oder gleichzeitig, wird nichts angelegt (VG9); das Beenden einer Rolle
        sperrt dasselbe Konto. `creation_key` ist die Kennung des Formulars: Schickt jemand dasselbe Formular zweimal
        ab, etwa mit einem Doppelklick, auch gleichzeitig, bleibt es bei einer Veranstaltung, und die zweite Antwort
        gibt dieselbe zurück (VG8, #380 BG1). Gehört die Kennung zu einer Veranstaltung, die die Person nicht leitet,
        oder hat sie die falsche Form, ist das „nicht gefunden“.
        """
        self.require_section(self.may_create_event())
        if not is_key(creation_key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            fresh.require_section(fresh.may_create_event())
            if Event.objects.filter(creation_key=creation_key).exists():
                return fresh._created_before(creation_key)
            # Was das Formular nicht kennt, bleibt wie im Datenmodell: ohne Uhrzeit und ohne Ort (#379).
            created = Event(creation_key=creation_key, creating_by=me,
                            **{name: values[name] for name in EVENT_FIELDS if name in values})
            try:
                with transaction.atomic():
                    created.save()
            except IntegrityError:
                # Dasselbe Formular wurde gleichzeitig ein zweites Mal abgeschickt (VG8).
                if not Event.objects.filter(creation_key=creation_key).exists():
                    raise
                return fresh._created_before(creation_key)
            created.leads.add(me)
        return created

    def _created_before(self, creation_key: str) -> Event:
        """Die Veranstaltung, die schon aus diesem Formular entstanden ist, wenn die Person sie leitet; sonst „nicht gefunden“."""
        found = self.events().filter(creation_key=creation_key).first()
        if found is None:
            raise Http404
        return found

    # Anlegen in Schritten (#380, VA-06)
    #
    # Den Ablauf eines Entwurfs (Schritt 1, Zusammenfassung, „Anlegen abbrechen?“) hat nur die Person, die ihn gerade
    # anlegt (`Event.creating_by`), und nur, solange sie ihn leitet; alle anderen bekommen „nicht gefunden“, auch
    # Mitleitungen und Admins im Support-Zugang (BV1). Beendet ist das Anlegen mit „Veranstaltung speichern“ oder
    # „Entwurf speichern“; danach führen die Adressen des Ablaufs zur Leitungsseite (BV2). Eine Zuordnung braucht es
    # dafür nicht mehr: Wer den Entwurf schon hat, leitet ihn und kann das Anlegen beenden (BG5, wie V4 aus #100).

    def is_creating(self, entry: Event) -> bool:
        """Legt die Person diese Veranstaltung gerade an, ist das Anlegen also noch nicht beendet (#380)?"""
        return self.user is not None and entry.creating_by_id == self.user.pk

    def may_delete_draft(self, entry: Event) -> bool:
        """Darf die Person den Entwurf beim Abbrechen löschen (VA-06, #29 Frage 6)?

        Nur, wer ihn gerade anlegt, als einzige Leitung und solange es keine Anmeldung gibt, ohne Frist (BV3).
        """
        return (self.is_creating(entry) and list(entry.leads.values_list("pk", flat=True)) == [self.user.pk]
                and not Registration.objects.filter(event=entry).exists())

    def finish_creating(self, key) -> tuple[Event, bool]:
        """Beendet das Anlegen eines eigenen Entwurfs („Veranstaltung speichern“, „Entwurf speichern“; #380).

        Gibt die Veranstaltung zurück und ob das Anlegen gerade jetzt beendet wurde; war es schon beendet, etwa nach
        einem Doppelklick, ändert sich nichts. Gesperrt ist die Veranstaltung, damit ein gleichzeitiges „Entwurf
        löschen“ danach frisch sieht, dass das Anlegen beendet ist. Ohne Leitung „nicht gefunden“; legt eine andere
        Person an, ebenso (BV1).
        """
        if self.user is None or not is_key(key):
            raise Http404
        with transaction.atomic():
            entry = self.entry(self.events().select_for_update(), key)
            if entry.creating_by_id is None:
                return entry, False
            if not self.is_creating(entry):
                raise Http404
            entry.creating_by = None
            entry.save(update_fields=["creating_by"])
        return entry, True

    def delete_draft(self, key) -> str | None:
        """Löscht einen Entwurf beim Abbrechen des Anlegens („Entwurf löschen“, VA-06); gibt seinen Namen zurück.

        Gelöscht wird nur nach `may_delete_draft()`, frisch geprüft unter Sperre der Veranstaltung: Hat die Person
        gleichzeitig „Entwurf speichern“ gewählt, kommt eine Mitleitung oder Anmeldung dazu, löscht sie nichts, und
        das Ergebnis ist None. Ohne Leitung „nicht gefunden“, auch für Mitleitungen (BV1). Löschen nach dem Anlegen
        gibt es nicht (VA-04, DSG-04 in P5).
        """
        if self.user is None or not is_key(key):
            raise Http404
        with transaction.atomic():
            entry = self.entry(self.events().select_for_update(), key)
            if entry.creating_by_id is not None and not self.is_creating(entry):
                raise Http404
            if not self.may_delete_draft(entry):
                return None
            name = entry.name
            entry.delete()
        return name

    def edit_event(self, key, values: dict, version) -> tuple[bool, Event, str]:
        """Speichert die Grunddaten einer eigenen Veranstaltung; gibt zurück, ob es geklappt hat, sie und die Meldung (VA-02).

        Grunddaten sind Name, Beginn und Ende mit Uhrzeiten und Ort (#379). Eine Zuordnung braucht es dafür in
        P2 nicht (V4; danach #146). Ohne Leitung „nicht gefunden“, auch für eine Kennung, die die Person gerade
        nicht mehr leitet (VA-03). Gesperrt sind das eigene Konto und die Veranstaltung. `version` ist der Stand,
        den der Dialog beim Öffnen gezeigt hat; hat inzwischen jemand gespeichert, auch in einem zweiten Fenster,
        wird nichts überschrieben: Das Ergebnis ist „nicht geklappt“ mit der Veranstaltung, wie sie jetzt ist,
        und dem Satz „… wurde inzwischen geändert. …“ (#379, AG7, wie bei verwalteten Personen). Stimmen die Angaben
        genau mit dem Gespeicherten überein, ist das „geklappt“, ohne erneut zu speichern (#391). Läge der Beginn vor
        einer Frist der Anmeldung, wie sie unter der Sperre gespeichert ist, wird nichts gespeichert (#360, FG4).
        """
        if self.user is None or not is_key(key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            entry = fresh.entry(fresh.events().select_for_update(), key)
            if str(entry.version) != str(version):
                if _same_as_stored(entry, values, EVENT_FIELDS):
                    # Doppelklick oder dieselben Angaben von jemand anderem: schon gespeichert (#391).
                    return True, entry, str(event_texts.SAVED % {"event": entry.name})
                return False, entry, str(event_texts.CHANGED_MEANWHILE % {"event": entry.name})
            # Der Beginn liegt nie vor einer Frist (#360, FG4), auch wenn die Fristen gleichzeitig verschoben wurden.
            latest = entry.latest_deadline()
            if latest is not None and values.get("start", entry.start) < latest:
                return False, entry, str(event_texts.START_BEFORE_DEADLINE)
            # Was die Angaben nicht nennen, bleibt, wie es war (etwa die Adresse, #163).
            for name in EVENT_FIELDS:
                if name in values:
                    setattr(entry, name, values[name])
            entry.version += 1
            entry.save()
        return True, entry, str(event_texts.SAVED % {"event": entry.name})

    def edit_invitation(self, key, text: str, version) -> tuple[bool, Event, str]:
        """Speichert den Einladungstext einer eigenen Veranstaltung; gibt zurück, ob es geklappt hat, sie und die Meldung.

        Teil von VA-02 seit #358: nur die Veranstaltungsleitung, auch ohne Zuordnung wie bei den Grunddaten (V4 aus
        #100) und auch, während die Veranstaltung läuft (G8); alle anderen „nicht gefunden“ (VA-03). Gespeichert wird
        nur der bereinigte Text (`events.invitation.clean()`), gleich, woher er kommt. `version` ist der Stand des
        Einladungstexts beim Öffnen; hat inzwischen jemand anderes gespeichert, auch in einem zweiten Fenster, wird
        nichts überschrieben: „nicht geklappt“ mit der Veranstaltung, wie sie jetzt ist, und dem Satz aus G2. Bringt
        das ältere Fenster genau den gespeicherten Text, gilt das als gespeichert (#391). Gesperrt sind das eigene
        Konto und die Veranstaltung, wie bei `edit_event()`.
        """
        if self.user is None or not is_key(key):
            raise Http404
        text = invitation.clean(text)
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            entry = fresh.entry(fresh.events().select_for_update(), key)
            names = {"event": entry.name}
            if str(entry.invitation_version) != str(version):
                if entry.invitation_text == text:
                    return True, entry, str(event_texts.INVITATION_SAVED % names)
                return False, entry, str(event_texts.INVITATION_CHANGED_MEANWHILE % names)
            entry.invitation_text = text
            entry.invitation_version += 1
            entry.save(update_fields=["invitation_text", "invitation_version"])
        return True, entry, str(event_texts.INVITATION_SAVED % names)

    def edit_deadlines(self, key, values: dict, version) -> tuple[bool, Event, str]:
        """Speichert die Fristen einer eigenen Veranstaltung; gibt zurück, ob es geklappt hat, sie und die Meldung.

        Teil von VA-02 seit #360: jede Veranstaltungsleitung (TEAM-01), auch ohne Zuordnung wie bei den Grunddaten (V4
        aus #100); alle anderen „nicht gefunden“ (VA-03). `values` sind die geprüften Fristen aus `DeadlinesForm`;
        gesperrt sind das eigene Konto und die Veranstaltung, wie bei `edit_event()`. `version` ist der Stand der
        Fristen beim Öffnen; hat inzwischen jemand gespeichert, auch in einem zweiten Fenster, wird nichts
        überschrieben: „nicht geklappt“ mit der Veranstaltung, wie sie jetzt ist, und dem Satz aus #379 (AG7; FG7).
        Bringt das ältere Fenster genau die gespeicherten Fristen, gilt das als gespeichert (#391). Unter der Sperre
        prüft es die Fristen gegen den Beginn, wie er jetzt gespeichert ist: Hat ihn jemand gleichzeitig vorverlegt,
        wird ebenso nichts gespeichert (FG4).
        """
        if self.user is None or not is_key(key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            entry = fresh.entry(fresh.events().select_for_update(), key)
            names = {"event": entry.name}
            if str(entry.deadlines_version) != str(version):
                if _same_as_stored(entry, values, DEADLINE_FIELDS):
                    return True, entry, str(event_texts.DEADLINES_SAVED % names)
                return False, entry, str(event_texts.CHANGED_MEANWHILE % names)
            if deadline_problems(entry.start, values):
                return False, entry, str(event_texts.CHANGED_MEANWHILE % names)
            for name in DEADLINE_FIELDS:
                setattr(entry, name, values.get(name))
            entry.deadlines_version += 1
            entry.save(update_fields=[*DEADLINE_FIELDS, "deadlines_version"])
        return True, entry, str(event_texts.DEADLINES_SAVED % names)

    # Teilnahmekreis (#387, Teil A von #361; TK-01 bis TK-05, TK-07)
    #
    # Sehen und ändern darf ihn nur die Veranstaltungsleitung, jede, auch ohne Zuordnung (TK-04); alle anderen bekommen
    # „nicht gefunden“, auch Admins im Support-Zugang (TK-05). Was jemand hinzufügen darf, kommt allein aus den eigenen
    # Rollen, nie aus einem Support-Zugang: Organisationen im eigenen Bund mit Zuordnung (TK-01), dazu für Bundesleitung,
    # Verbandsleitung und DPV-Veranstaltungsteam andere Bünde als Ganzes, die Rollen im ganzen Verband und „Alle“ (TK-02,
    # TK-07). Entfernen darf jede Leitung alles; geprüft wird nur, was neu dazukommt (#361, Frage 6).

    def audience_options(self) -> "AudienceOptions":
        """Was die Person im Teilnahmekreis hinzufügen darf und was die Auswahl dafür zeigt (TK-01 bis TK-03, TK-07).

        Je eigener Bund (auf der Kette nach oben ab Mitgliedschaft und geleiteten Organisationen) der Bund und alles
        darunter in der Reihenfolge der Gliederung, darunter jeweils nach dem Alphabet; für Bundesleitung,
        Verbandsleitung und DPV-Veranstaltungsteam dazu die übrigen Bünde nur mit Namen, die Rollen und „Alle“. Ohne
        Zuordnung nichts (TG4). Die Organisationen kommen mit einer einzigen Abfrage, egal wie viele es sind.
        """
        own = self._without_support
        if not own.has_assignment():
            return AudienceOptions()
        tree = own._tree
        own_associations = sorted((unit for unit in own.chain if tree[unit][1] == UnitKind.ASSOCIATION))
        wide = any(kind in WIDE_AUDIENCE for kind, _unit in own._own_roles)
        others = [unit for unit, (_parent, kind) in tree.items()
                  if kind == UnitKind.ASSOCIATION and unit not in own_associations] if wide else []
        shown = {unit for association in own_associations for unit in own._below(association)} | set(others)
        units = {unit.pk: unit for unit in Unit.objects.filter(pk__in=shown).only("pk", "key", "name", "kind", "parent_id")}

        def ordered(association: int) -> list[tuple[Unit, int, tuple[int, ...]]]:
            found, pending = [], [(association, 0, ())]
            while pending:
                pk, depth, above = pending.pop()
                found.append((units[pk], depth, above))
                children = sorted(own._children.get(pk, []), key=lambda child: alphabetical(units[child].name))
                pending.extend((child, depth + 1, (*above, pk)) for child in reversed(children))
            return found

        trees = tuple((units[association], tuple(ordered(association)))
                      for association in sorted(own_associations, key=lambda pk: alphabetical(units[pk].name)))
        other_units = tuple(sorted((units[pk] for pk in others), key=lambda found: alphabetical(found.name)))
        roles = AUDIENCE_ROLES if wide else ()
        tokens = {audience_token(entry) for _association, entries in trees for entry, _depth, _above in entries}
        tokens |= {audience_token(found) for found in other_units}
        tokens |= {f"{AudiencePart.Kind.ROLE}-{kind}" for kind in roles}
        if wide:
            tokens.add(str(AudiencePart.Kind.ALL))
        return AudienceOptions(everyone=wide, role_kinds=roles, trees=trees, others=other_units, tokens=frozenset(tokens))

    def audience_of(self, entry: Event) -> list[AudiencePart]:
        """Die Bausteine des Teilnahmekreises einer eigenen Veranstaltung, mit Organisation und der darüber (TK-04)."""
        if not self.events().filter(pk=entry.pk).exists():
            return []
        return list(AudiencePart.objects.filter(event=entry).select_related("unit__parent"))

    def edit_audience(self, key, tokens: list[str], version, confirmed: bool = False) -> "AudienceOutcome":
        """Speichert den Teilnahmekreis einer eigenen Veranstaltung (TK-04); gibt zurück, wie es ausging.

        `tokens` sind die Bausteine aus dem Dialog in der Form von `AudiencePart.token`; was es so nicht gibt oder die
        Person nicht hinzufügen darf, wird abgelehnt, und nichts wird gespeichert („Diese Auswahl ist nicht möglich.“,
        TV1 bis TV3, TG3, TG4). Steht „Alle“ darin, entfallen die übrigen (TG6). Gesperrt sind das eigene Konto und die
        Veranstaltung, wie bei `edit_event()`; `version` ist der Stand beim Öffnen. Hat inzwischen jemand gespeichert,
        wird nichts überschrieben (TG5, wie AG7), außer der Dialog bringt genau das Gespeicherte (#391). Ist die
        Veranstaltung veröffentlicht, bleibt er nie leer (TV6), und ohne `confirmed` kommt zuerst die Rückfrage mit dem,
        was neu dazukommt und wegfällt (T7). Ohne Leitung „nicht gefunden“ (TK-05).
        """
        if self.user is None or not is_key(key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            entry = fresh.entry(fresh.events().select_for_update(), key)
            names = {"event": entry.name}
            stored = {part.token: part for part in AudiencePart.objects.filter(event=entry).select_related("unit")}
            # Zuerst, ob die Person das hinzufügen darf, noch vor dem Stand: So bekommt eine fremde, aber vorhandene
            # Kennung dieselbe Antwort wie eine, die es nicht gibt, auch zusammen mit „Alle“ (Befund M-A).
            if set(tokens) - fresh.audience_options().tokens - set(stored):
                return AudienceOutcome("refused", entry, str(event_texts.AUDIENCE_NOT_POSSIBLE))
            wanted = audience_parts_from(tokens)
            if wanted is None:
                return AudienceOutcome("refused", entry, str(event_texts.AUDIENCE_NOT_POSSIBLE))
            if str(AudiencePart.Kind.ALL) in wanted:
                wanted = {str(AudiencePart.Kind.ALL): wanted[str(AudiencePart.Kind.ALL)]}
            if str(entry.audience_version) != str(version):
                if set(wanted) == set(stored):
                    return AudienceOutcome("saved", entry, str(event_texts.AUDIENCE_SAVED % names))
                return AudienceOutcome("conflict", entry, str(event_texts.CHANGED_MEANWHILE % names))
            added = [token for token in wanted if token not in stored]
            removed = [token for token in stored if token not in wanted]
            if entry.published and not wanted:
                return AudienceOutcome("refused", entry, str(event_texts.AUDIENCE_PUBLISHED_EMPTY))
            if not added and not removed:
                return AudienceOutcome("saved", entry, str(event_texts.AUDIENCE_SAVED % names))
            if entry.published and not confirmed:
                return AudienceOutcome("confirm", entry, "", added=[wanted[token] for token in added],
                                       removed=[stored[token] for token in removed])
            AudiencePart.objects.filter(pk__in=[stored[token].pk for token in removed]).delete()
            for token in added:
                part = wanted[token]
                part.event = entry
                part.save()
            entry.audience_version += 1
            entry.save(update_fields=["audience_version"])
        return AudienceOutcome("saved", entry, str(event_texts.AUDIENCE_SAVED % names))

    # Veröffentlichen (#359, VA-08, VER-07, VER-08)
    #
    # Jede Veranstaltungsleitung darf die eigene Veranstaltung veröffentlichen und die Veröffentlichung zurücknehmen
    # (TEAM-01), auch ohne Zuordnung wie beim Bearbeiten (V4); alle anderen bekommen „nicht gefunden“, auch Admins im
    # Support-Zugang (VA-03). Das Formular nennt, was es will; ist es schon so, ändert sich nichts (ZG3).

    def set_published(self, key, publish: bool) -> tuple[str, Event, str]:
        """Veröffentlicht eine eigene Veranstaltung oder nimmt die Veröffentlichung zurück (VA-08).

        Gibt zurück, wie es ausging („done“, „already“ oder „refused“), die Veranstaltung und den Satz dazu. Veröffentlicht
        wird nur mit Beginn ab heute (VER-03, Frage 2), zurückgenommen nur vor dem Beginn (Frage 3); beides prüft es zur
        Zeit des Abschickens unter Sperre der Veranstaltung, damit eine über Mitternacht offene Rückfrage oder ein
        verändertes Formular nichts ändert (ZV1, ZV2, ZG4); seit #387 nur mit Teilnahmekreis (TV5). Ist sie schon so, etwa weil eine zweite Leitung schneller
        war, ändert sich nichts, und der Satz sagt „schon …“ (ZG3). Veröffentlichen beendet ein laufendes Anlegen in
        Schritten (`finish_creating()`). Ohne Leitung „nicht gefunden“.
        """
        if self.user is None or not is_key(key):
            raise Http404
        with transaction.atomic():
            entry = self.entry(self.events().select_for_update(), key)
            now = timezone.now()
            names = {"event": entry.name}
            if entry.published == publish:
                text = event_texts.ALREADY_PUBLISHED if publish else event_texts.ALREADY_WITHDRAWN
                return "already", entry, str(text % names)
            if publish and entry.starts_before(now):
                return "refused", entry, str(event_texts.START_PASSED)
            # Seit #387 nur mit Teilnahmekreis (TV5); geprüft unter derselben Sperre wie das Leeren (TV6).
            if publish and not AudiencePart.objects.filter(event=entry).exists():
                return "refused", entry, str(event_texts.NO_AUDIENCE % names)
            if not publish and entry.has_begun(now):
                return "refused", entry, str(event_texts.ALREADY_BEGUN)
            entry.published = publish
            # Veröffentlichen beendet ein noch laufendes Anlegen in Schritten, wie „Veranstaltung speichern“: Sonst
            # löschte „Entwurf löschen“ danach eine veröffentlichte Veranstaltung (Sebastian, 26.11.2026:
            # „Veröffentlichen beendet“; Befund M1 der unabhängigen Prüfung).
            if publish:
                entry.creating_by = None
            entry.save(update_fields=["published", "creating_by"])
        return "done", entry, str((event_texts.PUBLISHED if publish else event_texts.WITHDRAWN) % names)

    # Anmeldungen (#101, ANM-01, ANM-02; Probe in P2)
    #
    # Eine Anmeldung sehen nur die Veranstaltungsleitung (AN-01) und ihre Ansprechperson (AN-02), auch nach Verlust
    # einer Leitungsrolle oder der Zuordnung; sonst niemand, auch nicht die Leitungen der Einheit der angemeldeten
    # Personen und Admins im Support-Zugang (AN-03, #92, #110). Anmelden geht in P2 nur im Datenmodell (AN-06); wer
    # wen anmelden darf, prüft das Datenmodell selbst (`events.models.may_register()`, AN-04, AN-05).

    def register(self, event: Event, people: list) -> Registration:
        """Meldet `people` zu `event` an; die Person wird Ansprechperson (AN-04). Ohne Recht `ValidationError` (AN-05).

        Wen die Person anmelden darf, prüft `Registration.create()` im Datenmodell; ein Support-Zugang zählt dort nie.

        `Registration.create()` sperrt Konten, Bünde und verwaltete Personen und prüft darunter frisch: Endet eine
        Leitungsrolle oder wechselt ein Stamm gleichzeitig den Ring, entsteht nichts (AG1, Befund B1). In P2 rufen
        das nur der Testdaten-Befehl und Tests auf; ein Formular gibt es nicht (AN-06).
        """
        return Registration.create(event, self.user, people)

    def registrations(self) -> QuerySet:
        """Die Anmeldungen, die die Person sieht: zu ihren Veranstaltungen (AN-01) und die eigenen (AN-02)."""
        if self.user is None:
            return Registration.objects.none()
        return Registration.objects.filter(Q(event__in=self.events()) | Q(contact_id=self.user.pk))

    def event_registrations(self, event: Event) -> list[Registration]:
        """Die Anmeldungen zu einer eigenen Veranstaltung, die älteste zuerst (AN-01, S1); sonst keine.

        Mit Ansprechperson und Personen vorab geladen; so bleibt die Zahl der Abfragen gleich, egal wie viele
        Anmeldungen es sind (AG2).
        """
        entries = Registration.objects.filter(event__in=self.events(), event=event)
        return list(_with_persons(entries.select_related("contact")).order_by("created_at", "pk"))

    def registration(self, key) -> Registration:
        """Eine Anmeldung über ihre Kennung, mit Veranstaltung, Ansprechperson und Personen; sonst „nicht gefunden“ (AN-03)."""
        return self.entry(_with_persons(self.registrations().select_related("event", "contact")), key)

    def leads_event(self, event: Event) -> bool:
        """Leitet die Person diese Veranstaltung (VA-02)? Nur dann führt die Seite der Anmeldung zu ihr (S3)."""
        return self.events().filter(pk=event.pk).exists()

    # Verschieben, Austragen und Löschen verwalteter Personen (#118, PER-02)
    #
    # Wie bei Personen mit Konto (#286, #287) darf das nur die Leitung der eigenen Organisation der Person und,
    # solange dort keine Leitung mit Konto ist, die einspringende Leitung darüber (`leads_unit()`); Leitungen
    # darüber sonst nicht (EH-19). Verschieben nur in eine Organisation direkt darunter (VP-07, VP-08), Austragen
    # nur eine Ebene nach oben (VP-18, Klärung vom 11.11.2026, Frage 1), Löschen endgültig (VP-09, VP-10).
    # Die Person kommt immer über ihre Kennung direkt aus der Organisation der Adresse (`managed_person()`).

    def may_expel_managed(self, unit: Unit | None) -> bool:
        """Darf die Person verwaltete Personen dieser Organisation eine Ebene nach oben austragen (VP-18)?

        Wie `may_expel()`, aber nie im Bund: Eine verwaltete Person gehört immer zu einer Organisation, und
        über dem Bund gibt es keine (#88); dort bleibt nur Löschen.
        """
        return unit is not None and unit.kind != UnitKind.ASSOCIATION and self.may_expel(unit)

    def may_delete_managed(self, unit: Unit | None) -> bool:
        """Darf die Person verwaltete Personen dieser Organisation endgültig löschen (VP-09, VP-10)?

        Nur die Leitung der Organisation selbst oder die einspringende, nicht jede, die bearbeiten darf (N5 aus #117).
        """
        return unit is not None and self.leads_unit(unit)

    def moving_managed(self, unit: Unit, person_key) -> dict:
        """Was der Dialog „Verschieben“ bei einer verwalteten Person zeigt, wie `moving()`; ohne Recht „nicht gefunden“."""
        if not self.may_move(unit):
            raise Http404
        entry = self.managed_person(unit, person_key)
        return {"person": entry.display_name, "targets": self.move_targets(unit)}

    def expulsion_managed(self, unit: Unit, person_key) -> dict:
        """Was der Dialog „Austragen“ bei einer verwalteten Person zeigt, wie `expulsion()`; ohne Recht „nicht gefunden“.

        Es gibt nur die Möglichkeit „hoch“ (gehört danach direkt zur Organisation darüber). Leitungsrollen, die
        enden, hat eine verwaltete Person nicht: Ihre angezeigten Leitungsrollen (#99) liegen nach einem Schritt
        nach oben immer noch auf dem Pfad und bleiben.
        """
        if not self.may_expel_managed(unit):
            raise Http404
        entry = self.managed_person(unit, person_key)
        return {"person": entry.display_name,
                "options": [{"value": MANAGED_EXPEL_CHOICE, "target": after_leaving(unit, False), "endings": []}]}

    def deleting_managed(self, unit: Unit, person_key) -> ManagedPerson:
        """Die verwaltete Person für die Rückfrage vor dem Löschen; ohne Recht „nicht gefunden“ (VP-10)."""
        if not self.may_delete_managed(unit):
            raise Http404
        return self.managed_person(unit, person_key)

    def _changing_managed(self, unit: Unit, person_key, allowed: Callable[["Rights"], bool]):
        """Sperrt Konto, Bund, Organisation und Person und prüft das Recht frisch; gibt Rechte, Konto, Organisation und Person zurück.

        Nur innerhalb einer Transaktion aufrufen. Gesperrt wird immer in der Reihenfolge Konto, Bund,
        Organisation, Person, wie beim Ringwechsel (#95, OG9). Erst danach wird das Recht berechnet, wie bei
        `create()`: Wer gerade als Leitung entfernt wurde, ändert nichts mehr, auch aus einer schon offenen
        Rückfrage (VG5), und wer für eine Organisation nur einsprang, die gleichzeitig in einen anderen Ring
        wechselt, auch nicht (unabhängige Prüfung, Befund B1). Die Organisation kommt frisch zurück. Die Person
        kommt mit Sperre direkt aus `unit`; wurde sie gleichzeitig verschoben, ausgetragen oder gelöscht, ist sie
        „nicht gefunden“, und von zwei Änderungen gelingt genau eine (VG1, VG2).
        """
        if self.user is None or not is_key(person_key):
            raise Http404
        me = self._lock_with(self.user.pk)
        unit = self._lock_structure(unit)
        fresh = Rights(me)
        if not allowed(fresh):
            raise Http404
        entry = fresh.entry(fresh._managed_entries().filter(unit_id=unit.pk).select_for_update(), person_key)
        return fresh, me, unit, entry

    def move_managed(self, unit: Unit, person_key, target_key) -> tuple[bool, str]:
        """Verschiebt eine verwaltete Person in eine Organisation direkt unter `unit` (VP-07).

        Gibt zurück, ob es geklappt hat, und die Meldung. Das Ziel kommt nur aus den Organisationen direkt
        darunter, gelesen unter der Sperre des Bundes; jedes andere ist „nicht gefunden“, und nichts ändert
        sich (VP-08, VV3). Läge danach eine angezeigte Leitungsrolle nicht mehr auf dem Pfad, lehnt das Tool
        ab und nennt sie (#99, LG2, wie PK-25). Ins Protokoll kommen „entfernt“ und „vergeben“ (#91) in derselben
        Transaktion: Scheitert ein Eintrag, wird nicht verschoben (VG4). Die Bestätigung der Einwilligung bleibt (V9).
        """
        if not is_key(target_key):
            raise Http404
        with transaction.atomic():
            fresh, me, unit, entry = self._changing_managed(unit, person_key, lambda rights: rights.may_move(unit))
            target = next((found for found in self.move_targets(unit) if found.key == target_key), None)
            if target is None:
                raise Http404
            blocking = entry.leads_outside(target)
            if blocking:
                return False, roles_blocking(entry, blocking, target)
            only_via_support = fresh._only_via_support(lambda rights: rights.may_move(unit))
            entry.unit = target
            entry.save(update_fields=["unit"])
            RoleChange.record_managed(me, entry, unit, RoleChange.Action.REMOVED)
            RoleChange.record_managed(me, entry, target, RoleChange.Action.GRANTED)
            fresh._record_change(only_via_support)
        return True, str(unit_texts.MOVED % {"person": entry.display_name, "unit": unit_label(target)})

    def expel_managed(self, unit: Unit, person_key, choice: str) -> str:
        """Trägt eine verwaltete Person eine Ebene nach oben aus; gibt die kurze Meldung zurück (VP-18).

        Danach gehört sie direkt zur Organisation über `unit`. `choice` muss „hoch“ sein, die einzige Möglichkeit;
        jede andere Wahl, auch „ganz“, ist „nicht gefunden“. Protokoll und Sperren wie bei `move_managed()`.
        """
        if choice != MANAGED_EXPEL_CHOICE:
            raise Http404
        with transaction.atomic():
            fresh, me, unit, entry = self._changing_managed(unit, person_key,
                                                            lambda rights: rights.may_expel_managed(unit))
            target = after_leaving(unit, False)
            only_via_support = fresh._only_via_support(lambda rights: rights.may_expel_managed(unit))
            entry.unit = target
            entry.save(update_fields=["unit"])
            RoleChange.record_managed(me, entry, unit, RoleChange.Action.REMOVED)
            RoleChange.record_managed(me, entry, target, RoleChange.Action.GRANTED)
            fresh._record_change(only_via_support)
        return str(unit_texts.EXPELLED % {"person": entry.display_name, "unit": unit_label(unit)})

    def delete_managed(self, unit: Unit, person_key) -> str:
        """Löscht eine verwaltete Person endgültig, ohne Papierkorb; gibt die kurze Meldung zurück (VP-09).

        Mit ihr verschwinden alle ihre Angaben und die Bestätigung der Einwilligung (#98), die in derselben
        Zeile stehen. Im Protokoll bleibt „entfernt“ mit ihrem Namen; wie lange, klärt #66. Ein zweites
        Abschicken, etwa ein Doppelklick, findet sie nicht mehr: „nicht gefunden“, ein Eintrag (VG3).
        """
        with transaction.atomic():
            fresh, me, unit, entry = self._changing_managed(unit, person_key,
                                                            lambda rights: rights.may_delete_managed(unit))
            name = entry.display_name
            only_via_support = fresh._only_via_support(lambda rights: rights.may_delete_managed(unit))
            RoleChange.record_managed(me, entry, unit, RoleChange.Action.REMOVED)
            entry.delete()
            fresh._record_change(only_via_support)
        return str(person_texts.DELETED % {"person": name})

    # Angezeigte Leitungsrollen verwalteter Personen (#99, PER-07)
    #
    # Eintragen und entfernen darf, wer in der Organisation Leitungen benennen darf (`may_appoint()`, VP-14):
    # die Leitungen darüber in ihrem Bereich, Leitungen derselben Organisation und die einspringende Leitung,
    # im Support-Zugang auch ein Admin; die Verbandsleitung nie (VP-15). Die Organisation kommt immer aus der
    # Adresse. Die Rolle steht in einer eigenen Tabelle (`DisplayedLead`) und gibt deshalb nirgends Rechte
    # (VP-16): `_units_with_lead`, `_led` und `_covered` lesen nur `Role`.

    def _managed_suggestions(self, unit: Unit, text: str) -> list[dict]:
        """Verwaltete Personen für die Vorschläge im Dialog „… benennen“ von `unit` (#99, Klärung vom 11.11.2026, Frage 3).

        Nur Personen, die die Person ohnehin sieht (`_managed_entries()`), und nur solche, bei denen die Rolle
        auf dem Leitungspfad läge (LV1). Gesucht wie bei Konten in Vorname, Nachname, beidem und Fahrtenname.
        """
        named = self._managed_entries().annotate(
            full_name=Concat("first_name", Value(" "), "last_name", output_field=CharField()))
        matches = (Q(first_name__icontains=text) | Q(last_name__icontains=text) | Q(full_name__icontains=text)
                   | Q(scout_name__icontains=text))
        found = named.filter(matches).select_related("unit").order_by("last_name", "first_name", "pk")
        return [{
            "key": entry.key,
            "first_name": entry.first_name,
            "last_name": entry.last_name,
            "scout_name": entry.scout_name,
            "username": "",
            "unit_name": entry.unit.name,
            "unit_label": unit_label(entry.unit),
            "elsewhere": False,
            "is_self": False,
            "managed": True,
        } for entry in found if self._lies_on_path(entry.unit_id, unit.pk)][:SUGGESTION_MOST]

    def _lies_on_path(self, member_unit: int, target: int) -> bool:
        """Wie `on_path()`, aber über die Einheiten, die die Anfrage ohnehin geladen hat; ohne weitere Abfragen."""
        anchor = self._tree[member_unit][0] if self._tree[member_unit][1] == UnitKind.GROUP else member_unit
        return anchor in self._all_above(target) or target in self._all_above(anchor)

    def _all_above(self, unit: int | None) -> set[int]:
        """Die Einheit und alle darüber, mit dem Verband."""
        found = set()
        while unit is not None and unit in self._tree:
            found.add(unit)
            unit = self._tree[unit][0]
        return found

    def appoint_displayed(self, unit: Unit, person_key) -> tuple[bool, str]:
        """Trägt bei einer verwalteten Person eine angezeigte Leitungsrolle in `unit` ein (VP-14, #99).

        Gibt zurück, ob es geklappt hat, und die Meldung. Die Rolle ist die Leitungsrolle der Ebene von
        `unit`, nie eine aus dem Formular. Ohne Recht in `unit` oder mit einer Person, die die Person nicht
        sieht oder die es nicht mehr gibt, ist das Ergebnis „nicht gefunden“ (LV2 bis LV4, LG4). Abgelehnt mit
        Meldung wird eine Rolle, die es schon gibt (LG1), und eine außerhalb des Leitungspfads der Person
        (LV1). Ins Protokoll der Rollenänderungen kommt nichts (L9), im Support-Zugang „ändern“ ins Protokoll
        der Admin-Zugriffe (#92). Gesperrt werden eigenes Konto, Bund, Organisation und Person in dieser
        Reihenfolge, wie beim Verschieben (#118); so laufen gleichzeitiges Eintragen, Verschieben und Löschen
        derselben Person nacheinander, und von zweimal derselben Rolle gelingt genau eine (LG3).
        """
        if not self.may_appoint(unit) or not is_key(person_key):
            raise Http404
        kind = LEAD_ROLE[unit.kind]
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            if not fresh.may_appoint(unit):
                raise Http404
            entry = fresh.entry(fresh._managed_entries().select_for_update(of=("self",)).select_related("unit"), person_key)
            values = {"person": entry.display_name, "role": kind.label, "unit": unit.name}
            if DisplayedLead.objects.filter(person=entry, kind=kind, unit=unit).exists():
                return False, str(unit_texts.ALREADY_LEAD % values)
            if not fresh._lies_on_path(entry.unit_id, unit.pk):
                return False, str(person_texts.DISPLAYED_OFF_PATH % {
                    "person": entry.display_name, "unit": unit_label(entry.unit),
                    "target": unit_texts.KIND_AND_NAME[unit.kind] % {"unit": unit.name}})
            only_via_support = fresh._only_via_support(lambda rights: rights.may_appoint(unit)
                                                       and entry.unit_id in rights.area)
            try:
                with transaction.atomic():
                    DisplayedLead(person=entry, kind=kind, unit=unit).save()
            except IntegrityError:
                # Nur am Tool vorbei möglich, weil die Sperre gleichzeitiges Eintragen nacheinander reiht.
                return False, str(unit_texts.ALREADY_LEAD % values)
            fresh._record_change(only_via_support)
        return True, str(unit_texts.APPOINTED % values)

    def displayed_leads(self) -> list[dict]:
        """Name und Rolle der angezeigten Leitungsrollen, die die Person sieht (RO-09, BER-01, Grund 3).

        Wer die Leitungen einer Organisation sieht, sieht auch ihre angezeigten (wie `leads()`): die
        Organisationen auf der Kette nach oben und im eigenen Bereich, die Verbandsleitung außerdem
        angezeigte Bundesleitungen, ebenso das DPV-Veranstaltungsteam (#134). Jeder Eintrag enthält nur Name, Fahrtenname, Rolle, Organisation und die
        Kennungen von Organisation und Rolle, nie Geburtsdatum oder interne Nummern; mehr gibt die
        Einwilligung nicht her (#149, Frage 5).
        """
        if self.user is None:
            return []
        seen = Q(unit_id__in=self.chain | self.area)
        if self.sees_federation():
            seen |= Q(kind=R.ASSOCIATION_LEAD)
        found = DisplayedLead.objects.filter(seen, kind__in=LEADS_IN_UNITS).order_by(
            "unit__name", "kind", "person__last_name", "person__first_name", "pk")
        return list(found.values("kind", first_name=F("person__first_name"), last_name=F("person__last_name"),
                                 scout_name=F("person__scout_name"), unit_name=F("unit__name"),
                                 unit_key=F("unit__key"), role_key=F("key")))

    def _displayed_removable(self, unit: Unit, role_key, entries: QuerySet | None = None) -> DisplayedLead:
        """Die angezeigte Rolle mit dieser Kennung in genau dieser Organisation, wenn die Person sie entfernen darf.

        Sonst „nicht gefunden“, auch für eine Rolle einer anderen Organisation (LV6).
        """
        entries = DisplayedLead.objects.all() if entries is None else entries
        return self.entry(entries.filter(unit_id=unit.pk).select_related("person"), role_key,
                          allowed=lambda _lead: self.may_appoint(unit))

    def displayed_removal(self, unit: Unit, role_key) -> dict:
        """Was die Bestätigung zum Entfernen einer angezeigten Rolle zeigt, wie `removal()` (L6).

        Eine angezeigte Rolle ist nie die letzte Leitung, deshalb ohne den Satz dazu (VP-16).
        """
        entry = self._displayed_removable(unit, role_key)
        return {"person": entry.person.display_name, "is_self": False, "role": entry.get_kind_display(),
                "last": False, "cover": None}

    def remove_displayed(self, unit: Unit, role_key) -> str:
        """Entfernt eine angezeigte Leitungsrolle; gibt die kurze Meldung zurück (VP-14, L6).

        Die Person bleibt in ihrer Organisation. Ohne Recht, mit einer fremden Kennung oder wenn die Rolle
        schon weg ist, „nicht gefunden“, und nichts ändert sich. Sperren wie beim Eintragen; ins Protokoll der
        Rollenänderungen kommt nichts (L9).
        """
        if self.user is None or not is_key(role_key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            entry = fresh._displayed_removable(unit, role_key, DisplayedLead.objects.select_for_update())
            values = {"person": entry.person.display_name, "role": entry.get_kind_display(), "unit": unit.name}
            only_via_support = fresh._only_via_support(lambda rights: rights.may_appoint(unit))
            entry.delete()
            fresh._record_change(only_via_support)
        return str(unit_texts.REMOVED % values)

    # Leitungen entfernen und die eigene Rolle abgeben (#191)

    def may_remove(self, role: Role) -> bool:
        """Darf die Person diese Rolle entfernen oder, wenn es ihre eigene ist, abgeben (RO-10, RO-11, RO-20)?

        Nur Leitungsrollen von Gruppe bis Bund in ihrem Bereich, also genau dort, wo sie benennen
        darf (`may_appoint()`), auch bei gesperrten Konten (RO-21). Die eigenen Leitungsrollen liegen
        immer im eigenen Bereich. Mitgliedschaften, Verbandsleitung, DPV-Veranstaltungsteam und Admin
        entfernt diese Stelle nie (CV3, CV8, RO-18, RO-19).
        """
        return role.kind in LEADS_IN_UNITS and self.sees_organisation() and role.unit_id in self.area

    def _removable(self, unit: Unit, role_key) -> Role:
        """Die Rolle mit dieser Kennung in genau dieser Einheit, wenn die Person sie entfernen darf; sonst „nicht gefunden“ (CV3)."""
        return self.entry(Role.objects.filter(unit_id=unit.pk).select_related("user"), role_key, allowed=self.may_remove)

    def removal(self, unit: Unit, role_key) -> dict:
        """Was die Bestätigung zum Entfernen oder Abgeben zeigt (C1 bis C6, C11, C12).

        `person` ist der Name wie in der Meldung nach dem Benennen, `is_self` sagt, ob es die eigene
        Rolle ist. `last` heißt: Danach hat die Einheit keine Leitung mit Konto mehr; gesperrte
        Leitungen zählen dabei nicht (C12). Dann nennt `cover` die interne Nummer der Einheit,
        deren Leitung einspringt, oder None (EH-18, EH-27); Seiten zeigen nur ihren Namen.
        """
        return self._describe(self._removable(unit, role_key))

    def _describe(self, role: Role) -> dict:
        user = role.user
        others = Role.objects.filter(unit_id=role.unit_id, kind=role.kind, user__is_active=True).exclude(pk=role.pk)
        last = not others.exists()
        return {
            "person": display_name(user.first_name, user.last_name, user.scout_name) or user.username,
            "is_self": user.pk == self.user.pk,
            "role": role.get_kind_display(),
            "last": last,
            "cover": self._lead_above(role.unit_id) if last else None,
        }

    def remove(self, unit: Unit, role_key) -> str:
        """Entfernt die Leitungsrolle oder gibt die eigene ab; gibt die kurze Meldung zurück (C13).

        Ohne Recht, mit einer fremden Kennung oder wenn die Rolle schon entfernt ist, ist das Ergebnis
        „nicht gefunden“, und nichts ändert sich. Die Mitgliedschaft bleibt immer (C7, CV8, #89). Die
        Änderung steht im Protokoll, eine Nachricht gibt es nicht (#91, ROL-04). Gesperrt sind das
        eigene Konto und das der Person mit der Rolle, dann der Bund, und das Recht wird unter der Sperre
        noch einmal geprüft: Entfernen sich zwei Leitungen gleichzeitig gegenseitig, gelingt nur die erste
        Änderung (CV5); entfernen zwei dieselbe Leitung, sieht die zweite „nicht gefunden“ (CV6); bei
        einem gleichzeitigen Ringwechsel gilt der Stand danach (#295).
        """
        if self.user is None or not is_key(role_key):
            raise Http404
        with transaction.atomic():
            owner = Role.objects.filter(key=role_key).values_list("user_id", flat=True).first()
            if owner is None:
                raise Http404
            me = self._lock_with(owner)
            unit = self._lock_structure(unit)
            fresh = Rights(me)
            role = fresh._removable(unit, role_key)
            shown = fresh._describe(role)
            only_via_support = fresh._only_via_support(lambda rights: rights.may_remove(role))
            role.delete(by=me)
            fresh._record_change(only_via_support)
        values = {**shown, "unit": unit.name}
        return str((unit_texts.GAVE_UP if shown["is_self"] else unit_texts.REMOVED) % values)

    # Organisationen anlegen und bearbeiten (#95, ORG-06)

    def may_create(self, parent: Unit | None) -> bool:
        """Darf die Person unter `parent` eine Organisation anlegen (EH-10 bis EH-13, EH-18, EH-19)?

        Gruppen in jedem Stamm des eigenen Bereichs: die Stammesleitung, die Ringleitung im ganzen
        Ring, die Bundesleitung im ganzen Bund. Stämme in einem Ring nur die Leitung des Rings
        selbst oder, solange er keine Leitung mit Konto hat, die einspringende Bundesleitung. Ringe
        und, in einem Bund ohne Ringe, Stämme nur die Bundesleitung. Unter einer Gruppe und im
        Verband entsteht nichts; Verbandsleitung, Team, Mitglieder und Admins leiten keine Organisation.
        """
        kind = child_kind(parent)
        if kind is None or not self.sees_organisation():
            return False
        if kind == UnitKind.GROUP:
            return parent.pk in self.area
        if parent.kind == UnitKind.RING:
            return self.leads_unit(parent)
        return parent.pk in self._led

    def create(self, parent: Unit, name: str) -> tuple[bool, str]:
        """Legt unter `parent` eine Organisation der Art aus `child_kind()` an; gibt zurück, ob es geklappt hat, und die Meldung.

        Art und Organisation darüber kommen nur aus der Adresse, nie aus dem Formular (OV1, OV4).
        Ohne Recht „nicht gefunden“. Gibt es den Namen dort schon, nennt die Meldung die vorhandene
        Organisation (OG1, OG2); legen zwei gleichzeitig denselben Namen an, entsteht genau eine.
        Das Anlegen steht im Protokoll der Strukturänderungen (#131). Gesperrt sind das eigene Konto,
        der Bund und die Organisation darüber, dann wird das Recht frisch geprüft.
        """
        if not self.may_create(parent):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            # Erst den Bund sperren, dann das Recht prüfen: Ein gleichzeitiger Ringwechsel ist danach
            # entweder schon gespeichert oder wartet (unabhängige Prüfung, Befund 2).
            parent = self._lock_structure(parent)
            fresh = Rights(me)
            if not fresh.may_create(parent):
                raise Http404
            only_via_support = fresh._only_via_support(lambda rights: rights.may_create(parent))
            created = Unit(kind=child_kind(parent), name=name, parent=parent)
            refused = _saved_or_reason(created, me)
            if not refused:
                fresh._record_change(only_via_support)
        if refused:
            return False, refused
        return True, str(unit_texts.CREATED % {"unit": unit_label(created)})

    def may_rename(self, unit: Unit | None) -> bool:
        """Darf die Person diese Organisation umbenennen (EH-14, EH-15, EH-20)?

        Jede Leitung ihre eigene Organisation und alle darunter, die Bundesleitung auch ihren Bund;
        also genau der eigene Bereich. Den Verband benennt niemand im Tool um; die Verbandsleitung
        benennt Bünde auf der Seite „Verband“ um (`may_rename_association()`, #431).
        """
        return unit is not None and self.sees_organisation() and unit.pk in self.area

    def rename(self, unit: Unit, name: str) -> tuple[bool, str]:
        """Benennt eine Organisation um; gibt zurück, ob es geklappt hat, und die Meldung (EH-14). Wie `edit()`."""
        return _done_or_refused(self.edit(unit, name=name))

    def may_change_ring(self, troop: Unit | None) -> bool:
        """Darf die Person diesen Stamm einem Ring zuordnen oder in einen anderen Ring wechseln (EH-16, EH-17)?

        Nur die Bundesleitung des Bundes, nur in einem Bund mit Ringen und nur, wenn es einen
        anderen Ring gibt. Ringleitungen, Stammesleitungen und alle anderen nie.
        """
        if troop is None or troop.kind != UnitKind.TROOP or not self.sees_organisation():
            return False
        if troop.association_id not in self._led or not self.ring_targets(troop):
            return False
        return Unit.objects.filter(pk=troop.association_id, has_rings=True).exists()

    @staticmethod
    def rings_of(troop: Unit) -> list[Unit]:
        """Alle Ringe des Bundes eines Stammes nach dem Alphabet, der jetzige eingeschlossen: die Wahl im Dialog (#95)."""
        rings = Unit.objects.filter(kind=UnitKind.RING, parent_id=troop.association_id)
        return sorted(rings, key=lambda ring: alphabetical(ring.name))

    @staticmethod
    def ring_targets(troop: Unit) -> list[Unit]:
        """Die Ringe des Bundes außer dem jetzigen, nach dem Alphabet: die einzigen Ziele (EH-16, EH-26)."""
        rings = Unit.objects.filter(kind=UnitKind.RING, parent_id=troop.association_id).exclude(pk=troop.parent_id)
        return sorted(rings, key=lambda ring: alphabetical(ring.name))

    def change_ring(self, troop: Unit, ring_key) -> tuple[bool, str]:
        """Ordnet einen Stamm einem Ring zu oder wechselt ihn; gibt zurück, ob es geklappt hat, und die Meldung (EH-16). Wie `edit()`."""
        if not is_key(ring_key):
            raise Http404
        return _done_or_refused(self.edit(troop, ring_key=ring_key))

    def may_introduce_rings(self, unit: Unit | None) -> bool:
        """Darf die Person für diesen Bund „hat Ringe“ einschalten (EH-23, EH-24)? Nur die eigene Bundesleitung, nur einmal."""
        return (unit is not None and unit.kind == UnitKind.ASSOCIATION and not unit.has_rings
                and self.sees_organisation() and unit.pk in self._led)

    def edit(self, unit: Unit, name: str | None = None, ring_key: str | None = None, rings_on: bool = False) -> dict:
        """Speichert den Dialog „… bearbeiten“: Name, Ring und „hat Ringe“, alles zusammen oder nichts (#95).

        Ohne Recht, die Organisation umzubenennen, ist das Ergebnis „nicht gefunden“ (EH-15). Ändert
        die Anfrage etwas, das die Person nicht ändern darf, etwa den Ring als Ringleitung oder „hat
        Ringe“ in einem fremden Bund, ebenso, und nichts ändert sich (OV6, OV8). `None` und ein
        ausgeschalteter Schalter heißen „bleibt“; ausschalten lässt sich „hat Ringe“ nie (EH-25). Als
        Ring zählen nur `ring_targets()` und der jetzige Ring; „" heißt ohne Ring und geht nur, solange
        der Stamm keinen hat (EH-26, OV9).

        Gelesen und das Recht geprüft wird unter der Sperre (Konto, Bund, Organisation) frisch,
        geschrieben nur, was sich ändert (OG4). Gibt `{"messages": [...], "errors": {...}}` zurück: je Änderung die kurze
        Meldung, bei einer Ablehnung je Feld („name“, „ring“) der Grund; dann ist nichts gespeichert,
        auch nicht die übrigen Änderungen.
        """
        if not self.may_rename(unit) or (ring_key not in (None, "") and not is_key(ring_key)):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            current = self._lock_structure(unit)
            fresh = Rights(me)
            if not fresh.may_rename(current):
                raise Http404
            target = fresh._ring_target(current, ring_key)
            if rings_on and not current.has_rings and not fresh.may_introduce_rings(current):
                raise Http404
            # „hat Ringe“ braucht keinen eigenen Vergleich: Im Bereich liegt ein Bund nur bei seiner Bundesleitung.
            only_via_support = fresh._only_via_support(lambda rights: rights.may_rename(current) and (
                target is None or rights.may_change_ring(current)))
            saved = transaction.savepoint_create()
            result = _apply_edit(current, me, name, target, rings_on and not current.has_rings)
            if result["errors"]:
                transaction.savepoint_rollback(saved)
            elif result["messages"]:
                fresh._record_change(only_via_support)
        return result

    def _ring_target(self, troop: Unit, ring_key: str | None) -> Unit | None:
        """Der neue Ring aus der Anfrage, oder None, wenn er bleibt; ohne Recht oder fremd „nicht gefunden“."""
        if ring_key is None or troop.kind != UnitKind.TROOP:
            if ring_key not in (None, ""):
                raise Http404
            return None
        now = troop.parent.key if troop.parent.kind == UnitKind.RING else ""
        if ring_key == now:
            return None
        if not self.may_change_ring(troop):
            raise Http404
        target = next((ring for ring in self.ring_targets(troop) if ring.key == ring_key), None)
        if target is None:
            raise Http404
        return target

    def _lock_structure(self, unit: Unit) -> Unit:
        """Sperrt den Bund der Organisation und dann sie selbst; gibt sie frisch zurück (#95).

        Dieselbe Reihenfolge wie beim Speichern einer Rolle oder Einheit: Konten, Bund, Einheit. Jeder
        Handgriff, dessen Recht vom Ring abhängen kann, ruft das vor der Prüfung des Rechts auf: Ein
        gleichzeitiger Ringwechsel ist danach entweder schon gespeichert oder wartet, nie halb (#95, #295).
        """
        bund = self._association_of(unit.pk)
        if bund is not None:
            list(Unit.objects.select_for_update().filter(pk=bund).values_list("pk"))
        list(Unit.objects.select_for_update().filter(pk=unit.pk).values_list("pk"))
        return Unit.objects.select_related("parent").get(pk=unit.pk)

    # Seite „Verband“ der Verbandsleitung (#94)

    def appoint_in_federation(self, kind: str, unit: Unit, person_key) -> tuple[bool, str, dict]:
        """Benennt als Verbandsleitung eine Bundesleitung, Verbandsleitung oder ein Teammitglied (RO-15).

        Gibt zurück, ob es geklappt hat, die Meldung und die Werte für sie. `unit` ist der Bund
        (Bundesleitung) oder der Verband (Verbandsleitung, DPV-Veranstaltungsteam); passt beides
        nicht zusammen, ist das Ergebnis „nicht gefunden“, ebenso ohne Rolle Verbandsleitung und für
        Konten, die nie angemeldet oder gesperrt sind. Abgelehnt mit Meldung wird, wer sich selbst
        benennen will (RO-12, RO-16), wer die Rolle schon hat und wer als Bundesleitung nicht auf
        seinem Leitungspfad läge (#89), ohne dessen Organisation zu nennen (PK-16). Gesperrt sind
        das eigene Konto und das der Person; das Recht wird unter der Sperre noch einmal geprüft, wie
        bei `appoint()`.
        """
        if not self._federation_target(kind, unit) or not is_key(person_key):
            raise Http404
        users = get_user_model().objects
        with transaction.atomic():
            found = users.filter(key=person_key).values_list("pk", flat=True).first()
            if found is None:
                raise Http404
            me = self._lock_with(found)
            if not Rights(me).is_federation_lead():
                raise Http404
            target = users.filter(pk=found, is_active=True, last_login__isnull=False).first()
            if target is None:
                raise Http404
            values = {"person": display_name(target.first_name, target.last_name, target.scout_name) or target.username,
                      "role": Role.Kind(kind).label, "unit": unit.name}
            if target.pk == me.pk:
                return False, str(unit_texts.NOT_YOURSELF_FEDERATION), values
            if Role.objects.filter(user_id=target.pk, kind=kind, unit_id=unit.pk).exists():
                return False, str(unit_texts.FEDERATION_ALREADY[kind] % values), values
            try:
                Role(user=target, kind=kind, unit=unit).save(by=me)
            except ValidationError as error:
                if error.error_list[0].code not in ("outside_path", "second_membership"):
                    raise
                return False, str(unit_texts.MEMBER_ELSEWHERE), values
        return True, str(unit_texts.FEDERATION_APPOINTED[kind] % values), values

    def _federation_target(self, kind: str, unit: Unit | None) -> bool:
        """Passt die Rolle zur Organisation, und darf die Person dort als Verbandsleitung benennen?"""
        if unit is None or not self.is_federation_lead():
            return False
        if kind == R.ASSOCIATION_LEAD:
            return unit.kind == UnitKind.ASSOCIATION
        return kind in (R.FEDERATION_LEAD, R.EVENT_TEAM) and unit.kind == UnitKind.FEDERATION

    def create_association(self, name: str, has_rings: bool = False) -> tuple[bool, str]:
        """Legt als Verbandsleitung einen Bund an, auf Wunsch gleich mit Ringen; gibt zurück, ob es geklappt hat, und die Meldung (EH-22).

        Alle anderen bekommen „nicht gefunden“, auch ein Admin im Support-Zugang (EH-20). Gesperrt ist
        das eigene Konto, dann wird das Recht frisch geprüft. Legen zwei gleichzeitig denselben Namen
        an, entsteht genau einer; die Meldung nennt den vorhandenen Bund.
        """
        if not self.is_federation_lead():
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            federation = Unit.objects.filter(kind=UnitKind.FEDERATION).first()
            if federation is None or not Rights(me).is_federation_lead():
                raise Http404
            created = Unit(kind=UnitKind.ASSOCIATION, name=name, parent=federation, has_rings=has_rings)
            refused = _saved_or_reason(created, me, sees_associations=True)
        if refused:
            return False, refused
        text = unit_texts.CREATED_WITH_RINGS if has_rings else unit_texts.CREATED
        return True, str(text % {"unit": unit_label(created)})

    def may_rename_association(self, unit: Unit | None) -> bool:
        """Darf die Person diesen Bund auf der Seite „Verband“ umbenennen (EH-22)? Nur als Verbandsleitung und nur Bünde (EH-15, EH-20)."""
        return unit is not None and unit.kind == UnitKind.ASSOCIATION and self.is_federation_lead()

    def rename_association(self, unit: Unit, name: str | None) -> tuple[bool, str]:
        """Benennt als Verbandsleitung einen Bund um; gibt zurück, ob es geklappt hat, und die Meldung (EH-22).

        `None` heißt „bleibt“, die Meldung ist dann leer. „Hat Ringe“ ändert die Verbandsleitung hier nie;
        das entscheidet die Bundesleitung (EH-24). Gesperrt wird wie bei `edit()`: Benennt die
        Bundesleitung gleichzeitig um, stehen beide Änderungen nacheinander im Protokoll.
        """
        if not self.may_rename_association(unit):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            current = self._lock_structure(unit)
            if not Rights(me).may_rename_association(current):
                raise Http404
            result = _apply_edit(current, me, name, ring=None, rings_on=False, sees_associations=True)
        return _done_or_refused(result)

    def may_remove_in_federation(self, role: Role) -> bool:
        """Darf die Person diese Rolle auf der Seite „Verband“ entfernen oder, wenn es ihre ist, abgeben (RO-15, RO-20)?

        Als Verbandsleitung Bundesleitungen, Verbandsleitungen und Mitglieder des
        DPV-Veranstaltungsteams, auch mit gesperrtem Konto; als Teammitglied nur die eigene Rolle im Team
        (RO-20, #134). Leitungen von Ringen, Stämmen und Gruppen, Mitgliedschaften und Admin nie (RO-17, RO-19).
        """
        if role.kind in SEEN_BY_FEDERATION_LEAD and self.is_federation_lead():
            return True
        # Das Team gibt auf „Verband“ nur die eigene Rolle ab (#134, Frage 5).
        return role.kind == R.EVENT_TEAM and self.user is not None and role.user_id == self.user.pk

    def _removable_in_federation(self, role_key) -> Role:
        roles = Role.objects.filter(kind__in=SEEN_BY_FEDERATION_LEAD).select_related("user", "unit")
        return self.entry(roles, role_key, allowed=self.may_remove_in_federation)

    def removal_in_federation(self, role_key) -> tuple[Role, dict]:
        """Die Rolle und was die Bestätigung zeigt, wie `removal()`; ohne Recht „nicht gefunden“."""
        role = self._removable_in_federation(role_key)
        return role, self._describe(role)

    def remove_in_federation(self, role_key) -> tuple[Role, dict]:
        """Entfernt die Rolle auf der Seite „Verband“ oder gibt die eigene ab; gibt Rolle und Beschreibung zurück.

        Wie `remove()`: ohne Recht oder wenn die Rolle schon weg ist „nicht gefunden“; gleichzeitiges
        gegenseitiges Entfernen gelingt nur einmal (VG1), weil beide Konten gesperrt und die Rechte
        danach frisch geprüft werden. Die Mitgliedschaft einer Bundesleitung bleibt (#89).
        """
        if self.user is None or not is_key(role_key):
            raise Http404
        with transaction.atomic():
            owner = Role.objects.filter(key=role_key).values_list("user_id", flat=True).first()
            if owner is None:
                raise Http404
            me = self._lock_with(owner)
            fresh = Rights(me)
            role = fresh._removable_in_federation(role_key)
            shown = fresh._describe(role)
            role.delete(by=me)
        return role, shown

    # Kreise (#381, GRP-01, GRP-02; Rechtematrix, Abschnitt „Kreise“)
    #
    # Rechte an einem Kreis entstehen nur aus der Mitgliedschaft im Kreis, aus seiner Verwaltung und aus einer offenen
    # Einladung, nie aus Rollen in Organisationen: Leitungen der Mitglieder, Verbandsleitung und Admins, auch im
    # Support-Zugang, sehen einen fremden Kreis nicht (KR-05, #141 F9). Alles braucht eine Zuordnung (BER-03, KR-02);
    # ohne ist der Bereich „kein Zugriff“, an Adressen mit Kennung „nicht gefunden“. Was über Personen sichtbar ist, ist
    # nur Name und Fahrtenname (BER-01, Grund für Kreise; KR-03).

    def may_use_circles(self) -> bool:
        """Menüpunkt und Bereich „Kreise“: nur mit Zuordnung (BER-03, KR-01, KR-02); ein Support-Zugang zählt nicht."""
        return self.has_assignment()

    def _circle_ids(self, manages: bool = False) -> QuerySet:
        """Die Nummern der Kreise, in denen die Person Mitglied ist, mit `manages` nur die, die sie verwaltet."""
        memberships = CircleMember.objects.filter(user_id=self.user.pk)
        if manages:
            memberships = memberships.filter(manages=True)
        return memberships.values("circle_id")

    def own_circles(self) -> list[Circle]:
        """Die Kreise der Person für „Meine Kreise“, nach Name, mit `member_count` und `managed` (KR-03).

        Ohne Zuordnung keine. Die Zahl der Mitglieder kommt in derselben Abfrage, damit die Liste nicht mit den
        Kreisen wächst (`CONTRIBUTING.md`, Abschnitt 5).
        """
        if not self.may_use_circles():
            return []
        managed = CircleMember.objects.filter(circle=OuterRef("pk"), user_id=self.user.pk, manages=True)
        found = (Circle.objects.filter(pk__in=self._circle_ids())
                 .annotate(member_count=Count("members"), managed=Exists(managed)))
        return sorted(found, key=lambda entry: (alphabetical(entry.name), entry.created_at))

    def own_invitations(self) -> list[dict]:
        """Die offenen Einladungen an die Person, die älteste zuerst: Kreis mit Name und Beschreibung, wer einlädt (KR-04).

        Mehr erfährt eine eingeladene Person über den Kreis nicht, auch nicht, wer schon Mitglied ist (#141 F4).
        Ohne Zuordnung keine; die Startseite von Konten ohne Zuordnung bleibt, wie sie ist.
        """
        if not self.may_use_circles():
            return []
        found = (CircleInvitation.objects.filter(user_id=self.user.pk).select_related("circle", "invited_by")
                 .order_by("invited_at", "pk"))
        return [{"key": entry.key, "circle_key": entry.circle.key, "circle_name": entry.circle.name,
                 "description": entry.circle.description, "by": _person_name(entry.invited_by)} for entry in found]

    def circle(self, key) -> tuple[Circle, "CircleMember | None"]:
        """Ein Kreis über seine Kennung für seine Seite, mit der eigenen Mitgliedschaft (KR-03, KR-04, KR-05).

        Mitglieder bekommen ihre Mitgliedschaft dazu, Eingeladene None: Sie sehen nur die Einladung. Alle anderen
        bekommen „nicht gefunden“ wie bei einem Kreis, den es nicht gibt (#64).
        """
        self.require_section(self.may_use_circles())
        invited = CircleInvitation.objects.filter(user_id=self.user.pk).values("circle_id")
        found = self.entry(Circle.objects.filter(Q(pk__in=self._circle_ids()) | Q(pk__in=invited)), key)
        return found, CircleMember.objects.filter(circle=found, user_id=self.user.pk).first()

    def invitation_to(self, circle: Circle) -> dict | None:
        """Die offene Einladung der Person in diesen Kreis, wie in `own_invitations()`; sonst None."""
        return next((entry for entry in self.own_invitations() if entry["circle_key"] == circle.key), None)

    def circle_members(self, circle: Circle, membership: "CircleMember | None") -> list[dict]:
        """Mitglieder und Verwaltende mit Name und Fahrtenname, die Verwaltenden zuerst, dann nach Nachname (KR-03).

        Nur für Mitglieder (`membership`), sonst leer: Eingeladene sehen keine Mitglieder (KR-04, AV5). Nie die Mail,
        nie die Organisation (#141 F4).
        """
        if membership is None or membership.circle_id != circle.pk:
            return []
        found = CircleMember.objects.filter(circle=circle).select_related("user")
        rows = [{**_person_fields(entry.user), "manages": entry.manages, "is_self": entry.user_id == self.user.pk}
                for entry in found]
        return sorted(rows, key=lambda row: (not row["manages"], *_name_order(row)))

    def circle_invitations(self, circle: Circle, membership: "CircleMember | None") -> list[dict]:
        """Die offenen Einladungen des Kreises mit Name und Fahrtenname, nur für Verwaltende (KR-08); sonst leer."""
        if membership is None or membership.circle_id != circle.pk or not membership.manages:
            return []
        found = CircleInvitation.objects.filter(circle=circle).select_related("user")
        rows = [{**_person_fields(entry.user), "key": entry.key} for entry in found]
        return sorted(rows, key=_name_order)

    def managed_circle(self, key) -> Circle:
        """Ein Kreis, den die Person verwaltet, über seine Kennung; sonst „nicht gefunden“ (KR-07), auch für Mitglieder."""
        self.require_section(self.may_use_circles())
        return self.entry(Circle.objects.filter(pk__in=self._circle_ids(manages=True)), key)

    def find_for_circle(self, circle: Circle, text: str) -> list[dict]:
        """Konten für „Person einladen“ über die genaue bestätigte Mail oder den genauen Benutzernamen (KR-06, PK-13).

        Nur für Verwaltende des Kreises, sonst leer. Der Treffer zeigt Name und Fahrtenname, nie die Organisation und
        nie, ob die Person woanders Mitglied ist (#141 F2). `refusal` ist der Satz statt des Knopfs „Einladen“: bei
        sich selbst, schon Mitglied, schon eingeladen oder ohne Zuordnung (#141 F3, F12); leer heißt einladbar. Das
        Suchlimit zählt `count_search()`, zusammen mit den Suchen als Leitung (PK-24).
        """
        if not self.may_use_circles() or not self._circle_ids(manages=True).filter(circle_id=circle.pk).exists():
            return []
        users = _exact_accounts(text)
        return [{**_person_fields(user), "key": user.key, "refusal": refusal}
                for user, refusal in zip(users, self._invite_refusals(circle, users), strict=True)]

    def _invite_refusals(self, circle: Circle, users: list) -> list[str]:
        """Je Konto der Satz, warum es nicht eingeladen werden kann, oder leer (AG1, AV2); drei Abfragen für alle."""
        ids = [user.pk for user in users]
        members = set(CircleMember.objects.filter(circle=circle, user_id__in=ids).values_list("user_id", flat=True))
        invited = set(CircleInvitation.objects.filter(circle=circle, user_id__in=ids).values_list("user_id", flat=True))
        assigned = set(Role.objects.filter(user_id__in=ids, kind__in=ASSIGNMENT).values_list("user_id", flat=True))
        found = []
        for user in users:
            short = _short_name(user)
            if user.pk == self.user.pk:
                found.append(str(circle_texts.YOURSELF))
            elif user.pk in members:
                found.append(str(circle_texts.ALREADY_MEMBER % {"name": short}))
            elif user.pk in invited:
                found.append(str(circle_texts.ALREADY_INVITED % {"name": short}))
            elif user.pk not in assigned:
                found.append(str(circle_texts.NO_ASSIGNMENT % {"name": _person_name(user)}))
            else:
                found.append("")
        return found

    def invite(self, key, person_key) -> tuple[bool, str]:
        """Lädt ein Konto in einen Kreis ein, den die Person verwaltet; gibt zurück, ob es geklappt hat, und die Meldung.

        Eingeladen wird nur ein Konto, das auch die Suche fände, mit Zuordnung, das noch nicht Mitglied und noch nicht
        eingeladen ist, und nie man selbst (KR-08, AV2, AG1), auch mit einem manipulierten Formular. Beide Konten sind
        bis zum Ende gesperrt und alles wird darunter frisch geprüft: Endet gleichzeitig die Verwaltung, die eigene
        Zuordnung oder die der eingeladenen Person, wird niemand eingeladen. Zweimal gleichzeitig abgeschickt bleibt
        es bei einer Einladung.
        """
        circle = self.managed_circle(key)
        target = _findable_accounts().filter(key=person_key).first() if is_key(person_key) else None
        if target is None:
            return False, str(circle_texts.NO_ACCOUNT)
        with transaction.atomic():
            me = self._lock_with(target.pk)
            fresh = Rights(me)
            circle = fresh.managed_circle(key)
            # Unter der Sperre frisch: ein inzwischen gesperrtes Konto wird nicht eingeladen (unabhängige Prüfung, G1).
            target = _findable_accounts().filter(pk=target.pk).first()
            if target is None:
                return False, str(circle_texts.NO_ACCOUNT)
            refusal = fresh._invite_refusals(circle, [target])[0]
            if refusal:
                return False, refusal
            try:
                with transaction.atomic():
                    CircleInvitation.objects.create(circle=circle, user=target, invited_by=me)
            except IntegrityError:
                return False, str(circle_texts.ALREADY_INVITED % {"name": _short_name(target)})
        return True, str(circle_texts.INVITED % {"name": _person_name(target)})

    def withdrawal(self, key, invitation_key) -> tuple[Circle, dict]:
        """Kreis und Einladung für „Zurücknehmen“, nur für Verwaltende des Kreises; sonst „nicht gefunden“ (KR-08)."""
        circle = self.managed_circle(key)
        entry = self.entry(CircleInvitation.objects.filter(circle=circle).select_related("user"), invitation_key)
        return circle, {**_person_fields(entry.user), "key": entry.key}

    def withdraw(self, key, invitation_key) -> str:
        """Nimmt eine offene Einladung zurück (KR-08, A6); gibt die Meldung zurück.

        Frisch geprüft unter der Sperre des eigenen Kontos. Nimmt die Person die Einladung gerade an, gewinnt, wer
        die Einladung zuerst sperrt: Danach ist sie Mitglied, und hier heißt es „Diese Einladung gibt es nicht mehr.“,
        oder sie bekommt diesen Satz beim Annehmen (AG4).
        """
        self.withdrawal(key, invitation_key)
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            circle = fresh.managed_circle(key)
            entry = (CircleInvitation.objects.select_for_update().filter(circle=circle, key=invitation_key)
                     .select_related("user").first())
            if entry is None:
                return str(circle_texts.GONE)
            name = _person_name(entry.user)
            entry.delete()
        return str(circle_texts.WITHDRAWN % {"name": name})

    def invitation(self, invitation_key) -> CircleInvitation:
        """Eine Einladung an die Person selbst über ihre Kennung; eine fremde ist „nicht gefunden“ (KR-09, AV6)."""
        self.require_section(self.may_use_circles())
        return self.entry(CircleInvitation.objects.filter(user_id=self.user.pk), invitation_key)

    def answer_invitation(self, invitation_key, accept: bool) -> tuple[Circle | None, str]:
        """Nimmt eine eigene Einladung an oder lehnt sie ab (KR-09, A3, A5); gibt den Kreis und die Meldung zurück.

        Erst mit „Annehmen“ ist die Person Mitglied (GRP-02). Der Server prüft unter der Sperre des eigenen Kontos,
        dass die Einladung noch besteht (AG4; mit dem Kreis verschwindet auch sie) und die Person eine Zuordnung
        hat (AG5; ohne „kein Zugriff“). Gibt es die Einladung nicht mehr, ist der Kreis None und die Meldung
        „Diese Einladung gibt es nicht mehr.“ Ablehnen ist still: Die Einladung verschwindet, auch bei den
        Verwaltenden, und erneutes Einladen geht (#141 F12).
        """
        self.invitation(invitation_key)
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            fresh.require_section(fresh.may_use_circles())
            entry = (CircleInvitation.objects.select_for_update().filter(user_id=me.pk, key=invitation_key)
                     .select_related("circle").first())
            if entry is None:
                return None, str(circle_texts.GONE)
            circle = entry.circle
            entry.delete()
            if not accept:
                return circle, str(circle_texts.DECLINED % {"circle": circle.name})
            CircleMember.objects.create(circle=circle, user=me)
        return circle, str(circle_texts.ACCEPTED % {"circle": circle.name})

    def create_circle(self, values: dict, creation_key) -> Circle:
        """Legt einen Kreis an; die Person ist danach sein erstes Mitglied und verwaltet ihn (KR-01, GRP-01).

        `values` sind die geprüften Angaben aus `CircleForm`. Ohne Zuordnung „kein Zugriff“ (KR-02), frisch geprüft
        unter der Sperre des eigenen Kontos. `creation_key` ist die Kennung des Formulars: Wird es zweimal
        abgeschickt, auch gleichzeitig, bleibt es bei einem Kreis, und die zweite Antwort gibt denselben zurück
        (AG3). Gehört die Kennung zu einem Kreis, in dem die Person nicht Mitglied ist, oder hat sie die falsche Form,
        ist das „nicht gefunden“.
        """
        self.require_section(self.may_use_circles())
        if not is_key(creation_key):
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            fresh = Rights(me)
            fresh.require_section(fresh.may_use_circles())
            before = Circle.objects.filter(creation_key=creation_key).first()
            if before is None:
                before = Circle.objects.create(creation_key=creation_key, name=values["name"],
                                               description=values["description"])
                CircleMember.objects.create(circle=before, user=me, manages=True)
            elif not fresh._circle_ids().filter(circle_id=before.pk).exists():
                raise Http404
        return before

    # Support-Zugang der Admins (#92, BER-02)

    @cached_property
    def support(self) -> "Support | None":
        """Der laufende Support-Zugang eines Admins: Organisation und Ende; sonst None (SZ-01, SZ-04).

        Er gilt nur, solange die Person Admin ist und seine 60 Minuten nicht um sind, beim nächsten
        Klick danach also nicht mehr (#90). Eine inzwischen gelöschte Organisation öffnet nichts mehr.
        """
        if not self._with_support or self.user is None or not self.is_admin():
            return None
        entry = AdminAccess.running(self.user.pk)
        if entry is None or entry.ends_at <= timezone.now():
            return None
        unit = Unit.objects.filter(pk=entry.unit_id).exclude(kind=UnitKind.FEDERATION).first()
        return Support(unit=unit, ends_at=entry.ends_at) if unit is not None else None

    @cached_property
    def _without_support(self) -> "Rights":
        """Die Rechte allein aus den eigenen Rollen, für die Frage, was nur der Zugang erlaubt (#92, Frage 5)."""
        return Rights(self.user, support=False)

    def _only_via_support(self, allowed: Callable[["Rights"], bool]) -> bool:
        """Erlaubt erst der laufende Support-Zugang, was `allowed` prüft? Dann kommt es ins Protokoll (S8)."""
        return self.support is not None and allowed(self) and not allowed(self._without_support)

    def may_support(self, unit: Unit | None) -> bool:
        """Darf die Person für diese Organisation einen Support-Zugang starten? Admins, nie im Verband (SZ-01, SZ-02, SV5)."""
        return (unit is not None and self.is_admin() and unit.pk in self._tree
                and self._tree[unit.pk][1] != UnitKind.FEDERATION)

    def shows_support_button(self, unit: Unit | None) -> bool:
        """Steht „Support-Zugang starten“ auf der Seite? Wie `may_support()`, außer ein laufender Zugang umfasst sie schon (N4b)."""
        if not self.may_support(unit):
            return False
        return self.support is None or unit.pk not in self._below(self.support.unit.pk)

    def start_support(self, unit: Unit, reason: str) -> str:
        """Startet einen Support-Zugang für `unit` mit Anlass; gibt die kurze Meldung zurück (SZ-01).

        Läuft schon einer für eine andere Organisation, endet er dabei; beides steht im Protokoll (S7).
        Läuft er schon für dieselbe, ändert sich nichts und die Meldung ist leer, etwa bei einem
        Doppelklick (SG5). Ohne Rolle Admin, für den Verband oder mit einem Anlass außerhalb der festen
        Liste „nicht gefunden“. Das eigene Konto bleibt bis zum Ende gesperrt, damit gleichzeitige
        Starts nacheinander laufen.
        """
        if not self.may_support(unit) or reason not in SUPPORT_REASONS:
            raise Http404
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            if not Rights(me).may_support(unit):
                raise Http404
            texts = []
            running = AdminAccess.running(me.pk)
            if running is not None and running.ends_at <= timezone.now():
                _end(me, running, AdminAccess.Detail.EXPIRED)
            elif running is not None and running.unit_id == unit.pk:
                return ""
            elif running is not None:
                texts.append(str(role_texts.SUPPORT_ENDED % {"unit": _logged_label(running)}))
                _end(me, running, AdminAccess.Detail.SWITCHED)
            AdminAccess.record(me, AdminAccess.Action.STARTED, unit, detail=reason)
            texts.append(str(role_texts.SUPPORT_STARTED % {"unit": unit_label(unit)}))
        return " ".join(texts)

    def end_support(self, detail: str = AdminAccess.Detail.BUTTON) -> str:
        """Beendet den laufenden Support-Zugang, per Knopf oder beim Abmelden; gibt die kurze Meldung zurück.

        Ohne laufenden Zugang leer. Ist er schon abgelaufen, steht das Ende mit dem Zeitpunkt des
        Ablaufs im Protokoll, und die Meldung ist ebenso leer.
        """
        if self.user is None:
            return ""
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            running = AdminAccess.running(me.pk) if me is not None else None
            if running is None:
                return ""
            if running.ends_at <= timezone.now():
                _end(me, running, AdminAccess.Detail.EXPIRED)
                return ""
            _end(me, running, detail)
        return str(role_texts.SUPPORT_ENDED % {"unit": _logged_label(running)})

    def close_expired(self) -> tuple[str, str | None] | None:
        """Schließt einen abgelaufenen Support-Zugang ab; gibt Name und Kennung seiner Organisation zurück, sonst None (SA1).

        Das Ende steht mit dem Zeitpunkt des Ablaufs im Protokoll. Für alle außer Admins fragt die
        Stelle die Datenbank nicht zusätzlich; die Rollen lädt die Anfrage ohnehin.
        """
        if self.user is None or not self.is_admin():
            return None
        running = AdminAccess.running(self.user.pk)
        if running is None or running.ends_at > timezone.now():
            return None
        with transaction.atomic():
            me = self._lock_with(self.user.pk)
            running = AdminAccess.running(me.pk) if me is not None else None
            if running is None or running.ends_at > timezone.now():
                return None
            _end(me, running, AdminAccess.Detail.EXPIRED)
        unit = Unit.objects.filter(pk=running.unit_id).first()
        return _logged_label(running), unit.key if unit is not None else None

    def record_view(self, unit: Unit) -> None:
        """Schreibt „ansehen“, wenn die Seite dieser Organisation Personendaten nur über den Support-Zugang zeigt (S3, S8).

        Höchstens einmal je Anfrage. Gelingt der Eintrag nicht, scheitert die Seite (SG1).
        """
        # Gezählt wird die Stufe: Wer die Seite als Mitglied oder Leitung schon lesend sieht, bekommt Personen und
        # Mails erst über den Zugang (#134, unabhängige Prüfung B1).
        if self._viewed or self.support is None:
            return
        with_support, own = self.unit_access(unit), self._without_support.unit_access(unit)
        if with_support not in (MANAGE, READ) or _DEPTH.get(with_support, 0) <= _DEPTH.get(own, 0):
            return
        self._record_viewed()

    def record_shown(self, shown: list, own: Callable[["Rights"], list]) -> None:
        """Schreibt „ansehen“, wenn `shown` etwas enthält, das ohne den Support-Zugang nicht da stünde (#446).

        `own` liefert dasselbe wie `shown`, aber mit den Rechten allein aus den eigenen Rollen. So zählt auch auf
        der Seite und in den Dialogen einer selbst geleiteten Organisation, was dort nur der Zugang zeigt.
        Ohne laufenden Zugang wird `own` nicht gefragt; höchstens ein Eintrag je Anfrage.
        """
        if not self._viewed and self._shows_more(shown, own):
            self._record_viewed()

    def record_search(self, hits: list[dict], own: Callable[["Rights"], list],
                      allowed: Callable[["Rights"], bool]) -> None:
        """Schreibt „ansehen · Kontosuche“, ohne Suchbegriff, wenn erst der Zugang die Suche oder ihren Treffer so erlaubt.

        Erlaubt erst er die Suche, zählt auch eine ohne Treffer (#92, Frage 1); darf die Person dort ohnehin
        suchen, zählt sie nur, wenn der Treffer mehr zeigt als ohne Zugang (#446, P3, P4, O2).
        """
        if self._only_via_support(allowed) or self._shows_more(hits, own):
            self._record_viewed(AdminAccess.Detail.ACCOUNT_SEARCH)

    def _shows_more(self, shown: list, own: Callable[["Rights"], list]) -> bool:
        if self.support is None:
            return False
        without_support = own(self._without_support)
        return any(entry not in without_support for entry in shown)

    def _record_viewed(self, detail: str = "") -> None:
        AdminAccess.record(self.user, AdminAccess.Action.VIEWED, self.support.unit, detail=detail)
        self._viewed = True

    def _record_change(self, only_via_support: bool) -> None:
        """Schreibt „ändern“ in der Transaktion der Änderung, wenn erst der Zugang sie erlaubt; scheitert er, scheitert sie (SG1).

        `only_via_support` ist das Ergebnis von `_only_via_support()` für genau diese Änderung, mit Person und
        Ziel, berechnet vor dem Speichern: Danach zählte schon der neue Stand, etwa ein Stamm im neuen Ring (#461).
        """
        if only_via_support:
            AdminAccess.record(self.user, AdminAccess.Action.CHANGED, self.support.unit)

    # Leitungen (BER-01, Grund 3)

    def leads(self) -> QuerySet:
        """Name und Rolle der Leitungen, die die Person sieht, ohne Mail (RO-01 bis RO-03, RO-05).

        Das sind die Leitungen der Einheiten auf ihrer Kette nach oben und in ihrem Bereich, für
        die Verbandsleitung und das DPV-Veranstaltungsteam (#134) außerdem Bundesleitungen,
        Verbandsleitungen und das DPV-Veranstaltungsteam. Jeder Eintrag enthält nur die Felder aus `LEAD_FIELDS` und `LEAD_NAMES`.

        Leitungen mit im Tool gesperrtem Konto stehen nur dabei, wo die Person Leitungen entfernen
        darf, also in ihrem Bereich (RO-10, RO-11), gekennzeichnet mit `locked`; alle anderen
        erfahren nichts von der Sperre (#189, Frage B). Die Verbandsleitung sieht außerdem
        gesperrte Bundesleitungen, Verbandsleitungen und Mitglieder des DPV-Veranstaltungsteams,
        wie vor #189; gesperrte Leitungen von Ringen, Stämmen und Gruppen außerhalb ihres Bereichs
        nicht mehr. Das Team sieht keine gesperrten (#134). Was sie davon zeigt, regelt die Seite „Verband“ (#94).
        """
        if self.user is None:
            return Role.objects.none().values(*LEAD_FIELDS, **LEAD_NAMES)
        seen = Q(kind__in=LEADS_IN_UNITS, unit_id__in=self.chain | self.area)
        locked_seen = Q(unit_id__in=self.area)
        if self.is_federation_lead():
            seen |= Q(kind__in=SEEN_BY_FEDERATION_LEAD)
            locked_seen |= Q(kind__in=SEEN_BY_FEDERATION_LEAD)
        elif self.is_event_team():
            # Das Team sieht dieselben Personen, aber keine gesperrten Konten (#134, Frage 6).
            seen |= Q(kind__in=SEEN_BY_FEDERATION_LEAD)
        leads = Role.objects.filter(seen).exclude(Q(user__is_active=False) & ~locked_seen)
        order = ("unit__name", "kind", "user__last_name", "user__first_name", "user__username")
        return leads.order_by(*order).values(*LEAD_FIELDS, **LEAD_NAMES)

    # Leitung einer Einheit

    def covers(self, unit: Unit | None) -> bool:
        """Springt die Person für diese Einheit ein, weil sie keine Leitung mit Konto hat (EH-18)?"""
        return unit is not None and unit.pk in self._covered

    def leads_unit(self, unit: Unit | None) -> bool:
        """Hat die Person in dieser Einheit die Rechte einer Leitung, selbst oder einspringend?

        Rechte, die nur die Leitung der Einheit selbst hat, hat die Leitung darüber nur dann,
        wenn sie einspringt (EH-19).
        """
        return unit is not None and (unit.pk in self._led or unit.pk in self._covered)

    def leads_unit_of(self, person) -> bool:
        """Ist die Person Leitung der eigenen Einheit von `person`, selbst oder einspringend (PK-21, PK-22)?"""
        if person is None or getattr(person, "pk", None) is None:
            return False
        membership = Role.objects.filter(user_id=person.pk, kind=R.MEMBER).select_related("unit").first()
        return membership is not None and self.leads_unit(membership.unit)


# Was unter jeder Ebene angelegt wird (#95); unter einem Bund hängt es an „hat Ringe“ (#88).
CHILD_KINDS = {UnitKind.RING: UnitKind.TROOP, UnitKind.TROOP: UnitKind.GROUP}


def child_kind(parent: Unit | None) -> str | None:
    """Die Art einer neuen Organisation unter `parent`: im Bund Ringe oder Stämme, im Ring Stämme, im Stamm Gruppen."""
    if parent is None:
        return None
    if parent.kind == UnitKind.ASSOCIATION:
        return UnitKind.RING if parent.has_rings else UnitKind.TROOP
    return CHILD_KINDS.get(parent.kind)


def _saved_or_reason(unit: Unit, by, sees_associations: bool = False, **options) -> str:
    """Speichert die Organisation; gibt bei Ablehnung den Grund für die Seite zurück, sonst einen leeren Text.

    Gibt es den Namen schon, nennt der Grund die vorhandene Organisation wie in OG1; das gilt
    auch, wenn die Datenbank einen gleichzeitig angelegten gleichen Namen ablehnt. Einen
    vorhandenen Bund nennt er nur mit `sees_associations`, also der Verbandsleitung (EH-03, EH-04).
    """
    try:
        with transaction.atomic():
            unit.save(by=by, **options)
    except ValidationError as error:
        other = unit.clashing()
        if other is None:
            return " ".join(error.messages)
        if other.kind == UnitKind.ASSOCIATION:
            if sees_associations:
                return str(unit_texts.ASSOCIATION_NAME_TAKEN % {"name": other.name})
            # Andere Bünde sieht eine Leitung nicht (EH-03); die Meldung nennt deshalb nur den eigenen Namen.
            return str(unit_texts.NAME_TAKEN[other.kind] % {"name": unit.name})
        place = unit.parent.name if unit.kind == UnitKind.GROUP else other.association.name
        return str(unit_texts.NAME_TAKEN[other.kind] % {"name": other.name, "place": place})
    return ""


def _apply_edit(unit: Unit, by, name: str | None, ring: Unit | None, rings_on: bool, sees_associations: bool = False) -> dict:
    """Schreibt die Änderungen aus „… bearbeiten“ nacheinander, je nur ihr Feld; sammelt Meldungen und Gründe (#95).

    Nur innerhalb der Transaktion von `Rights.edit()`; bei einem Grund rollt sie alles zurück. Ebenso
    von `Rights.rename_association()`, das nur den Namen ändert (#431).
    """
    messages, errors = [], {}
    # Zuerst prüfen, ob der Ring passt, solange der Name noch der alte ist; sonst nennte die Meldung
    # einen Namen, der wegen der Ablehnung gar nicht gespeichert wird.
    blocking = leads_off_path(unit, ring) if ring is not None else []
    # Angezeigte Leitungsrollen verwalteter Personen ebenso, mit demselben Satz (#99, LG5).
    shown = displayed_off_path(unit, ring) if ring is not None else []
    if blocking or shown:
        sentences = [_off_path_sentence(membership, leads) for membership, leads in blocking]
        sentences += [_displayed_off_path_sentence(person, leads) for person, leads in shown]
        errors["ring"] = " ".join(sentences)
    if name is not None and name.strip() != unit.name:
        old = unit_label(unit)
        unit.name = name
        refused = _saved_or_reason(unit, by, sees_associations=sees_associations, update_fields=["name"])
        if refused:
            errors["name"] = refused
        else:
            messages.append(str(unit_texts.RENAMED_TO % {"old": old, "new": unit_label(unit)}))
    if ring is not None and not errors:
        unit.parent = ring
        unit.save(update_fields=["parent"], by=by)
        messages.append(str(unit_texts.RING_CHANGED_TO % {"unit": unit_label(unit), "ring": unit_label(ring)}))
    if rings_on and not errors:
        unit.has_rings = True
        unit.save(update_fields=["has_rings"], by=by)
        messages.append(str(unit_texts.RINGS_INTRODUCED % {"unit": unit.name}))
    return {"messages": messages, "errors": errors}


def _done_or_refused(result: dict) -> tuple[bool, str]:
    """Aus dem Ergebnis von `Rights.edit()`: ob es geklappt hat, und die Meldungen oder Gründe als ein Text."""
    if result["errors"]:
        return False, " ".join(result["errors"].values())
    return True, " ".join(result["messages"])


def _off_path_sentence(membership: Role, leads: list[Role]) -> str:
    """Ein Satz je Person, deren Leitungsrollen nach einem Ringwechsel nicht mehr passen (OG5)."""
    user = membership.user
    roles = [str(unit_texts.ROLE_OF % {"role": lead.get_kind_display(), "unit": unit_label(lead.unit)}) for lead in leads]
    text = unit_texts.RING_CHANGE_ROLE_BLOCKS if len(roles) == 1 else unit_texts.RING_CHANGE_ROLES_BLOCK
    name = display_name(user.first_name, user.last_name, user.scout_name) or user.username
    return str(text % {"person": name, "roles": listed(roles), "unit": unit_label(membership.unit)})


def _displayed_off_path_sentence(person: ManagedPerson, leads: list[DisplayedLead]) -> str:
    """Wie `_off_path_sentence()`, für eine verwaltete Person mit angezeigten Leitungsrollen (#99, LG5)."""
    roles = [str(unit_texts.ROLE_OF % {"role": lead.get_kind_display(), "unit": unit_label(lead.unit)}) for lead in leads]
    text = unit_texts.RING_CHANGE_ROLE_BLOCKS if len(roles) == 1 else unit_texts.RING_CHANGE_ROLES_BLOCK
    return str(text % {"person": person.display_name, "roles": listed(roles), "unit": unit_label(person.unit)})


def _person_fields(user) -> dict:
    """Was ein Kreis über eine Person zeigt: Vorname, Nachname, Fahrtenname und Benutzername, nie Mail oder Organisation (KR-03)."""
    return {"first_name": user.first_name, "last_name": user.last_name, "scout_name": user.scout_name,
            "username": user.username}


def _person_name(user) -> str:
    """Der volle Name einer Person wie auf jeder Seite, ohne Namen der Benutzername (#111, #189 A12)."""
    return display_name(user.first_name, user.last_name, user.scout_name) or user.username


def _short_name(user) -> str:
    """Wie eine Person in kurzen Sätzen heißt, etwa „Möwe ist schon Mitglied.“: Fahrtenname, Vorname oder Benutzername."""
    return user.scout_name or user.first_name or user.username


def _name_order(row: dict) -> tuple:
    """Personen nach Nachname, dann Vorname; ohne Namen am Ende, nach dem Benutzernamen (wie bei Leitungen)."""
    return (not row["last_name"], alphabetical(row["last_name"]), alphabetical(row["first_name"]), row["username"])


def _findable_accounts() -> QuerySet:
    """Konten, die eine Suche über die genaue Mail oder den Benutzernamen finden kann: aktiv und schon einmal angemeldet (PK-13, BV11)."""
    return get_user_model().objects.filter(is_active=True, last_login__isnull=False)


def _exact_accounts(text: str) -> list:
    """Höchstens `SUGGESTION_MOST` Konten mit genau dieser bestätigten Mail oder genau diesem Benutzernamen (PK-13).

    Die Regeln stehen bei `Rights.find_accounts()`; hier ohne die Frage, wer suchen darf, damit Leitungen und
    Verwaltende eines Kreises (#381, KR-06) dieselbe Suche haben. Leer, nur aus Platzhaltern oder nur aus
    Leerzeichen findet der Text nichts (PK-15).
    """
    text = text.strip()
    if not text or set(text) <= WILDCARDS:
        return []
    accounts = _findable_accounts()
    if "@" in text:
        confirmed = EmailAddress.objects.filter(user=OuterRef("pk"), email__iexact=text, verified=True)
        found = accounts.filter(Exists(confirmed))
    else:
        found = accounts.filter(username__iexact=text)
    return list(found.order_by("username")[:SUGGESTION_MOST])


def _with_persons(registrations: QuerySet) -> QuerySet:
    """Anmeldungen mit ihren Personen in der Reihenfolge des Anmeldens, unter `shown_persons`, samt Konto (#101)."""
    persons = RegisteredPerson.objects.select_related("account").order_by("pk")
    return registrations.prefetch_related(Prefetch("persons", queryset=persons, to_attr="shown_persons"))


def unit_label(unit: Unit) -> str:
    """Wie eine Organisation im Abschnitt „Personen“ und beim Aufnehmen heißt: „Stamm Walhall“, „Sippe Falken“ (#285)."""
    return str(unit_texts.MEMBER_UNIT_NAME[unit.kind] % {"unit": unit.name})


def _chain_of(membership: Role) -> list[Unit]:
    """Die Organisationen, aus denen eine Mitgliedschaft austreten kann: ihre eigene und die darüber bis zum Bund (EP-06)."""
    found = []
    unit = membership.unit
    while unit is not None and unit.kind != UnitKind.FEDERATION:
        found.append(unit)
        unit = unit.parent
    return found


def listed(parts: list[str]) -> str:
    """„A“, „A und B“, „A, B und C“; für Meldungen, die mehrere Rollen nennen (#286, #287)."""
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} {unit_texts.AND} {parts[-1]}"


def alphabetical(name: str) -> str:
    """Schlüssel für die Sortierung nach dem Alphabet: Ä bei A, É bei E, ohne Groß- und Kleinschreibung.

    Python vergleicht sonst nach Zeichencode und stellt „Ährenfeld“ hinter „Zugvögel“.
    """
    without_marks = "".join(char for char in unicodedata.normalize("NFKD", name) if not unicodedata.combining(char))
    return without_marks.casefold()


def on_lead_path(person, unit: Unit | None) -> bool:
    """Liegt `unit` auf dem Leitungspfad von `person` (#89, ROL-01)? Ohne Mitgliedschaft nie."""
    if person is None or unit is None or getattr(person, "pk", None) is None:
        return False
    membership = Role.objects.filter(user_id=person.pk, kind=R.MEMBER).select_related("unit__parent").first()
    return membership is not None and on_path(membership.unit, unit)


@dataclass(frozen=True)
class AudienceOptions:
    """Was eine Person im Teilnahmekreis hinzufügen darf (`Rights.audience_options()`, #387).

    `trees` je eigener Bund der Bund und seine Einträge als (Organisation, Tiefe unter dem Bund, Nummern der
    Organisationen darüber); `others` die übrigen Bünde nur als Ganzes; `tokens` alle Bausteine in der Form des Formulars.
    """

    everyone: bool = False
    role_kinds: tuple = ()
    trees: tuple = ()
    others: tuple = ()
    tokens: frozenset = frozenset()


@dataclass
class AudienceOutcome:
    """Wie das Speichern des Teilnahmekreises ausging (`Rights.edit_audience()`, #387).

    `outcome` ist „saved“, „confirm“ (Rückfrage nötig, mit `added` und `removed`), „refused“ oder „conflict“.
    """

    outcome: str
    entry: Event
    text: str
    added: list = field(default_factory=list)
    removed: list = field(default_factory=list)


def audience_token(unit: Unit) -> str:
    """Eine Organisation als Baustein des Formulars, wie `AudiencePart.token` (#387)."""
    return f"{AudiencePart.Kind.UNIT}-{unit.key}"


def audience_parts_from(tokens: list[str]) -> dict[str, AudiencePart] | None:
    """Die Bausteine aus dem Formular, noch ohne Veranstaltung, je in der Form des Formulars; None, wenn einer nicht passt.

    Nicht passt, was keine der drei Formen hat, eine Rolle außerhalb von `AUDIENCE_ROLES` oder eine Organisation, die
    es nicht gibt oder die der Verband ist. Ob die Person ihn hinzufügen darf, prüft erst `Rights.edit_audience()`;
    eine fremde Kennung ist so dasselbe wie eine, die es nicht gibt.
    """
    found: dict[str, AudiencePart] = {}
    unit_keys = {}
    for token in dict.fromkeys(tokens):
        kind, _dash, rest = str(token).partition("-")
        if token == AudiencePart.Kind.ALL:
            found[token] = AudiencePart(kind=AudiencePart.Kind.ALL)
        elif kind == AudiencePart.Kind.ROLE and rest in AUDIENCE_ROLES:
            found[token] = AudiencePart(kind=AudiencePart.Kind.ROLE, role=rest)
        elif kind == AudiencePart.Kind.UNIT and is_key(rest):
            unit_keys[rest] = token
        else:
            return None
    units = Unit.objects.filter(key__in=unit_keys).exclude(kind=UnitKind.FEDERATION).select_related("parent")
    for unit in units:
        found[unit_keys[unit.key]] = AudiencePart(kind=AudiencePart.Kind.UNIT, unit=unit)
    if len(found) != len(dict.fromkeys(tokens)):
        return None
    return found


@dataclass(frozen=True)
class Support:
    """Ein laufender Support-Zugang: die Organisation und wann er endet (#92)."""

    unit: Unit
    ends_at: object


def _same_as_stored(entry: Model, values: dict, names) -> bool:
    """Stimmen die abgeschickten Angaben genau mit dem Gespeicherten überein? Was `values` nicht nennen, zählt nicht.

    Regel aus #391 (`docs/entscheidungen.md`, 20.11.2026): Bringt ein Bearbeiten-Dialog einen älteren Stand mit,
    aber genau diese Angaben, gelten sie als gespeichert. Aufgerufen erst nach der Rechteprüfung und unter der
    Sperre des Eintrags, damit die Antwort nie verrät, was gespeichert ist.
    """
    return all(getattr(entry, name) == values[name] for name in names if name in values)


def _end(by, running: AdminAccess, detail: str) -> None:
    """Schreibt das Ende eines Zugangs zu seinem Start; nach Ablauf mit dem Zeitpunkt des Ablaufs (SA1)."""
    at = running.ends_at if detail == AdminAccess.Detail.EXPIRED else None
    running.record_end(by, detail, at=at)


def _logged_label(entry: AdminAccess) -> str:
    """Wie die Organisation eines Eintrags in Meldungen heißt, etwa „Stamm Walhall“; gelöscht so, wie sie dort steht."""
    found = Unit.objects.filter(pk=entry.unit_id).first()
    if found is None:
        return str(unit_texts.MEMBER_UNIT_NAME[entry.unit_kind] % {"unit": entry.unit_name})
    return unit_label(found)


class RightsMiddleware:
    """Gibt jeder Anfrage ihre eigenen Rechte als `request.rights`, erst beim ersten Zugriff geladen.

    Außerdem wird „kein Zugriff“ an einer Adresse mit Kennung zu „nicht gefunden“ (#64), damit
    keine Seite durch die Art der Fehlerseite verrät, dass es einen Eintrag gibt.
    """

    def __init__(self, get_response) -> None:
        self.get_response = get_response

    def __call__(self, request):
        """Hängt die Rechte an die Anfrage; ob ein abgelaufener Support-Zugang woanders hinführt, sagt `_after_expiry()`."""
        request.rights = SimpleLazyObject(lambda: Rights(getattr(request, "user", None)))
        after_expiry = self._after_expiry(request)
        if after_expiry is not None:
            return after_expiry
        return self.get_response(request)

    @staticmethod
    def _after_expiry(request):
        """Ist ein Support-Zugang abgelaufen, führt der nächste Klick zur Seite seiner Organisation (SA1, SA2).

        Dort steht dann fest oben die Meldung aus `SUPPORT_EXPIRED_SESSION_KEY`; ein abgeschicktes
        Formular wird nicht verarbeitet, also auch nichts gespeichert. Nur das Abmelden läuft weiter,
        damit es nie an einem abgelaufenen Zugang hängt.
        """
        closed = request.rights.close_expired()
        if closed is None:
            return None
        label, key = closed
        # „beenden“ nach Ablauf und Vorschläge beim Tippen aus dem Skript speichern nichts; dafür reicht die
        # Information (Befunde 2 und 4).
        unsaved = (request.method not in ("GET", "HEAD", "OPTIONS") and request.path != reverse("support_end")
                   and request.headers.get("Sec-Fetch-Dest") != "empty")
        request.session[SUPPORT_EXPIRED_SESSION_KEY] = {"unit": label, "unsaved": unsaved}
        request.rights = SimpleLazyObject(lambda: Rights(getattr(request, "user", None)))
        if request.path == reverse("account_logout"):
            return None
        return redirect(reverse("organisation_unit", args=[key]) if key else reverse("organisation"))

    def process_exception(self, request, exception):
        """Macht aus „kein Zugriff“ einer Seite mit Kennung in der Adresse „nicht gefunden“ (#64)."""
        match = getattr(request, "resolver_match", None)
        if isinstance(exception, PermissionDenied) and match is not None and has_key(match.route):
            raise Http404 from exception
        return None
