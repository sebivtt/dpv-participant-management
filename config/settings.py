"""Einstellungen des DPV Anmeldetools.

Zugangsdaten und alles, was sich je Rechner unterscheidet, kommen aus Umgebungsvariablen
(NFA-10). Lokal stehen sie in der Datei .env, die nie ins Repo kommt. Was jede Einstellung
bedeutet, steht in testumgebung/.env.example, was nur für den eigenen Rechner gilt, in
.env.example; die Absicherungen für den Betrieb auf einem Server listet docs/betrieb.md.
Die Kommentare hier erklären nur, warum das Tool eine Einstellung so verwendet. Fehlt eine
Pflichtangabe, bricht der Start mit einer verständlichen Meldung ab, statt mit einem
unsicheren Ersatzwert weiterzulaufen.
"""

import hashlib
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def required_env(name: str) -> str:
    """Liest eine Pflichtangabe aus der Umgebung; fehlt sie oder ist sie leer, bricht der Start ab."""
    value = os.environ.get(name, "")
    if not value:
        raise ImproperlyConfigured(
            f"Die Umgebungsvariable {name} fehlt. Lokal: .env.example nach .env kopieren (README.md)."
        )
    return value


def own_test_database(database: str, folder: Path) -> str:
    """Name der Test-Datenbank für die Arbeitskopie im Ordner folder (#184).

    Jede Arbeitskopie bekommt ihre eigene, damit zwei Prüfläufe gleichzeitig laufen können.
    Der Name hängt nur am Ordner: Dieselbe Arbeitskopie nutzt immer dieselbe Test-Datenbank
    wieder, es bleibt also höchstens eine je Arbeitskopie übrig (Aufräumen: README.md, „Übrige Test-Datenbanken entfernen“).
    """
    folder_key = hashlib.sha256(str(folder).encode()).hexdigest()[:12]
    return f"test_{database}_{folder_key}"


SECRET_KEY = required_env("DJANGO_SECRET_KEY")

# Testumgebung auf dem Server (#58): Band auf jeder Seite, Bitte an Suchmaschinen, keine
# Fehleranzeige für Entwickler. Nur mit dem ausdrücklichen Wert 1, nie als Standard.
TEST_ENVIRONMENT = os.environ.get("TEST_ENVIRONMENT") == "1"

# Die Fehleranzeige für Entwickler zeigt Formularinhalte und Einstellungen. Sie ist
# deshalb nur an, wenn sie ausdrücklich eingeschaltet wird, nie als Standard. In der
# Testumgebung bleibt sie aus, auch wenn die Umgebungsdatei sie einschalten will: Die
# Testumgebung ist im Internet erreichbar. Auf einem Server bricht der Start mit dem Schalter ganz ab
# (Startprüfung, core/server_checks.py, #325).
DEBUG = os.environ.get("DJANGO_DEBUG") == "1" and not TEST_ENVIRONMENT

# Eigener Rechner (#103): Nur dann legt der Befehl `testdata` Konten an und leert die Datenbank; sonst
# nur in der Testumgebung. Nur mit dem ausdrücklichen Wert 1, nie als Standard, und nie zusammen mit der
# Testumgebung. Die Fehleranzeige für Entwickler (DJANGO_DEBUG) allein genügt nicht: Sie wird auch auf
# einem Server zur Fehlersuche eingeschaltet, und der Befehl löscht alles außer den Konten.
LOCAL_ENVIRONMENT = os.environ.get("LOCAL_ENVIRONMENT") == "1" and not TEST_ENVIRONMENT

# Bausteinkatalog unter /bausteine/ (#176): nur auf dem eigenen Rechner (DJANGO_DEBUG=1) und in
# der Testumgebung. Im Betrieb ist keins von beiden gesetzt; dort gibt es die Seite nicht, auch
# nicht für Admins, weil ihre erfundenen Namen Nutzende verwirren würden.
BUILDING_BLOCKS_VISIBLE = os.environ.get("DJANGO_DEBUG") == "1" or TEST_ENVIRONMENT

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.openid_connect",
    "core",
    "accounts",
    "units",
    "roles",
    "persons",
    "events",
    "circles",
]

