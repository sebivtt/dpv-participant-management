"""Bausteine der Grundgestaltung für die Vorlagen (#7): Symbole, Meldungen (#165), kurze Meldungen (#186), Textfelder (#111), Felder zum Antippen (#180), Adressfeld (#163), Fußbereich, Band der Testumgebung (#58).

Alle Bausteine kommen ohne Anfrage, Sitzung und Datenbank aus, damit sie auch auf der
Fehlerseite funktionieren (core/errors.py).
"""

from django import forms, template
from django.conf import settings
from django.utils.html import format_html
from django.utils.safestring import SafeString
from django.utils.timezone import localdate
from django.utils.translation import gettext_lazy

from core import address_texts
from core.models import GERMANY

register = template.Library()

@register.simple_tag
def icon(name: str) -> SafeString:
    """Ein Symbol aus core/templates/core/_symbole.svg; für Bildschirmleser ausgeblendet.

    Symbole ergänzen Beschriftungen, sie ersetzen sie nie. Wo ein Symbol allein steht,
    bekommt sein Knopf oder Link selbst eine Beschriftung.
    """
    return format_html('<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-{}"></use></svg>', name)


# Je Art einer Meldung: Klasse, Symbol und das Wort, das Vorleseprogramme vorweg ansagen. Die
# Schlüssel sind die Stufen von Djangos Meldungen (message.level_tag), damit die Login-Seite sie
# direkt weitergeben kann. Farben wie die Statuskennzeichen (core/static/core/app.css).
MESSAGE_KINDS = {
    "info": ("ist-info", "info", gettext_lazy("Information:")),
    "warning": ("ist-warnung", "hinweis", gettext_lazy("Warnung:")),
    "error": ("ist-fehler", "nein", gettext_lazy("Fehler:")),
    "success": ("ist-erfolg", "erfolg", gettext_lazy("Erfolg:")),
}

# Nach einer Handlung angesagt: Warnung und Fehler sofort, Info und Erfolg, sobald das
# Vorleseprogramm frei ist.
LIVE_ROLES = {"info": "status", "success": "status", "warning": "alert", "error": "alert"}


@register.inclusion_tag("core/_meldung.html")
def meldung(kind: str, text: str = "", title: str = "", icon: str = "", live: bool = False, element_id: str = "",
            link_href: str = "", link_label: str = "") -> dict:
    """Meldung einer der vier Arten (#165, docs/gestaltung.md): Info, Warnung, Fehler, Erfolg.

    `title` steht fett als eigene Zeile über `text`. Ein passenderes Symbol als das der Art
    ist erlaubt (`icon`, z. B. das Schloss). Die Art ist nie nur Farbe: Jede hat ihr Symbol,
    und Vorleseprogramme hören vorweg ihr Wort, etwa „Warnung:“. `live` nur für Meldungen
    nach einer Handlung (Login-Seite); fest auf einer Seite stehende werden nicht ungefragt
    angesagt. Eine unbekannte Art, etwa eine eigene Stufe einer Django-Meldung, erscheint als
    Information, statt die Seite mit einem Serverfehler zu sperren. `element_id` gibt der Meldung
    eine Kennung, etwa um sie mit einem Feld zu verknüpfen. Mit `link_href` und `link_label` steht rechts neben dem Text
    ein zarter Knopf, etwa „Zur Einladung“ beim Hinweis auf eine Einladung in einen Kreis (#381, Sebastian, 27.11.2026:
    „Meldung erweitern“; bei der Vorschau ein Knopf statt eines Links im Text, rechtsbündig).
    """
    kind = kind if kind in MESSAGE_KINDS else "info"
    css_class, icon_name, prefix = MESSAGE_KINDS[kind]
    return {
        "css_class": css_class,
        "icon_name": icon or icon_name,
        "prefix": prefix,
        "role": LIVE_ROLES[kind] if live else "note",
        "title": title,
        "text": text,
        "element_id": element_id,
        "link_href": link_href,
        "link_label": link_label,
    }


# Nur diese Arten werden kurz (#186, Frage 1): Sie bestätigen eine eigene Handlung, und es ist
# nichts zu tun. Bei Fehler und Warnung muss man etwas tun; verschwänden sie, übersähe man sie.
SHORT_KINDS = ("info", "success")


@register.inclusion_tag("core/_kurzmeldung.html")
def kurzmeldung(kind: str, text: str) -> dict:
    """Kurze Meldung nach einer eigenen Handlung (#186, docs/gestaltung.md), etwa „Dein Fahrtenname ist gespeichert.“

    Aufbau, Farbe und Symbol wie die Meldung derselben Art (`meldung`), dazu ein ×. Das Skript
    (core/static/core/app.js) blendet sie unten über dem Inhalt ein, wo Vorleseprogramme sie
    ansagen, und nach rund 6 Sekunden wieder aus. Ohne Skript steht sie fest an ihrem Platz,
    angesagt wie jede Meldung nach einer Handlung. Fehler und Warnungen werden nie kurz: Sie
    erscheinen hier als feste Meldung.
    """
    context = meldung(kind, text=text, live=True)
    context["short"] = kind in SHORT_KINDS
    return context


