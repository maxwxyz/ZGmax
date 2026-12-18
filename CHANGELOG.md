# ZGmax – Änderungshistorie

## Version 1.3 vom 18.12.2026

- Starkes Hineinzoomen in PDF/SVG: Nach „Ausschnitt verschieben“ oder Leeren einer Auswahl zeigte die scharfe Ansicht stellenweise noch den alten Inhalt an der alten Stelle. Behoben; die Lupe lässt die Ansicht nicht mehr dauernd neu zeichnen, ein- und ausgeblendete PDF-Ebenen und eine geänderte Datei werden richtig übernommen.
- Scharfe PDF-Ansicht schneller: Sie entsteht in kleinen Kacheln, ohne die Bedienung aufzuhalten. Beim Verschieben werden nur neu sichtbare Stellen gerendert, beim Zoomen bleibt die vorige scharfe Ansicht stehen, bis die neue da ist.
- Scharfer PDF-Zoom jetzt auch im Vergleich: Neu (B), Blinken, Nebeneinander, Schieber und die Überlagerungen zeigen Linien und Schrift beim starken Hineinzoomen scharf aus den Dateien, in den gewohnten Farben. Wo das Ergebnis B stellenweise anders legt, bleibt das normale Bild – es geht nichts verloren.
- Vergleich: Neue Linien, Maße oder Symbole direkt neben einem verschobenen Objekt fehlten manchmal im Ergebnis oder lagen versetzt. Sie bleiben jetzt blau an ihrer Stelle; das verschobene Objekt wird an alter und neuer Lage grün gezeigt.

## Version 1.2 vom 20.11.2026

- Texterkennung robuster: Jede Erkennung (auch Schriftfeld, Text je Änderung, Tabellen, Diagramm-Achsen) läuft im eigenen Prozess. Stürzt sie ab, läuft das Programm weiter und meldet die übersprungenen Stellen.
- Das Fenster öffnet in der Lage und Größe vom letzten Mal.
- Sicherheit: Eingebettete Zeichnungen aus Projektdateien werden immer im Datenordner abgelegt; alte entpackte Kopien werden nach 30 Tagen entfernt.
- Gelesener Text wird dauerhaft gemerkt und am Inhalt der Datei erkannt: dieselbe Zeichnung ist beim nächsten Öffnen sofort durchsuchbar, auch umbenannt; die Ablage räumt sich selbst auf und wandert mit dem Projekt mit.
- Schriftfeld lesen, Als Tabelle und Text kopieren nutzen den schon gelesenen Text (waagerecht, senkrecht, schräg) statt neu zu erkennen.
- Nach dem Bearbeiten einer Zeichnung (Drehen, Entzerren …) sucht die Textsuche im gezeigten Bild statt im Text der Originaldatei.
- Speichern abgesichert: Exporte entstehen erst vollständig und ersetzen dann die Zieldatei; schlägt das Speichern fehl (Datei geöffnet, kein Platz, keine Rechte), bleibt die alte Datei unverändert und es gibt eine klare Meldung. Vor dem Überschreiben der geöffneten Zeichnung wird nachgefragt.
- Alle Menübefehle haben jetzt eine kurze Erklärung (Tooltip, Statuszeile, Menüreferenz).
- Startseite: Eine Zeichnung in ein Feld legen startet nichts mehr vorzeitig – verglichen wird, sobald beide Felder belegt sind. Beim Hineinziehen einer Datei erscheinen die Ziele „Nur ansehen“, „Alte Zeichnung (A)“ und „Neue Zeichnung (B)“.
- Wer mit der neuen Zeichnung beginnt und später die alte dazunimmt, bekommt die richtigen Rollen (alt = A, neu = B).
- Schwärzungen wirken in allen Ausgaben: auch in „Kopieren wie angezeigt“, im Mehrseitenbericht, in PDF-Kommentaren, der CSV-Liste, der Maßtabelle und bei „Als Tabelle“.
- Lässt sich eine neu gewählte Datei nicht laden, sind Speichern und Berichte gesperrt, bis das angezeigte Ergebnis wieder zu den gewählten Dateien gehört.
- Mehrseitenbericht nutzt den geprüften Stand je Seite (Status, Kommentare, Zonen, Maßstab); ungeprüfte Seiten sind als automatisch gekennzeichnet.
- Ungleiche Seitenzahl: „Alle Seiten vergleichen“ meldet hinzugekommene bzw. entfallene Seiten.
- Prüfprotokoll: erkennt nachträgliche Änderungen an Maß, Lage, Typ und an den Dateien selbst.
- Schließen und Wiederherstellen berücksichtigen auch Markierungen und Prüfstände anderer Seiten.
- Dieselbe Datei als alt und neu (z. B. zwei Seiten) vergleicht und speichert korrekt.
- Einzelne PDF: Eine geänderte Auflösung lädt die Zeichnung neu, Messwerte stimmen wieder.
- Ordnervergleich: gleichnamige Dateien in anderen Formaten oder Unterordnern verdrängen sich nicht mehr, weder bei der Zuordnung noch bei den Ausgabedateien; die Befehlszeile meldet Teilfehler über den Rückgabewert.
- Projekte: Vektorvergleich wird beim Öffnen zuverlässig wiederhergestellt; eingebettete Zeichnungen werden gegen ihre Prüfsumme geprüft; Größengrenzen beim Öffnen; Maßstäbe je Seite bleiben auch auf einem anderen Rechner erhalten.
- „Als Bild speichern“ liefert in Nebeneinander, Schieber und Blinken, was zu sehen ist; Bereichsdruck stimmt auch mit Zuschnitt-Rahmen.
- Excel-Ausgabe: Text mit führendem „=“ bleibt Text. Der Hinweis auf ein sehr großes Blatt bleibt stehen, bis er gelesen ist.
- Texterkennung: Ein hängender Erkennungsprozess wird nach der Zeitgrenze beendet und blockiert nichts mehr.

