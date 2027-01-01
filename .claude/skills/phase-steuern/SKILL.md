---
name: phase-steuern
description: Eine Phase als Steuerungssession führen, vom Phasenstart über Aufträge, Nachtläufe und die Pflege des Phasen-Issues bis zur Übergabe an die nächste Steuerungssession und zum Abschluss. Verwenden, wenn eine Phase beginnt, wenn eine Steuerungssession startet oder übernimmt, und wenn Sebastian „Phase steuern“, „Phase starten“, „Nachtlauf“ oder „Phase abschließen“ sagt.
---

# Phase steuern

Hier stehen die Regeln und Handgriffe, die nur die Steuerungssession betreffen. Was für jede Session gilt, steht in `CLAUDE.md` und wird hier nicht wiederholt.

In der Cloud-Umgebung von Claude Code ist die GitHub-Suche (`search/issues`) gesperrt; dort nur Adressen unter `repos/...` verwenden, wie in den Befehlen dieses Skills.

Das Phasen-Issue folgt der Vorlage `.github/ISSUE_TEMPLATE/phase.yml`. Für P2 ist es #106. Nach der Vorlage angelegte Phasen-Issues findet dieser Befehl; `<phase>` ist das Label der Phase, etwa `P3`:

```bash
gh api --paginate "repos/sebivtt/dpv-participant-management/issues?state=open&labels=<phase>&per_page=100" \
  --jq '.[] | select(.pull_request == null) | select(.body // "" | contains("### Stand für die nächste Steuerungssession")) | "#\(.number) \(.title)"'
```

## 0. Einstieg einer neuen Steuerungssession

**Was die Steuerungssession darf:** lesen, Aufträge verteilen und das Phasen-Issue pflegen, dazu, was ihr dieser Skill beim Start, bei neuen Issues und beim Abschluss zuweist (Issues mit `issue-anlegen` anlegen, Labels und Abhängigkeiten eintragen; am Phasenende den Leistungstest starten und die Markierung setzen, Abschnitt 5). Sie entscheidet nichts Fachliches. <!-- R09 -->

Wann eine neue Steuerungssession beginnt, steht in Abschnitt 4. Gibt es schon ein Phasen-Issue, zuerst nur dieses lesen, besonders den Abschnitt „Stand für die nächste Steuerungssession“. Daraus ergibt sich, was gerade läuft und was als Nächstes kommt. Nicht nachfragen, was im alten Gespräch war; fehlt etwas Wichtiges im Stand, Sebastian fragen und die Antwort ins Phasen-Issue schreiben. Dazu den Lauf auf `main` abfragen (Befehl in Abschnitt 2).

```bash
gh api repos/sebivtt/dpv-participant-management/issues/<phasen-issue> --jq '.title, .body'
```

## 1. Phasenstart

Beim Start legt die Steuerungssession das Phasen-Issue nach Vorlage an und macht die Bestandsaufnahme: alle offenen Issues der Phase, dazu alle mit `vorgemerkt` oder ohne Phasen-Label (Issues ohne Phasen-Label sind bewusst offen, nicht vergessen); die Phasen-Labels werden dabei bei Bedarf korrigiert. <!-- R03 -->