MIDDLEWARE = [
    # Ganz außen, damit auch Fehlerseiten und Antworten der übrigen Bausteine die Bitte an
    # Suchmaschinen tragen (#58).
    "core.testumgebung.NoIndexMiddleware",
    # Gleich danach: Die Sicherheitsrichtlinie für Skripte (SECURE_CSP) steht so auf jeder Antwort,
    # auch auf Fehlerseiten und auf Dateien, die WhiteNoise liefert (#278). Der Testserver auf dem
    # eigenen Rechner (runserver, Rauchtests) liefert Dateien an allen Bausteinen vorbei, ohne sie.
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    # Außen, damit sie auch „kein Zugriff“ aus den übrigen Bausteinen sieht (#6).
    "core.errors.ClientErrorLogMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Liefert Gestaltung und Skripte vom eigenen Server (#7, CONTRIBUTING.md, Abschnitt 6),
    # auch ohne Fehleranzeige für Entwickler und vor der Login-Pflicht: Die Login-Seite
    # braucht sie schon, bevor jemand angemeldet ist.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Vor der Login-Pflicht: Wessen Login 12 Stunden her ist, gilt ab hier als nicht angemeldet (#8).
    "accounts.session.SessionMaxAgeMiddleware",
    # Jede Adresse verlangt einen Login, außer sie ist ausdrücklich als öffentlich markiert
    # (CONTRIBUTING.md, Abschnitt 4). Was jemand vergisst zu schützen, ist so trotzdem geschützt.
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    # Jede Anfrage bekommt ihre eigenen Rechte, frisch berechnet, nie aus einer früheren (#90).
    "access.rights.RightsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Der Schlüssel je Aufruf für die Gestaltung von Trix auf Seiten mit Editor (#358, base.html).
                "django.template.context_processors.csp",
                "core.navigation.navigation",
                "core.navigation.support",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Nur PostgreSQL, auch in den Tests: So prüfen die Tests dieselbe Datenbank, die
# später im Betrieb läuft.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": required_env("POSTGRES_DB"),
        "TEST": {"NAME": own_test_database(required_env("POSTGRES_DB"), BASE_DIR)},
        "USER": required_env("POSTGRES_USER"),
        "PASSWORD": required_env("POSTGRES_PASSWORD"),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Hinter HTTPS (#58, #324): Dem Hinweis X-Forwarded-Proto glaubt das Tool nur mit Schalter;
# ohne Programm davor könnte jede Anfrage ihn selbst mitschicken. Das Cookie „war angemeldet“
# folgt der Anfrage selbst. Die Weiterleitung auf HTTPS ist dauerhaft (301), und HSTS gilt nur
# für genau diese Adresse und ohne Vorab-Liste der Browser: Beides ließe sich sonst für andere
# Adressen derselben Domain oder nach einem Umzug kaum zurücknehmen (Klärung von #324).
BEHIND_HTTPS_PROXY = os.environ.get("DJANGO_BEHIND_HTTPS_PROXY") == "1"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if BEHIND_HTTPS_PROXY else None
SESSION_COOKIE_SECURE = BEHIND_HTTPS_PROXY
CSRF_COOKIE_SECURE = BEHIND_HTTPS_PROXY
SECURE_SSL_REDIRECT = BEHIND_HTTPS_PROXY
SECURE_HSTS_SECONDS = 365 * 24 * 60 * 60 if BEHIND_HTTPS_PROXY else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

# Mails gehen bis auf Weiteres nur als Hinweis ins Log, nie an einen Mailserver (#58). Den
# Versand über den DPV-Mailweg bringt P5; in der Testumgebung dann nur an erlaubte
# Testadressen (#60).
# MAILERS statt EMAIL_BACKEND: Diese Einstellung gibt es seit Django 6.1, EMAIL_BACKEND ist veraltet.
MAILERS = {"default": {"BACKEND": "core.mail.LogOnlyEmailBackend"}}

# Oberfläche nur auf Deutsch, Texte aber übersetzbar (NFA-02).
LANGUAGE_CODE = "de"
LANGUAGES = [("de", "Deutsch")]
USE_I18N = True
TIME_ZONE = "Europe/Berlin"
USE_TZ = True

STATIC_URL = "static/"
# WhiteNoise liest die Dateien direkt aus den Ordnern static/ der Apps. Ein eigener Schritt
# zum Einsammeln (collectstatic, braucht STATIC_ROOT) ist so weder lokal noch in der Prüfung
# nötig; für den Betrieb wird das in P6 neu bewertet.
WHITENOISE_USE_FINDERS = True

# Fußbereich jeder Seite (#7). Die Ziele zeigen vorerst auf die Seiten des DPV; ob die
# reichen, klärt Sebastian mit der Datenschutzperson (OP-2, #12).
IMPRESSUM_URL = os.environ.get("IMPRESSUM_URL", "https://dpvonline.de/impressum/")
DATENSCHUTZ_URL = os.environ.get("DATENSCHUTZ_URL", "https://dpvonline.de/datenschutz/")
COPYRIGHT_HOLDER = os.environ.get("COPYRIGHT_HOLDER", "DPV e.V.")
# Ab diesem Jahr zählt der Copyright-Hinweis, z. B. „2026–2027“.
COPYRIGHT_START_YEAR = 2026

# Login nur über den Keycloak des DPV (#5, ORG-02). Das Tool nutzt einen normalen
# Login-Client und schreibt nichts nach Keycloak.
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["allauth.account.auth_backends.AuthenticationBackend"]
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "start"

# Fehlen Adresse des Realms oder Zugang des Login-Clients, meldet die Systemprüfung beim Start
# einen Fehler (accounts/checks.py). Sie sind hier nicht Pflicht, damit sich die übrigen
# Einstellungen auch ohne sie laden lassen.
KEYCLOAK_REALM_URL = os.environ.get("KEYCLOAK_REALM_URL", "").rstrip("/")
KEYCLOAK_CLIENT_ID = os.environ.get("KEYCLOAK_CLIENT_ID", "")
KEYCLOAK_CLIENT_SECRET = os.environ.get("KEYCLOAK_CLIENT_SECRET", "")
# Die interne Adresse (#58) nutzt nur das Tool selbst für seine Anfragen an Keycloak; der
# Browser bekommt weiter KEYCLOAK_REALM_URL.
KEYCLOAK_REALM_URL_INTERN = os.environ.get("KEYCLOAK_REALM_URL_INTERN", "").rstrip("/") or KEYCLOAK_REALM_URL

# Adresssuche (#163): der öffentliche Suchdienst von OpenStreetMap (Nominatim). Nur der Server fragt ihn, nie der
# Browser (#278). Seine Nutzungsregeln verlangen eine Kennung der Anwendung und höchstens eine Anfrage pro Sekunde,
# für alle zusammen (docs/entscheidungen.md, 18.11.2026). Im Betrieb ergänzt die Umgebungsdatei die Kennung um eine
# Kontaktadresse des Teams, das das Tool betreibt (testumgebung/.env.example).
ADDRESS_SEARCH_URL = os.environ.get("ADRESSSUCHE_URL", "https://nominatim.openstreetmap.org/search")
ADDRESS_SEARCH_AGENT = os.environ.get("ADRESSSUCHE_KENNUNG", "") or "DPV-Anmeldetool"
ADDRESS_SEARCH_INTERVAL_SECONDS = 1.0
# Wie lange eine Antwort höchstens dauern darf, bevor die Suche als „nicht erreichbar“ gilt (G2).
ADDRESS_SEARCH_TIMEOUT_SECONDS = 5.0

# Sicherheitsrichtlinie für Skripte (Content-Security-Policy, #278): Hat eine Seite einmal eine
# Lücke, führt der Browser eingeschmuggelten Code trotzdem nicht aus. Alles kommt nur vom eigenen
# Server; eingebetteter Code in den Seiten ist verboten (docs/entscheidungen.md, 14.11.2026).
# Eingebettete Bilder (data:) braucht Bootstrap für seine Symbole. Formulare dürfen außer an den
# eigenen Server nur an den Realm von Keycloak gehen: Login und Registrierung leiten dorthin
# weiter, Abmelden schickt das Formular direkt dorthin (#280); Chrome wendet die Regel auch auf
# die Weiterleitung an. Der Schrägstrich am Ende lässt alle Adressen unterhalb des Realms zu,
# keine anderen auf demselben Server. Überall gleich streng, ohne Beobachtungsmodus.
SECURE_CSP = {
    "default-src": ["'none'"],
    "script-src": ["'self'"],
    "style-src": ["'self'"],
    "font-src": ["'self'"],
    "img-src": ["'self'", "data:"],
    "connect-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'none'"],
    "frame-ancestors": ["'none'"],
    "form-action": ["'self'", f"{KEYCLOAK_REALM_URL}/"] if KEYCLOAK_REALM_URL else ["'self'"],
}

# Seit #358 eine schmale Ausnahme nur auf Seiten mit dem Baustein „Editor“: Trix legt beim Start seine
# eigene Gestaltung in die Seite; dort ist Gestaltung mit einem Schlüssel je Aufruf erlaubt
# (`with_editor()` in core/views.py, docs/entscheidungen.md, Eintrag zu #358). Hier ändert sich nichts.

# Link „Noch kein Konto? Registrieren“ (#5); nur der ausdrückliche Wert 0 blendet ihn aus.
REGISTRATION_LINK_ENABLED = os.environ.get("REGISTRATION_LINK_ENABLED", "1") != "0"
ACCOUNT_HELP_EMAIL = os.environ.get("ACCOUNT_HELP_EMAIL", "anmeldetool@dpvonline.de")

# Nach so vielen Minuten ohne Aktivität endet die Sitzung (#5). Jede Anfrage verlängert sie.
# Unabhängig davon endet sie spätestens so viele Stunden nach dem Login (#8), auch bei
# laufender Aktivität; beim neuen Login merkt Keycloak gesperrte und gelöschte Konten.
SESSION_IDLE_MINUTES = 120
SESSION_MAX_HOURS = 12
SESSION_COOKIE_AGE = SESSION_IDLE_MINUTES * 60
SESSION_SAVE_EVERY_REQUEST = True

# Meldungen nach einer Handlung liegen nur in der Sitzung und enden mit ihr (#448). In der Grundeinstellung
# von Django lägen sie in einem Cookie, das Ablauf und Abmelden überdauert: Die öffentliche Login-Seite zeigte
# dann noch „… wurde gelöscht.“ mit dem Namen einer Person.
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# allauth: nur der Login über Keycloak, keine eigene Anmeldung mit Passwort und keine
# eigene Registrierung. Konten werden nie über die Mail gefunden oder verknüpft; zwei
# Konten mit derselben Mail sind deshalb möglich (Entscheidung zu #5, Umgang damit in #8).
SOCIALACCOUNT_ONLY = True
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_UNIQUE_EMAIL = False
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "accounts.adapter.SocialAccountAdapter"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
# Der Login startet nur mit einem Formular (POST), nie über einen bloßen Link.
SOCIALACCOUNT_LOGIN_ON_GET = False
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_PROVIDERS = {
    "openid_connect": {
        "OAUTH_PKCE_ENABLED": True,
        "APPS": [
            {
                "provider_id": "keycloak",
                "name": "DPV-Konto",
                "client_id": KEYCLOAK_CLIENT_ID,
                "secret": KEYCLOAK_CLIENT_SECRET,
                "settings": {"server_url": KEYCLOAK_REALM_URL_INTERN, "fetch_userinfo": True},
            }
        ],
    }
}

# Fehlerprotokoll ohne Personendaten (DSG-08, #6). Alles geht in die Ausgabe des Servers;
# wo und wie lange es aufbewahrt wird, klärt #11 (P6). Ersetzt Djangos Grundeinstellung
# vollständig, auch deren Fehlerbericht per Mail.
ADMINS = []
MANAGERS = []
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        # Zeigt bei Fehlern nur Art und Stellen im Code, nie den Meldungstext (core/errors.py).
        "safe": {
            "()": "core.errors.SafeFormatter",
            "format": "{asctime} {levelname} {name} {message}",
            "datefmt": "%Y-%m-%d %H:%M:%S %z",
            "style": "{",
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "safe"},
        # Schreibt nichts. Ein Logger ganz ohne Ausgabe, der nichts weitergibt, landet sonst in
        # Pythons Notausgabe, und die schreibt alles ab „Warnung“ doch ins Log (#25).
        "nichts": {"class": "logging.NullHandler"},
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # Djangos eigene Zeilen zu Fehlern, „nicht gefunden“ und „kein Zugriff“ enthalten die
        # echte Adresse. Sie sind abgeschaltet; core.errors schreibt stattdessen eigene Zeilen.
        "django.request": {"handlers": ["nichts"], "propagate": False},
        # Ebenso Djangos Zeilen zu verdächtigen Anfragen und zum Formularschutz (CSRF): Sie
        # enthalten die echte Adresse oder frei gewählten Text, z. B. aus dem Namen des Servers.
        "django.security": {"handlers": ["nichts"], "propagate": False},
        # Der Testserver auf dem eigenen Rechner (runserver) zeigt Adressen mit Parametern.
        # Er läuft nur lokal mit erfundenen Daten; der Webserver im Betrieb kommt mit #11.
        "django.server": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "core": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "accounts": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