## Version 1.1 vom 18.11.2026

- Schneller Start per Doppelklick: Das Bild erscheint sofort als Vorschau, während das Programm lädt.
- Läuft ZGmax schon, öffnet ein weiterer Doppelklick die Datei dort in einem neuen Fenster – ohne zweiten Programmstart.
- Schneller beim Start, Laden und Vergleichen: Die Texterkennung im Hintergrund startet erst, wenn das Programm ruht, pausiert während Laden und Vergleich und startet ohne zweite Programmoberfläche.
- Windows: zusätzlich ein Installer (ohne Adminrechte nur für den Benutzer, sonst wahlweise für alle; Dateitypen wählbar; Update durch Darüberinstallieren). Die portable App bleibt.
- Diagramm digitalisieren: Fenster sofort offen (Analyse im Hintergrund), Zoom um die Maus wie im Hauptfenster, scharfe Ansicht bei PDF, Gitter ausblendbar, gestrichelte und strichpunktierte Kurven, umgekehrte Achsen (z. B. 7 → 5) richtig auch im Excel, Excel mit Live-Formeln der Polynome; behoben: zweiter Punkt der y-Achse wurde nicht übernommen.
- Tabelle aus Auswahl erkennt verbundene Zellen (waagerecht, senkrecht, gemischt); Vorschau und Excel zeigen sie verbunden.
- Markierungen: passende Größen-Mauszeiger an den Anfassern, Anfasser in den Seitenmitten (nur in eine Richtung skalieren) und Drehanfasser (Umschalt = 15°-Schritte) – auch im Bild-, PDF-, SVG- und XFDF-Export.
- Ausrichten robuster: zwei Startwerte, der bessere gewinnt – verhindert, dass ein Vergleich je nach Rechner um viele Pixel daneben liegt.
- Windows und Linux: Nicht verfügbare Befehle erscheinen in Menüs und Knöpfen wieder grau (wie am Mac).
- Weniger Speicher: Bilder früher geöffneter Dateien werden freigegeben, wenn A oder B gewechselt wird.
- Behoben: Stempel brachen den Export „PDF mit Anmerkungen“ ab; Abstürze unter Linux und Windows, wenn Texterkennung und eine andere Berechnung gleichzeitig liefen.

## Version 1.0 vom 4.11.2026