1. **Phasen-Issue anlegen** nach der Vorlage, mit den Labels `enhancement` und dem der Phase. Alle Überschriften der Vorlage als `### <Feldname>` in derselben Reihenfolge übernehmen (wie im Skill `issue-anlegen`, Abschnitt 2). Die Abschlusskriterien bekommen je ein Häkchen mit kurzem Stichwort und Verweis auf `docs/fahrplan.md`, nicht den Wortlaut.
2. **Bestandsaufnahme:** alle offenen Issues lesen (Text, nicht nur Titel) und die eingetragenen Abhängigkeiten.
   ```bash
   gh api --paginate "repos/sebivtt/dpv-participant-management/issues?state=open&per_page=100" \
     --jq '.[] | select(.pull_request == null) | "#\(.number) [\(.labels | map(.name) | join(","))] \(.title)"'
   gh api repos/sebivtt/dpv-participant-management/issues/<nummer>/dependencies/blocked_by --jq '.[] | "#\(.number) \(.state)"'
   ```
   Abgleichen mit den Anforderungen und Abschlusskriterien der Phase in `docs/fahrplan.md`. Phasen-Labels bei Bedarf korrigieren. Widersprüche (zwischen Issues, Labels, Abhängigkeiten oder Doku) Sebastian einzeln mit Vorschlag vorlegen. Fehlende Issues mit dem Skill `issue-anlegen` anlegen. Ab P3 legt sie dabei ein Issue „Aufräumen“ an; es benennt die Zusammenführungen und Bereinigungen dieser Phase, die das Verhalten nicht ändern, und läuft wie jedes andere Issue. <!-- R07 --> Vorschläge dafür kommen aus dem letzten Rückblick und den offenen Befunden. Das Issue „Aufräumen“ ist ein Sammel-Issue mit einem Unter-Issue je Bereich (etwa Rechteprüfung, Tests, Regeln), und umgesetzt werden die Unter-Issues; welche Bereiche es werden, legt seine Klärung fest. Ein Bereich wird nur weiter geteilt, wenn die Beschreibung seines Pull Requests sonst nicht auf eine Bildschirmseite passt (Skill `grill-me`, Abschnitt 8). <!-- R43 --> Wie Test-Commit und Nachweis beim Aufräumen aussehen, steht in `CONTRIBUTING.md`, Abschnitt 3.
3. **Grundlagen zuerst:** Issues, von denen andere abhängen, kommen in der Reihenfolge nach vorn und werden zuerst mit `grill-me` geklärt.
4. **Reihenfolge eintragen:** ins Phasen-Issue nur als nummerierte Liste von Issue-Nummern. Was technisch zuerst da sein muss, zusätzlich auf GitHub als „blockiert durch“ (Befehl im Skill `issue-anlegen`, Abschnitt 4).
5. **Planung prüfen lassen:** Eine zweite KI-Instanz ohne Kenntnis des Gesprächs prüft lesend das Phasen-Issue, die Abhängigkeiten auf GitHub und `docs/fahrplan.md`. Auftrag: fehlende Issues, fehlende oder überflüssige Abhängigkeiten, Abschlusskriterien ohne passendes Issue, Widersprüche. Befunde selbst nachprüfen und Sebastian vorlegen. Erst danach startet die erste Umsetzung.

## 2. Aufträge