def _textfeld(field, described_by: str = "") -> dict:
    """Feld und Fehler für beide Bausteine; dazu die Stelle für die Zahl der Zeichen (#215).

    Die Zahl gibt es nur bei einer fachlichen Grenze, die das Formular am Feld festlegt
    (`data-hoechstens`, dazu die Meldung „zu lang“ als `data-zu-lang`). Der Server liefert die
    Stelle leer und versteckt; das Skript (core/static/core/app.js) schreibt die Zahl beim
    Tippen. Sie ist mit der Eingabe verknüpft, damit Vorleseprogramme sie beim Betreten vorlesen.
    """
    error_id = f"{field.auto_id}-fehler"
    limit = field.field.widget.attrs.get("data-hoechstens")
    counter_id = f"{field.auto_id}-zahl" if limit else ""
    # Eine Auswahl sieht aus wie ein Textfeld, mit dem Pfeil von Bootstrap (#163, Bundesland und Land im Adressfeld).
    kind = "form-select" if isinstance(field.field.widget, forms.Select) else "form-control"
    attrs = {"class": kind}
    if field.errors:
        attrs = {"class": f"{kind} is-invalid", "aria-invalid": "true"}
        described_by = error_id
    described_by = " ".join(filter(None, [described_by, counter_id]))
    if described_by:
        attrs["aria-describedby"] = described_by
    # Sichtbar „12/30“; Vorleseprogramme hören „12 von 30 Zeichen“ statt eines Bruchs oder Datums.
    counter = format_html(
        '<p class="a-zeichenzahl" id="{}" data-vorlesen="{}" hidden><span aria-hidden="true"></span>'
        '<span class="sr-nur"></span></p>',
        counter_id,
        gettext_lazy("{anzahl} von %(hoechstens)s Zeichen") % {"hoechstens": limit},
    ) if limit else ""
    return {
        "field": field,
        "widget": field.as_widget(attrs=attrs),
        "errors": field.errors,
        "error_id": error_id,
        "counter": counter,
        "required": field.field.required,
    }


@register.inclusion_tag("core/_textfeld.html")
def textfeld(field, button: str = "", help_text: str = "", filters: str = "", action: str = "") -> dict:
    """Gemeinsamer Baustein für Textfelder (#111), den jedes Formular statt eines eigenen Felds einbindet.

    `field` ist ein Feld eines Django-Formulars. Die Beschriftung steht über dem Feld, bei
    Pflichtfeldern mit „(Pflicht)“. Ein Fehler steht rot direkt darunter, ist mit dem Feld
    verknüpft und keine Meldung der vier Arten (docs/gestaltung.md). Die passende Tastatur am
    Handy (z. B. `autocapitalize`, `autocorrect`, `inputmode`) legt das Formular am Feld fest,
    weil nur es weiß, ob ein Name, ein Satz oder eine Mail hineingehört.

    Als Suchfeld (#190) steht mit `button` ein Knopf zum Abschicken rechts neben dem Feld, mit
    `help_text` ein Satz darunter, mit dem Feld verknüpft. Mit `action` schickt der Knopf das Formular an diese
    Adresse statt an die des Formulars, wenn ein Dialog mehrere solche Felder in einem Formular hat (#431).

    Spielart „Filter“ (#387, Nachklärung N3): `filters` ist die Kennung einer Liste, die schon ganz auf der Seite
    steht. Mit Skript filtert core/static/core/app.js sie beim Tippen und blendet den Knopf aus; ohne Skript heißt der
    Knopf „suchen“ und gehört wie das Feld zum Formular aus dessen Attribut „form“. Die Kontosuche beim Benennen
    (PK-13, PK-24) bleibt das Suchfeld ohne diese Spielart, weil jedes Suchen dort zum Limit zählt.
    """
    help_id = f"{field.auto_id}-hilfe" if help_text else ""
    context = _textfeld(field, described_by=help_id)
    context.update(button=button, help_text=help_text, help_id=help_id, filters=filters, action=action,
                   form_id=field.field.widget.attrs.get("form", ""))
    return context