- Diagramm digitalisieren: Kurven eines Diagramms (z. B. Federkennlinien) als Wertetabelle und Funktion – Achsen kalibrieren sich per Texterkennung, Kurven werden auch über Kreuzungen verfolgt, farbige Kurven getrennt; Ausgabe als CSV oder Excel mit fertigem Diagramm, als Polynom oder glatte Kurve.
- Tabelle aus einer Auswahl: Zellen aus Linien oder Textlage, bearbeitbar, kopieren (direkt für Excel), als CSV oder Excel speichern, auch über mehrere Seiten zusammenfügen.
- Text kopieren: Text einer Auswahl in Lesereihenfolge, erst in einem kleinen Fenster zum Bearbeiten.
- Textsuche über alle Seiten eines PDFs oder mehrseitigen TIFFs; Enter/F3 springt auf die nächste Seite mit Treffer.
- Texterkennung robuster: zusätzlich schräge und kopfstehende Texte; eine zweite Zeichnung und die Suche warten nicht mehr hinter langen Durchläufen der ersten.
- Vektorisieren: Kreise und Kreisbögen als echte Kreise und Bögen (DXF, SVG, PDF) – im CAD maßlich nutzbar.
- Pfeil: Spitze am Ende (Standard), am Anfang, an beiden Enden oder ohne Spitze – auch in PDF, SVG und XFDF.
- Datei in ein offenes Fenster ziehen zeigt Ziele: in neuem Fenster, stattdessen öffnen, Alt (A) oder Neu (B) ersetzen bzw. damit vergleichen.

## Version 0.9 vom 3.11.2026

- Texterkennung im Hintergrund: Nach dem Öffnen liest ein eigener Prozess mit niedriger Priorität den Text in allen Lagen (auch senkrechte Maße), auch bei ausgeblendeten PDF-Ebenen. Textsuche, „Geänderten Text finden“ sowie „Index und Revisionstabelle prüfen“ sind danach sofort bereit und erkennen nichts mehr selbst; unten rechts zeigt „Text: 60 %“ den Fortschritt. Abschaltbar in den Einstellungen.
- Texterkennung ganzer Seiten schneller (mehrere Kacheln gleichzeitig, Kacheln ohne Text werden übersprungen); ein Absturz der Texterkennung beendet das Programm nicht mehr.
- „Geänderten Text finden“ und „Geänderte Maße finden“ sind eine Funktion: Text und Maßzahlen in einem Durchgang, Knopf direkt über der Änderungsliste. Schon gelesener Text wird wiederverwendet, schon gelesene Änderungen nicht erneut gelesen.
- Vergleich schneller: A1 mit 200 dpi 2,2 s → 1,45 s, A0 mit 300 dpi 3,8 s → 2,2 s (bessere Verteilung auf alle Rechenkerne, schnellere Filter).
- PDF und SVG bleiben beim starken Hineinzoomen scharf: der sichtbare Ausschnitt wird direkt aus der Datei gezeichnet.
- „Index und Revisionstabelle prüfen“: erkennt neue Einträge der Revisionstabelle und warnt, wenn ein Eintrag fehlt oder nicht zum Index passt.
- Sehr große Blätter (z. B. A0 mit 400 dpi): Hinweis beim Öffnen, bei PDF/SVG/DXF mit Knopf für eine geringere Auflösung.
- Neues Fenster „Einstellungen …“ (Strg+,): Darstellung, Sprache, Größe, Name, Text im Hintergrund und alle Einstellungen an einer Stelle.
- Aufgeräumte Oberfläche: Prüfknöpfe erst nach „Prüfen starten“, kurze einheitliche Hinweise in der rechten Leiste, Wolke und Formen teilen sich einen Knopf der Werkzeugleiste, „Vergleichen mit …“ steht im Schild „Ansehen: datei ▾“, sehr schmale Fenster fassen die Ansichten zu „Vergleich ▾“ zusammen.
- Kleinigkeiten: kein Hinweistext mehr in der Statusleiste nach dem Vergleich, kürzere Summenzeile, lesbarere Summen der Markierungen („Längen: 2 (Σ 350 mm) · Wolken: 1“).
- Behoben: Beim Start kam manchmal die Frage nach dem Wiederherstellen, obwohl das Programm normal geschlossen wurde (vor allem unter Windows).
- Texterkennung abgesichert gegen einen Absturz auf Macs mit Apple-Chip („Schriftfeld lesen“).

## Version 0.8 vom 26.10.2026