- **Vor dem Auftrag** prüfen, ob das Issue das Label `geklärt` trägt, keine offenen blockierenden Issues hat, alles, was die Umsetzung wissen muss, in seinem Text steht und der Lauf auf `main` nicht dagegen spricht (`gh run list --workflow "Prüfungen" --branch main --limit 2`; Regel in `CLAUDE.md`, „Roter Lauf auf `main` geht vor“; außer für die Behebung selbst). Geht die Abfrage nicht, das offen sagen und Sebastian fragen. Fehlt etwas, erst den Text des Issues ergänzen lassen (über `grill-me`), nicht den Auftrag.
- **Auftrag:** Ein Auftrag besteht nur aus dem Link zum Issue und dem Verweis auf `CLAUDE.md`, etwa „Setze #123 um, nach `CLAUDE.md`.“ Was sonst wichtig ist, steht vorher im Issue. <!-- R11 --> Nur ein Nachtlauf verweist zusätzlich auf Abschnitt 6. Der Auftrag geht an eine neue Session.
- **Stand selbst feststellen:** Ob ein Lauf grün oder ein Pull Request übernommen ist, stellt die Steuerungssession selbst fest, nicht über Sebastians Meldung: für Läufe wie in `CLAUDE.md`, Ablauf je Aufgabe Nr. 6; für die Übernahme bei jedem Wiedereinstieg mit `gh pr view <nummer> --json state,mergedAt`, und wartet sie darauf, mit einem Hintergrundauftrag, der diese Abfrage wiederholt und sie bei der Übernahme weckt.
- **Nachträge** zu einem geklärten Issue nach `CLAUDE.md` („Neuer Inhalt zu einem geklärten Issue“) an eine Klärung mit `grill-me` geben (Kurzform möglich).
- **In der Claude-Code-Desktop-App:** Wird der Zug der Steuerungssession durch die Meldung einer anderen Session oder durch ihren eigenen Hintergrundauftrag ausgelöst, legt sie eine neue Session als Vorschlag an (eine Karte in der App), den Sebastian mit einem Klick startet; der Inhalt ist der Auftrag nach Punkt „Auftrag“. Ausnahme sind Nachtläufe (Abschnitt 6): Nach der Rückmeldung einer Session, die sie selbst gestartet hat, darf sie die nächste selbst starten, weil Sebastian das abends in Worten freigegeben hat. Weckt sie ihr eigener Hintergrundauftrag, lässt die App das nicht zu.
- **Klären läuft voraus:** Mindestens drei Nacht-Issues und drei Tag-Issues liegen als Vorrat bereit. Geklärt wird in Gruppen, die fachlich zusammenhängen (also auch zwei, vier oder eines). Liegt der Vorrat beim Start einer Umsetzung unter dem Mindestwert, kommt spätestens dann die nächste Gruppe in Klärung. Issues, die ein Zielbild brauchen (`CLAUDE.md`, „Zielbild vor Gestaltung“), kommen früher in Klärung, etwa zwei Gruppen vorher, weil das Warten auf das Zielbild dauert. <!-- R04 -->
  - **Was zählt:** nur Issues der Phase, die `geklärt` sind und auf kein offenes Issue warten; Sammel-Issues und das Issue, das gerade umgesetzt wird, zählen nicht. Nacht-Issues tragen `nachts möglich` (Skill `issue-anlegen`, Abschnitt „Labels“), Tag-Issues sind alle anderen. Dieser Befehl zeigt alle geklärten Issues ohne Sammel-Issues; welche zur Phase gehören, zeigt die Reihenfolge im Phasen-Issue:
    ```bash
    gh api --paginate "repos/sebivtt/dpv-participant-management/issues?state=open&labels=gekl%C3%A4rt&per_page=100" \
      --jq '.[] | select(.pull_request == null and .sub_issues_summary.total == 0) | "#\(.number) \(if any(.labels[]; .name == "nachts möglich") then "Nacht" else "Tag" end), \(if .issue_dependencies_summary.blocked_by > 0 then "wartet" else "frei" end)\(if .issue_dependencies_summary.blocking > 0 then ", andere warten darauf" else "" end): \(.title)"'
    ```
  - **Beim Start einer Umsetzung** nennt die Steuerungssession Sebastian im Chat den Vorrat, getrennt nach Nacht und Tag, und was geklärt ist, aber noch wartet. Liegt er unter dem Mindestwert, schlägt sie vor, was er als Nächstes klärt. Ins Phasen-Issue kommt der Vorrat nicht.
- **Aufsparen für die Nacht:** Ist tagsüber ein Nacht-Issue an der Reihe und sind höchstens drei Nacht-Issues frei, schlägt die Steuerungssession stattdessen das nächste freie Tag-Issue der Reihe vor, und Sebastian bestätigt das. <!-- R51 --> Gibt es kein freies Tag-Issue oder wartet ein anderes Issue auf das Nacht-Issue, läuft es am Tag.
- **Solange keine Nächte laufen** (vor der ersten Nacht, oder nach der dritten Nacht der Probezeit bis zu Sebastians Entscheidung, Abschnitt 6), wird nichts aufgespart und kein Vorrat für die Nacht verlangt.