@register.inclusion_tag("core/_editor.html")
def editor(field) -> dict:
    """Baustein „Editor“ (#358, Zielbild docs/zielbilder/einladungstext.html) für formatierten Text, bisher nur den
    Einladungstext.

    Der Server liefert ein Textfeld mit der Formatierung als Zeichen und dem Satz „Ohne JavaScript siehst du die
    Formatierung als Zeichen.“ (E6). Mit Skript setzt core/static/core/app.js an seine Stelle Trix mit der Knopfleiste
    aus diesem Baustein (die Vorlage `data-editor-leiste`), schreibt beim Tippen die Zahl der Zeichen und nimmt den
    Satz weg. Beschriftung und Fehler stehen wie beim Textfeld; die Grenze legt das Formular mit `data-hoechstens`
    fest. Die Seite braucht dazu Trix und die schmale Ausnahme der Sicherheitsrichtlinie (`with_editor()` in
    core/views.py, `editor_page` in base.html).
    """
    error_id = f"{field.auto_id}-fehler"
    hint_id = f"{field.auto_id}-ohne-skript"
    counter_id = f"{field.auto_id}-zahl"
    limit = int(field.field.widget.attrs["data-hoechstens"])
    shown_limit = f"{limit:,}".replace(",", ".")
    attrs = {"class": "form-control a-editor-roh"}
    if field.errors:
        attrs = {"class": "form-control a-editor-roh is-invalid", "aria-invalid": "true"}
    attrs["aria-describedby"] = " ".join(filter(None, [error_id if field.errors else "", hint_id, counter_id]))
    counter = format_html(
        '<p class="a-zeichenzahl" id="{}" data-vorlesen="{}" data-hoechstens-text="{}" hidden>'
        '<span aria-hidden="true"></span><span class="sr-nur"></span></p>',
        counter_id,
        gettext_lazy("{anzahl} von %(hoechstens)s Zeichen") % {"hoechstens": shown_limit},
        shown_limit,
    )
    return {
        "field": field,
        "widget": field.as_widget(attrs=attrs),
        "errors": field.errors,
        "error_id": error_id,
        "hint_id": hint_id,
        "label_id": f"{field.auto_id}-beschriftung",
        "link_id": f"{field.auto_id}-adresse",
        "counter": counter,
    }


@register.inclusion_tag("core/_datumsfeld.html")
def datumsfeld(field, time=None) -> dict:
    """Baustein „Datumsfeld“ (#117, N3): das Datumsfeld des Browsers mit Beschriftung und Fehler am Feld.

    Wie das Textfeld, nur ohne Zahl der Zeichen; das Formular legt das Feld als Datum fest
    (`type="date"`) und mit `max` den letzten wählbaren Tag. Der Browser schickt das Datum immer als
    JJJJ-MM-TT, egal wie er es anzeigt; ein Datum, das er nicht versteht, kommt leer an.

    Erweitert mit #379 (Sebastian, 17.11.2026: „Datumsfeld erweitern“): Mit `time` steht rechts neben dem Datum
    ein freiwilliges Uhrzeitfeld des Browsers (`type="time"`), unter einer gemeinsamen Beschriftung, bei einem
    Pflichtdatum „(Pflicht, Uhrzeit freiwillig)“. Vorleseprogramme hören für die Uhrzeit deren eigene
    Beschriftung. Die Fehler beider Felder stehen zusammen darunter und sind mit beiden verknüpft.
    """
    if time is None:
        return _textfeld(field)
    error_id = f"{field.auto_id}-fehler"
    errors = [*field.errors, *time.errors]

    def widget(of):
        attrs = {"class": "form-control"}
        if of.errors:
            attrs = {"class": "form-control is-invalid", "aria-invalid": "true"}
        if errors:
            attrs["aria-describedby"] = error_id
        return of.as_widget(attrs=attrs)

    return {
        "field": field,
        "widget": widget(field),
        "time": time,
        "time_widget": widget(time),
        "errors": errors,
        "error_id": error_id,
        "required": field.field.required,
    }


def _has_address(form) -> bool:
    """Steht im Adressfeld etwas, das „Adresse leeren“ wegnähme? Das vorgewählte Deutschland allein zählt nicht."""
    def value(name: str) -> str:
        return str(form[name].value() or "").strip()

    return any(value(name) for name in ("street", "postal_code", "city", "state")) or value("country") not in ("", GERMANY)


@register.inclusion_tag("core/_adressfeld.html")
def adressfeld(form, address: dict) -> dict:
    """Baustein „Adressfeld“ (#163): die Felder einer Adresse aus einem Formular mit `core.forms.AddressForm`.

    `address` kommt von `address_field()` in core/views.py: zu welchem Formular Felder und Knöpfe gehören, wohin
    „Adresse suchen“ schickt (leer: Fassung ohne Suche), dazu Treffer und Meldung der Suche.
    """
    return {
        "form": form,
        "address": address,
        "title": address_texts.ADDRESS,
        "search_label": address_texts.SEARCH,
        "clear_label": address_texts.CLEAR,
        # „Adresse leeren“ gibt es, sobald in Straße, PLZ, Ort oder Bundesland etwas steht oder ein anderes Land als
        # Deutschland gewählt ist (#410, BA7); ohne Skript gilt, was beim Laden der Seite dasteht (BA8).
        "has_address": _has_address(form),
        # Ohne Skript führen „Übernehmen“ und „Adresse leeren“ zum Adressfeld zurück (#410, BA8); app.js nimmt die
        # Stelle wieder heraus und hält die Seite selbst an ihrem Platz.
        "back_action": f"{address['search_action']}#adressfeld" if "#" not in address["search_action"] else
        address["search_action"],
        "search_hint": address_texts.SEARCH_HINT,
        "hits_title": address_texts.HITS,
        "source": address_texts.SOURCE,
        "source_link": address_texts.SOURCE_LINK,
    }