- Bereiche zuordnen (A ↔ B): Der Rahmen in B muss nur ungefähr passen; das Programm sucht die Stelle selbst – zuerst bei gleichem Maßstab (Verschiebung, kleine Drehung), nur bei Bedarf mit anderem Maßstab. Keine verzerrten Ergebnisse mehr.
- Ecke ziehen mit Umschalt: Seitenverhältnis bleibt (z. B. eingefügte Bilder).
- Zuschnitt und Vergleichs-Ausschnitt stehen im Modus-Schild und lassen sich dort oder per Rechtsklick aufheben.
- Versionsnummer im Fenstertitel; Über-Fenster mit Copyright.
- Behoben: Projekte mit nur einer Zeichnung blieben nach dem Öffnen auf der Startseite.
- macOS: „Über ZGmax“ erscheint wieder (eigenes Fenster mit Programmsymbol).
- Markierungen: die zuletzt eingestellte Größe gilt für die nächsten Pfeile, Nummern usw. (auch nach dem Neustart).

## Version 0.7 vom 25.10.2026

- Dunkles Farbschema: Ordner-Symbole der Startseite („Datei wählen“) sind nach dem Umschalten wieder gut sichtbar.
- Bauen wahlweise ohne Testlauf (--ohne-tests); GitHub-Workflow mit Wahl von Plattform und Tests; Windows-Bau auf GitHub repariert.
- Änderungen: Regler „Feine oder dicke Linien ausklammern“ blendet Änderungen nach der Strichbreite der Linie aus; die Zeichnung bleibt vollständig.
- Entf/Rücktaste löscht die gewählte Änderung auch im Bild und im Prüfrundgang (weiter mit der nächsten, Strg+Z holt sie zurück).
- Eingefügtes Bild: keine Farb- und Werkzeugleiste mehr; „Werkzeug behalten“ nur beim Zeichnen.
- Kontextmenü im Bild: „In die Zwischenablage (wie angezeigt)“; im Speichern-Menü direkt nach „Als Bild speichern“.
- „Prüfen starten“ ist ein normaler Knopf (nicht mehr hervorgehoben).
- Nach dem Vergleich kein blauer Hinweisbalken mehr und die Optionen-Leiste öffnet nicht von selbst.
- Prüfrundgang: Nächste/Vorige folgen genau der Liste (auch mit Strichbreite, Suche, „Konturen und Maße“).
- Geänderte Maße: senkrecht geschriebene Maße in Leserichtung – Maßzahl vor Toleranz (PDF-Text und Texterkennung).
- Bereiche zuordnen verzerrt nicht mehr: verglichen wird ein gleich großer Ausschnitt um die Mitte, Ausrichtung wie gewohnt.
- Neues Werkzeug „Haken“ (unter Nummer): grüne Haken zum Abhaken geprüfter Maße.
- Rahmen, Ellipse und Polygon wahlweise gefüllt (auch in PDF, SVG und XFDF).
- Schwärzen ohne wirkungslose Größe; „Mit Hintergrundfarbe“, beim Bereich „Nur Linien (ohne Hintergrund)“; Marker zeigt seine gelbe Farbe.
- Speichern-Menü je Modus: beim Ansehen ohne Bericht/Liste/Maßtabelle, im Vergleich ohne „Bearbeitete Zeichnung speichern“.
- Bild aus der Zwischenablage öffnen/einfügen ohne Fehler, wenn kein Bild darin ist.
- Hilfe → Dateitypen mit ZGmax öffnen: PDF, Bilder, DXF und Projekte per Doppelklick in ZGmax öffnen (Windows, macOS, Linux; auch portable App).

## Version 0.6 vom 25.10.2026