## 3. Phasen-Issue pflegen

Text des Phasen-Issues holen, ändern, zurückschreiben:

```bash
gh api repos/sebivtt/dpv-participant-management/issues/<phasen-issue> --jq '.body' > phase.md
# phase.md bearbeiten
gh api -X PATCH repos/sebivtt/dpv-participant-management/issues/<phasen-issue> -F body=@phase.md
```

- **Nach jeder übernommenen Umsetzung:** Häkchen beim Abschlusskriterium, das sie belegt, mit Beleg (Pull Request, Commit, Test oder Datei). Das Issue selbst ist erledigt, wenn es geschlossen ist; dafür kein eigener Vermerk. Dazu den Lauf auf `main` abfragen (`gh run list --branch main --limit 1`); auf sein Ende muss sie vor dem nächsten Auftrag nicht warten. Danach schreibt sie den Stand neu (Abschnitt 4) und vergibt den nächsten Auftrag (Abschnitt 2); sie wechselt dafür nicht.
- **Roter Lauf auf `main`** (Regel in `CLAUDE.md`, „Roter Lauf auf `main` geht vor“): Die Steuerungssession stellt die Ursache fest. Erfüllt der Lauf die Bedingungen für den Neustart aus `CLAUDE.md`, Ablauf je Aufgabe Nr. 6, startet sie ihn neu; sieht es sonst nur nach einer Störung oder einem wackelnden Test aus, entscheidet Sebastian, ob sie neu startet. Sonst legt sie ein Fehler-Issue an; es läuft wie jedes Issue, auch vor einem offenen Pull Request.
- **Neues Issue in der Phase:** Nummer an ihren Platz in der Reihenfolge, Abhängigkeiten auf GitHub (Skill `issue-anlegen`, Abschnitt „Laufende Phase“).
- **Was nicht ins Phasen-Issue gehört,** ergibt sich aus `CLAUDE.md`, „Ein Ort je Angabe“: Es steht an seinem eigenen Ort und wird hier höchstens verlinkt.
- **Protokolle** (Bestandsaufnahme, Prüfung der Planung) kommen als Kommentar ins Phasen-Issue; der Text des Issues verlinkt sie.

## 4. Übergabe an die nächste Steuerungssession

Eine Steuerungssession steuert die Phase über beliebig viele Issues. Sie wechselt nur bei drei Anlässen: nach einer automatischen Zusammenfassung durch Claude Code, am Ende der Phase und wenn Sebastian es sagt. Übernommene Umsetzungen, Klärungen und Sammel-Issues lösen keinen Wechsel aus. Je Phase steuert nur eine Session; eine neue startet Sebastian erst, wenn die alte den Startsatz genannt hat oder unerwartet geendet ist. <!-- R12 -->

- **Nach einer automatischen Zusammenfassung** beginnt sie nichts Neues mehr, schreibt sofort den Stand ins Phasen-Issue und endet; ein Hook erinnert sie daran.
- **Wenn Sebastian es sagt,** schreibt sie sofort den Stand und endet, auch mitten in einer Umsetzung. Ihre Hintergrundaufträge enden mit ihr; die nächste stellt den Stand der Pull Requests selbst fest (Abschnitt 2).
- **Am Ende der Phase** (Abschnitt 5, das Phasen-Issue ist geschlossen) sagt sie Sebastian, dass sie endet, ohne Startsatz. Die nächste Phase beginnt in einer neuen Session mit dem Phasenstart (Abschnitt 1).

Den Abschnitt „Stand für die nächste Steuerungssession“ im Phasen-Issue schreibt sie nach jedem eingetragenen Issue neu (Abschnitt 3) und beim Wechsel nach einer Zusammenfassung oder auf Sebastians Wort noch einmal, jeweils mit allem, was gerade läuft (Klärungen, wartende Pull Requests, Hintergrundaufträge). So macht die nächste auch nach einem unerwarteten Ende, etwa am Nutzungslimit, allein mit dem Phasen-Issue weiter. <!-- R40 -->

