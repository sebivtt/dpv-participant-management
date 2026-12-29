"""Kurze Meldungen, die beim Doppelklick nicht doppelt erscheinen (#391, #448)."""

from django.contrib import messages
from django.http import HttpRequest


def saved_once(request: HttpRequest, text: str, extra_tags: str = "") -> None:
    """Die Erfolgsmeldung nach dem Speichern, nur wenn dieselbe nicht schon auf ihre Anzeige wartet (#391).

    Bei einem Doppelklick sind beide Anfragen „gespeichert“; angezeigt wird die Meldung trotzdem genau einmal.
    Meldungen warten in der Sitzung (`MESSAGE_STORAGE` in config/settings.py), also auch dann, wenn der Browser die
    Antwort auf den ersten Klick verwirft (#448). Nachsehen zählt hier nicht als Anzeigen: Die wartenden Meldungen
    bleiben für die nächste Seite.
    """
    waiting = messages.get_messages(request)
    already = any(entry.message == text for entry in waiting)
    waiting.used = False
    if not already:
        messages.success(request, text, extra_tags=extra_tags)
