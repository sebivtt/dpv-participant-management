// Kleine Helfer der Grundgestaltung (#7). Ohne Skript bleibt alles bedienbar (#281); am Handy
// öffnet das Skript das Menü von links, statt ans Seitenende zu springen.
(function () {
  "use strict";

  // Jeder Teil läuft für sich (#327): Bricht einer ab, wirft `part` den Fehler gleich danach außerhalb des Ablaufs
  // neu. So steht er in der Fehlerliste des Browsers (und jeder Rauchtest wird rot), und die übrigen Teile laufen
  // weiter. Was mehrere Teile gemeinsam nutzen, steht außerhalb der Teile; es tut beim Laden selbst nichts, was
  // scheitern kann.
  function part(name, run) {
    try {
      run();
    } catch (error) {
      window.setTimeout(function () {
        throw error;
      });
    }
  }

  // Kurze Seite beim Abmelden (#280): Ihr Formular bringt das Kennungs-Token zu Keycloak und
  // schickt sich sofort selbst ab, damit niemand einen Knopf mehr drücken muss. Ohne Skript
  // bleibt der Knopf. Es steht hier und nicht in der Seite, weil Skripte nur aus Dateien des
  // eigenen Servers kommen sollen (#278). Es steht am Anfang und läuft für sich,
  // damit kein Fehler in einem anderen Teil das Abmelden aufhält.
  part("Abmelden", function () {
    document.querySelectorAll("form[data-sofort-absenden]").forEach(function (form) {
      form.submit();
    });
  });

  // Handy-Menü: Der Browser hält den Fokus im geöffneten Dialog und schließt ihn mit Escape.
  // Dazu kommen: Schließen-Knopf, Antippen daneben und Rückkehr des Fokus auf „Menü“.
  part("Handy-Menü", function () {
    var menu = document.getElementById("menue");
    var openButton = document.getElementById("menue-auf");
    var closeButton = document.getElementById("menue-zu");
    if (menu && openButton && closeButton && typeof menu.showModal === "function") {
      // Ohne Skript springt „Menü“ ans Seitenende zur Liste (#281). Mit Skript gibt es Sprung und Liste
      // nicht mehr, auch wenn das Skript erst nach dem Sprung kommt; der Knopf tritt an die Stelle des Sprungs.
      var jump = document.getElementById("menue-sprung");
      var listBelow = document.getElementById("menue-unten");
      var jumpHadFocus = jump && jump === document.activeElement;
      if (jump) {
        jump.remove();
      }
      if (listBelow) {
        listBelow.remove();
      }
      openButton.hidden = false;
      if (jumpHadFocus) {
        openButton.focus();
      }
      openButton.addEventListener("click", function () {
        menu.showModal();
      });
      closeButton.addEventListener("click", function () {
        menu.close();
      });
      menu.addEventListener("click", function (event) {
        if (event.target === menu) {
          menu.close();
        }
      });
      menu.addEventListener("close", function () {
        openButton.focus();
      });
    }
  });

  // Fehlerseiten (#21): „Zurück“ nur, wenn die vorige Seite eine Seite des Tools war, damit
  // der Knopf nie ins Leere oder auf eine fremde Seite führt. Fremde Seiten nennt der Browser
  // wegen der Referrer-Policy „same-origin“ meist gar nicht; eine fremde Seite kann das aber
  // für sich selbst ausdrücklich erlauben, deshalb wird hier trotzdem verglichen. Der Knopf
  // lädt die vorige Seite neu, wie es die Seite „Formular abgelaufen“ verlangt.
  part("Fehlerseiten", function () {
    var back = document.querySelector("a[data-zurueck]");
    var previous = null;
    try {
      previous = document.referrer ? new URL(document.referrer) : null;
    } catch (error) {
      previous = null;
    }
    if (back && previous && previous.origin === window.location.origin) {
      back.href = previous.href;
      back.hidden = false;
    }
  });

  // Zahl der Zeichen (#215) unter Feldern mit fachlicher Grenze („data-hoechstens“): beim Tippen
  // „12/30“, zu lang rot mit der Meldung „zu lang“ darunter. Nichts wird abgeschnitten, Speichern
  // bleibt möglich; der Server prüft wie bisher. Gezählt wird wie dort (`trimmed()` und `len()` in
  // Python): ohne Leerzeichen am Rand, auch unsichtbare, und je Unicode-Zeichen, sodass ein Emoji
  // eins zählt und ein zerlegter Umlaut zwei. Python kennt \x1c-\x1f und \x85 als Leerraum,
  // JavaScripts \s nicht; deshalb stehen sie hier eigens. Die Zahl ist mit der Eingabe verknüpft,
  // wird aber nicht bei jedem Tastendruck angesagt; die Meldung nur, wenn sie erscheint.
  // Programmgesteuerte Änderungen (Verwerfen, ×) lösen deshalb selbst ein „input“ aus.
  var EDGE_SPACES = /^[\s\x1c-\x1f\x85­᠎​-‍⁠﻿]+|[\s\x1c-\x1f\x85­᠎​-‍⁠﻿]+$/g;

  function describedBy(input, id, linked) {
    var ids = (input.getAttribute("aria-describedby") || "").split(" ").filter(function (each) {
      return each && each !== id;
    });
    if (linked) {
      ids.unshift(id);
    }
    if (ids.length) {
      input.setAttribute("aria-describedby", ids.join(" "));
    } else {
      input.removeAttribute("aria-describedby");
    }
  }

  // Seit #381 auch im mehrzeiligen Textfeld (Beschreibung eines Kreises); das Feld des Editors zählt der Editor selbst.
  part("Zahl der Zeichen", function () {
    document.querySelectorAll("input[data-hoechstens], .a-textfeld textarea[data-hoechstens]").forEach(function (input) {
      var counter = document.getElementById(input.id + "-zahl");
      if (!counter) {
        return;
      }
      var limit = parseInt(input.getAttribute("data-hoechstens"), 10);
      var tooLong = input.getAttribute("data-zu-lang");
      var errorId = input.id + "-fehler";
      var shown = counter.querySelector("[aria-hidden]");
      var spoken = counter.querySelector(".sr-nur");

      function update() {
        var count = Array.from(input.value.replace(EDGE_SPACES, "")).length;
        var over = count > limit;
        shown.textContent = count + "/" + limit;
        spoken.textContent = counter.getAttribute("data-vorlesen").replace("{anzahl}", count);
        counter.classList.toggle("ist-zu-lang", over);
        // Die Meldung „zu lang“ ist dieselbe wie vom Server; andere Fehler am Feld bleiben stehen.
        var error = document.getElementById(errorId);
        if (over && !error) {
          error = document.createElement("div");
          error.className = "invalid-feedback";
          error.id = errorId;
          error.setAttribute("role", "alert");
          error.textContent = tooLong;
          counter.after(error);
        } else if (!over && error && error.textContent.trim() === tooLong) {
          error.remove();
          error = null;
        }
        input.classList.toggle("is-invalid", !!error);
        if (error) {
          input.setAttribute("aria-invalid", "true");
        } else {
          input.removeAttribute("aria-invalid");
        }
        describedBy(input, errorId, !!error);
      }

      input.addEventListener("input", update);
      update();
      counter.hidden = false;
    });
  });

  // Editor (#358, Baustein „Editor“, core/_editor.html): Der Server liefert ein Textfeld mit der Formatierung als
  // Zeichen. Gibt es Trix (vom eigenen Server, nur auf Seiten mit Editor), setzt das Skript an seine Stelle die
  // Knopfleiste aus der Vorlage und Trix; den Text schickt ein verstecktes Feld mit demselben Namen. Die Überschrift
  // ist h3 (der Text steht unter einer Überschrift der Ebene 2), Anhänge und Bilder nimmt der Editor nicht an.
  // Die Knopfleiste ist ein Halt der Tab-Taste, darin wechseln Pfeile, Pos1 und Ende; Enter und Leertaste drücken
  // einen Knopf, danach geht es im Text weiter. Tab im Text rückt nie ein, sondern führt hinaus (nur mit Tastatur
  // bedienbar, E5). Die Zahl der Zeichen zählt wie der Server (`visible_length()` in events/invitation.py): ohne
  // Formatierung und Zeilenumbrüche, je Unicode-Zeichen; über der Grenze wird sie rot, abgeschnitten wird nichts.
  part("Editor", function () {
    var editors = document.querySelectorAll("[data-editor]");
    if (editors.length && window.Trix && window.customElements) {
      window.Trix.config.blockAttributes.heading1.tagName = "h3";
      document.addEventListener("trix-file-accept", function (event) {
        event.preventDefault();
      });
      document.addEventListener("trix-attachment-add", function (event) {
        event.attachment.remove();
      });

    }

    function editorButtons(toolbar) {
      return Array.from(toolbar.querySelectorAll(".a-editor-leiste button"));
    }

    function editorSetStop(toolbar, button) {
      editorButtons(toolbar).forEach(function (each) {
        each.tabIndex = each === button ? 0 : -1;
      });
    }

    // Trix sperrt Knöpfe, die gerade nichts tun können (etwa „Rückgängig“ ohne Änderung), über `disabled`. Ein
    // gesperrter Knopf verlöre dabei den Fokus, und mit der Tastatur stünde man nirgends. Deshalb heißt „gesperrt“ hier
    // `aria-disabled`: Der Knopf bleibt erreichbar, Vorleseprogramme sagen „nicht verfügbar“, und er tut nichts.
    function editorKeepFocusable(button) {
      Object.defineProperty(button, "disabled", {
        configurable: true,
        get: function () { return button.getAttribute("aria-disabled") === "true"; },
        set: function (locked) {
          if (locked) {
            button.setAttribute("aria-disabled", "true");
          } else {
            button.removeAttribute("aria-disabled");
          }
        },
      });
    }

    function editorKeepStop(toolbar) {
      var buttons = editorButtons(toolbar);
      if (!buttons.some(function (each) { return each.tabIndex === 0; })) {
        editorSetStop(toolbar, buttons[0]);
      }
      buttons.forEach(function (each) {
        if (each.hasAttribute("data-trix-attribute")) {
          each.setAttribute("aria-pressed", each.classList.contains("trix-active") ? "true" : "false");
        }
      });
    }

    editors.forEach(function (box) {
      var textarea = box.querySelector("textarea");
      var template = box.querySelector("template[data-editor-leiste]");
      if (!window.Trix || !window.customElements || !textarea || !template) {
        return;
      }
      var id = textarea.id;
      var label = box.querySelector("label[for='" + id + "']");
      var counter = document.getElementById(id + "-zahl");
      var limit = parseInt(textarea.getAttribute("data-hoechstens"), 10);
      var value = document.createElement("input");
      value.type = "hidden";
      value.name = textarea.name;
      value.id = id + "-wert";
      value.value = textarea.value;
      if (textarea.hasAttribute("form")) {
        value.setAttribute("form", textarea.getAttribute("form"));
      }
      var toolbar = document.createElement("trix-toolbar");
      toolbar.id = id + "-leiste";
      toolbar.appendChild(template.content.cloneNode(true));
      editorButtons(toolbar).forEach(editorKeepFocusable);
      // Ein gesperrter Knopf tut nichts, auch nicht mit Maus oder Tippen.
      toolbar.addEventListener("mousedown", function (event) {
        var button = event.target.closest(".a-editor-leiste button");
        if (button && button.getAttribute("aria-disabled") === "true") {
          event.preventDefault();
          event.stopImmediatePropagation();
        }
      }, true);
      var editor = document.createElement("trix-editor");
      editor.id = id;
      editor.className = "a-editor-text";
      editor.setAttribute("input", value.id);
      editor.setAttribute("toolbar", toolbar.id);
      editor.setAttribute("aria-labelledby", label.id);
      editor.setAttribute("spellcheck", "true");
      editor.setAttribute("autocapitalize", "sentences");
      var described = (textarea.getAttribute("aria-describedby") || "").split(" ").filter(function (each) {
        return each && each !== id + "-ohne-skript";
      });
      if (described.length) {
        editor.setAttribute("aria-describedby", described.join(" "));
      }
      if (textarea.getAttribute("aria-invalid") === "true") {
        editor.setAttribute("aria-invalid", "true");
      }
      // Eingefügtes aus Word u. Ä. bringt eingebettete Gestaltung mit (Elemente <style>, Angaben style=…). Trix verwirft
      // sie, liest sie aber erst ein, und das meldet der Browser als Verstoß gegen die Sicherheitsrichtlinie. Deshalb
      // übernimmt das Skript eingefügtes HTML selbst: ohne Gestaltung an Trix, das daraus wie beim Einfügen nur
      // die eigenen Formatierungen macht. Text, Links und Dateien fügt Trix weiter selbst ein; den Rest bereinigt der
      // Server (E7).
      editor.addEventListener("paste", function (event) {
        var data = event.clipboardData;
        var html = data ? data.getData("text/html") : "";
        if (!html || data.getData("URL") || !editor.editor) {
          return;
        }
        event.preventDefault();
        event.stopImmediatePropagation();
        // Nur in den Tags selbst, damit sichtbarer Text wie „style=casual“ bleibt (Befund G2).
        editor.editor.insertHTML(html
          .replace(/<style[\s\S]*?<\/style\s*>/gi, "")
          .replace(/<[^>]*>/g, function (tag) {
            return tag.replace(/\sstyle\s*=\s*("[^"]*"|'[^']*'|[^\s>]*)/gi, "");
          }));
      }, true);
      // Tab rückt in Listen nicht ein: Der Browser führt wie überall zum nächsten Halt (Trix hört danach).
      editor.addEventListener("keydown", function (event) {
        if (event.key === "Tab") {
          event.stopImmediatePropagation();
        }
      }, true);
      var frame = document.createElement("div");
      frame.className = "a-editor-rahmen";
      frame.appendChild(toolbar);
      frame.appendChild(editor);
      textarea.before(value, frame);
      textarea.remove();
      var hint = document.getElementById(id + "-ohne-skript");
      if (hint) {
        hint.remove();
      }

      function count() {
        var text = editor.editor ? editor.editor.getDocument().toString() : "";
        return Array.from(text.replace(/[\r\n]/g, "")).length;
      }

      function update() {
        if (!counter) {
          return;
        }
        var shown = count();
        var number = shown.toLocaleString("de-DE");
        counter.querySelector("[aria-hidden]").textContent = number + "/" + counter.getAttribute("data-hoechstens-text");
        counter.querySelector(".sr-nur").textContent = counter.getAttribute("data-vorlesen").replace("{anzahl}", number);
        counter.classList.toggle("ist-zu-lang", shown > limit);
        counter.hidden = false;
      }

      editor.addEventListener("trix-initialize", function () {
        editorKeepStop(toolbar);
        update();
        // Trix setzt nach jedem Zeichnen die Schreibmarke im Text, auch wenn der Fokus woanders ist. Chrome holt den
        // Fokus dann in den Text und rollt die Seite dorthin, etwa kurz nach dem Laden oder aus der Knopfleiste. Die
        // Schreibmarke setzt Trix deshalb nur, solange der Fokus im Text ist oder das Feld für einen Link offen ist oder
        // sich gerade schließt; sonst merkt es sich die Stelle nur.
        var manager = editor.editorController && editor.editorController.selectionManager;
        if (manager && typeof manager.setLocationRange === "function") {
          var setLocationRange = manager.setLocationRange.bind(manager);
          manager.setLocationRange = function (locationRange) {
            var active = document.activeElement;
            if (linkOpen || (active && editor.contains(active))) {
              return setLocationRange(locationRange);
            }
            if (typeof manager.updateCurrentLocationRange === "function") {
              manager.updateCurrentLocationRange(locationRange);
            }
          };
        }
      });
      // Die Zahl steht gleich da, nicht erst, wenn Trix fertig ist; sonst rutschte die Seite darunter nach.
      if (counter) {
        counter.querySelector("[aria-hidden]").textContent = "0/" + counter.getAttribute("data-hoechstens-text");
        counter.hidden = false;
      }
      editor.addEventListener("trix-change", update);

      // Feld „Adresse“ für einen Link (Vorschau, Sebastian, 26.11.2026): Es schwebt direkt unter dem gewählten Text über
      // allem anderen, wie die Knöpfe beim Fahrtennamen. Ohne Link darin „Link setzen“ und „Verwerfen“, mit Link
      // „Link setzen“ und „Link entfernen“. Trix öffnet und schließt es; das Skript stellt es nur an seinen Platz.
      var linkField = toolbar.querySelector(".a-editor-link");
      function placeLink() {
        if (!linkField || !linkField.hasAttribute("data-trix-active")) {
          return;
        }
        var range = editor.editor.getSelectedRange();
        var start = editor.editor.getClientRectAtPosition(range[0]);
        var end = editor.editor.getClientRectAtPosition(range[1]) || start;
        var area = frame.getBoundingClientRect();
        var box = editor.getBoundingClientRect();
        if (!start) {
          start = end = { left: box.left, bottom: box.top };
        }
        var bottom = Math.min(Math.max(start.bottom, end.bottom), box.bottom);
        var width = linkField.offsetWidth;
        var left = Math.min(Math.max(start.left - area.left, 0), Math.max(area.width - width, 0));
        linkField.style.left = left + "px";
        linkField.style.top = (Math.max(bottom, box.top) - area.top + 6) + "px";
      }
      var linkOpen = false;
      editor.addEventListener("trix-toolbar-dialog-hide", function () {
        requestAnimationFrame(function () {
          requestAnimationFrame(function () {
            linkOpen = false;
          });
        });
      });
      editor.addEventListener("trix-toolbar-dialog-show", function () {
        linkOpen = true;
        var linked = editor.editor.attributeIsActive("href");
        linkField.querySelector("[data-mit-link]").hidden = !linked;
        linkField.querySelector("[data-ohne-link]").hidden = linked;
        placeLink();
      });
      editor.addEventListener("scroll", placeLink);
      window.addEventListener("resize", placeLink);
      new MutationObserver(function () {
        editorKeepStop(toolbar);
      }).observe(toolbar, { subtree: true, attributes: true, attributeFilter: ["class"] });

      // Trix setzt nach dem Zeichnen die Schreibmarke neu; Chrome holt dabei den Fokus in den Text, auch wenn er gerade
      // in der Knopfleiste steht. Nur wer selbst in den Text geht (Tab, Klick, Tippen, ein Knopf), soll dort landen;
      // sonst kommt der Fokus auf den Knopf zurück, auf dem er war.
      var inToolbar = null;
      var leaving = false;
      toolbar.addEventListener("focusin", function (event) {
        if (event.target.matches(".a-editor-leiste button")) {
          editorSetStop(toolbar, event.target);
          inToolbar = event.target;
          leaving = false;
        }
      });
      toolbar.addEventListener("focusout", function (event) {
        if (!event.relatedTarget || !toolbar.contains(event.relatedTarget)) {
          if (event.relatedTarget !== editor || leaving) {
            inToolbar = null;
          }
        }
      });
      editor.addEventListener("focus", function () {
        var back = inToolbar;
        inToolbar = null;
        if (back && !leaving) {
          back.focus();
        }
        leaving = false;
      });
      document.addEventListener("pointerdown", function (event) {
        if (editor.contains(event.target)) {
          leaving = true;
        }
      }, true);
      toolbar.addEventListener("keydown", function (event) {
        var button = event.target.closest(".a-editor-leiste button");
        if (!button) {
          return;
        }
        if (event.key === "Tab") {
          leaving = true;
          return;
        }
        var buttons = editorButtons(toolbar);
        var at = buttons.indexOf(button);
        var next = null;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          next = buttons[(at + 1) % buttons.length];
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          next = buttons[(at - 1 + buttons.length) % buttons.length];
        } else if (event.key === "Home") {
          next = buttons[0];
        } else if (event.key === "End") {
          next = buttons[buttons.length - 1];
        } else if (event.key === "Enter" || event.key === " ") {
          // Trix reagiert nur auf das Drücken der Maus; mit der Tastatur löst das Skript dasselbe aus und kehrt danach
          // mit derselben Auswahl in den Text zurück. „Link“ öffnet das Feld „Adresse“, das dann den Fokus hat.
          event.preventDefault();
          if (button.getAttribute("aria-disabled") === "true") {
            return;
          }
          var range = editor.editor.getSelectedRange();
          button.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true }));
          if (button.getAttribute("data-trix-action") !== "link") {
            leaving = true;
            editor.focus();
            if (button.hasAttribute("data-trix-attribute")) {
              editor.editor.setSelectedRange(range);
            }
          }
          return;
        }
        if (next) {
          event.preventDefault();
          editorSetStop(toolbar, next);
          next.focus();
        }
      });
    });
  });

  // Feld zum Antippen (#180, Zielbild „Mein Profil“): In Ruhe zeigt es den gespeicherten Wert
  // wie eine Angabe; Antippen öffnet die Eingabe mit „Verwerfen“ und „Speichern“. Gespeichert
  // wird wie ohne Skript mit dem Formular, also nur mit „Speichern“ oder Enter. Verwerfen geht
  // mit dem Knopf, mit Escape oder mit Tippen außerhalb. Ohne Skript bleiben Eingabe und
  // „Speichern“ einfach stehen (core/templates/core/_antippfeld.html).
  part("Feld zum Antippen", function () {
    document.querySelectorAll("[data-antippfeld]").forEach(function (box) {
      var rest = box.querySelector("[data-oeffnen]");
      var clear = box.querySelector("[data-leeren]");
      var discard = box.querySelector("[data-verwerfen]");
      var editor = box.querySelector(".a-antippfeld-eingabe");
      var input = editor.querySelector("input");
      var buttons = box.querySelector(".a-antippfeld-knoepfe");
      var label = box.querySelector("label");
      var announcer = box.querySelector("[data-ansage]");
      var counter = box.querySelector(".a-zeichenzahl");
      var saved = box.getAttribute("data-gespeichert") || "";
      var isOpen = false;

      // Erst leeren, dann kurz danach setzen: So sagen Vorleseprogramme auch denselben Satz zweimal an.
      function say(text) {
        announcer.textContent = "";
        window.setTimeout(function () {
          announcer.textContent = text;
        }, 50);
      }

      function show(open) {
        isOpen = open;
        rest.hidden = open;
        editor.hidden = !open;
        buttons.hidden = !open;
        box.classList.toggle("ist-offen", open);
        // Die Zahl der Zeichen (#215) steht nur bei offener Eingabe.
        if (counter) {
          counter.hidden = !open;
        }
        clear.disabled = open ? input.value === "" : saved === "";
      }

      // Der Fehler gehört zur verworfenen Eingabe und verschwindet mit ihr.
      function forgetError() {
        var error = box.querySelector(".invalid-feedback");
        if (error) {
          describedBy(input, error.id, false);
          error.remove();
        }
        input.classList.remove("is-invalid");
        input.removeAttribute("aria-invalid");
        // Eine Fehlermeldung nach gescheitertem Speichern bleibt stehen (#186) und mit der Eingabe verknüpft,
        // ebenso die Zahl der Zeichen.
        var failure = box.querySelector(".a-meldung.ist-fehler");
        if (failure) {
          describedBy(input, failure.id, true);
        }
      }

      // Wie Tippen: Die Zahl der Zeichen und der Knopf × passen sich an.
      function setValue(value) {
        input.value = value;
        input.dispatchEvent(new Event("input"));
      }

      function open() {
        show(true);
        input.focus();
        input.select();
      }

      // Der Fokus geht zurück aufs Feld, außer jemand hat außerhalb etwas anderes angetippt,
      // das den Fokus selbst nimmt, etwa einen Link.
      function close(keepFocusElsewhere) {
        setValue(saved);
        forgetError();
        show(false);
        if (!keepFocusElsewhere) {
          rest.focus();
        }
        say(box.getAttribute("data-ansage-verworfen"));
      }

      rest.hidden = false;
      clear.hidden = false;
      discard.hidden = false;
      box.classList.add("ist-bereit");

      rest.addEventListener("click", open);
      label.addEventListener("click", function (event) {
        if (!isOpen) {
          event.preventDefault();
          open();
        }
      });
      // Leeren löscht nichts selbst: Es öffnet das Feld leer, gelöscht wird erst mit „Speichern“.
      clear.addEventListener("click", function () {
        show(true);
        setValue("");
        input.focus();
        say(box.getAttribute("data-ansage-geleert"));
      });
      input.addEventListener("input", function () {
        clear.disabled = input.value === "";
      });
      discard.addEventListener("click", function () {
        close(false);
      });
      // Escape wirkt auch, wenn der Fokus mit Tab schon aus dem offenen Feld hinaus ist.
      document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && isOpen) {
          event.preventDefault();
          close(false);
        }
      });
      // „pointerdown“ statt „click“: Safari am iPhone meldet ein Antippen von Flächen ohne eigene
      // Funktion (Überschrift, leerer Rand) nicht als Klick. Ob das Angetippte den Fokus selbst
      // nimmt, steht am Ziel fest; Safari gibt angeklickten Knöpfen und Links keinen Fokus.
      // Den Fokus erst danach zurückgeben: Das Antippen selbst nimmt ihn sonst gleich wieder weg.
      document.addEventListener("pointerdown", function (event) {
        if (isOpen && !box.contains(event.target)) {
          close(true);
          if (!event.target.closest("a, button, input, select, textarea, label, [tabindex]")) {
            window.setTimeout(function () {
              rest.focus();
            }, 0);
          }
        }
      });

      // Nach einem Fehler kommt das Feld offen vom Server, nach dem Speichern mit dem Fokus darauf.
      // Scheiterte das Speichern, zeigt der Bildschirm das Feld mit der Fehlermeldung darunter (#186).
      if (box.hasAttribute("data-offen")) {
        show(true);
        if (box.querySelector(".a-meldung.ist-fehler")) {
          input.focus({ preventScroll: true });
          box.scrollIntoView({ block: "center" });
        } else {
          input.focus();
        }
      } else {
        show(false);
        if (box.hasAttribute("data-fokus")) {
          rest.focus();
        }
      }
    });
  });

  // Kurze Meldungen (#186, docs/gestaltung.md): Eine Meldung mit „data-kurz“ (Erfolg oder Information
  // nach einer eigenen Handlung) wandert in den Bereich unten. Dort sagen Vorleseprogramme sie an, ohne
  // dass der Cursor sich bewegt, und nach rund 6 Sekunden verschwindet sie. Solange die Maus über einer
  // Meldung oder der Fokus darin ist, bleiben alle stehen und zählen danach neu. Höchstens drei, die
  // neueste unten. Ohne Skript oder ohne Bereich (Login-Seite) bleibt sie fest, wo sie steht.
  part("Kurze Meldungen", function () {
    var shortArea = document.getElementById("kurzmeldungen");
    var SHORT_TIME = 6000;
    var SHORT_MOST = 3;
    // Erst kurz nach dem Laden einblenden: Vorleseprogramme sagen nur an, was nach dem Bereich selbst
    // dazukommt.
    var SHORT_DELAY = 100;
    var FADE_TIME = 200;
    // Stehen die Meldungen gerade still (Maus oder Fokus darauf)? Nur dann zählen sie danach neu.
    var shortPaused = false;

    function shortOpen() {
      return Array.prototype.slice.call(shortArea.querySelectorAll(".a-kurz:not(.ist-weg)"));
    }

    function shortHeld() {
      return shortArea.matches(":hover") || shortArea.contains(document.activeElement);
    }

    function shortCount(notice) {
      window.clearTimeout(notice.kurzUhr);
      notice.kurzUhr = window.setTimeout(function () {
        shortFade(notice);
      }, SHORT_TIME);
    }

    // Lag der Fokus in der Meldung, geht er dorthin zurück, wo er war, als sie erschien.
    function shortRemove(notice) {
      var hadFocus = notice.contains(document.activeElement);
      window.clearTimeout(notice.kurzUhr);
      notice.remove();
      if (hadFocus && notice.kurzHer && notice.kurzHer.isConnected) {
        notice.kurzHer.focus();
      }
      // Mit der Meldung verschwinden oft Maus oder Fokus aus dem Bereich, ohne dass der Browser es meldet.
      shortGoOn();
    }

    function shortFade(notice) {
      notice.classList.add("ist-weg");
      window.setTimeout(function () {
        shortRemove(notice);
      }, FADE_TIME);
    }

    function shortShow(notice) {
      notice.removeAttribute("role");
      notice.classList.add("a-kurz");
      notice.kurzHer = document.activeElement === document.body ? null : document.activeElement;
      var close = notice.querySelector(".a-kurz-zu");
      close.hidden = false;
      close.addEventListener("click", function () {
        shortRemove(notice);
      });
      shortArea.appendChild(notice);
      var open = shortOpen();
      if (open.length > SHORT_MOST) {
        shortRemove(open[0]);
      }
      if (shortHeld()) {
        shortPaused = true;
      } else {
        shortCount(notice);
      }
    }

    function shortHold() {
      shortPaused = true;
      shortOpen().forEach(function (notice) {
        window.clearTimeout(notice.kurzUhr);
      });
    }

    function shortGoOn() {
      window.setTimeout(function () {
        if (shortPaused && !shortHeld()) {
          shortPaused = false;
          shortOpen().forEach(shortCount);
        }
      }, 0);
    }

    if (shortArea) {
      document.querySelectorAll("[data-kurz]").forEach(function (notice) {
        notice.remove();
        window.setTimeout(function () {
          shortShow(notice);
        }, SHORT_DELAY);
      });
      shortArea.addEventListener("mouseover", shortHold);
      shortArea.addEventListener("mouseout", shortGoOn);
      shortArea.addEventListener("focusin", shortHold);
      shortArea.addEventListener("focusout", shortGoOn);

      // Bausteinkatalog: Knöpfe blenden Beispiele aus Vorlagen ein, mehrere kurz nacheinander.
      document.querySelectorAll("[data-kurz-zeigen]").forEach(function (button) {
        button.addEventListener("click", function () {
          button.getAttribute("data-kurz-zeigen").split(" ").forEach(function (name, index) {
            window.setTimeout(function () {
              var example = document.getElementById(name).content.querySelector("[data-kurz]");
              shortShow(example.cloneNode(true));
            }, index * 700);
          });
        });
      });
    }
  });

  // Gliederung (#189): Ist sie kürzer als der Baum und rollt innen, steht die geöffnete
  // Organisation beim Laden im sichtbaren Teil. Nur die Gliederung rollt, nie die Seite selbst.
  part("Gliederung", function () {
    var outline = document.querySelector(".a-gliederung-rolle");
    var current = outline && outline.querySelector("[aria-current]");
    if (current && outline.scrollHeight > outline.clientHeight) {
      var offset = current.getBoundingClientRect().top - outline.getBoundingClientRect().top;
      outline.scrollTop += offset - outline.clientHeight / 3;
    }
  });

  // Stelle merken (#220): Jeder Dialog hat eine eigene Adresse (#190); Öffnen, Schließen und Speichern laden
  // die Seite neu, und sie stünde danach oben. Deshalb merkt sich die Seite bei jedem Link und Formular, wie
  // weit sie gerollt war, und die nächste Seite stellt das wieder her, aber nur, wenn sie von genau dieser
  // Seite kommt (`document.referrer`) und es um einen Dialog geht: Die neue Seite zeigt einen Dialog (Öffnen,
  // „Suchen“, Ablehnung im Dialog), oder die vorige zeigte einen und die neue ist die Seite darunter
  // (Schließen, Speichern). Eine andere Seite, etwa die neue Veranstaltung, beginnt oben; ebenso, wer eine
  // Seite später über einen Link, die Navigation oder die Adresse öffnet. Gemerkt wird je Tab und nur für
  // den nächsten Seitenwechsel. Ist die Seite kürzer geworden, begrenzt der Browser die Stelle aufs Ende.
  // Ohne Skript springen die Seiten stattdessen zum Abschnitt mit dem Knopf („#abschnitt-…“, core/sections.py);
  // mit Skript fällt diese Sprungmarke weg, bevor die Seite wechselt, damit sie nicht dorthin springt.
  var SPOT_KEY = "dialog-stelle";
  var openDialog = document.querySelector("dialog[data-dialog]");

  function withoutJump(address) {
    var at = address.indexOf("#abschnitt-");
    return at < 0 ? address : address.slice(0, at);
  }

  function pathOf(address) {
    return new URL(address, window.location.href).pathname;
  }

  function rememberSpot() {
    try {
      window.sessionStorage.setItem(SPOT_KEY, JSON.stringify({
        y: window.scrollY,
        title: document.title,
        from: window.location.href.split("#")[0],
        below: openDialog ? pathOf(openDialog.getAttribute("data-schliessen")) : null,
      }));
    } catch (error) {
      // Ist der Speicher im Browser gesperrt, beginnt die Seite oben wie früher.
    }
  }

  function recallSpot() {
    var spot = null;
    try {
      spot = JSON.parse(window.sessionStorage.getItem(SPOT_KEY));
      window.sessionStorage.removeItem(SPOT_KEY);
    } catch (error) {
      return null;
    }
    if (!spot || typeof spot.y !== "number" || document.referrer.split("#")[0] !== spot.from) {
      return null;
    }
    // Gleicher Pfad heißt nicht gleiche Seite: Wer seine Verbandsleitung abgibt, sieht unter „/organisation/“
    // danach die Seite seines Stamms. Der Titel unterscheidet sie; ein Dialog trägt den Titel der Seite darunter.
    if (openDialog || (spot.below === window.location.pathname && spot.title === document.title)) {
      return spot.y;
    }
    return null;
  }

  var spot = null;
  part("Stelle merken", function () {
    spot = recallSpot();

    document.addEventListener("click", function (event) {
      var link = event.target.closest ? event.target.closest("a[href]") : null;
      // Mit Strg, Cmd oder Umschalt öffnet der Link einen neuen Tab oder ein neues Fenster; die Seite hier bleibt.
      if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
        return;
      }
      link.setAttribute("href", withoutJump(link.getAttribute("href")));
      rememberSpot();
    });
    document.addEventListener("submit", function (event) {
      var form = event.target;
      var action = form.getAttribute("action");
      if (action) {
        form.setAttribute("action", withoutJump(action));
      }
      // Ein Knopf mit eigenem Ziel, etwa „Suchen“ im Dialog „… bearbeiten“ eines Bundes (#431).
      var target = event.submitter && event.submitter.getAttribute("formaction");
      if (target) {
        event.submitter.setAttribute("formaction", withoutJump(target));
      }
      rememberSpot();
    });
  });

  // Enter je Feld (#431): Hat ein Dialog mehrere Felder mit eigenem Knopf in einem Formular, wirkt Enter wie der
  // Knopf neben dem Feld, etwa „Speichern“ beim Namen und „Suchen“ darunter. Während eine Eingabe noch
  // zusammengesetzt wird (Wortvorschläge, Akzente), schließt Enter nur sie ab. Ohne Skript entscheidet der Server.
  part("Enter je Feld", function () {
    document.querySelectorAll("form[data-enter-je-feld] .a-textfeld-zeile").forEach(function (row) {
      row.querySelector("input").addEventListener("keydown", function (event) {
        if (event.key !== "Enter" || event.isComposing || event.keyCode === 229) {
          return;
        }
        event.preventDefault();
        row.querySelector("button").click();
      });
    });
  });

  // Dialog (#190): Er kommt offen vom Server und hat eine eigene Adresse. Mit Skript wird er modal: Der
  // Browser hält den Fokus darin, und Escape oder Tippen daneben führen wie × und „Abbrechen“ zurück zur
  // Seite darunter. Ohne Skript liegt er einfach über der Seite.
  part("Dialog", function () {
    document.querySelectorAll("dialog[data-dialog]").forEach(function (dialog) {
      var back = withoutJump(dialog.getAttribute("data-schliessen"));
      if (typeof dialog.showModal !== "function") {
        return;
      }
      dialog.close();
      dialog.showModal();
      var first = dialog.querySelector("[autofocus]");
      if (first) {
        first.focus({ preventScroll: spot !== null });
      }
      function leave() {
        rememberSpot();
        window.location.href = back;
      }
      dialog.addEventListener("cancel", function (event) {
        event.preventDefault();
        leave();
      });
      dialog.addEventListener("click", function (event) {
        if (event.target === dialog) {
          leave();
        }
      });
    });
  });

  // Schalter mit Rückfrage (#359): Er ist ein Link zur Rückfrage; Vorleseprogramme sagen ihn als Schalter an, und
  // einen Schalter bedient man mit der Leertaste. Ein Link kennt nur Enter, deshalb öffnet die Leertaste hier die
  // Rückfrage ebenso, statt die Seite zu rollen. Ohne Skript gehen Enter, Klick und Tippen.
  part("Schalter mit Rückfrage", function () {
    document.querySelectorAll("a[data-schalter-rueckfrage]").forEach(function (link) {
      link.addEventListener("keydown", function (event) {
        if (event.key === " ") {
          event.preventDefault();
          link.click();
        }
      });
    });
  });

  // Zurück aus einem Dialog (#117): Führt der Dialog zur Seite mit der Kennung eines Knopfs in der Adresse
  // („#…“), etwa „Bearbeiten“ bei einer verwalteten Person, bekommt dieser Knopf wieder den Fokus. Ohne
  // Skript beginnt die Tastatur dort, weil der Browser zu ihm springt. Mit gemerkter Stelle (#220) springt
  // die Seite dabei nicht zum Knopf.
  part("Zurück aus einem Dialog", function () {
    if (window.location.hash.length > 1 && !openDialog) {
      var returnTo = document.getElementById(window.location.hash.slice(1));
      if (returnTo && returnTo.matches("a[href], button")) {
        returnTo.focus({ preventScroll: spot !== null });
      }
      // Safari rollt nach dem Laden noch selbst weich zur Kennung in der Adresse, auch nach dem Zurückrollen.
      // Mit gemerkter Stelle fällt die Kennung deshalb aus der Adresse; der Fokus liegt schon auf dem Knopf.
      if (spot !== null) {
        window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
      }
    }
  });

  // „instant“: Bootstrap lässt die Seite sonst weich rollen, und man sähe sie von oben zur Stelle fahren.
  part("Gemerkte Stelle", function () {
    if (spot !== null) {
      window.scrollTo({ top: spot, behavior: "instant" });
    }
  });

  // Adressfeld am Handy (#400): Dort klebt die Kopfleiste oben. Nach „Adresse suchen“ rollte der Browser zum Fokus
  // auf Treffern oder Meldung (`autofocus`), und wo „Straße und Hausnummer“ dann stand, war Zufall, manchmal halb
  // unter der Leiste. Deshalb setzt das Skript den Fokus selbst, ohne zu rollen, und stellt die Seite so, dass die
  // Straße direkt unter der Leiste beginnt; passt so der Anfang der Treffer oder der Meldung nicht ins Bild, rollt es
  // nur so weit, dass er unten im Bild steht, denn der Fokus liegt nie außerhalb (WCAG 2.4.11). Am Ende der Seite hält
  // der Browser früher an; die Straße steht dann tiefer, aber ganz im Bild. Am PC (dort klebt keine Leiste) und im
  // Dialog bleibt es beim Browser, ebenso ohne Skript. Nach „Übernehmen“ gilt der nächste Abschnitt (#410).
  var topbar = document.querySelector(".a-topbar");
  var GAP = 8;
  var stickyTopbar = topbar && window.getComputedStyle(topbar).position === "sticky";
  var addressFocus = document.querySelector(".a-adressfeld [autofocus]");
  var streetInput = addressFocus && addressFocus.closest(".a-adressfeld").querySelector("[name='street']");
  var street = streetInput && streetInput.closest(".a-textfeld");
  part("Adressfeld am Handy", function () {
    if (stickyTopbar && street && addressFocus.matches(".a-adresse-ergebnis") && !addressFocus.closest("dialog")) {
      addressFocus.focus({ preventScroll: true });
      var below = topbar.getBoundingClientRect().bottom + GAP;
      var target = window.scrollY + street.getBoundingClientRect().top - below;
      var resultStart = addressFocus.querySelector(".a-treffer") || addressFocus.firstElementChild || addressFocus;
      target = Math.max(target, window.scrollY + resultStart.getBoundingClientRect().bottom + GAP - window.innerHeight);
      window.scrollTo({ top: target, behavior: "instant" });
    }
  });

  // Ein Feld des Adressfelds mit seiner Beschriftung (der ganze Baustein „Textfeld“) ganz ins Bild holen und nur so weit
  // rollen wie nötig (#410; Befund M1 der unabhängigen Prüfung: nur das Feld ließ am Handy die Beschriftung unter der
  // Kopfleiste): auf der Seite unter der Kopfleiste, wenn sie oben klebt, im Dialog in dessen Fläche. `wanted` ist, wo
  // es oben stehen soll.
  function placeField(field, wanted) {
    var dialog = field.closest("dialog");
    var box = field.getBoundingClientRect();
    var top = dialog ? dialog.getBoundingClientRect().top + GAP : (stickyTopbar ? topbar.getBoundingClientRect().bottom : 0) + GAP;
    var bottom = dialog ? dialog.getBoundingClientRect().bottom - GAP : window.innerHeight - GAP;
    var at = Math.min(Math.max(typeof wanted === "number" ? wanted : box.top, top), bottom - box.height);
    var by = box.top - at;
    if (Math.abs(by) < 1) {
      return;
    }
    if (dialog) {
      dialog.scrollTop += by;
    } else {
      window.scrollTo({ top: window.scrollY + by, behavior: "instant" });
    }
  }

  // Adressfeld: Seite bleibt stehen (#410, BA4). Nach „Übernehmen“ kommt die Seite neu vom Server, mit dem Fokus auf
  // der Straße. Stand die Straße dabei schon im Bild, rollte der Browser nicht zu ihr, und die Seite stand wieder oben.
  // Deshalb merkt sich die Seite beim Klick, wo die Straße im Bild stand, und die neue Seite stellt sie genau dorthin,
  // in der Seite oder im Dialog, aber nur, wenn sie von genau dieser Seite kommt. Stand sie außerhalb des Bilds oder
  // am Handy unter der Kopfleiste, rollt sie nur so weit, dass sie ganz zu sehen ist. Ohne Skript führt „#adressfeld“
  // in der Adresse zum Adressfeld; mit Skript fällt diese Stelle weg, damit der Fokus auf der Straße liegen kann.
  part("Adressfeld: Seite bleibt stehen", function () {
    var STREET_KEY = "adresse-stelle";
    document.querySelectorAll(".a-adressfeld button[formaction*='#adressfeld']").forEach(function (button) {
      button.setAttribute("formaction", button.getAttribute("formaction").split("#")[0]);
    });
    document.addEventListener("submit", function (event) {
      var button = event.submitter;
      var box = button && button.closest ? button.closest(".a-adressfeld") : null;
      var field = box && box.querySelector("[name='street']");
      if (!field || (button.name !== "treffer" && button.name !== "leeren")) {
        return;
      }
      try {
        window.sessionStorage.setItem(STREET_KEY, JSON.stringify({
          top: field.closest(".a-textfeld").getBoundingClientRect().top,
          from: window.location.href.split("#")[0],
        }));
      } catch (error) {
        // Ist der Speicher gesperrt, steht die Straße nur sicher im Bild.
      }
    });
    if (streetInput && addressFocus === streetInput) {
      var streetSpot = null;
      try {
        streetSpot = JSON.parse(window.sessionStorage.getItem(STREET_KEY));
        window.sessionStorage.removeItem(STREET_KEY);
      } catch (error) {
        streetSpot = null;
      }
      var cameFrom = streetSpot && document.referrer.split("#")[0] === streetSpot.from;
      streetInput.focus({ preventScroll: true });
      placeField(street, cameFrom && typeof streetSpot.top === "number" ? streetSpot.top : null);
    }
  });

  // Adressfeld: Enter sucht (#410, BA1 bis BA3, BA9). Enter in Bezeichnung, Straße, PLZ oder Ort (die Felder aus
  // „data-enter-sucht“) wirkt wie „Adresse suchen“, am Handy ebenso die Eingabetaste der Bildschirmtastatur. In den
  // übrigen Feldern bleibt Enter, was der Browser tut: der erste Knopf des Formulars, also „Weiter“ oder „Speichern“.
  // Während eine Eingabe noch zusammengesetzt wird (Wortvorschläge, Akzente), schließt Enter nur sie ab. Ohne Skript
  // bleibt Enter überall „Weiter“ bzw. „Speichern“, gesucht wird über den Knopf.
  part("Adressfeld: Enter sucht", function () {
    document.querySelectorAll(".a-adressfeld[data-enter-sucht]").forEach(function (box) {
      var search = box.querySelector(".a-adresse-suchen");
      var names = box.getAttribute("data-enter-sucht").split(" ");
      if (!search || !search.form) {
        return;
      }
      document.addEventListener("keydown", function (event) {
        var input = event.target;
        if (event.key !== "Enter" || event.isComposing || event.keyCode === 229 || event.shiftKey || event.ctrlKey ||
            event.metaKey || event.altKey || !(input instanceof HTMLInputElement) || input.form !== search.form ||
            names.indexOf(input.name) < 0) {
          return;
        }
        event.preventDefault();
        search.click();
      });
    });
  });

  // Adressfeld: „Adresse leeren“ (#410, BA5 bis BA7, BG3 bis BG5). Den Knopf gibt es, sobald in Straße, PLZ, Ort oder
  // Bundesland etwas steht oder ein anderes Land als Deutschland gewählt ist. Mit Skript leert er die Adresse im
  // Browser, ohne die Seite neu zu laden und ohne Rückfrage: Straße, PLZ, Ort und Bundesland leer, das Land
  // Deutschland, die Koordinaten eines übernommenen Treffers, Treffer und Meldung der Suche und die Fehler an der
  // Adresse weg; die Bezeichnung bleibt. Der Fokus liegt danach auf der Straße. Gespeichert wird erst mit „Weiter“
  // bzw. „Speichern“; an OpenStreetMap geht nichts. Ohne Skript schickt der Knopf das Formular (core/views.py).
  part("Adressfeld: „Adresse leeren“", function () {
    var GERMANY = "DE";
    document.querySelectorAll(".a-adressfeld").forEach(function (box) {
      var clear = box.querySelector(".a-adresse-leeren");
      if (!clear) {
        return;
      }
      function field(name) {
        return box.querySelector("[name='" + name + "']");
      }
      var texts = ["street", "postal_code", "city"].map(field);
      var state = field("state");
      var country = field("country");
      var coordinates = field("coordinates");

      function update() {
        clear.hidden = !(texts.some(function (input) { return input.value.trim(); }) || state.value ||
          (country.value && country.value !== GERMANY));
      }

      clear.addEventListener("click", function (event) {
        event.preventDefault();
        texts.forEach(function (input) {
          input.value = "";
          // Wie Tippen: Die Zahl der Zeichen passt sich an.
          input.dispatchEvent(new Event("input", { bubbles: true }));
        });
        state.value = "";
        country.value = GERMANY;
        country.dispatchEvent(new Event("change", { bubbles: true }));
        if (coordinates) {
          coordinates.value = "";
        }
        var result = box.querySelector(".a-adresse-ergebnis");
        if (result) {
          result.remove();
        }
        box.querySelectorAll(".is-invalid").forEach(function (input) {
          input.classList.remove("is-invalid");
          input.removeAttribute("aria-invalid");
          describedBy(input, input.id + "-fehler", false);
        });
        box.querySelectorAll(".invalid-feedback").forEach(function (error) {
          error.remove();
        });
        update();
        texts[0].focus({ preventScroll: true });
        placeField(texts[0].closest(".a-textfeld"), null);
      });
      box.addEventListener("input", update);
      box.addEventListener("change", update);
      update();
    });
  });

  // Vorschläge beim Tippen (#190, PK-09): Ab drei Zeichen fragt das Skript die Personen aus dem eigenen
  // Bereich ab und zeigt sie in der Trefferliste; darunter wird nicht gesucht und nichts gezählt. Nur die
  // neueste Abfrage zählt; eine ältere Antwort, auch ein späterer Fehlschlag, wird verworfen. „Suchen“ und
  // Enter schicken weiter das Formular ab. Ohne Skript gibt es keine Vorschläge, nur „Suchen“.
  // Scheitert die neueste Abfrage (#378: keine Verbindung, Fehler im Tool oder nach 5 Sekunden keine
  // Antwort), wird die Liste leer und an ihrer Stelle steht die Meldung, die der Server im Dialog mitbringt.
  // Beim Warten bleiben die alten Vorschläge stehen; neu versucht wird erst beim Weitertippen.
  part("Vorschläge beim Tippen", function () {
    var SUGGESTIONS_LIMIT = 5000;
    document.querySelectorAll("form[data-vorschlaege]").forEach(function (form) {
      var input = form.querySelector("input[name='suche']");
      var list = form.parentElement.querySelector("[data-treffer]");
      var failure = form.parentElement.querySelector("template[data-vorschlaege-fehler]");
      var address = form.getAttribute("data-vorschlaege");
      var asked = 0;
      var timer = null;
      if (!input || !list) {
        return;
      }
      list.setAttribute("aria-live", "polite");
      function showFailure() {
        list.innerHTML = "";
        if (failure) {
          list.appendChild(failure.content.cloneNode(true));
        }
      }
      input.addEventListener("input", function () {
        window.clearTimeout(timer);
        var text = input.value.trim();
        var number = ++asked;
        if (text.length < 3) {
          list.innerHTML = "";
          return;
        }
        timer = window.setTimeout(function () {
          var stop = new AbortController();
          var over = false;
          // Nur das Erste zählt: Antwort, Fehlschlag oder Zeitlimit; was danach kommt, ändert nichts mehr.
          function finish(show) {
            if (over) {
              return;
            }
            over = true;
            window.clearTimeout(limit);
            if (number === asked) {
              show();
            }
          }
          var limit = window.setTimeout(function () {
            finish(showFailure);
            stop.abort();
          }, SUGGESTIONS_LIMIT);
          // Als Formular mit Formularschutz, damit der Name nicht in der Adresse und in keinem Protokoll steht.
          fetch(address, { method: "POST", body: new FormData(form), credentials: "same-origin", signal: stop.signal })
            .then(function (response) {
              // Abgelaufene Anmeldung oder abgelaufener Support-Zugang (#92): Statt der Seite in der Liste geht es
              // dorthin, wohin das Tool weiterleitet, etwa zum Login oder zur Seite mit der Meldung nach Ablauf.
              if (response.redirected) {
                finish(function () {});
                window.location.assign(response.url);
                return null;
              }
              if (!response.ok) {
                throw new Error("Vorschläge: " + response.status);
              }
              return response.text();
            })
            .then(function (html) {
              if (html !== null) {
                finish(function () {
                  list.innerHTML = html;
                });
              }
            })
            .catch(function () {
              finish(showFailure);
            });
        }, 200);
      });
    });
  });

  // Prüfung beim Verlassen (#411; so gebaut, dass #299 sie für leere Pflichtfelder nutzen kann). `inputs` sind die
  // Eingaben, bei deren Verlassen geprüft wird. `check()` gibt je Baustein „Textfeld“ oder „Datumsfeld“ (als dessen
  // erste Eingabe) die Meldungen zurück, die jetzt gelten; `known` sind Muster aller Meldungen dieser Prüfung, damit
  // sie von denen des Servers zu unterscheiden sind. Eine Meldung steht im Fehler des Bausteins („…-fehler“), mit
  // allen seinen Eingaben verknüpft, und wird angesagt; der Fokus bleibt, wo er ist. Beim Verlassen zeigt sie, was
  // gilt; beim Tippen nimmt sie nur weg, was nicht mehr gilt, damit nichts aufblinkt, solange man noch tippt. Andere
  // Meldungen vom Server am selben Feld (etwa „Bitte gib den Beginn ein.“) bleiben, bis das Formular abgeschickt ist.
  // `after(leaving)` läuft nach jeder Prüfung, etwa für einen Schalter, der zu einer Meldung gehört.
  var pointerDown = false;
  part("Prüfung beim Verlassen", function () {
    document.addEventListener("pointerdown", function () { pointerDown = true; }, true);
    document.addEventListener("pointerup", function () { pointerDown = false; }, true);
    document.addEventListener("pointercancel", function () { pointerDown = false; }, true);
  });

  function checkOnLeave(inputs, owners, known, check, after) {
    var state = new Map();
    owners.forEach(function (owner) {
      var box = document.getElementById(owner.id + "-fehler");
      var text = box ? box.textContent : "";
      var shown = [];
      known.forEach(function (pattern) {
        text = text.replace(pattern, function (found) {
          shown.push(found);
          return "";
        });
      });
      var block = owner.closest(".a-textfeld");
      state.set(owner, {
        others: text.replace(/\s+/g, " ").trim(),
        shown: shown,
        inputs: Array.from(block.querySelectorAll("input")),
        // Was der Server rot umrandet hat, bleibt es, solange seine übrigen Meldungen dastehen.
        invalid: Array.from(block.querySelectorAll("input.is-invalid")),
      });
    });

    function show(owner, messages) {
      var entry = state.get(owner);
      var errorId = owner.id + "-fehler";
      var box = document.getElementById(errorId);
      var text = [entry.others].concat(messages).filter(Boolean).join(" ");
      var added = messages.some(function (message) { return entry.shown.indexOf(message) < 0; });
      entry.shown = messages;
      if (!text) {
        if (box) {
          box.remove();
        }
      } else {
        if (!box) {
          box = document.createElement("div");
          box.className = "invalid-feedback";
          box.id = errorId;
          owner.closest(".a-textfeld").append(box);
        }
        // Angesagt wird nur, wenn eine Meldung dazukommt; wegfallende sagt niemand an.
        if (added) {
          box.setAttribute("role", "alert");
        } else {
          box.removeAttribute("role");
        }
        if (box.textContent !== text) {
          box.textContent = text;
        }
      }
      entry.inputs.forEach(function (input) {
        var invalid = (input === owner && messages.length > 0) || (!!entry.others && entry.invalid.indexOf(input) >= 0);
        input.classList.toggle("is-invalid", invalid);
        if (invalid) {
          input.setAttribute("aria-invalid", "true");
        } else {
          input.removeAttribute("aria-invalid");
        }
        describedBy(input, errorId, !!text);
      });
    }

    function update(leaving) {
      var now = check();
      owners.forEach(function (owner) {
        var valid = now.get(owner) || [];
        var entry = state.get(owner);
        var next = leaving ? valid : entry.shown.filter(function (message) { return valid.indexOf(message) >= 0; });
        if (next.join("\n") !== entry.shown.join("\n")) {
          show(owner, next);
        }
      });
      after(leaving);
    }

    inputs.forEach(function (input) {
      input.addEventListener("focusout", function () {
        // Verlässt man das Feld mit einem Klick, etwa auf „Weiter“, erscheint die Meldung erst nach dem Klick: Sonst
        // rutschte der Knopf unter der Maus weg, und der Klick ginge ins Leere (gefunden im Rauchtest).
        if (pointerDown) {
          var later = function () {
            document.removeEventListener("pointerup", later);
            document.removeEventListener("pointercancel", later);
            window.setTimeout(function () { update(true); }, 0);
          };
          document.addEventListener("pointerup", later);
          document.addEventListener("pointercancel", later);
          return;
        }
        update(true);
      });
      input.addEventListener("input", function () {
        update(false);
      });
    });
  }

  function exactly(text) {
    return new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  }

  // Datumsprüfungen beim Verlassen (#411, Teil C von #398): Beginn, Ende und ihre Uhrzeiten in „Veranstaltung
  // erstellen“ und im Dialog des Stifts prüft die Seite schon beim Verlassen eines dieser Felder, mit denselben Regeln
  // und Wortlauten wie der Server (`EventForm.clean()` in core/forms.py; docs/entscheidungen.md, 17.11.2026, #379,
  // Nr. 2): Ende vor Beginn, auch am selben Tag mit früherer Uhrzeit; Beginn vor dem heutigen Tag, und zwar dem des
  // Servers („data-heute“), nicht dem der Uhr am Rechner; ab „data-dauer-ab“ Tagen die Nachfrage zur Dauer mit dem
  // Schalter „Ja, die Dauer stimmt“, aber erst, wenn der Beginn stimmt. Beim Bearbeiten zählt wie dort nur, was
  // anders ist als gespeichert („data-gespeichert“). Leere oder unvollständige Felder meldet es nicht (#299); das
  // Feld des Browsers gibt dann keinen Wert. Den Schalter holt es aus der Vorlage „data-dauerfrage“; ändert sich die
  // Zahl der Tage, steht er wieder auf aus. Der Server prüft beim Speichern weiter; ohne Skript kommen die Meldungen
  // erst dann.
  part("Datumsprüfungen beim Verlassen", function () {
    document.querySelectorAll("input[data-dauer-frage]").forEach(function (end) {
      var start = document.getElementById(end.getAttribute("data-beginn"));
      var startTime = start && document.getElementById(start.getAttribute("data-uhrzeit"));
      var endTime = document.getElementById(end.getAttribute("data-uhrzeit"));
      var pair = end.closest(".a-felder-nebeneinander");
      if (!start || !startTime || !endTime || !pair) {
        return;
      }
      var today = start.getAttribute("data-heute");
      var past = start.getAttribute("data-vergangen");
      var beforeStart = end.getAttribute("data-vor-beginn");
      var question = end.getAttribute("data-dauer-frage");
      var limit = parseInt(end.getAttribute("data-dauer-ab"), 10);
      var template = pair.parentElement.querySelector("template[data-dauerfrage]");
      var existing = pair.parentElement.querySelector("input[name='duration_ok']");
      var row = existing ? existing.closest(".a-schalter-zeile") : null;
      var asked = 0;

      // Uhrzeiten ohne Sekunden, wie der Server sie vergleicht (`_whole_minute()`).
      // Ein Datum, das der Server nicht versteht (etwa ein fünfstelliges Jahr), zählt wie ein unvollständiges (Befund B2).
      function value(input) {
        if (input.type === "time") {
          return input.value.slice(0, 5);
        }
        return /^\d{4}-\d{2}-\d{2}$/.test(input.value) ? input.value : "";
      }

      function changed() {
        return Array.prototype.some.call(arguments, function (input) {
          var stored = input.getAttribute("data-gespeichert");
          return stored === null || stored !== value(input);
        });
      }

      function dayNumber(day) {
        var parts = day.split("-");
        return Date.UTC(+parts[0], +parts[1] - 1, +parts[2]) / 86400000;
      }

      function asking(days) {
        return question.replace("{anzahl}", days);
      }

      function check() {
        var found = new Map([[start, []], [end, []]]);
        var from = value(start), to = value(end), fromTime = value(startTime), toTime = value(endTime);
        asked = 0;
        if (from && from < today && changed(start, startTime)) {
          found.get(start).push(past);
        }
        if (!from || !to) {
          return found;
        }
        if (to < from || (to === from && fromTime && toTime && toTime < fromTime)) {
          found.get(end).push(beforeStart);
          return found;
        }
        var days = dayNumber(to) - dayNumber(from) + 1;
        if (!found.get(start).length && days >= limit && changed(start, startTime, end, endTime)) {
          asked = days;
          // Ist genau diese Dauer schon bestätigt, fragt auch der Server nicht mehr (`_ask_duration()`; Befund B1).
          var confirmed = row && row.isConnected && row.querySelector("input");
          if (!(confirmed && confirmed.checked && confirmed.value === String(days))) {
            found.get(end).push(asking(days));
          }
        }
        return found;
      }

      // Der Schalter steht da, solange die Nachfrage gilt; für eine andere Zahl an Tagen wieder auf aus. Beim Tippen
      // fällt er nur weg, wenn die Nachfrage nicht mehr gilt. Er hängt an der Prüfung, nicht an der Meldung: Nach
      // „Adresse suchen“ steht ein schon eingeschalteter Schalter ohne Meldung da (#163, A9) und bleibt so.
      function toggleSwitch(leaving) {
        var current = row && row.isConnected ? row.querySelector("input").value : "";
        if (!leaving || !asked) {
          if (current && current !== String(asked)) {
            row.querySelector("input").checked = false;
            row.remove();
          }
          return;
        }
        if (!row && template) {
          row = template.content.querySelector(".a-schalter-zeile").cloneNode(true);
        }
        if (!row) {
          return;
        }
        var box = row.querySelector("input");
        if (box.value !== String(asked)) {
          box.value = String(asked);
          box.checked = false;
        }
        if (!row.isConnected) {
          pair.after(row);
        }
      }

      checkOnLeave([start, startTime, end, endTime], [start, end],
                   [exactly(past), exactly(beforeStart), new RegExp(exactly(question).source.replace("\\{anzahl\\}", "\\d+"))],
                   check, toggleSwitch);
    });
  });

  // Suchfeld, Spielart „Filter“ (#387, N3, TG9): Für eine Liste, die schon ganz auf der Seite steht (Kennung in
  // data-filtert), filtert das Skript beim Tippen und blendet den Knopf „Suchen“ aus; Enter schickt nichts ab. Zu sehen
  // bleibt jeder Eintrag, dessen Name den Text enthält, mit den Einträgen darüber zur Orientierung (data-ka-ueber);
  // Groß- und Kleinschreibung und Akzente zählen nicht, wie auf dem Server. Ausgeblendete Häkchen bleiben gesetzt.
  function plain(text) {
    return text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("de");
  }

  part("Suchfeld, Spielart „Filter“", function () {
    document.querySelectorAll(".a-textfeld.ist-filter[data-filtert]").forEach(function (box) {
      var field = box.querySelector("input");
      var list = document.getElementById(box.getAttribute("data-filtert"));
      var button = box.querySelector("button");
      if (!field || !list) {
        return;
      }
      if (button) {
        button.hidden = true;
      }
      var none = list.querySelector(".a-ka-keine");
      var entries = Array.prototype.slice.call(list.querySelectorAll(".a-ka-eintrag"));

      function filter() {
        var needle = plain(field.value.trim());
        var shown = new Set();
        entries.forEach(function (entry) {
          var name = entry.querySelector(".a-ka-name");
          if (!needle || (name && plain(name.textContent).indexOf(needle) !== -1)) {
            shown.add(entry);
            (entry.getAttribute("data-ka-ueber") || "").split(" ").forEach(function (token) {
              var above = token && list.querySelector('input[value="' + token + '"]');
              if (above) {
                shown.add(above.closest(".a-ka-eintrag"));
              }
            });
          }
        });
        entries.forEach(function (entry) {
          entry.hidden = !shown.has(entry);
        });
        if (none) {
          none.hidden = shown.size > 0;
        }
      }

      field.addEventListener("input", filter);
      field.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && !event.isComposing) {
          event.preventDefault();
        }
      });
    });
  });

  // Kreisauswahl (#387, Baustein „Kreisauswahl“, core/_kreisauswahl_dialog.html): Ohne Skript schicken × und „Suchen“
  // das Formular des Dialogs ab, und die Seite kommt mit den Häkchen wieder. Mit Skript ändert ein Häkchen gleich die
  // Marken unter „Gewählt:“ und die Zahl an der zugeklappten Liste; unter einer gewählten Organisation steht alles als
  // „mit dabei“ mit Haken und lässt sich nicht einzeln abwählen (Frage 1). Ein × nimmt das Häkchen oder, bei
  // Gewähltem ohne Kästchen, das versteckte Feld weg; der Fokus geht zur nächsten Marke. Gespeichert wird erst mit
  // „Übernehmen“.
  part("Kreisauswahl", function () {
    document.querySelectorAll("[data-kreisauswahl]").forEach(function (box) {
      var marks = box.querySelector(".a-ka-gewaehlt .a-kreismarken");
      var nothing = box.querySelector(".a-ka-nichts");
      if (!marks) {
        return;
      }

      function boxFor(token) {
        return box.querySelector('input[type="checkbox"][value="' + token + '"]');
      }

      function newMark(input) {
        var mark = document.createElement("li");
        mark.className = "a-kreismarke";
        mark.setAttribute("data-ka-token", input.value);
        var symbol = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        symbol.setAttribute("class", "ic");
        symbol.setAttribute("aria-hidden", "true");
        symbol.setAttribute("focusable", "false");
        var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
        use.setAttribute("href", "#i-" + input.getAttribute("data-ka-symbol"));
        symbol.appendChild(use);
        mark.appendChild(symbol);
        var name = document.createElement("span");
        name.className = "a-kreismarke-name";
        name.textContent = input.getAttribute("data-ka-marke");
        mark.appendChild(name);
        if (input.getAttribute("data-ka-zusatz")) {
          var note = document.createElement("small");
          note.textContent = input.getAttribute("data-ka-zusatz");
          mark.appendChild(note);
        }
        var remove = document.createElement("button");
        remove.type = "submit";
        remove.className = "a-kreismarke-weg";
        remove.name = "weg";
        remove.value = input.value;
        remove.setAttribute("form", input.getAttribute("form"));
        remove.innerHTML = '<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-schliessen"></use></svg>';
        var label = document.createElement("span");
        label.className = "sr-nur";
        label.textContent = input.getAttribute("data-ka-entfernen");
        remove.appendChild(label);
        mark.appendChild(remove);
        return mark;
      }

      function markFor(token) {
        return Array.prototype.find.call(marks.querySelectorAll(".a-kreismarke"), function (mark) {
          return mark.getAttribute("data-ka-token") === token;
        });
      }

      function refresh() {
        box.querySelectorAll("details.a-ka-liste").forEach(function (list) {
          var count = list.querySelectorAll('input[type="checkbox"]:checked:not(:disabled)').length;
          var shown = list.querySelector(".a-ka-zahl");
          if (shown) {
            shown.textContent = shown.textContent.replace(/^\d+/, String(count));
            shown.hidden = count === 0;
          }
        });
        if (nothing) {
          nothing.hidden = marks.querySelector(".a-kreismarke") !== null;
        }
      }

      // Unter einer gewählten Organisation: „mit dabei“, Haken, nicht einzeln abwählbar. Was einzeln gewählt ist, bleibt
      // wie es ist, mit Häkchen und Marke, wie der Server es zeigt (TG7; Befund M1 der unabhängigen Prüfung).
      function below(token, included) {
        box.querySelectorAll(".a-ka-eintrag[data-ka-ueber]").forEach(function (entry) {
          if (entry.getAttribute("data-ka-ueber").split(" ").indexOf(token) === -1) {
            return;
          }
          var input = entry.querySelector('input[type="checkbox"]');
          if (input.checked && !input.disabled) {
            return;
          }
          var stillIncluded = included || entry.getAttribute("data-ka-ueber").split(" ").some(function (other) {
            var above = other !== token && boxFor(other);
            return above && above.checked && !above.disabled;
          });
          input.checked = stillIncluded;
          input.disabled = stillIncluded;
          entry.classList.toggle("ist-mit-dabei", stillIncluded);
          var hint = entry.querySelector(".a-ka-mit");
          if (hint) {
            hint.hidden = !stillIncluded;
          }
        });
      }

      // Ein abgewählter Eintrag unter einer gewählten Organisation ist wieder „mit dabei“, wie der Server ihn zeigt
      // (Befund G-D der zweiten Prüfung).
      function rejoin(input) {
        var entry = input.closest(".a-ka-eintrag[data-ka-ueber]");
        var included = entry && entry.getAttribute("data-ka-ueber").split(" ").some(function (other) {
          var above = boxFor(other);
          return above && above.checked && !above.disabled;
        });
        if (included) {
          input.checked = true;
          input.disabled = true;
          entry.classList.add("ist-mit-dabei");
          var hint = entry.querySelector(".a-ka-mit");
          if (hint) {
            hint.hidden = false;
          }
        }
      }

      box.addEventListener("change", function (event) {
        var input = event.target;
        if (!(input instanceof HTMLInputElement) || input.type !== "checkbox" || input.name !== "auswahl") {
          return;
        }
        if (!input.checked) {
          rejoin(input);
        }
        var mark = markFor(input.value);
        var own = input.checked && !input.disabled;
        if (own && !mark) {
          marks.appendChild(newMark(input));
        } else if (!own && mark) {
          mark.remove();
        }
        below(input.value, input.checked);
        refresh();
      });

      marks.addEventListener("click", function (event) {
        var remove = event.target.closest(".a-kreismarke-weg");
        if (!remove) {
          return;
        }
        event.preventDefault();
        var mark = remove.closest(".a-kreismarke");
        var next = mark.nextElementSibling || mark.previousElementSibling;
        var input = boxFor(remove.value);
        if (input) {
          input.checked = false;
          rejoin(input);
          below(input.value, input.checked);
        } else {
          box.querySelectorAll('input[type="hidden"][name="auswahl"]').forEach(function (hidden) {
            if (hidden.value === remove.value) {
              hidden.remove();
            }
          });
        }
        mark.remove();
        refresh();
        var focus = next ? next.querySelector(".a-kreismarke-weg") : input;
        if (focus) {
          focus.focus();
        }
      });
    });
  });

  // Formulare im Bausteinkatalog (#176) zeigen nur das Aussehen und schicken nichts ab.
  part("Formulare im Bausteinkatalog", function () {
    document.querySelectorAll("form[data-nur-ansicht]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
      });
    });
  });
})();