Der Stand hat höchstens 15 Zeilen, keine Zeile länger als ein Satz, und nur diese fünf Angaben:

- Datum und Uhrzeit, zu der der Stand geschrieben wurde,
- welches Issue zuletzt umgesetzt und eingetragen wurde,
- was gerade läuft (Klärung, offene Frage an Sebastian, wartender Pull Request, Lauf auf `main`, Hintergrundauftrag), mit Link,
- welches Issue als Nächstes beauftragt wird,
- Besonderheiten, die nirgends sonst stehen; gehören sie in ein Issue, dort eintragen und hier nur verlinken.

Nichts Abgeschlossenes als „Davor: …“; der Verlauf steht in der Bearbeitungshistorie des Issues.

Beim Wechsel nach einer Zusammenfassung oder auf Sebastians Wort sagt sie ihm danach, dass die Session endet, mit genau diesem Startsatz für die nächste und sonst nichts: „Steuere Phase <Pn> weiter, Phasen-Issue #<nr>, nach `CLAUDE.md` und Skill `phase-steuern`.“

## 5. Abschluss

Abgeschlossen ist eine Phase, wenn alle Häkchen im Phasen-Issue einen Beleg haben, das externe Review nach `docs/review-leitfaden.md` (ab P1) und danach der Rückblick gelaufen sind und die neuen Erfahrungen in `CLAUDE.md`, „Erfahrungen“, stehen. Wer das Review zusammenführt, arbeitet nur lesend, schreibt nur ins Review-Issue und legt Befund-Issues erst nach Sebastians Entscheidung an. Ist das Review-Issue eingeordnet und sind alle blockierenden Befunde behoben, prüft der Rückblick zuerst, welche Regeln sich streichen, zusammenfassen oder durch eine Prüfschranke ersetzen lassen, und wertet die Befunde der unabhängigen Prüfung nach Fehlerarten aus; erst dann kommt Neues dazu, und vor jeder neuen Regel die Frage, ob eine Prüfschranke genügt. <!-- R06 --> Erst dann wechselt der „Stand“ im `README.md`.