@register.inclusion_tag("core/_schalter.html")
def schalter(field) -> dict:
    """Baustein „Schalter“ (#95) für ein Ankreuzfeld eines Formulars, erweitert mit #98 (Regler der Einwilligung).

    Er wirkt erst mit dem Knopf des Dialogs; Vorleseprogramme sagen ihn deshalb als Ankreuzfeld an,
    nicht als Schalter, der sofort schaltet. Titel ist die Beschriftung des Felds, ohne Satz darunter.
    Der Fehler steht rot unter der Zeile und ist mit dem Feld verbunden; nach einem Fehler bleibt er
    gewählt, wie er war. Das Formular legt am Feld fest, zu welchem Formular es gehört (`form`) und
    welchen Wert es schickt (`value`).
    """
    attrs = field.field.widget.attrs
    return {
        "switch": {
            "id": field.auto_id,
            "name": field.html_name,
            "value": attrs.get("value", "on"),
            "title": field.label,
            "checked": bool(field.value()),
            "checkbox": True,
            "error": " ".join(field.errors),
        },
        "form_id": attrs.get("form", ""),
    }


@register.inclusion_tag("core/_antippfeld.html")
def antippfeld(field, saved: str, icon: str, failure: str = "", focus: bool = False) -> dict:
    """Feld zum Antippen (#180, Zielbild „Mein Profil“): in Ruhe wie eine Angabe, angetippt eine Eingabe.

    In Ruhe steht der gespeicherte Wert `saved` (leer: „Noch nicht angegeben“) mit dem Symbol
    `icon` und rechts dem Knopf zum Leeren. Antippen öffnet im selben Rahmen die Eingabe, darunter
    „Verwerfen“ und „Speichern“. Das Öffnen und Schließen macht das Skript (core/static/core/app.js);
    ohne Skript bleiben Eingabe und „Speichern“ wie beim Baustein Textfeld stehen, deshalb
    nutzt es dessen Feld und Fehler. Gespeichert wird immer mit dem Formular drumherum.

    `failure`: Fehlermeldung, wenn das Speichern technisch scheiterte. Sie steht als Meldung direkt
    unter der Eingabe, an der Stelle der Handlung (#186), ist mit der Eingabe verknüpft, und das
    Feld kommt offen vom Server. Mit einem Fehler am Feld ist es ebenso offen, damit die Eingabe
    stehen bleibt. `focus`: Das Feld bekommt beim Laden den Fokus, z. B. gleich nach dem Speichern.
    """
    failure_id = f"{field.auto_id}-meldung"
    context = _textfeld(field, described_by=failure_id if failure else "")
    context.update(saved=saved, icon=icon, open=bool(failure or field.errors), focus=focus, failure=failure,
                   failure_id=failure_id)
    return context


def copyright_years(today=None) -> str:
    """Jahreszahl für den Copyright-Hinweis: „2026“, ab dem Folgejahr „2026–2027“."""
    start = settings.COPYRIGHT_START_YEAR
    current = (today or localdate()).year
    return str(start) if current <= start else f"{start}–{current}"


@register.inclusion_tag("core/_fuss.html")
def fussbereich() -> dict:
    """Fußbereich jeder Seite: Impressum und Datenschutz links, Copyright rechts."""
    return {
        "impressum_url": settings.IMPRESSUM_URL,
        "datenschutz_url": settings.DATENSCHUTZ_URL,
        "holder": settings.COPYRIGHT_HOLDER,
        "years": copyright_years(localdate()),
    }


@register.inclusion_tag("core/_testband.html")
def testumgebung_band() -> dict:
    """Band „Testumgebung“ oben auf jeder Seite, nur wenn die Testumgebung eingeschaltet ist (#58).

    Mit Symbol und Text, nicht nur in Farbe (NFA-03). Als Hinweis (role="note") ohne Fokus,
    damit die Tastatur weiter mit dem ersten Tab zum Inhalt kommt. Gestreift und mit
    Laborsymbol, damit es nicht wie eine Warnmeldung aussieht (#165).
    """
    return {"show": settings.TEST_ENVIRONMENT}