- Vergleich: Papierausgleich für Scans, Zeichenprüfung für ähnliche Ziffern (z. B. 41.8 → 43.2), Vorschlag zum exakten Vektorvergleich bei PDF, abgelehnte Funde als Zonen übernehmen.
- Manuelles Ausrichten mit zwei oder drei Punkten.
- Texterkennung Deutsch/Englisch (Umlaute, ß, °, ±); Textsuche im PDF-Text oder per Texterkennung, Treffer auch in der neuen Zeichnung.
- Kommentare aus XFDF und PDF-Anmerkungen einlesen und als XFDF speichern; Antworten und Prüfstatus je Person (wie Acrobat und Bluebeam).
- Englische Oberfläche (Systemsprache) und englische Anleitungen; Größe der Oberfläche einstellbar.
- Messen: Maße wie Bemaßung, Maßkette, Summen und Zählungen, Messungen als CSV, Maßstab und Kalibrierung je Seite, CAD-Fang an Mittelpunkten, Ecken, Schnitt- und Endpunkten, Nullpunkt und Koordinateneingabe.
- Zeichenwerkzeuge: Stift, Ellipse, Linie, Linienzug, Polygon, Text direkt im Bild; Werkzeugkasten mit Vorlagen und eigenen Stempeln.
- Ebenen, Zeichnung bearbeiten (Bereich verschieben), durchsuchbares PDF, Vektorisieren (SVG, PDF, DXF), Schwärzen.
- Zuschnitt als verstellbarer Rahmen für Ausgaben; Markierungen einzeln ein- und ausblenden.
- Mehrseitige Dateien: Markierungen und Prüfstand je Seite, Seitenliste mit Anzahl, Seitenwahl oben und Blättern mit Bild auf/ab, PDF mit Anmerkungen und Änderungsbericht über alle Seiten.
- Scans aufbereiten: Hintergrund bereinigen, gerade ausrichten, Foto eines Blatts entzerren.
- Linienfilter: nur Konturen, nur dünne Linien oder eigene Strichbreite – beim Ansehen und im Vergleich; bei Vektor-PDF mit den echten Strichbreiten.
- Änderungsliste: Filter „Konturen und Maße“, Rückgängig auch für Löschen, Status und Kommentare, Neu nummerieren, Rücktaste löscht; Bericht, CSV und Bild enthalten nur die Einträge der Liste.
- Bedienung: Doppelklick auf ein Werkzeug = Werkzeug behalten; Umschalt = waagerecht/senkrecht verschieben, Linie in 45°-Schritten, Kreis, Quadrat; Einrasten an anderen Markierungen; Ansicht wie angezeigt in die Zwischenablage; von der Startseite zurück zur Zeichnung.
- Projekt als Container: Die Zeichnungen werden in die .zgmax-Datei eingebettet und lassen sich mit ihr verschicken; Programmversion im Projekt.
- Ausschnitte merken (Ansicht → Ausschnitte, Strg+D) und mit einem Klick wieder anspringen; Drucken im Maßstab auch für den sichtbaren Ausschnitt oder einen gewählten Bereich, mit Fußzeile.
- Anleitungen: neuer Abschnitt „Alle Menübefehle“, automatisch aus den Menüs erzeugt; Menüpunkt „Zeichnung ansehen“ heißt jetzt „Einzelne Zeichnung öffnen“.
- „Prüfen starten“: ein Knopf sucht die Änderungen, zeigt die erste offene und blendet die Tasten ein; Einführung in drei Schritten beim ersten Start.
- Prüfung abschließen: Prüfer, Ergebnis (freigegeben, mit Auflagen, nicht freigegeben) und Bemerkung als Prüfprotokoll mit Prüfsumme im Projekt und als PDF.
- Maßänderungen als Tabelle (PDF/CSV) mit Maß alt → neu, Toleranz alt/neu (ISO-Passung, ±, Abmaße), Position und Prüfstatus.
- Ordner vergleichen: eigener Stand gegen Lieferanten-Datensatz, alle Seiten, Unterordner, Revisionskennung im Namen ignorierbar; Übersicht (geändert, gleich, nur alt/neu) als Tabelle, PDF und CSV.
- Suchfelder über der Änderungs- und der Markierungsliste.
- Anleitungen mit Bildern, Inhaltsverzeichnis als Seitenleiste und Umschalter Deutsch/Englisch, der im selben Abschnitt bleibt.
- Versionen mit Änderungshistorie (Hilfe → Was ist neu).
- Lizenz AGPL-3.0.
- Behoben: Menüsymbole im hellen Modus, überlappende Haken in Listen, gewählte Änderung ließ sich nicht abwählen, „Vergleich läuft“ beim bloßen Ansehen, angefangene Markierung klebte nach einem abgebrochenen Dialog am Mauszeiger, „Auf Papier einpassen“ beim Drucken in englischer Oberfläche; Knopf „Löschen“ der Bereichsauswahl heißt jetzt „Markierungen entfernen“; Pfeile (→) erschienen in PDF-Berichten als „?“; die Leiste oben lief bei langen Dateinamen über.

## Version 0.5 vom 22.10.2026

- Ausgangsstand: Viewer und Vergleich mit Ausrichtung, Kachel-Feinausrichtung, verschobenen Blöcken und Objekten, Änderungsliste mit Prüfstatus, Markierungen, Messen, Projekt, PDF-Bericht, Stapel und Revisionen, Kommandozeile.