1. **Leistungstest** (#145; Handgriffe im `README.md`, „Leistungstest (am Ende einer Phase)“; Ergebnisse in `docs/leistungstest.md`). Die Steuerungssession legt mit `issue-anlegen` das Issue „Leistungstest am Ende von P<n>“ an; es läuft wie jedes andere Issue, und sein Pull Request umfasst Erweitern und Ablegen:
   - **Erweitern:** Generator (`core/management/mass_data.py`) und Messung (`tests/leistungstest.py`) für alle in der Phase neu gebauten Seiten mit Personen oder Anmeldungen und für die Seiten, die der letzte Lauf als „ohne Messung“ meldet; eine Seite, die nicht gemessen wird, steht mit Grund in `NOT_MEASURED`. Nur hier, in keinem anderen Pull Request.
   - **Messen:** Meldet die Umsetzungs-Session, dass das Erweitern fertig ist (letzte Änderung am Code, Zweig auf dem Stand von `main`), startet die Steuerungssession den Ablauf „Leistungstest“ auf diesem Zweig, gegen die Markierung der vorigen Phase (`README.md`, L1):
     ```bash
     gh workflow run leistungstest.yml --ref <zweig> -f phase=P<n> -f vorige_phase=phasenende-p<n-1>
     ```
     Am Ende von P2 bleibt `vorige_phase` leer; der Lauf legt den Ausgangswert ab. Am Ende von P3 kommt einmal die Messung von Hand in der Testumgebung auf dem Server dazu (L3 bis L5; `docs/entscheidungen.md`, 16.11.2026, #369). Den Abschnitt aus der Zusammenfassung des Laufs gibt sie der Umsetzungs-Session (`SendMessage`).
   - **Ablegen:** Die Umsetzungs-Session übernimmt ihn unverändert in `docs/leistungstest.md`.

   Was bei Rot gilt, steht in `docs/entscheidungen.md` (14.11.2026, #145, Nr. 3): Bei „blockiert“ endet die Phase nicht, der Fehler kommt als Issue. Bei „Sebastian entscheidet“ hält die Phase an, bis er entschieden hat; seine Entscheidung steht in seinen Worten im Issue und mit Link unter dem Abschnitt in `docs/leistungstest.md`. Ist der alte Stand rot, klärt die Steuerungssession die Ursache, bevor sie neu misst. Nach der Übernahme:
   - **Markieren:** Die Steuerungssession setzt die Markierung `phasenende-p<n>` auf den Commit in `main`, der den Pull Request übernommen hat, und trägt sie als Beleg ins Phasen-Issue. Eine Markierung wird nie verschoben; ist eine falsch, entscheidet Sebastian.
     ```bash
     git fetch origin main
     git tag phasenende-p<n> <commit>
     git push origin phasenende-p<n>
     ```
2. Alle Abschlusskriterien im Phasen-Issue abgehakt, jedes mit Beleg; Sebastian die Liste zeigen.
3. Externes Review nach `docs/review-leitfaden.md` anstoßen (Vorlage `externes-review.yml`); das Review-Issue verlinkt das Phasen-Issue.
4. **Regel- und Doku-Dateien zählen** (#269): Sind alle blockierenden Befunde behoben, beginnt der Rückblick damit, dass die Steuerungssession eine eigene, frische Session startet, mit dem Link zum Phasen-Issue und dem Verweis auf diesen Punkt als Auftrag. Diese Session liest nur und schreibt ihr Ergebnis nur als Kommentar ins Phasen-Issue: eine Tabelle und Vorschläge zum Einsparen. <!-- R44 -->
   - **Dateien:** `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`, alle Skills unter `.claude/skills/`, die Vorlagen für Issues und Pull Requests unter `.github/` und alle Dateien in `docs/`.
   - **Tabelle:** je Datei die Wörter jetzt und beim Vergleichsstand und wer sie wie oft liest (jede Sitzung, jede Umsetzung, jede Klärung, nur Steuerung, selten). Die Wörter zählt der zweite Befehl, einmal mit `origin/main` und einmal je Vergleichsstand als `<stand>`:
     ```bash
     git fetch origin main --tags
     git -c core.quotePath=false ls-tree -r --name-only <stand> -- CLAUDE.md CONTRIBUTING.md README.md .claude/skills .github/ISSUE_TEMPLATE .github/pull_request_template.md docs |
       while IFS= read -r datei; do echo "$(git show "<stand>:$datei" | wc -w) $datei"; done
     ```
   - **Vergleichsstand:** die Markierung der vorigen Phase, `phasenende-p<n-1>`. Für P1 gibt es keine; am Ende von P2 sind es deshalb zwei Stände: das Ende von P1 (Commit `2a801c7`, mit dem der „Stand“ im `README.md` auf P2 wechselte) und der Stand nach dem Rückbau (Commit `22dfb67`, Übernahme von PR #277).
   - **Vorschläge:** streichen, durch einen Verweis ersetzen, verlagern oder das Lesen eingrenzen; je Vorschlag die Ersparnis in Wörtern, das Risiko und ob Code oder Tests geändert werden müssten. Für `docs/entscheidungen.md` nur Vorschläge, die das Lesen betreffen; die Einträge selbst bleiben (R33).
   - **Entscheidung:** Die Steuerungssession legt Sebastian die Vorschläge vor, und er entscheidet je Vorschlag. Was er annimmt, kommt ins Issue „Aufräumen“ der nächsten Phase (gibt es das noch nicht, beim Phasenstart, Abschnitt 1) oder in ein eigenes Issue.
5. Danach der weitere Rückblick mit Sebastian: was lief gut, was nicht. Dazu aus den Zeilen „Unabhängige Prüfung“ der Pull Requests der Phase bis zu drei häufige Fehlerarten mit je einer Folgerung, mit der Zahl der ausgewerteten Pull Requests und fehlenden Angaben; die gestrichenen oder zusammengefassten Regeln oder der Grund, warum es keine gibt (Regel oben). Neustarts mit dem Issue „Wackelnde Prüfungen“ abgleichen (`gh run list --workflow "Prüfungen" --created ">=<Phasenstart>" --limit 1000 --json attempt,headSha,url`, Versuch über 1; kommen genau 1000 zurück, das offen sagen). Streichungen und neue Erfahrungen kommen als Issue (Skill `issue-anlegen`) und von dort per Auftrag an eine Umsetzungs-Session in `CLAUDE.md`, „Erfahrungen“.
6. Erst danach geht der „Stand“ im `README.md` ebenso per Issue und Auftrag an eine Umsetzungs-Session. Ist er in `main`, das Phasen-Issue schließen.

## 6. Nachtläufe

Geklärte Issues werden über Nacht umgesetzt, damit die Wartezeit in die Nacht fällt (`docs/entscheidungen.md`, 01.01.2027, #479). Alle übrigen Regeln gelten auch nachts, besonders die unabhängige Prüfung, grüne Prüfungen und „Was die KI nie allein entscheidet oder tut“ in `CLAUDE.md`.

**Abends**

- **Liste:** Die Steuerungssession schlägt Issues vor, und nachts läuft nur, was Sebastian abends in seinen eigenen Worten als feste Liste freigegeben hat; nachts kommt keines dazu. <!-- R45 --> Seine Freigabe kommt im Wortlaut als Kommentar ins Phasen-Issue.
- **Je Issue** prüft sie, was Abschnitt 2, „Vor dem Auftrag“, verlangt, und dass im Text „Vorschau: keine.“ steht.
- **Nur in der Probezeit:** Auf der Liste stehen zwei bis drei Issues, die voneinander unabhängig und nicht heikel sind, und jedes startet von `main`. <!-- R46 --> Heikel sind: Code der Rechteprüfung, Datenbankänderungen, neue oder geänderte Pakete, der Prüfablauf auf GitHub samt `pruefen.sh` und die Sperren für die KI. Nicht heikel sind Issues, die nur Tests, die Code-Prüfung (`ruff`) oder Regeltexte ändern.
- **Dateien vergleichen:** Sie stellt fest, welche Dateien die Issues voraussichtlich ändern. Ändern zwei dieselbe, kommt nur eines auf die Liste; ausgenommen sind neue Einträge in `docs/entscheidungen.md`.
- **Vor dem Start** fragt sie den Lauf auf `main` ab (Abschnitt 2) und beginnt nur, wenn er nicht dagegen spricht. Keine andere von ihr gestartete Session arbeitet noch oder wartet in einem Fragefenster, sonst weckt die App sie nachts womöglich nicht. Dann schreibt sie den Stand im Phasen-Issue neu (Abschnitt 4), mit Link zur Freigabe und Nummer der Nacht, damit beides auch nach einem unerwarteten Ende dasteht. Sie erinnert Sebastian: Mac am Netzteil und aufgeklappt, App offen.

**Nachts**

- **Nacheinander:** Jedes Issue läuft in einer eigenen, frischen Session. Der Auftrag lautet „Setze #123 um, nach `CLAUDE.md`, als Nachtlauf nach Skill `phase-steuern`, Abschnitt 6.“
- **Die nächste starten:** Meldet sich eine Session, sieht die Steuerungssession selbst nach. Fertig ist sie, wenn ihr Pull Request auf „bereit“ steht und alle Prüfungen für den letzten Stand grün sind; angehalten hat sie, wenn Frage oder Stand im Issue steht und sie geendet ist. Erst dann startet die nächste. Wartet die Session noch auf GitHub, startet nichts. Eigene Hintergrundaufträge legt die Steuerungssession nachts nicht an (Grund: Abschnitt 2, „In der Claude-Code-Desktop-App“).
- **Probe vor der ersten Nacht:** Dieses Starten probiert sie einmal tagsüber ohne Sebastians Zutun aus, besonders, ob die Rückmeldung auch kommt, wenn die Umsetzung zwischendurch auf GitHub gewartet hat. Womit geprobt wird, schlägt sie vor; Sebastian gibt es vorher in seinen eigenen Worten frei, und dann gelten für die Probe dieselben Ausnahmen wie für eine Nacht. Das Ergebnis kommt als Kommentar ins Phasen-Issue. Klappt es nicht, gelten feste Startzeiten, die sie abends anlegt; jede Session prüft dann beim Start, ob die vorige fertig ist oder angehalten hat, und beginnt sonst nicht. Ihr Auftrag nennt dafür zusätzlich Startzeit und voriges Issue. Startet die App sie verspätet, etwa morgens beim Öffnen, beginnt sie ebenfalls nicht.
- **Anhalten statt fragen:** Bei einer fachlichen Frage oder einer roten Prüfung, die Sebastian beurteilen muss, hält nur das betroffene Issue an: Die Umsetzungs-Session schreibt die Frage mit Möglichkeiten und Empfehlung oder den Stand ins Issue und endet, ohne ein Fragefenster zu öffnen. <!-- R47 --> An einem Fragefenster bliebe sie bis zum Morgen hängen. Ebenso hält sie an, wenn sich erst nachts zeigt, dass das Issue heikel ist. Das nächste Issue startet.
- **Nutzungslimit oder schlafender Mac:** Alles ruht. Morgens stellt die Steuerungssession den Stand fest und macht erst nach Sebastians Wort weiter.

**Morgens**

- **Morgenliste** im Chat der Steuerungssession: grüne Pull Requests in der Reihenfolge zum Übernehmen, offene Fragen mit Empfehlung, was hängen blieb und warum, und Einstellungen, die nur Sebastian machen kann. Offene Fragen stehen zusätzlich im betroffenen Issue. Danach schreibt sie den Stand im Phasen-Issue neu (Abschnitt 4).
- **Übernehmen:** Sebastian übernimmt einzeln; nach jeder Übernahme bringt die KI den nächsten Pull Request auf den Stand von `main` und schickt den Link, sobald alle Prüfungen für diesen Stand grün sind. <!-- R48 --> Das macht die Session, die ihn umgesetzt hat, auf Nachricht der Steuerungssession (`SendMessage`); gibt es sie nicht mehr, eine neue Session für dasselbe Issue. Einen neuen Auftrag vergibt die Steuerungssession erst, wenn die grünen Pull Requests der Nacht in `main` sind.
- **Konflikte:** Treffen sich beim Aktualisieren nur neue Einträge in `docs/entscheidungen.md`, bleiben alle stehen, ebenso ihre neuen Zeilen in der Übersicht. Bei jedem anderen Konflikt, auch an einer bestehenden Zeile der Übersicht, fragt die KI Sebastian.

**Probezeit**

- Sie dauert drei Nächte. Es zählt jede Nacht, in der mindestens ein Issue gestartet ist, auch eine misslungene. Die Zahl steht im Stand des Phasen-Issues, bei den Besonderheiten.
- Nach der dritten Nacht zeigt die Steuerungssession Sebastian: freigegeben, grün geworden, hängen geblieben, Nacharbeit und seine Wartezeit am Morgen. Er entscheidet, ob es dabei bleibt und ob aufbauende und heikle Issues dazukommen. Bis dahin gibt es keine weitere Nacht.
- Ändert sich, was nachts laufen darf, etwa durch diese Entscheidung, prüft die Steuerungssession das Label `nachts möglich` einmal an allen offenen Issues neu.
