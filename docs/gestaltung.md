# Gestaltung des DPV Anmeldetools

Leitlinie für alle Seiten. Abschnitt 1 hält fest, was bei der Klärung von #7 am 21.10.2026 konkret entschieden wurde. Abschnitt 2 ist Sebastians Gestaltungskonzept vom 21.10.2026, unverändert übernommen bis auf die Technik in Nr. 8 (Entscheidung vom 05.11.2026). Der Bausteinkatalog steht unter `/bausteine/` (#176). Dashboard, „Veranstaltung anlegen“ und Teilnehmendenverwaltung kommen in eigenen Issues, wenn sie laut `docs/fahrplan.md` dran sind (#28, #29, #30).

Wer eine Seite baut, nimmt die Bausteine aus dem Bausteinkatalog (unten) und die Farben aus `core/static/core/app.css`. Ob und wann vorher ein Zielbild nötig ist: `CLAUDE.md`, „Zielbild vor Gestaltung“ (Entscheidung in `docs/entscheidungen.md`, Eintrag vom 26.10.2026 zu #162); die Zielbilder liegen unter `docs/zielbilder/`.

## Bausteinkatalog (#176, 27.10.2026)

Protokoll und Szenarien in #176, Entscheidung mit Begründung in `docs/entscheidungen.md`, Eintrag vom 27.10.2026 zu #176. Jeder Baustein steht einmal als Vorlagenstück unter `core/templates/core/`, sein Aussehen in `core/static/core/app.css`. Der Katalog unter `/bausteine/` (`core/templates/core/bausteine.html`) zeigt jeden über dasselbe Vorlagenstück wie die echten Seiten, mit erfundenen Daten, je Baustein mit einem Satz zum Zweck, dem Issue, das ihn entschieden hat, und den Seiten, die ihn nutzen. Es gibt ihn nur für Angemeldete auf dem eigenen Rechner und in der Testumgebung; im Betrieb zeigt die Adresse allen „Diese Seite gibt es nicht.“

- **Regel: einbinden, nicht kopieren.** Eine Seite bindet den Baustein ein, statt sein Aussehen nachzubauen. Eingabefelder kommen immer aus einem Baustein (Textfeld, Datumsfeld, Feld zum Antippen, Auswahl im Dialog). Zwei Tests in `tests/test_bausteinkatalog.py` werden rot, wenn eine Seite ein eigenes Eingabefeld hat oder ein Vorlagenstück einbindet, das nicht im Katalog steht.
- **Nur Entschiedenes:** ein Baustein, den Sebastian an einem Zielbild (#162) oder in einer Klärung mit `grill-me` ausdrücklich freigegeben hat und den das Issue dazu nennt. Er kommt in den Katalog, sobald Sebastian ihn entschieden hat, spätestens mit seiner ersten Seite. Bis eine Seite ihn einbindet, trägt er den Vermerk „noch auf keiner Seite“.
- **Passt ein vorhandener Baustein nicht genau,** wird er erweitert oder es entsteht ein neuer; das entscheidet Sebastian, nie eine stille Kopie (für die KI: `CLAUDE.md`, „Ablauf je Aufgabe“).
- **Prüfung:** Im Katalog läuft die Prüfung auf Barrierefreiheit am PC und am Handy, am Handy auch mit offenem Menü. Mit der Tastatur geprüft wird ein Baustein auf seiner ersten echten Seite.
- **Überholt:** Die Vorschauen aus #7 (Dashboard, Veranstaltungszeilen, Statuskennzeichen, Schritte von „Veranstaltung anlegen“, Teilnehmendentabelle, Beispiel-Navigation) sind entfallen. Ihre Regeln stehen in Abschnitt 1 als Text und kommen über die Zielbilder von #28, #29 und #30 wieder.
- **Alter Name:** Wo ein Issue „Musterseite“ oder `/muster/` sagt, ist seit #176 der Bausteinkatalog gemeint.

## 1. Festgelegt bei der Klärung von #7

Protokolle in #7. Entscheidungen mit Begründung in `docs/entscheidungen.md`, Eintrag vom 21.10.2026.

- **Grundlage:** Bootstrap 5.3, ohne Build-Schritt, alle Dateien vom eigenen Server. Schrift: die Systemschrift des Geräts.
- **Farben:** DPV-Blau `#1a4b7e` trägt die Gestaltung, dazu Weiß und kühle Grautöne. Eine Akzentfarbe, Sonnengelb `#f0ad2c`, sparsam: aktiver Navigationspunkt, aktueller Schritt (das Plus von „Veranstaltung erstellen“ ist seit #379 weiß wie jeder Knopf im Kopf einer Fläche, E1 aus #356); als Fläche nur für das gestreifte Band der Testumgebung, nie für Meldungen (#165). Sonnengelb trägt nie Text auf Weiß. Statusfarben sind gedeckt und stehen immer mit Wort und Symbol. Alle Farben stehen an einer Stelle; nur heller Modus, ein dunkler ist vorbereitet (#15).
- **Formen:** abgerundete Ecken, Flächen statt Rahmen, kaum Schatten, lieber Luft als Fülle. Einzige Ausnahme mit deutlichem Schatten ist die kurze Meldung (#186), damit man sie ohne Farbe als schwebend erkennt.
- **Aufbau am PC:** feste Seitenleiste links, keine Kopfzeile über dem Inhalt. Oben Lilie und „DPV Anmeldetool“, darunter die Navigation, unten Profilkreis mit Vornamen und „Abmelden“ mit Symbol und Wort. Der Profilkreis führt am PC und am Handy zu „Mein Profil“ und ist dort hervorgehoben wie der aktive Navigationspunkt, mit zarter Fläche und gelbem Ring; einen eigenen Punkt in der Navigation hat „Mein Profil“ nicht (#13). Rechts der Seitenleiste stehen Band „Testumgebung“, Inhalt und Fußbereich als ein Block mit fester Höchstbreite (`.a-main` in `core/static/core/app.css`); ist die Fläche breiter, steht der Block in ihrer Mitte, links und rechts gleich viel Platz bis zum Fensterrand; eine Scrollleiste liegt im Platz rechts, damit der Block nicht verrutscht, wenn sie kommt oder geht. Füllt er die Fläche, beginnt er mit dem gewohnten Rand an der Seitenleiste (#332; so ist „beginnt direkt rechts neben der Seitenleiste“ in Abschnitt 2, Nr. 2 zu lesen).
- **Aufbau am Handy:** schmale Leiste oben mit „Menü“, Lilie mit Namen und Profilkreis. „Menü“ öffnet die Navigation von links; „Abmelden“ steht darin mit Symbol und Wort. Solange das Menü offen ist, rollt die Seite dahinter nicht mit (#210). Ohne Skript springt „Menü“ ans Seitenende; dort stehen Navigation, Profilkreis und „Abmelden“ als schlichte Liste (#281, Grundsatz „ohne Skript bedienbar“ in `docs/entscheidungen.md`, Eintrag vom 10.11.2026). Die Leiste wechselt unter 992 Pixel Breite.
- **Navigation:** Auf echten Seiten steht nur, was es gibt, und nur für Personen, die es nutzen dürfen (`core/navigation.py`). Keine leeren Platzhalter. Ausblenden ersetzt nie die Rechteprüfung auf dem Server.
- **Fußbereich:** eine flache Zeile am Ende des Inhalts, links „Impressum“ und „Datenschutz“, rechts „© DPV e.V. · Anmeldetool 2026“; die Jahreszahl zählt weiter. Auf Seiten mit Seitenleiste steht er bei kurzem Inhalt am unteren Rand des Fensters; bei langem Inhalt folgt er dem Inhalt, klebt nicht am Fenster und überdeckt nichts (#206). Ausnahme: Auf der Login- und der Fehlerseite steht er mittig direkt unter der Karte.
- **Login- und Fehlerseite:** ruhig und mittig, ohne Seitenleiste.
- **Dashboard (#28):** oben die Begrüßung, darunter einige Statusmeldungen, darunter am PC zwei Drittel „Kommende Veranstaltungen“ und ein Drittel „Schnellaktionen“; am Handy untereinander, Schnellaktionen zuerst.
- **Veranstaltungen in Übersichten:** breite, flache Zeilen (seit #379 der Baustein „Veranstaltung in einer Liste“, Abschnitt unten). Links ein Bild (Ausschnitt aus dem Banner oder eigenes Logo, #31), ohne Bild nichts (N1 aus #356: die Lilie kommt erst zusammen mit Bildern, #31); in der Mitte Name, Zeitraum, Ort, Organisation; rechts Zustand und Anmeldezahl. Mit Obergrenze „23 von 40 angemeldet“ mit Balken, voll zusätzlich „ausgebucht“; ohne Obergrenze nur „23 angemeldet“. Entwürfe gestrichelt umrandet und mit dem Wort „Entwurf“.
- **Zustände** (#356 N2): „Entwurf“, „Angekündigt“, „Anmeldung offen“, „Geschlossen“, „Läuft“, „Beendet“, je als Marke mit Wort und Symbol, die nächste Frist klein darunter. Gebaut sind alle sechs, „Anmeldung offen“, „Geschlossen“ und die Frist seit #360 (Abschnitte „Zustand und Veröffentlichen“ und „Fristen der Anmeldung“ unten).
- **Menüs:** öffnen am PC beim Darüberfahren und zusätzlich per Klick, Antippen und Tastatur; sie schließen mit kurzer Verzögerung.
- **Sprache:** neutrale Wörter („Teilnehmende“, „Leitung“, „Person“), sonst beide Formen oder umformulieren; kein Sternchen, kein Doppelpunkt. Die Texte duzen.
- **Umbruch langer Wörter** (#327, 30.11.2026): eine Regel für das ganze Tool, auf Seiten und in Dialogen, für Texte, Überschriften und Namen. Am Zeilenende trennt der Browser mit Trennstrich, wo er das Wort trennen kann, auch normale Wörter und Namen. Kennt er ein Wort nicht, bricht es notfalls mitten im Wort ohne Strich um; nichts ragt über den Rand. Felder zum Schreiben, der Editor und mehrzeilige Textfelder, trennen nicht und brechen nur um. Die Regel steht an einer Stelle (`core/static/core/app.css`, ganz oben); eine neue Seite oder ein neuer Baustein braucht nichts Eigenes. Ein Bereich, der absichtlich innen rollt (etwa die Gliederung), trägt `data-rollt-innen`; nur er ist von der Prüfung auf überstehenden Text in den Rauchtests ausgenommen.
- **Browser:** die gängigen der letzten rund zwei Jahre: Safari auf iPhone und Mac, Chrome und Samsung Internet auf Android, Chrome, Firefox und Edge am PC.

### Meldungen (Klärung von #165, 26.10.2026)

Protokoll und Zielbild in #165, Zielbild als `docs/zielbilder/meldungen.html`. Entscheidungen mit Begründung in `docs/entscheidungen.md`, Eintrag vom 26.10.2026 zu #165. Jede Meldung im Tool gehört zu genau einer von vier Arten und nutzt deren Baustein (`{% meldung %}` in `core/templatetags/layout.py`, im Bausteinkatalog unter „Meldungen“):

| Art | Wann | Aussehen |
|---|---|---|
| Informationsmeldung | neutraler Hinweis, nichts zu tun | zart blaue Fläche, dunkle Schrift, Symbol „i“; ein passenderes Symbol darf stehen (z. B. Schloss) |
| Warnmeldung | etwas fehlt, die Person muss selbst etwas tun | helles Gelb, Schrift und Symbol in Braun, Warndreieck |
| Fehlermeldung | etwas hat nicht geklappt; nur neu versuchen oder warten | gedecktes Rot, Kreuz |
| Erfolgsmeldung | etwas hat geklappt | gedecktes Grün, Haken |

- **Fehler am Feld** ist keine Meldung dieser Arten: rote Schrift direkt unter dem Feld, mit dem Feld verknüpft (Bausteinkatalog, „Textfeld“).
- **Eine Farbfamilie:** Meldungen und Statuskennzeichen teilen sich die Farben: Warnung wie „Warteliste“, Fehler wie „abgemeldet“, Erfolg wie „angemeldet“. Unterschieden wird über die Form, kleine Pille gegen Fläche mit Satz.
- **Aufbau:** das Symbol in einem hellen Kästchen links, daneben der Text; ein fetter erster Satz steht als eigene Zeile über dem Rest. Mehrere Meldungen stehen getrennt untereinander, am Handy bricht der Text um und das Symbol bleibt links.
- **Ohne Farbe erkennbar:** Jede Art hat ihr eigenes Symbol, und Vorleseprogramme hören vorweg ihr Wort („Information:“, „Warnung:“, „Fehler:“, „Erfolg:“), das unsichtbar bleibt.
- **Ansagen:** Meldungen nach einer Handlung (Login-Seite) sagen Vorleseprogramme sofort an; fest auf einer Seite stehende nicht.
- **Band der Testumgebung** ist keine Meldung: Sonnengelb mit schrägen Streifen wie ein Absperrband und eigenem Laborsymbol.

### Kurze Meldungen und Fehlermeldungen an der Stelle der Handlung (#186, 27.10.2026)

Protokoll, Szenarien und Zielbild in #186, Zielbild als `docs/zielbilder/kurze-meldungen.html`. Entscheidung mit Begründung in `docs/entscheidungen.md`, Eintrag vom 27.10.2026 zu #186. Die kurze Meldung ist ein eigener Baustein (`{% kurzmeldung %}` in `core/templatetags/layout.py`, im Bausteinkatalog unter „Kurze Meldung“); Art, Farbe, Symbol und Aufbau bleiben die der Meldungen oben.

| Form | Wann | Wo und wie |
|---|---|---|
| Kurze Meldung | Erfolg oder Information, die eine eigene Handlung bestätigt (z. B. „Dein Fahrtenname ist gespeichert.“) | unten mittig über dem Inhalt, mit deutlichem Schatten und ×; verschwindet nach rund 6 Sekunden |
| Feste Meldung | ein dauerhafter Zustand (z. B. „Du bist noch keiner Organisation zugeordnet.“); jede Warnung | fest auf der Seite |
| Fehlermeldung nach einer Handlung | etwas hat technisch nicht geklappt | fest, direkt an der Stelle der Handlung: unter dem Feld, auf späteren Seiten unter der betroffenen Zeile |
| Fehler am Feld | die Eingabe ist falsch | rote Schrift direkt unter dem Feld (unverändert, „Textfelder“ unten) |

- **Kurz nur nach einer eigenen Handlung:** Fehler und Warnungen werden nie kurz; bei ihnen muss man etwas tun, und verschwänden sie, übersähe man sie. Die Login-Seite bekommt keine kurzen Meldungen; ihre Meldungen bleiben fest direkt über dem Knopf.
- **Dauer und Bedienung:** rund 6 Sekunden, mit × zum Schließen. Solange die Maus darüber oder der Fokus darin ist, bleiben alle stehen und zählen danach neu. Schließt man sie mit der Tastatur, geht der Fokus dorthin zurück, wo er war, als sie erschien. Kein Zeitbalken.
- **Lage:** am PC unten mittig im Inhaltsbereich, die Seitenleiste bleibt frei, höchstens 560 Pixel breit; am Handy unten über fast die ganze Breite mit etwas Rand. Langer Text bricht um.
- **Mehrere:** stapeln sich, die neueste unten, höchstens drei; bei einer vierten verschwindet die älteste sofort.
- **Vorleseprogramme** sagen sie an („Erfolg:“ bzw. „Information:“ vorweg), ohne dass der Cursor sich bewegt.
- **Bewegung:** sanftes Ein- und Ausblenden; ist im Gerät „Bewegung reduzieren“ eingestellt, ohne Bewegung.
- **Ohne Skript** steht sie fest oben auf der Seite wie eine feste Meldung, bis zum nächsten Seitenwechsel.
- **Fehlermeldung an der Stelle der Handlung:** Der Bildschirm zeigt die Stelle, der Cursor steht im Feld, und Vorleseprogramme sagen sie an. Sie verschwindet erst beim erneuten Versuch oder beim Seitenwechsel. So übersieht man sie auch auf einer langen Seite nicht und wird nicht nach oben geholt.

### Seite „Organisation“ (#189, 28.10.2026)

Zielbild als `docs/zielbilder/organisation.html`, Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 28.10.2026 zu #189. Neue Bausteine im Bausteinkatalog: Gliederung, Marke, Leitung in einer Liste, Kopf einer Organisationsseite; die Rollenkachel kann seitdem anklickbar und „ohne Zugriff“ sein.

- **Aufbau am PC:** links die Gliederung, rechts die Seite der Organisation. Die Gliederung ist so hoch wie der Bildschirm abzüglich des Rands (mindestens 360 Pixel), auf jeder Seite gleich, bleibt beim Rollen stehen und rollt innen.
- **Am Handy** zuerst nur die Gliederung; die Seite einer Organisation steht allein, mit „‹ Gliederung“ zurück.
- **Marken** sind kleine runde Pillen mit Wort: „Du springst ein“ (gelblich), „nur lesen“ (grau, mit Schloss), „gesperrt“ (rot). Die eigene Rolle bekommt keine Marke.
- **Leitungen** in zwei Zeilen: oben Fahrtenname, Name und „das bist du“, darunter links die Rolle als Rollenmarke, rechts die Mail.

### Leitung benennen: Dialog, Suchfeld und Trefferliste (#190, 28.10.2026)

Zielbild wie bei der Seite „Organisation“ (`docs/zielbilder/organisation.html`), Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 28.10.2026 zu #190. Neue Bausteine im Bausteinkatalog: Dialog und Trefferliste; das Textfeld kann ein Suchfeld sein, die Überschrift einer Fläche einen Knopf rechts haben.

- **Dialog:** ein Fenster über der Seite mit Titel, Zeile darunter, × oben rechts und „Abbrechen“ unten; Escape und Tippen daneben schließen ihn. Er hat eine eigene Adresse und kommt offen vom Server, deshalb geht er auch ohne Skript. Er steht senkrecht mittig im Fenster, gleich wo er im Inhalt der Seite steht; solange er offen ist, rollt die Seite dahinter nicht mit, auch ohne Skript. Ist er länger als das Fenster, bleibt oben und unten ein schmaler Rand, und nur er rollt (#210).
- **Suchfeld:** das Textfeld mit dem Knopf „Suchen“ rechts daneben und einem Satz darunter; Enter sucht ebenso. Seit #387 gibt es dazu die Spielart „Filter“ (Abschnitt „Teilnahmekreis“).
- **Trefferliste:** Kreis, Fahrtenname und Name, darunter die Organisation, rechts „Benennen“. Bei sich selbst steht statt des Knopfs ein Satz, bei jemandem, der woanders Mitglied ist, eine Warnung.
- **Knopf in der Überschrift einer Fläche:** rechts mit Plus, etwa „Gruppenleitung benennen“; am Handy seit #298 nur das Plus in der Zeile der Überschrift (Abschnitt „Person aufnehmen“).
- **Nach dem Benennen** eine kurze Meldung (#186), Ablehnungen fest im Dialog an der Stelle der Handlung.

### Leitung entfernen und Rolle abgeben (#191, 28.10.2026)

Zielbild wie oben, Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 28.10.2026 zu #191. Ein neuer Baustein, zwei erweitert:

- **Knopf „Entfernen“** (neu): zarte rote Fläche mit roter Schrift, die Farben der Fehlermeldung, für Handlungen, die etwas wegnehmen; „Austragen“ in #65 bindet ihn ein. Er führt immer erst zur Bestätigung. Das weicht vom Zielbild zu #93 ab, das nur rote Schrift zeigt (Sebastian, 28.10.2026, aus der Klärung von #65).
- **Leitung in einer Liste:** rechts ein kleiner Knopf, nur wo man Leitungen entfernen darf: der Knopf „Entfernen“, beim eigenen Eintrag „Rolle abgeben“ neutral. Auf der Leseseite nie.
- **Dialog zum Bestätigen:** Titel ist die Frage, darunter die Folgen; unten neben „Abbrechen“ ein roter Knopf mit der Handlung („Entfernen“, „Rolle abgeben“). Rot nur für Handlungen, die etwas wegnehmen.
- **Danach** eine kurze Meldung (#186), wie nach dem Benennen.

### Personen und „Person aufnehmen“ (#285, 10.11.2026)

Zielbild als `docs/zielbilder/personen.html` (aus #65), Abweichungen in `docs/zielbilder/README.md`. Kein neuer Baustein, drei erweitert:

- **Person in einer Liste** (vorher „Leitung in einer Liste“): eine Person hat keine, eine oder mehrere Leitungsrollen als Rollenmarken; rechts ist Platz für mehrere Knöpfe („Austragen“ seit #286, „Verschieben“ seit #287). Leitungen sehen aus wie vorher (Entscheidung „A: Baustein erweitern“ vom 01.11.2026 in #65).
- **Überschrift einer Fläche:** hinter dem Titel darf klein und grau eine Zahl stehen, etwa „4 Personen“.
- **Trefferliste:** im Dialog „Person aufnehmen“ ohne Organisation darunter, mit dem Knopf „Aufnehmen“.
- **Danach** eine kurze Meldung (#186), wie nach dem Benennen.

### Austragen und Austreten (#286, 10.11.2026)

Kein eigenes Zielbild; Orientierung sind `docs/zielbilder/personen.html` (Dialog „Austragen“) und `docs/zielbilder/mein-profil.html` (Austreten, Abweichung 2 in `docs/zielbilder/README.md`). Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 10.11.2026 zu #286. Ein neuer Baustein, zwei erweitert:

- **Auswahl im Dialog** (neu): Optionsfelder untereinander, die erste gewählt, die gewählte fett und blau; darunter auf grauer Fläche die Vorschau der gewählten Möglichkeit, der erste Satz fett. Die Vorschau wechselt mit der Wahl, auch ohne Skript; ohne `:has()` im Browser stehen alle Vorschauen untereinander.
- **Dialog:** Der rote Knopf schickt die Wahl mit („Austragen“, „Austreten“).
- **Knopf „Entfernen“:** auch für „Austragen“ in der Liste „Personen“, dort auch beim eigenen Eintrag, und für „Austreten“ in der Fläche der Mitgliedschaft auf „Mein Profil“.
- **Danach** eine kurze Meldung (#186): „… ist aus … ausgetragen.“, „Du bist aus … ausgetreten.“

### Verschieben (#287, 10.11.2026)

Kein eigenes Zielbild; Orientierung ist `docs/zielbilder/personen.html` (Dialog „Verschieben“, #65 N4 und N5), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 10.11.2026 zu #287. Ein neuer Baustein, drei erweitert:

- **Knopf „Verschieben“** (neu): klein, zarte blaue Fläche, blaue Schrift, die Farben der Informationsmeldung; in der Liste „Personen“ vor „Austragen“.
- **Person in einer Liste:** rechts „Verschieben“ und „Austragen“ nebeneinander, wo die Person beides darf.
- **Dialog:** Wo nichts weggenommen wird, ist der Knopf zum Bestätigen dunkelblau statt rot.
- **Auswahl im Dialog:** Die Vorschau ist freiwillig; beim Verschieben fehlt sie. Nach einer Ablehnung bleibt die abgelehnte Möglichkeit gewählt.
- **Danach** eine kurze Meldung (#186): „… gehört jetzt zu ….“ Passt eine Leitungsrolle nicht zum Ziel, steht die Fehlermeldung fest im Dialog unter der Wahl.

### Organisationen anlegen und bearbeiten (#95, 11.11.2026)

Kein Zielbild (Frage 14 in #95); Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 11.11.2026 zu #95, Nr. 4. Zwei Bausteine neu, zwei erweitert:

- **Bearbeiten-Symbol** (neu; Sebastian bei der Vorschau, 11.11.2026): ein Stift oben rechts in einer Fläche, wo ein Dialog sein × hat. Er öffnet den Dialog „… bearbeiten“ mit allen Einstellungen dieser Sache, nie gleich eine Handlung. Bearbeitbare Werte einer Sache bekommen so einen festen Ort, statt dass überall eigene Knöpfe stehen.
- **Kopf einer Organisationsseite** (erweitert): oben rechts der Stift, nur wo man die Organisation umbenennen darf; auf der Leseseite keiner.
- **Schalter** (neu, nach dem Zielbild „Mein Profil“, Zeile „Profil freigeben“): fetter Titel und ein Satz links, rechts der runde Schalter, eingeschaltet blau; gesperrt grau, wenn sich etwas nicht zurücknehmen lässt, wie „Hat Ringe“. Gespeichert wird erst mit dem Knopf des Dialogs.
- **Auswahl im Dialog** (erweitert): Die Überschrift darf sichtbar sein wie die Beschriftung eines Textfelds, etwa „Ring“ unter dem Feld „Name“.
- **„… anlegen“** steht als Knopf mit Plus in der Überschrift von „Organisationen darunter“ und heißt nach der Art („Gruppe anlegen“, „Stamm anlegen“, „Ring anlegen“); der Dialog hat das Textfeld „Name“ (Pflicht, Zahl der Zeichen bis 100).
- **„… bearbeiten“:** Textfeld „Name“; beim Stamm für die Bundesleitung „Ring“ als „Auswahl im Dialog“ ohne Vorschau, bei einem Stamm ohne Ring zuerst „ohne Ring (bisher)“; beim Bund für die Bundesleitung der Schalter „Hat Ringe“. Wird er eingeschaltet, kommt vor dem Speichern die Rückfrage „Ringe für … einführen?“. Der Knopf zum Bestätigen ist überall dunkelblau. Ein doppelter oder leerer Name steht als Fehler am Feld, eine Ablehnung beim Ringwechsel fest im Dialog unter der Wahl.
- **Danach** je Änderung eine kurze Meldung (#186), etwa „Sippe Kraniche ist angelegt.“

### Verwaltete Personen (#117, 11.11.2026)

Zielbild als `docs/zielbilder/verwaltete-personen.html`, Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 11.11.2026 zu #117. Ein Baustein neu, fünf erweitert:

- **Datumsfeld** (neu, N3): das Datumsfeld des Browsers, mit Beschriftung und Fehler am Feld wie das Textfeld, ohne Zahl der Zeichen. Der Browser zeigt das Datum in seiner Schreibweise, am PC mit kleinem Kalender, am Handy mit Drehrädern; Tage nach „heute“ lässt er beim Geburtsdatum nicht wählen. Der Kalender aus `docs/zielbilder/mein-profil.html` entfällt hier. Datum und Uhrzeit stehen in jedem Browser senkrecht mittig wie der Text im Textfeld (#409; in Safari stellt das eine eigene Regel in `core/static/core/app.css` sicher).
- **Überschrift einer Fläche:** links neben dem Knopf darf ein zweiter stehen, zart blau wie „Verschieben“, etwa „Verwaltete Person anlegen“ neben „Person mit Konto aufnehmen“ (N6); am Handy untereinander. Seit #298 entfallen (Abschnitt „Person aufnehmen“ unten).
- **Person in einer Liste:** Eine verwaltete Person hat einen grauen Kreis, in der zweiten Zeile die Marke „verwaltet“ statt der Mail und rechts „Bearbeiten“. Mail und Geburtsdatum stehen nicht in der Liste.
- **Marke:** neu „verwaltet“, grau wie „nur lesen“, ohne Schloss.
- **Knopf „Verschieben“:** auch für „Bearbeiten“ bei einer verwalteten Person, ohne Symbol.
- **Dialog:** Nach dem Dialog bekommt der Knopf, der ihn geöffnet hat, wieder den Fokus; dafür trägt der Knopf eine Kennung, und der Dialog führt zur Seite mit dieser Kennung in der Adresse zurück. Bisher nur bei verwalteten Personen. Dort und seit #296 auch in den Dialogen „… anlegen“ und „… bearbeiten“ einer Organisation prüft der Browser die Felder nicht selbst (`novalidate`), damit die Meldungen des Tools am Feld erscheinen statt der Blase des Browsers.
- **„Verwaltete Person anlegen“ und „… bearbeiten“:** derselbe Dialog mit Vorname und Nachname nebeneinander (schmal untereinander), Geburtsdatum und Fahrtenname; darunter „in … · ohne Konto, verwaltet“; der Knopf „Anlegen“ oder „Speichern“ ist dunkelblau, einen Knopf zum Löschen gibt es nicht (N5; seit #118 im Dialog „Bearbeiten“ für wer löschen darf, Abschnitt unten). Bei leerer Liste steht „Dieser Organisation sind noch keine Personen zugeordnet.“, für wer dort anlegen darf mit einem zweiten Satz (seit #298 dessen Wortlaut, Abschnitt „Person aufnehmen“ unten).
- **Danach** eine kurze Meldung (#186): „Kiwi (Lena Probe) gehört jetzt zu Sippe Falken.“, „Die Angaben zu Kiwi (Lena Probe) sind gespeichert.“ Hat inzwischen jemand anderes andere Angaben gespeichert, steht die Fehlermeldung oben im Dialog, und er zeigt den neuen Stand; mit genau den gespeicherten Angaben, etwa beim Doppelklick, kommt die kurze Meldung (#391).

### Verwaltete Personen verschieben, austragen und löschen (#118, 12.11.2026)

Kein eigenes Zielbild; Vorlage für das Löschen ist das Zielbild zu #117, Fassung 1 (N5), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 12.11.2026 zu #118. Kein neuer Baustein, zwei erweitert:

- **Dialog** (Sebastian, 12.11.2026: „Dialog erweitern“): Links unten kann ein zart roter Knopf aus dem Baustein „Knopf „Entfernen““ stehen, etwa „Verwaltete Person löschen“ im Dialog „Bearbeiten“, nur für wer löschen darf. „Abbrechen“ kann anders heißen und woandershin führen, etwa „Nicht löschen“ zurück in den Dialog „Bearbeiten“. Am Handy rutschen die Knöpfe bei Platzmangel in eine zweite Zeile.
- **Person in einer Liste:** Bei einer verwalteten Person stehen nach „Bearbeiten“ „Verschieben“ und „Austragen“ wie bei Personen mit Konto, nur wo die Person das darf.
- **Rückfrage vor dem Löschen:** Titel „… endgültig löschen?“, darunter „Das lässt sich nicht rückgängig machen.“, unten „Nicht löschen“ und der rote Knopf „Endgültig löschen“. Danach die kurze Meldung (#186) „… wurde gelöscht.“; nach dem Verschieben und Austragen dieselben Sätze wie bei Personen mit Konto.

### Einwilligung beim Anlegen (#98, 12.11.2026)

Zielbild ist der Regler aus `docs/zielbilder/mein-profil.html` („Profil freigeben“), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 12.11.2026 zu #98. Kein neuer Baustein, einer erweitert:

- **Schalter** (Sebastian, 12.11.2026: „Schalter erweitern“): Er kann ohne Satz unter dem Titel stehen, wie ein Ankreuzfeld angesagt werden, wenn er erst mit dem Knopf des Dialogs wirkt, und den Fehler am Feld rot unter der Zeile zeigen, mit ihm verbunden. Aus einem Formular eingebunden mit `{% schalter form.feld %}` (`core/templatetags/layout.py`). „Hat Ringe“ bleibt, wie er ist.
- **„Verwaltete Person anlegen“:** unter den vier Feldern der Schalter mit dem Satz aus DSG-02, ohne Hilfesatz und ohne „i“, beim Öffnen immer auf „aus“. Ohne ihn steht nach „Anlegen“ „Bitte bestätige die Einwilligung. Ohne sie wird die Person nicht gespeichert.“ darunter, und die Eingaben bleiben stehen. Beim Bearbeiten gibt es ihn nicht.

### Support-Zugang der Admins (#92, 12.11.2026)

Zielbild als `docs/zielbilder/support-zugang.html`, Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 12.11.2026 zu #92. Ein Baustein neu, drei erweitert:

- **Balken Support-Zugang** (neu, N1): auf jeder Seite, solange ein Admin im Support-Zugang ist; dunkelblau mit weißer Schrift, Schild-Symbol, „Support-Zugang für Stamm Walhall aktiv bis 14:35“ und rechts der weiße Knopf „beenden“. Am PC bleibt er beim Scrollen oben im Inhalt stehen, am Handy steht er oben auf der Seite und bricht um. Er läuft nicht über die ganze Breite (kein Banner) und ist weder Sonnengelb noch eine der vier Meldungsarten.
- **Zart blauer Knopf** (bisher „Knopf ‚Verschieben‘“, erweitert, N4a): Beschriftung und Symbol sind wählbar, und er kann so groß sein wie die übrigen Knöpfe; „Verschieben“ und „Bearbeiten“ sehen aus wie bisher.
- **Kopf einer Organisationsseite** (erweitert, N4b): oben rechts neben dem Titel ein Knopf, am Handy unter dem Namen; für Admins „Support-Zugang starten“ mit Schild, nicht, solange ein laufender Zugang die Organisation umfasst. Ohne Zugang steht für Admins nur dieser Kopf auf der Seite.
- **Auswahl im Dialog** (erweitert, Frage 4): Es darf keine Möglichkeit vorgewählt sein, etwa beim Anlass eines Support-Zugangs.
- **Gliederung** (wie im Zielbild): Admins sehen alle Bünde; neben der Überschrift steht dann „alle Bünde“ statt der Namen.
- **„Support-Zugang für … starten“:** Dialog mit dem Satz zu Dauer und Protokoll, darunter sichtbar „Anlass“ mit vier Möglichkeiten ohne Vorwahl, unten „Abbrechen“ und der dunkelblaue Knopf „Support-Zugang starten“. Ohne Wahl steht „Bitte wähle einen Anlass.“ als Fehlermeldung im Dialog unter der Wahl. Danach eine kurze Meldung (#186).
- **Nach Ablauf** (N2): fest oben auf der nächsten Seite die Informationsmeldung „Dein Support-Zugang für … ist nach 60 Minuten abgelaufen.“; war ein Formular abgeschickt, eine Warnmeldung mit diesem Satz fett und darunter „Was du gerade abgeschickt hast, ist nicht gespeichert.“

### Veranstaltungen, Probe (#100, 13.11.2026)

Seit #379 gestaltet (Abschnitt „Veranstaltungen: Liste und Leitungsseite“ unten); was hier zur Liste und zur Seite einer Veranstaltung steht, gilt nur noch, wo jener Abschnitt nichts Neues sagt.

Kein Zielbild (Probe, Entscheidung F1 aus #106). Nur schlichte Platzhalter, bis #28 und #29 die Seiten gestalten (Sebastian bei der Vorschau, 13.11.2026; `docs/entscheidungen.md`, Eintrag vom 13.11.2026 zu #100). Kein Baustein neu oder erweitert:

- **„Veranstaltungen“** in der Seitenleiste mit dem Symbol Kalender: mit Zuordnung immer, ohne nur, solange man eine Veranstaltung leitet. Die Liste ist eine einfache Aufzählung (Name als Link, Zeitraum), nach Beginn; ohne eigene steht „Du leitest noch keine Veranstaltung.“ Den Knopf „Veranstaltung erstellen“ in der Überschrift der Fläche gibt es nur mit Zuordnung.
- **„Veranstaltung erstellen“ und „… bearbeiten“:** Dialog mit Textfeld „Name“ und den Datumsfeldern „Beginn“ und „Ende“, Knopf „Anlegen“ oder „Speichern“; danach eine kurze Meldung (#186).
- **Seite einer Veranstaltung:** Name als Überschrift, darunter der Zeitraum und der zart blaue Knopf „Bearbeiten“. Einen Knopf zum Löschen gibt es nicht.

### Anmeldungen, Probe (#101, 15.11.2026)

Kein Zielbild (Probe, Entscheidung F1 aus #106). Schlichte Platzhalter wie bei den Veranstaltungen, bis #29 die Seiten gestaltet (`docs/entscheidungen.md`, Eintrag vom 15.11.2026 zu #101). Kein Baustein neu oder erweitert:

- **Abschnitt „Anmeldungen“** auf der Seite einer Veranstaltung, nur für ihre Leitung, mit dem Symbol Personen: je Anmeldung die Ansprechperson als Link zur Anmeldung und dahinter die Namen der angemeldeten Personen (mit Fahrtenname wie überall), die älteste zuerst. Ohne Anmeldungen steht „Zu dieser Veranstaltung gibt es noch keine Anmeldungen.“
- **Seite einer Anmeldung:** Überschrift „Anmeldung“, darunter eine Fläche mit dem Namen der Veranstaltung (nur für die Leitung ein Link), dem Zeitraum und „Ansprechperson: …“, darunter die Fläche „Angemeldete Personen“ mit Namen und Geburtsdatum (bei Personen mit Konto ohne). Knöpfe zum Anlegen, Ändern oder Löschen gibt es nicht.

### Dialog: Seite bleibt an ihrer Stelle (#220, 14.11.2026)

Kein Zielbild (Nachbesserung eines bestehenden Bausteins). Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 14.11.2026 zu #220. Ein Baustein erweitert:

- **Dialog:** Öffnen, Schließen und Speichern laden die Seite neu, weil jeder Dialog eine eigene Adresse hat. Mit Skript steht die Seite dahinter danach an derselben Stelle wie vor dem Öffnen, auch nach „Suchen“ und einer Ablehnung im Dialog; ist sie kürzer geworden, so nah wie möglich daran. Führt die Handlung auf eine andere Seite, beginnt diese oben, ebenso eine Seite, die man später neu öffnet. Das gilt für jeden Dialog mit eigener Adresse, ohne dass er etwas eigenes braucht. Ohne Skript springt die Seite zum Abschnitt mit dem Knopf, der den Dialog geöffnet hat („#abschnitt-…“ in der Adresse); steht der Knopf ganz oben auf der Seite, bleibt sie oben. Bei verwalteten Personen führt der Dialog wie bisher zum Knopf selbst (#117); mit Skript bekommt er den Fokus, ohne dass die Seite zu ihm springt.
- **„Verbandsleitung benennen“:** Die Zeile unter dem Titel heißt „für den DPV“.

### Auswahl: der ganze Kasten wählt (#329, 15.11.2026)

Kein Zielbild (Nachbesserung eines bestehenden Bausteins, Sebastian bei der Klärung am 14.11.2026). Ein Baustein erweitert:

- **Auswahl im Dialog:** Ein Klick oder Tippen irgendwo in den Kasten einer Möglichkeit wählt sie, auch auf den Rand neben Text und rundem Knopf, auch ohne Skript; über dem ganzen Kasten zeigt der Mauszeiger die Hand. Ein Klick in die Lücke zwischen zwei Kästen ändert die Wahl nicht. Mit der Tastatur bleibt alles wie bisher, der Fokusrahmen sitzt am runden Knopf. Das Aussehen der Kästen bleibt gleich.

### Dialog: lange Namen brechen um (#331, 15.11.2026)

Kein Zielbild (Nachbesserung eines bestehenden Bausteins, Sebastian bei der Klärung am 14.11.2026). Ein Baustein erweitert:

- **Dialog:** Jeder Text im Dialog bricht um, im Kopf und im Inhalt, nach der Regel für das ganze Tool (Abschnitt 1, „Umbruch langer Wörter“, seit #327). Der Dialog bleibt so breit wie sonst und rollt nie seitlich; der Titel steht links, das × oben rechts bleibt sichtbar. Das gilt für jeden Dialog, ohne dass er etwas eigenes braucht.

### Person aufnehmen (#298, 15.11.2026)

Zielbild als `docs/zielbilder/person-aufnehmen.html`, Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 15.11.2026 zu #298. Ein Baustein neu, zwei erweitert:

- **Wahl mit großen Flächen** (neu): im Dialog untereinander je Weg eine Fläche mit feinem Rand, links das Symbol im zart blauen Kästchen, daneben der Titel fett und ein Satz grau, rechts der Pfeil „›“, am Handy ohne. Darüberfahren färbt Rand und Fläche zart blau, der Fokus hat den Rahmen. Ein Tipp führt direkt zum Weg, nichts ist vorgewählt; die erste Fläche bekommt beim Öffnen den Fokus. Als Wahl zwischen wenigen Wegen, nicht zwischen Werten eines Formulars; dafür bleibt die „Auswahl im Dialog“.
- **Überschrift einer Fläche:** wieder nur ein Knopf; er kann eine Kennung tragen, zu der sein Dialog zurückführt. Der zweite, zart blaue Knopf aus #117 entfällt. Am Handy zeigt der Knopf überall nur das Plus und bleibt rechts in der Zeile der Überschrift; Vorleseprogramme lesen weiter seinen Text, am PC bleibt der Text sichtbar (Sebastian bei der Vorschau, 15.11.2026: „Kleiner Knopf nur mit „+““, „Nur am Handy“). Bei Platzmangel rückt die Zahl unter den Titel, ein langer Titel bricht um. Ersetzt „am Handy unter der Überschrift“ aus #190.
- **Dialog:** Wo ein Dialog aus einer Wahl kommt, heißt „Abbrechen“ „Zurück“ und führt zur Wahl; × und Escape schließen zur Seite, und der Knopf, der die Wahl geöffnet hat, bekommt den Fokus.
- **Abschnitt „Personen“:** im Kopf nur „Person aufnehmen“ im Aussehen des Hauptknopfs; am Handy bleibt der Kopf einzeilig. Der Dialog „Person aufnehmen“ hat oben „Person mit Konto aufnehmen“ mit dem Symbol „@“, darunter „Verwaltete Person anlegen“ mit dem Plus, unten „Abbrechen“. Bei leerer Liste steht für wer dort aufnehmen darf: „Mit „Person aufnehmen“ oben kannst du eine Person mit Konto aufnehmen oder eine verwaltete Person anlegen.“

### Veranstaltungen: Liste und Leitungsseite (#379, 17.11.2026)

Zielbild als `docs/zielbilder/veranstaltung.html` (aus #356; gebaut Ansicht 1, nur „Von mir geleitet“, und von Ansicht 6 Kopf und Kachel „Grunddaten“), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 17.11.2026 zu #379. Zwei Bausteine neu, einer erweitert (Sebastian, 17.11.2026, [Kommentar in #379](https://github.com/sebivtt/dpv-participant-management/issues/379#issuecomment-6956297747)):

- **Veranstaltung in einer Liste** (neu): eine breite, flache Zeile mit feinem Rand; der Name fett in DPV-Blau als Link zur Seite der Veranstaltung, darunter grau Zeitraum und Ort, etwa „02.06.2028, 18:00 bis 05.06.2028, 12:00 · Burg Ludwigstein“. Keine Lilie, solange es keine Bilder gibt (N1 aus #356). Seit #359 rechts die Zustandsmarke und Entwürfe gestrichelt (Abschnitt „Zustand und Veröffentlichen“).
- **Kalenderblätter** (neu): Beginn und Ende als zart blaue Kalenderblätter mit Wochentag, großem Tag, Monat und Jahr und, falls eingetragen, der Uhrzeit in einer weißen Pille; dazwischen auf einer Linie die Dauer in Tagen. Darunter auf grauer Fläche mit Symbol der Ort, falls eingetragen.
- **Datumsfeld** (erweitert): rechts neben dem Datum eine freiwillige Uhrzeit, halb so breit wie das Datum, unter derselben Beschriftung „Beginn (Pflicht, Uhrzeit freiwillig)“; Vorleseprogramme hören für die Uhrzeit „Uhrzeit Beginn“. Die Fehler beider stehen zusammen darunter; die Felder haben dann den roten Rahmen ohne Ausrufezeichen.
- **Liste „Veranstaltungen“:** die Fläche „Von mir geleitet“ mit dem Knopf „Veranstaltung erstellen“ (weißes Plus, E1 aus #356), darunter die Zeilen nach Beginn; ohne eigene „Du leitest noch keine Veranstaltung.“
- **Leitungsseite** (Grundgerüst, #356 Nr. 4): oben Name und Zeitraum ohne Uhrzeit, mit „· Ort“; darunter die Kacheln, am PC zwei nebeneinander, schmal untereinander. Eine Kachel ist eine Fläche mit „Überschrift einer Fläche“ und dem Stift oben rechts; bisher gibt es nur „Grunddaten“ mit den Kalenderblättern. Darunter der Abschnitt „Anmeldungen“ wie in #101. Der Knopf „Bearbeiten“ entfällt.
- **Dialog des Stifts** „… bearbeiten“ (bis #380 auch „Veranstaltung erstellen“, seitdem Schritt 1 mit denselben Feldern, Abschnitt unten): Name, darunter Beginn und Ende nebeneinander je mit Uhrzeit (schmal untereinander), darunter „Ort“. Beim Anlegen sind die Tage leer und die Uhrzeiten mit 18:00 und 12:00 vorausgefüllt. Fragt das Tool nach der Dauer, steht die Frage rot am Feld „Ende“ und darunter der Schalter „Ja, die Dauer stimmt“. Seit #411 kommen „Das Ende liegt vor dem Beginn.“, „Der Beginn liegt in der Vergangenheit.“ und diese Frage mit Skript schon beim Verlassen eines Datums- oder Uhrzeitfelds, an derselben Stelle und im selben Aussehen, und verschwinden beim Korrigieren; ohne Skript erst nach „Weiter“ bzw. „Speichern“. Hat inzwischen jemand andere Angaben gespeichert, steht die Fehlermeldung oben im Dialog, und er zeigt den neuen Stand, wie bei verwalteten Personen; mit genau den gespeicherten Angaben gilt das als gespeichert (#391).
- **Danach** die kurze Meldung (#186) wie bisher: „Die Angaben zu … sind gespeichert.“ (die Meldung „… ist angelegt. …“ gibt es seit #380 nicht mehr).

### Veranstaltung anlegen in Schritten (#380, 17.11.2026)

Zielbild als `docs/zielbilder/veranstaltung.html` (aus #356; gebaut die Ansichten 2, 5 und 5b), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 17.11.2026 zu #380. So ist Abschnitt 2, Nr. 4 umgesetzt. Ein Baustein neu, einer erweitert (Sebastian, 17.11.2026, [Kommentar in #380](https://github.com/sebivtt/dpv-participant-management/issues/380#issuecomment-6959775532)):

- **Fortschrittsanzeige** (neu): die Schritte nebeneinander als weiße Flächen, schmal untereinander, je „Schritt 1“ klein und darunter der Name. Der aktuelle Schritt ist fett mit sonnengelbem Strich unten (Akzentfarbe „aktueller Schritt“), erledigte haben einen dunkelblauen, spätere einen grauen. Die Schritte sind keine Links. Seit #358 „Schritt 1 Grunddaten · Schritt 2 Einladungstext · Schritt 3 Zusammenfassung“, seit #360 mit „Schritt 3 Anmeldung“ davor und „Schritt 4 Zusammenfassung“; spätere Issues fügen ihre Schritte vor der Zusammenfassung ein (#356, Tabelle).
- **Dialog** (erweitert): Statt „Abbrechen“ kann unten ein zweiter, roter Knopf stehen, der etwas abschickt, etwa „Entwurf löschen“ neben dem dunkelblauen „Entwurf speichern“; geschlossen wird er dann mit × und Escape.
- **Jeder Schritt** ist eine eigene Seite mit eigener Adresse, oben der Kopf („Veranstaltung erstellen“, für einen gespeicherten Entwurf sein Name mit „Entwurf · Veranstaltung erstellen“), darunter die Fortschrittsanzeige und der Inhalt. Unten links „Abbrechen“ (zart), rechts ab dem zweiten Schritt „Zurück“ (blau umrandet) und der Hauptknopf („Weiter“, auf der Zusammenfassung „Veranstaltung speichern“). Schmal rutschen die Knöpfe in eine zweite Zeile, der Hauptknopf bleibt rechts.
- **Schritt 1 „Grunddaten“:** dieselben Felder wie der Dialog des Stifts (#379), mit „(Pflicht)“ bei Name, Beginn und Ende; „Ort“ ohne Zusatz, seit #163 als „Bezeichnung“ in der eigenen Fläche „Ort“ (Abschnitt „Adressfeld mit Adresssuche“). Mit „Weiter“ ist die Veranstaltung als Entwurf gespeichert, bei einem Fehler bleibt der Schritt mit den Eingaben und dem Fehler am Feld stehen. „Abbrechen“ führt ohne Rückfrage zur Liste.
- **Zusammenfassung:** die Grunddaten wie die Kachel der Leitungsseite (Kalenderblätter) mit dem Stift zurück zu Schritt 1, seit #358 darunter der Einladungstext mit dem Stift zu Schritt 2 (Abschnitt „Einladungstext mit Editor“). „Veranstaltung speichern“ führt zur Leitungsseite mit „… ist als Entwurf gespeichert. Nur die Leitung sieht die Veranstaltung.“ „Abbrechen“ öffnet den Dialog „Anlegen abbrechen?“ mit „Entwurf löschen“ und „Entwurf speichern“; beide führen zur Liste mit kurzer Meldung. Wer nicht löschen darf (Mitleitung, Anmeldung), sieht nur „Entwurf speichern“.

### Adressfeld mit Adresssuche (#163, 18.11.2026)

Zielbild als `docs/zielbilder/adressfeld.html`, Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 18.11.2026 zu #163. Jedes Formular mit Adresse bindet das Adressfeld ein (`{% adressfeld form address %}` in `core/templatetags/layout.py`, im Bausteinkatalog unter „Adressfeld“), statt seine Felder selbst zu schreiben; in P3 nur der Ort einer Veranstaltung. Dort steht es in einer eigenen Fläche „Ort“ unter Name, Beginn und Ende, unter dem Feld „Bezeichnung“; im Dialog des Stifts als eigener Abschnitt „Ort“ (Vorschau, Sebastian, 18.11.2026). Ein Baustein neu, drei erweitert:

- **Adressfeld** (neu): ohne Linie und ohne sichtbare Überschrift (Vorleseprogramme hören „Adresse“), ohne Satz; darunter „Straße und Hausnummer“, PLZ und Ort nebeneinander (die PLZ so breit, dass ihre Meldung in eine Zeile passt), Bundesland und Land nebeneinander, am Handy alles untereinander. Die Felder stehen dicht, auch die Bezeichnung darüber; die Zahl der Zeichen steht unter ihrem Feld in derselben Zeile wie die Beschriftung des Felds darunter. Bundesland und Land sind Auswahlfelder im Aussehen des Textfelds, „Deutschland“ vorgewählt; das Bundesland verschwindet bei einem anderen Land, auch ohne Skript. Freiwillig und ohne „(Pflicht)“; sobald etwas eingetragen ist, stehen die Fehler „Bitte gib die PLZ ein.“, „Bitte gib den Ort ein.“ und „Bitte gib 5 Ziffern ein.“ am Feld. Die Suche lässt sich abschalten; dann fehlen Knopf, Treffer und Meldungen.
- **Adresse suchen:** der zart blaue Knopf mit Lupe unter den Feldern, daneben „Sucht mit der Bezeichnung oder einer Straße mit PLZ oder Ort.“ Darunter, an der Stelle der Handlung (#186), entweder die Meldung (Information „Keine Adresse gefunden. …“, Fehler „Die Adresssuche ist gerade nicht erreichbar. …“, Warnung „Für die Suche gib bitte …“) oder bis zu 5 Treffer mit „Adressdaten © OpenStreetMap-Mitwirkende“ und Link darunter. Nach der Suche steht die Seite beim Adressfeld und der Fokus bei Treffern oder Meldung, nach „Übernehmen“ auf „Straße und Hausnummer“. Am Handy beginnt „Straße und Hausnummer“ nach der Suche direkt unter der Kopfleiste; passt so der Anfang der Treffer oder der Meldung nicht ins Bild, rollt die Seite nur so weit, dass er unten steht (#400). Ohne Skript ist beides ein gewöhnliches Formular. Seit #410 sucht auch Enter in Bezeichnung, Straße, PLZ oder Ort, am Handy ebenso die Eingabetaste; in den übrigen Feldern bleibt Enter „Weiter“ bzw. „Speichern“, ohne Skript überall. Nach „Übernehmen“ bleibt die Seite stehen: Die Straße steht, wo sie vor dem Klick stand, am Handy ganz unter der Kopfleiste; ohne Skript steht die Seite beim Adressfeld (Eintrag vom 24.11.2026 zu #410).
- **Adresse leeren** (#410): der zart blaue Knopf neben „Adresse suchen“, nur da, sobald in Straße, PLZ, Ort oder Bundesland etwas steht oder ein anderes Land als Deutschland gewählt ist. Er leert ohne Rückfrage Straße, PLZ, Ort und Bundesland, setzt das Land auf Deutschland und nimmt Treffer, Meldung, Koordinaten eines Treffers und die Fehler an der Adresse weg; die Bezeichnung bleibt. Die Seite bleibt stehen, der Fokus liegt auf der Straße, gespeichert wird erst mit „Weiter“ bzw. „Speichern“. An OpenStreetMap geht dabei nichts.
- **Zart blauer Knopf** (erweitert): kann ein Formular abschicken statt zu einem Dialog zu führen, bisher nur „Adresse suchen“ und „Adresse leeren“, die nichts speichern.
- **Trefferliste** (erweitert, Form „Ort“): Ortssymbol im zart blauen Kreis statt des Anfangsbuchstabens, fett die Bezeichnung, darunter die Adresse mit Bundesland (im Ausland mit Land), rechts „Übernehmen“; ein Klick irgendwo in die Zeile übernimmt ebenso.
- **Kalenderblätter** (erweitert): Der Ort steht mit dem Ortssymbol statt des Gebäudes (Abweichung vom Zielbild von #356), fett die Bezeichnung, darunter Zeile für Zeile Straße und Hausnummer, PLZ und Ort und im Ausland das Land; das Bundesland wird nicht angezeigt. Im Kopf der Leitungsseite steht der Ort in einer Zeile: „Burg Ludwigstein, Burgweg 1, 99999 Musterhausen“.

### Zustand und Veröffentlichen (#359, 26.11.2026)

Zielbild als `docs/zielbilder/veranstaltung.html` (aus #356; gebaut Ansicht 1 mit Marken und Zeilen in „Von mir geleitet“, Ansicht 6 mit der Zeile „Zustand“, 6b, 6c und 6d), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 26.11.2026 zu #359. Ein Baustein neu, zwei erweitert:

- **Marke** (erweitert; Klärung von #359, Frage 1: „Marke erweitern“): die Zustandsmarke einer Veranstaltung mit Wort und Symbol (#356 N3) in gedeckter Statusfarbe: „Entwurf“ weiß mit gestricheltem Rand und Blatt, „Angekündigt“ zart blau mit Megafon, „Läuft“ dunkelblau mit Weiß und Abspielzeichen, „Beendet“ grau mit Zielfahne.
- **Schalter mit Rückfrage** (neu; Sebastian, 26.11.2026: „Neuer Baustein“): der runde Schalter wie beim Baustein „Schalter“, eingeschaltet blau, rechts daneben der fette Titel. Er wirkt nicht erst mit dem Knopf eines Dialogs, sondern öffnet selbst die Rückfrage, einen Dialog mit eigener Adresse, der erst umschaltet; mit Klick, Tippen, Enter und der Leertaste, ohne Skript mit Klick, Tippen und Enter. Gesperrt steht er grau da und lässt sich nicht bedienen. Nach der Rückfrage hat er wieder den Fokus. Bisher nur „Veröffentlicht“.
- **Veranstaltung in einer Liste** (erweitert): rechts die Zustandsmarke; Entwürfe gestrichelt umrandet, „Angekündigt“ und „Beendet“ grau, die übrigen hell.
- **Leitungsseite:** unter dem Kopf eine Fläche „Zustand“: links die Marke mit einem Satz darunter („Nur die Leitung sieht die Veranstaltung.“, „Die Veranstaltung ist veröffentlicht.“, „Die Veranstaltung läuft bis ….“, „Die Veranstaltung ist am … zu Ende gegangen.“), rechts der Schalter „Veröffentlicht“; schmal untereinander. Liegt der Beginn eines Entwurfs vor heute, ist der Schalter gesperrt, und der Satz sagt, wo man den Beginn ändert; ab Beginn ist er eingeschaltet gesperrt.
- **Rückfragen:** „… veröffentlichen?“ mit „Danach sieht der Teilnahmekreis die Einladung.“, unten „Abbrechen“ und der dunkelblaue Knopf „Veröffentlichen“; „Veröffentlichung von … zurücknehmen?“ mit dem Satz zum Teilnahmekreis, unten „Abbrechen“ und der rote Knopf „Zurücknehmen“. Danach eine kurze Meldung (#186); war es schon so, sagt sie „… ist schon …“. Lehnt der Server ab, bleibt die Rückfrage offen, und der Satz steht als Fehlermeldung oben darin.

### Fristen der Anmeldung (#360, 27.11.2026)

Zielbild als `docs/zielbilder/veranstaltung.html` (aus #356; gebaut Ansicht 4 mit der Gruppe „Fristen“, Ansicht 5 mit dem Abschnitt „Anmeldung“, Ansicht 6 mit der Kachel „Anmeldung“, Ansicht 1 mit der Frist unter der Marke, 6b und 6c mit den Sätzen zur Anmeldung), Abweichungen in `docs/zielbilder/README.md`. Wortlaute im Text von #360. Ein Baustein neu, zwei erweitert:

- **Zeitleiste** (neu, nach dem Zielbild; Klärung von #360: es gibt keinen ähnlichen zum Erweitern): Tage untereinander, je ein dunkelblau umrandeter Punkt mit feinem Strich zum nächsten, daneben fett der Name und darunter der Tag mit Wochentag („Di, 01.02.2028“), grau dahinter, was dazu gilt („· in 27 Tagen“, „· morgen“, „· heute“ an der nächsten Frist, „· bis dahin Nachmelden“ am Änderungsschluss). „Heute“ hat einen sonnengelben Punkt ohne Text darauf (#356 N4) und steht vor der nächsten Frist ab heute, sonst hinter der letzten eingetragenen. Eine vergangene Frist hat einen zart grünen Punkt mit dunkelgrünem Haken, in den Farben der Marke „Anmeldung offen“; Vorleseprogramme hören „vorbei“ (Vorschau, Sebastian, 27.11.2026: abgeschlossen und bevorstehend sollen sich unterscheiden). Ohne Tag steht grau, was dann gilt, etwa „nicht festgelegt, öffnet mit dem Veröffentlichen“.
- **Marke** (erweitert): „Anmeldung offen“ zart grün mit offenem Schloss, „Geschlossen“ zart gelblich mit Schloss, wie im Zielbild.
- **Veranstaltung in einer Liste** (erweitert): klein und grau unter der Marke die Frist, etwa „bis 30.04.2028“ oder „Nachmelden bis 07.05.2028“; „Anmeldung offen“ und „Geschlossen“ stehen hell.
- **Schritt 3 „Anmeldung“** beim Anlegen: eine Fläche „Fristen“ mit drei Datumsfeldern nebeneinander, am Handy untereinander, alle ohne Zusatz, weil freiwillig. Die Zusammenfassung zeigt die Fläche „Anmeldung“ mit Stift zu Schritt 3 genau wie die Kachel der Leitungsseite, mit der Zeitleiste, neben „Grunddaten“; darunter den Einladungstext (Vorschau, Sebastian, 27.11.2026: Leitungsseite und Zusammenfassung sehen gleich aus, wie bei den Kalenderblättern).
- **Leitungsseite:** die Kachel „Anmeldung“ neben „Grunddaten“ mit der Zeitleiste und dem Stift zum Dialog „Anmeldung bearbeiten“ (dieselben Felder wie Schritt 3). Unter der Zustandsmarke folgt auf „Die Veranstaltung ist veröffentlicht.“ der Satz zur Anmeldung, etwa „Die Anmeldung läuft bis 30.04.2028.“; die Rückfrage „… veröffentlichen?“ nennt darunter, wann sie öffnet und bis wann sie läuft.

### Organisation für Mitglieder und das Veranstaltungsteam (#134, 02.12.2026)

Kein Zielbild: reine Erweiterung der Seiten „Organisation“ und „Verband“. Entscheidung in `docs/entscheidungen.md`, Eintrag vom 02.12.2026 zu #134. Ein Baustein erweitert, einer verkleinert:

- **Marke** (erweitert; Frage bei der Umsetzung, Antwort „Marke erweitern“): grau „ohne Leitung“ wie „verwaltet“, ohne Symbol, in der Gliederung hinter dem Namen einer Organisation ohne Leitung mit Konto. Mitglieder und Leitungen sehen sie gleich.
- **Rollenkachel** (verkleinert): Den Knopf „Rolle abgeben“ unten gibt es nicht mehr; das DPV-Veranstaltungsteam gibt seine Rolle auf der Seite „Verband“ beim eigenen Eintrag ab, mit dem Knopf aus „Leitung in einer Liste“.
- Mitglieder sehen Gliederung und Leseseite wie Leitungen, das Team die Seite „Verband“ ohne Knöpfe zum Benennen und Entfernen.

### Flächen untereinander (#434, 02.12.2026)

Klärung und Szenarien in #434, Entscheidung in `docs/entscheidungen.md`, Eintrag vom 02.12.2026 zu #434. Zwischen Flächen, die auf einer Seite untereinander stehen, sind 20 Pixel Abstand, am PC und am Handy, so viel wie zwischen den Kacheln einer Veranstaltung. Jede Seite mit mehreren Flächen untereinander bindet dafür den Baustein „Flächen untereinander“ ein (`core/templates/core/_flaechen_auf.html` und `core/templates/core/_flaechen_zu.html`), statt einen eigenen Abstand zu setzen. Ihn nutzen die Seite einer Anmeldung, „Kreise“, die Seite eines Kreises und seit #438 (Klärung und Szenarien dort) „Mein Profil“, „Organisation“ mit dem Kopf der Seite, „Verband“ und Schritt 1 von „Veranstaltung anlegen“. Auf „Verband“ steht die Überschrift „Bünde“ zwischen zwei solchen Bausteinen und behält ihre Abstände, 40 Pixel darüber und 20 darunter (#438, Frage 3).

### Kreise (#381, 27.11.2026)

Zielbild als `docs/zielbilder/kreise.html`, Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 27.11.2026 zu #381. Drei Bausteine neu, zwei erweitert ([Nachklärung](https://github.com/sebivtt/dpv-participant-management/issues/381#issuecomment-6951072934), N1 und N2; [Bausteine bei der Umsetzung](https://github.com/sebivtt/dpv-participant-management/issues/381#issuecomment-7215338086), U1 bis U4):

- **Eintrag zum Öffnen** (neu, N1): eine weiße Zeile mit feinem Rand, die ganz ein Link ist; links das Symbol im zart blauen Kreis, daneben fett der Titel und grau eine Zeile darunter, rechts eine Marke und der Pfeil „›“. Beim Darüberfahren zart blau mit dunkelblauem Rand. Anklickbares ist weiß mit Rand, nie grau; grau bleiben nur nicht anklickbare Personen.
- **Einladung** (neu, N2): ein weißer Kasten mit feinem Rand, ohne den blauen Streifen links des Zielbilds (Vorschau, 27.11.2026); fett der Name des Kreises, darunter grau „… lädt dich ein.“ und die Beschreibung, rechts „Ablehnen“ (zart) und „Annehmen“ (dunkelblau). Für spätere Anfragen zum Annehmen oder Ablehnen wiederverwendbar.
- **Zurück-Zeile über dem Seitenkopf** (neu, U3): klein und grau über der Überschrift einer Unterseite, fett der Link „Kreise“, dahinter „›“ und der Name der Seite, wie die Zeile im Kopf von „Organisation“.
- **Meldungen** (erweitert, U1): ein freiwilliger zarter Knopf rechts neben dem Text (am Handy bei Platzmangel darunter), etwa „Zur Einladung“ beim Hinweis der Startseite (Vorschau, 27.11.2026: Knopf statt Link); #430 kann ihn für die Beitrittsanfragen nutzen.
- **Textfeld** (erweitert, U4): eine mehrzeilige Form mit derselben Zahl der Zeichen und demselben Fehler am Feld, etwa die Beschreibung eines Kreises.
- **Seite „Kreise“:** Seitenkopf wie auf „Mein Profil“; oben die Fläche „Einladungen“, immer da, darunter „Meine Kreise“ mit dem Knopf „Kreis anlegen“ (am Handy nur das Plus). **Seite eines Kreises:** Zurück-Zeile, Name groß, Beschreibung darunter; „Mitglieder“ mit dem Baustein „Person in einer Liste“ (Marke „Verwaltend“, nie die Mail), für Verwaltende mit „Person einladen“ und der Fläche „Offene Einladungen“ mit „Zurücknehmen“ im Aussehen von „Entfernen“. Eingeladene sehen unter dieser Adresse Name und Beschreibung und darunter die Fläche „Einladung“ mit „Ablehnen“ und „Annehmen“, keine Mitglieder (Vorschau, 27.11.2026).

### Teilnahmekreis (#387, 28.11.2026)

Zielbild als `docs/zielbilder/teilnahmekreis.html` (gebaut alle Ansichten außer den Kreisen, die mit #388 kommen), Abweichungen in `docs/zielbilder/README.md`. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 28.11.2026 zu #387; Wortlaute im Text von #387. Ein Baustein neu, einer erweitert ([Nachklärung](https://github.com/sebivtt/dpv-participant-management/issues/387#issuecomment-6951242134), N1 bis N3):

- **Kreisauswahl** (neu, für Teilnahme- und später Benachrichtigungskreis, #151 mit eigenen Regeln): Das **Feld** zeigt die gewählten Bausteine als Marken, alle zart blau, die Art am Symbol (Organisation, Rolle, Weltkugel für „Alle“; N1), bei Gruppen klein die Organisation darüber, weil Gruppen gleich heißen dürfen; immer in einer eigenen Fläche mit Überschrift; in Schritt 3 mit × zum Entfernen und rechts neben dem Satz „Festlegen“ (Plus) oder „Ändern“ (Stift), in Kachel und Zusammenfassung ruhig ohne ×. Ohne Auswahl „Noch nicht festgelegt“, in der Kachel dazu klein „Zum Veröffentlichen nötig.“ Was eine andere Leitung gewählt hat und die Person selbst nicht wählen dürfte, ist grau gestrichelt wie ein Entwurf, im Dialog mit dem Hinweis „… hat eine andere Leitung gewählt. …“. Der **Dialog** „Teilnahmekreis festlegen“ (mit Auswahl „Teilnahmekreis ändern“) bindet den Baustein „Dialog“ in seiner breiten Form unverändert ein (N2): oben ein Satz, dann die Fläche „Alle“ mit Weltkugel und Satz, danach aufklappbare Listen statt Reitern, „Organisationen“ beim Öffnen aufgeklappt, „Rollen“ zugeklappt; zugeklappt nennen sie „1 gewählt“. „Organisationen“ zeigt je eigenen Bund „Mein Bund: …“ mit dem ganzen Baum, eingerückt je Ebene, darunter „Andere Bünde“ nur als Ganzes. Unter einer gewählten Organisation steht alles mit Haken und dem Wort „mit dabei“ in zartem Grün, nicht einzeln abwählbar. Listen und „Alle“ stehen nur da, wenn die Person dort etwas wählen darf. Unten „Gewählt:“ mit allen Marken und ×, dann „Übernehmen“. Ist die Veranstaltung veröffentlicht, fragt davor „Teilnahmekreis jetzt ändern?“ mit „Neu dabei“ und „Nicht mehr dabei“ (Bausteine als Marken oder „niemand“) und dem dunkelblauen Knopf „Ändern“. Ohne Skript sind Häkchen, „Suchen“ und × Knöpfe eines Formulars, und dieselbe Seite kommt wieder; mit Skript ändern sie die Marken sofort, gespeichert wird erst mit „Übernehmen“.
- **Suchfeld** (erweitert, Spielart „Filter“, N3): für eine Liste, die schon ganz auf der Seite steht, etwa „Organisation suchen“ im Dialog; mit Skript filtert die Liste beim Tippen, der Knopf „Suchen“ verschwindet, und Enter schickt nichts ab; ohne Skript bleibt „Suchen“. Zu sehen bleiben die passenden Einträge mit denen darüber zur Orientierung; Gewähltes bleibt gewählt, auch ausgeblendet (TG9). Die Kontosuche beim Benennen (PK-13, PK-24) bleibt das Suchfeld ohne diese Spielart, weil dort jedes Suchen zum Limit zählt.
- **Schritt 3 „Anmeldung“:** unter den Fristen eine eigene Fläche „Teilnahmekreis“ mit dem Symbol „Personen“ (Baustein „Kreisauswahl“, Feld; Sebastian bei der Vorschau am 28.11.2026: als eigene Kachel, nicht in den Fristen), „Festlegen“ oder „Ändern“ rechts neben dem Satz; „Festlegen“, „Ändern“ und × speichern die Fristen mit, wie „Weiter“. **Zusammenfassung und Leitungsseite:** die Kachel „Teilnahmekreis“ mit dem Symbol „Personen“ neben „Anmeldung“, der Stift führt zu Schritt 3 oder zum Dialog. Ist die Veranstaltung veröffentlicht, nicht beendet und ihr Teilnahmekreis leer, steht auf der Leitungsseite in der Kachel unter der Überschrift die Warnmeldung „Der Teilnahmekreis ist leer. …“ (#451; Regel in `docs/entscheidungen.md`, 01.01.2027). **Rückfrage zum Veröffentlichen** ohne Teilnahmekreis: der Fehler „… hat noch keinen Teilnahmekreis. …“ und statt „Veröffentlichen“ der dunkelblaue Knopf „Teilnahmekreis festlegen“.

### Einladungstext mit Editor (#358, 26.11.2026)

Zielbild als `docs/zielbilder/einladungstext.html`, Abweichungen in `docs/zielbilder/README.md`; für die umgebenden Seiten gilt das Zielbild von #356. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 26.11.2026 zu #358. Ein Baustein neu, einer erweitert (Text von #358; [Nachklärung](https://github.com/sebivtt/dpv-participant-management/issues/358#issuecomment-6951036238), N1 und N2):

- **Editor** (neu): ein weißer Rahmen um Knopfleiste und Text, mit Fokus dunkelblau, mit Fehler rot. Beschriftung wie beim Textfeld, ohne Zusatz („Einladungstext“, N1). Die Knopfleiste in drei Gruppen mit feinen Trennlinien: fett, kursiv, durchgestrichen, Link · Überschrift (eine Stufe), Zitat, Aufzählung, nummerierte Liste · Rückgängig, Wiederholen, die letzte Gruppe rechts; am Handy bricht sie in Zeilen um. Jeder Knopf mindestens 36 Pixel mit Symbol aus dem Bausteinkatalog oder fettem Buchstaben (B, I, S, Ü) und Beschriftung für Vorleseprogramme; was an der Schreibmarke gilt, ist zart blau. Die Knopfleiste ist ein Halt der Tab-Taste, darin wechseln die Pfeile; Tab im Text rückt nie ein, sondern führt weiter. „Link“ öffnet direkt unter dem gewählten Text, über allem anderen schwebend wie die Knöpfe beim Fahrtennamen, das Feld „Adresse“ mit „Link setzen“ und „Verwerfen“ rechtsbündig darunter, bei einem schon gesetzten Link „Link entfernen“ statt „Verwerfen“; Escape schließt es ohne Änderung (Vorschau, Sebastian, 26.11.2026); erlaubt sind https, http, mailto und tel, sonst steht rot darunter „Bitte gib eine Adresse mit https, http, mailto oder tel ein.“. Rechts unter dem Editor beim Tippen die Zahl der Zeichen wie beim Textfeld (#215), gezählt ohne Formatierung, mit Tausenderpunkt („708/10.000“), rot über der Grenze; abgeschnitten wird nichts, die Meldung kommt erst beim Speichern am Feld. Kein Code, keine Anhänge, keine Bilder. Ohne Skript ein Textfeld mit der Formatierung als Zeichen und darunter grau „Ohne JavaScript siehst du die Formatierung als Zeichen.“, ohne Zahl der Zeichen.
- **Formatierter Text** in Zusammenfassung und Kachel: dieselbe Gestaltung wie im Editor (Überschrift fett und etwas größer, Zitat mit grauem Strich links, Links in DPV-Blau); die ersten höchstens 300 Zeichen, an einer Wortgrenze gekürzt mit „…“, ohne offene Formatierung; leer „Noch kein Einladungstext.“ grau.
- **Dialog** (erweitert, N2: „Dialog erweitern“): eine breite Form bis etwa 860 Pixel, am Handy bildschirmfüllend; ist der Inhalt höher als das Fenster, rollt nur der Dialog. Titel, ×, Escape, eigene Adresse und ohne Skript bleiben gleich.
- **Schritt 2 „Einladungstext“** beim Anlegen: der Editor in einer Fläche; unten „Abbrechen“ (Dialog „Anlegen abbrechen?“), „Zurück“ zu Schritt 1 und „Weiter“, das auch leer speichert.
- **Kachel „Einladungstext“** auf der Leitungsseite unter den übrigen Kacheln über die ganze Breite, mit Info-Symbol und Stift; der Stift öffnet den breiten Dialog „Einladungstext bearbeiten“ mit dem Namen der Veranstaltung darunter, „Abbrechen“ und dem dunkelblauen „Speichern“. Danach die kurze Meldung (#186) „Der Einladungstext von … ist gespeichert.“. Hat inzwischen jemand anderes gespeichert, steht oben im Dialog die Meldung (Art Warnung, #165) „Der Einladungstext von … wurde inzwischen von jemand anderem geändert. …“, und der eigene Text bleibt im Editor.

### Bünde auf der Seite „Verband“ (#431, 30.12.2026)

Kein Zielbild: Erweiterung der Seite „Verband“ mit vorhandenen Bausteinen (Klärung in #431). Entscheidung in `docs/entscheidungen.md`, Eintrag vom 30.12.2026 zu #431. Ein Baustein sichtbar erweitert:

- **Überschrift einer Fläche** (erweitert): eine große Form ohne Symbol, so groß wie die Seitenüberschrift, über mehreren Flächen. „Bünde“ hat damit rechts den Knopf „Bund anlegen“, am Handy nur das Plus; die Abstände bleiben (40 Pixel darüber, 20 darunter).
- **Bearbeiten-Symbol:** oben rechts in der Fläche jedes Bundes; nur für die Verbandsleitung. Der Stift enthält alles, was sie am Bund ändern kann; einen eigenen Knopf „Bundesleitung benennen“ gibt es dort nicht.
- **Dialog „… bearbeiten“:** oben das Feld „Name“ als Suchfeld-Form des Textfelds, mit „Speichern“ daneben; darunter, unter einer Linie, „Bundesleitung benennen“ als Überschrift einer Fläche mit Suchfeld und Trefferliste; unten nur „Schließen“. „Speichern“ gilt nur für den Namen, „Benennen“ wirkt sofort. Enter wirkt wie der Knopf neben dem Feld. Ein getippter, nicht gespeicherter Name bleibt beim Suchen stehen; nach dem Benennen sagt die kurze Meldung (#186) dazu „Der neue Name ist nicht gespeichert.“

### Textfelder (#111, 26.10.2026)

Jedes Formular bindet seine Textfelder über den gemeinsamen Baustein ein (`{% textfeld form.feld %}` in `core/templatetags/layout.py`, im Bausteinkatalog unter „Textfeld“), statt sein Feld selbst zu schreiben. Entscheidungen mit Begründung in `docs/entscheidungen.md`, Eintrag vom 26.10.2026 zu #111.

- **Beschriftung** über dem Feld, bei Pflichtfeldern mit „(Pflicht)“; freiwillige Felder ohne Zusatz.
- **Fehler am Feld** rot direkt darunter, mit dem Feld verknüpft; die Eingabe bleibt stehen.
- **Passende Handy-Tastatur:** Das Formular legt sie am Feld fest, z. B. bei Namen Großbuchstabe am Wortanfang, ohne Autokorrektur. Jedes neue Feld wird auch wie am Handy geprüft, mit Autokorrektur und Wortvorschlägen (Rauchtest).
- **Weiß** auf grauem oder weißem Grund, damit es sich von gesperrten Feldern (grau, mit Schloss) abhebt.
- **Zahl der Zeichen** (#215) nur bei fachlicher Grenze: beim Tippen rechts unter der Eingabe „12/30“, zu lang rot mit der Meldung darunter; nichts wird abgeschnitten. Gilt ebenso im Feld zum Antippen, dort nur bei offener Eingabe. Entscheidungen in `docs/entscheidungen.md`, Eintrag vom 31.10.2026 zu #215.
- Gleiches gilt für Datumsfelder (seit #117 der Baustein „Datumsfeld“) und das Adressfeld (seit #163, Abschnitt „Adressfeld mit Adresssuche“ oben).

### Felder zum Antippen (#180, 26.10.2026)

Ein einzelnes Feld, das man auf einer Seite mit Angaben ändern kann, ist ein Feld zum Antippen (`{% antippfeld form.feld saved=… icon=… %}` in `core/templatetags/layout.py`, im Bausteinkatalog unter „Feld zum Antippen“). Vorbild ist das Zielbild „Mein Profil“; zuerst genutzt für den Fahrtennamen. Entscheidungen mit Begründung in `docs/entscheidungen.md`, Eintrag vom 26.10.2026 zu #180.

- **In Ruhe** sieht es aus wie die gesperrten Angaben daneben, aber weiß: Beschriftung, Symbol, Wert oder „Noch nicht angegeben“, rechts ein ×-Knopf zum Leeren (ausgegraut, wenn leer).
- **Antippen** öffnet die Eingabe im selben Rahmen, darunter „Verwerfen“ und „Speichern“ in einer kleinen Fläche über dem Inhalt darunter.
- **Speichern** mit dem Knopf oder Enter; **Verwerfen** mit dem Knopf, Esc oder Tippen außerhalb, mit Ansage für Vorleseprogramme. Danach liegt der Fokus wieder auf dem Feld. Der ×-Knopf löscht nie selbst: Er öffnet das Feld leer, gelöscht wird erst mit „Speichern“.
- **Fokus:** genau eine Markierung, der kräftige Fokusrahmen außen um das ganze Feld, in Ruhe wie offen, mit Maus, Finger und Tastatur; innen keine zweite und kein blasser Schein (#207). Der ×-Knopf behält als eigener Knopf seinen eigenen Rahmen; das Feld daneben ist dann nicht markiert.
- **Ohne Skript** bleibt ein einfaches Formular mit Eingabe und „Speichern“; die Eingabe ist ein Textfeld wie oben.
- **Kopfzeile** auf „Mein Profil“: der Fahrtenname groß, „(Vorname Nachname)“ kleiner und grauer dahinter.

**Offener Widerspruch:** LIS-01 und das Abschlusskriterium von P5 verlangen, lebensbedrohliche Allergien in der Teilnehmendenliste hervorzuheben. Abschnitt 5 unten sagt, Gesundheitsdaten erscheinen nicht in der allgemeinen Übersicht. Geklärt wird das in #30, bevor die Liste gebaut wird.

## 2. Gestaltungskonzept: DPV Anmeldetool

Von Sebastian am 21.10.2026.

### 1. Gestalterische Grundidee

Das DPV Anmeldetool erhält eine klare, moderne und funktionale Oberfläche. Im Mittelpunkt stehen eine einfache Bedienung, eine gute Übersicht über Veranstaltungen und Anmeldungen sowie kurze, nachvollziehbare Arbeitsabläufe.

Die Gestaltung soll ruhig und aufgeräumt wirken. Informationen werden in klar abgegrenzten Bereichen dargestellt. Wiederkehrende Elemente und ein einheitliches Layout sorgen dafür, dass sich Nutzende schnell orientieren können.

Verbindlich gesetzt sind die DPV-Farbe und das DPV-Logo. Die übrige Gestaltung soll sich daran orientieren, ohne unnötig komplex zu werden.

### 2. Grundlayout und Navigation

#### Desktop

Das Desktop-Layout verwendet eine feste linke Seitenleiste. Es gibt keine zusätzliche, über die gesamte Inhaltsfläche laufende Kopfzeile oder ein separates Banner.

Die Seitenleiste enthält:

- DPV-Logo und Produktbezeichnung „DPV Anmeldetool“ im oberen Bereich
- Hauptnavigation mit den zentralen Bereichen
- Profil- und Kontobereich am unteren Rand
- Abmeldefunktion

Die Navigation soll mindestens folgende Bereiche vorsehen, soweit sie für die jeweilige Rolle verfügbar sind:

- Startseite
- Veranstaltungen
- Teilnehmende
- Organisation
- Einstellungen

Der aktive Navigationspunkt wird deutlich hervorgehoben. Die Seitenleiste bleibt über die verschiedenen Ansichten hinweg konsistent.

Der eigentliche Seiteninhalt beginnt direkt rechts neben der Seitenleiste. Er besitzt eine klare Überschriftenhierarchie und ausreichend Abstand zwischen den einzelnen Bereichen.

#### Smartphone und kleinere Bildschirme

Auf mobilen Geräten wird die feste Seitenleiste durch eine kompakte Navigation ersetzt. Diese bietet einen Menüzugang, die Produktidentität und den Profilzugang.

Listen und Tabellen werden für kleine Bildschirme angepasst. Insbesondere die Teilnehmendenverwaltung soll auf Smartphones mit kompakten Karten anstelle einer breiten Tabelle funktionieren.

### 3. Startseite / Dashboard

Das Dashboard ist der zentrale Einstiegspunkt nach der Anmeldung. Es soll die wichtigsten Aufgaben zugänglich machen, ohne eine überladene Übersichtsseite zu erzeugen.

#### Begrüßung und Einstieg

Im oberen Bereich des Inhalts erscheint eine kurze Begrüßung mit einem knappen Hinweis auf die wichtigsten Informationen. Eine zusätzliche globale Kopfzeile ist nicht vorgesehen.

#### Kommende Veranstaltungen

Der Bereich „Kommende Veranstaltungen“ ist ein zentrales Element des Dashboards.

Veranstaltungen werden in übersichtlichen Karten dargestellt. Diese können abhängig von den verfügbaren Daten enthalten:

- Veranstaltungsname
- Zeitraum
- Veranstaltungsort
- Organisationszuordnung
- Anmeldestatus bzw. Veröffentlichungsstatus
- Anzahl der angemeldeten Personen und gegebenenfalls die verfügbare Kapazität
- Direkten Zugang zur jeweiligen Veranstaltungsansicht

Entwürfe und veröffentlichte Veranstaltungen müssen klar voneinander unterscheidbar sein. Die Darstellung soll sich auf die Informationen konzentrieren, die für die schnelle Orientierung tatsächlich relevant sind.

#### Schnellaktionen

Der Bereich „Schnellaktionen“ ermöglicht den direkten Zugriff auf häufig benötigte Funktionen.

Dazu gehören insbesondere:

- Veranstaltung erstellen
- Eigene Anmeldungen aufrufen
- Veranstaltungen verwalten
- Organisationsbereich öffnen

Die verfügbaren Aktionen können abhängig von Rolle und Berechtigungen variieren. Die Aktion „Veranstaltung erstellen“ soll besonders gut auffindbar sein.

#### Schrittweise erweiterbare Informationsbereiche

Zusätzliche Übersichtsbereiche oder Kennzahlen sind optional. Sie sollen nicht allein deshalb dauerhaft vorgesehen werden, weil sie gestalterisch möglich sind.

Stattdessen soll das Dashboard modular aufgebaut sein: Wenn ein neues fachliches Modul hinzukommt, kann es einen passenden Übersichtsbereich, eine Schnellaktion oder einen direkten Verweis auf die entsprechende Funktion erhalten.

So wächst das Dashboard mit dem Funktionsumfang des Anmeldetools. Nicht verfügbare oder für eine Person irrelevante Bereiche werden nicht als leere Platzhalter angezeigt.

### 4. Veranstaltung anlegen

Das Anlegen einer Veranstaltung soll als klar geführter, mehrstufiger Ablauf gestaltet werden.

Die einzelnen Schritte werden durch eine Fortschrittsanzeige kenntlich gemacht. Als Grundstruktur bietet sich an:

1. Grunddaten
2. Anmeldung und weitere Einstellungen
3. Zusammenfassung und Veröffentlichung

Die konkreten Felder richten sich nach den fachlichen Anforderungen. Grunddaten umfassen insbesondere den Veranstaltungstitel, die organisatorische Zuordnung, Zeitraum, Ort und Beschreibung.

#### Bedienung und Navigation

- Die primäre Aktion „Weiter“ führt zum nächsten Schritt.
- Ab dem zweiten Schritt wird eine Zurück-Funktion angeboten, über die vorherige Eingaben erneut bearbeitet werden können.
- Abbrechen und Weiter sollen klar unterscheidbar sein.
- Eingaben dürfen beim Wechsel zwischen den Schritten nicht unbeabsichtigt verloren gehen.
- Fehler werden verständlich und möglichst direkt am betroffenen Feld angezeigt.
- Pflichtfelder werden eindeutig gekennzeichnet.

Vor einer Veröffentlichung soll eine Zusammenfassung der eingegebenen Daten möglich sein. Das Speichern eines Entwurfs und das Veröffentlichen einer Veranstaltung müssen klar voneinander getrennt sein.

### 5. Teilnehmendenverwaltung

Die Teilnehmendenverwaltung soll die effiziente Bearbeitung von Anmeldungen ermöglichen.

#### Übersicht

Die Übersicht enthält insbesondere:

- Auswahl der Veranstaltung
- Suche nach Namen
- Filtermöglichkeiten, beispielsweise nach Status oder Gruppe
- Eine übersichtliche Liste der Teilnehmenden
- Statuskennzeichnungen, etwa angemeldet, Warteliste oder abgemeldet
- Pagination oder eine vergleichbare Lösung bei größeren Listen

Auf dem Desktop kann eine tabellarische Darstellung verwendet werden. Auf mobilen Geräten werden die Informationen in kompakte Karten überführt.

#### Detailansicht

Die Auswahl einer Person öffnet eine Detailansicht mit den für die jeweilige Rolle zugänglichen Informationen. Die Darstellung soll klar zwischen allgemeinen Anmeldedaten und besonders schützenswerten Angaben unterscheiden.

Gesundheitsdaten und andere besonders sensible Angaben dürfen nicht in der allgemeinen Teilnehmendenübersicht erscheinen. Der Zugriff auf solche Daten muss auf berechtigte Veranstaltungsleitungen beschränkt sein und serverseitig geprüft werden.

Aktionen wie Statusänderungen oder Nachrichtenversand sollen nur dort angeboten werden, wo sie fachlich vorgesehen und durch die jeweilige Berechtigung erlaubt sind.

### 6. Visuelle Gestaltung

#### Farben und Kontraste

- DPV-Blau als zentrale Markenfarbe
- Weiß und dezente Grautöne für Hintergründe, Flächen und Trennlinien
- Statusfarben als ergänzende Orientierung, nicht als alleinige Informationsquelle
- Ausreichender Kontrast für Texte, Bedienelemente und Fokusmarkierungen

#### Karten und Inhaltsbereiche

Karten dienen der Gruppierung zusammengehöriger Informationen, beispielsweise bei Veranstaltungen, Schnellaktionen und Teilnehmenden.

Sie sollen einheitlich gestaltet sein und nicht unnötig viele Rahmen, Schatten oder dekorative Elemente verwenden. Die visuelle Hierarchie entsteht vor allem durch Abstände, Typografie, Ausrichtung und gezielte Hervorhebungen.

#### Typografie und Symbole

Überschriften, Beschreibungstexte, Statusinformationen und Aktionen müssen klar unterscheidbar sein. Symbole unterstützen die Orientierung, ersetzen jedoch keine verständlichen Beschriftungen, wenn deren Bedeutung nicht eindeutig ist.

### 7. Barrierefreiheit und Bedienbarkeit

Die Gestaltung berücksichtigt insbesondere:

- vollständige Bedienbarkeit per Tastatur
- gut sichtbare Fokuszustände
- verständlich beschriftete Formulare und Bedienelemente
- nachvollziehbare Fehlermeldungen
- ausreichende Kontraste und gut lesbare Schriftgrößen
- verständliche, inklusive Sprache
- responsives Verhalten auf Desktop, Tablet und Smartphone

Die Oberfläche soll auch ohne ausschließlich farbliche Hinweise verständlich bleiben.

### 8. Technische Leitlinien

Die Gestaltung soll zur vorgesehenen Architektur mit Django-Templates und einem eigenen kleinen Skript passen. Serverseitig gerenderte Seiten bilden die Grundlage; dynamische Interaktionen werden dort ergänzt, wo sie einen konkreten Bedienungsvorteil bieten.

Seiten und Bausteine bringen keinen eingebetteten Code mit (`docs/entscheidungen.md`, 14.11.2026, #278).

Berechtigungen werden serverseitig geprüft und nicht allein durch das Ausblenden von Navigationselementen oder Aktionen abgesichert.

Die Umsetzung soll möglichst einfach, wartbar und modular bleiben. Neue fachliche Funktionen sollen sich in die bestehende Navigation und das Dashboard integrieren lassen, ohne das gesamte Layout neu gestalten zu müssen.

### 9. Zielbild

Das Ergebnis soll ein ruhiges, modernes und funktionales Anmeldetool sein, das die Veranstaltungsverwaltung in den Mittelpunkt stellt.

Besonders wichtig sind:

- eine feste linke Desktop-Seitenleiste ohne zusätzliches Banner
- eine kompakte mobile Navigation
- ein Dashboard mit „Kommende Veranstaltungen“ und „Schnellaktionen“ als zentralen Elementen
- ein geführtes Veranstaltungsformular mit Vor- und Zurücknavigation
- eine übersichtliche, responsive Teilnehmendenverwaltung
- modular erweiterbare Übersichtsbereiche
- konsequente Beachtung von Barrierefreiheit, Rollen und Datenschutz

Das Konzept beschreibt die gewünschte Gestaltung und Bedienung. Die konkrete Umsetzung soll sich an den fachlichen Anforderungen und dem schrittweisen Ausbau der Anwendung orientieren.
