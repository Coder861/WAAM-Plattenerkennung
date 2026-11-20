# Kameragestützte Erkennung der Aufspannsituation für WAAM-Substratplatten

[English](README.md) | **Deutsch**

[![DOI](https://zenodo.org/badge/1299800773.svg)](https://doi.org/10.5281/zenodo.21441378)

Forschungsprototyp zur kameragestützten Unterstützung des Rüstprozesses einer Wire-Arc-Additive-Manufacturing-Zelle (WAAM). Die Software bestimmt eine nutzbare Fläche auf der Substratplatte in Werkobjektkoordinaten, erkennt markierte Spanneisen und übergibt die erzeugten Geometrien an Rhino für die CAD/CAM-Planung.

> **Projektstatus:** Der assistierte Workflow ist der empfohlene und validierte Betriebsmodus. Die automatische kantenbasierte Konturerkennung ist als experimenteller Entwicklungspfad enthalten und für einen uneingeschränkt robusten Einsatz nicht ausreichend.

<p align="center">
  <img src="media/graphical_abstract.png" alt="Ablauf der kameragestützten Rüsterfassung" width="850">
</p>

## Zielsetzung

Das System unterstützt einen Rüstprozess, bei dem Substratplatten und Spanneisen variabel auf einer Aufspannplatte angeordnet werden. Eine Monokamera erfasst die Szene. ChArUco- und ArUco-Fiducials stellen den geometrischen Bezug her, der für die Transformation von Bildpunkten in das Werkobjektkoordinatensystem erforderlich ist.

Der Softwarestand umfasst:

* intrinsische Kamerakalibrierung über das integrierte Kalibrierfenster;
* ChArUco-basierte Bestimmung der Kamerapose;
* Transformation von Bildkoordinaten in ein ebenes Werkobjektkoordinatensystem;
* assistierte Polygondefinition der nutzbaren Schweißfläche;
* experimentelle automatische Konturerkennung mit Canny-Kanten und probabilistischer Hough-Transformation;
* Erkennung und Orientierungsbestimmung ArUco-markierter Spanneisen;
* JSON-Export und Erzeugung der CAD-Geometrien in Rhino;
* Erzeugung eines entzerrten Referenzbilds zur visuellen Kontrolle im CAD.

## Getestete Umgebung und Voraussetzungen

Die Implementierung ist für Windows ausgelegt, da die Kameraerkennung und -aufnahme DirectShow beziehungsweise Media Foundation sowie `pygrabber` verwenden.

Erforderlich sind:

* eine 64-Bit-CPython-Installation, die mit den in `requirements.txt` angegebenen Paketversionen kompatibel ist;
* eine über OpenCV erreichbare Kamera;
* das gedruckte ChArUco-Referenzboard und die ArUco-Marker der Spanneisen mit den im Quellcode hinterlegten Abmessungen;
* Rhino 8 für den integrierten CAD-Import;
* das jeweilige CAM-Plug-in nur dann, wenn dessen Layerkonventionen und Maschinensimulation genutzt werden.

Rhino, ModuleWorks und weitere kommerzielle CAM-Komponenten sind nicht Bestandteil dieses Repositoriums.

## Installation

Repository klonen und Installationsskript ausführen:

```bat
git clone https://github.com/Coder861/waam-fixture-recognition.git
cd waam-fixture-recognition
install_requirements.bat
```

Das Skript erstellt die lokale virtuelle Umgebung `.venv` und installiert die externen Python-Abhängigkeiten.

Manuelle Installation:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Programmstart

### Eigenständiger Vision-Workflow

```bat
.venv\Scripts\python.exe mainGUI.py
```

### In Rhino integrierter Workflow

`rhinoWAAMContour.py` im Rhino ScriptEditor öffnen oder folgenden Befehl einer Rhino-Schaltfläche beziehungsweise einem Alias zuweisen:

```text
! _-ScriptEditor _Run "C:\path\to\waam-fixture-recognition\rhinoWAAMContour.py"
```

Das Rhino-Skript startet die externe Vision-GUI mit der lokalen virtuellen Umgebung. Nach dem Export liest Rhino die Datei `data.json` ein und erzeugt die Geometrien der Substratplatte und der erkannten Spanneisen.

### Standalone-Spannmittelbibliothek

Die eigenständige Spannmittelverwaltung (Schritte 1–5 und Vorbereitung des Bildtests 6a) ist separat startbar:

```powershell
.\.venv\Scripts\python.exe clamping_management.py
```

Im Hauptfenster öffnet **Spannmittel → Verwalten** denselben externen Editor. Eine bereits laufende Instanz derselben Bibliothek wird nach vorn geholt; ein minimiertes Fenster wird wiederhergestellt. Ungespeicherte Änderungen bleiben dabei erhalten. Der Editor kann nach Schließen des Hauptfensters weiterlaufen. Beide Programme behalten ihre eigene GUI-Ereignisschleife; das MainGUI wartet nicht auf den Editor.

Ein noch mit einer früheren Version gestartetes Editorfenster einmal speichern und schließen, bevor die neue Instanzverwaltung verwendet wird. Laufende ältere Prozesse werden nicht nachträglich aktualisiert oder automatisch beendet.

Für einen **separaten Rhino-8-Button** das Skript `rhinoClampingManagement.py` verwenden. Im Buttoneditor folgendes Makro mit dem tatsächlichen Projektpfad eintragen:

```text
! _-ScriptEditor _Run "C:\path\to\waam-fixture-recognition\rhinoClampingManagement.py"
```

Das Startskript verwendet Rhino-Python 3 und Eto ausschließlich für den Start-/Fehlerhinweis. Es startet die projektlokale `.venv` und installiert/importiert keine Qt-/CAD-Pakete in Rhino. Auch wiederholte Aufrufe aus Rhino oder der Konsole aktivieren die vorhandene Editorinstanz. Der erste Start öffnet die gespeicherte Bibliothek `clamping_library/library.json`; ein erneuter Aufruf lädt sie nicht über einen laufenden Entwurf hinweg neu. Für bewusstes Neuladen gibt es weiterhin die Schaltfläche im Editor.

Die lokale Instanzkennung ist an den kanonischen Bibliothekspfad gebunden und durch eine Start-Sperre gegen gleichzeitiges Öffnen geschützt. Startprobleme erscheinen im aufrufenden GUI; das zugehörige Protokoll liegt im Windows-Temp-Ordner unter `waam-clamping-<Projektkennung>.log`. Der optionale Konsolenparameter `--library "<Pfad>"` öffnet eine andere Bibliothek mit eigener Instanz. Diese Funktion übergibt keine Mess- oder CAD-Daten.

Die zusätzlichen direkten Abhängigkeiten `PySide6-Essentials`, `pyvista`, `pyvistaqt`, `cadquery` und `vtk` stehen in `requirements.txt`. Das Haupt-GUI bleibt bei Tkinter.

Mit **Test-Spannbock laden** werden `Spannbock_Bock.STEP` und `Spannbock_Spannbacke.STEP` aus dem Projektordner als gemeinsames Spannmittel **Spannbock** geladen. Die Komponenten stehen unterhalb dieses Eintrags. Ein Gruppenklick zeigt das gesamte Spannmittel; Häkchen erlauben gemeinsames oder einzelnes Ausblenden. Rechts neben dem Typnamen zeigt die Spalte **ArUco** das kleine Bild des definierten Markers und seine ID, bei fehlendem Marker einen Strich. Der Tooltip nennt Dictionary, ID und Breite; das Symbol ist kein Druckvorlage-Maßstab. Die Anzeige aktualisiert sich beim Übernehmen und Entfernen eines Markers. Der Suchfilter durchsucht Gruppen, Komponenten und Marker-IDs.

Mit **Neu** wird ein leerer Typ angelegt. **Komponenten hinzufügen** importiert eine oder mehrere STEP-/STL-Dateien in das ausgewählte Spannmittel. Die gemeinsamen CAD-Quellkoordinaten bleiben erhalten; STEP wird nach mm konvertiert, bei STL wird die Quellmaßeinheit ausdrücklich gewählt. Name und Notizen sind bearbeitbar; **Duplizieren** kopiert eine ganze Gruppe mit neuen internen Kennungen. **Löschen** entfernt den ausgewählten Typ oder die ausgewählte Komponente nach Rückfrage. Referenzierte Auflage-/Markerträger müssen zuerst umgeordnet werden. Die ursprünglichen Dateien werden nicht gelöscht.

**Bibliothek speichern** schreibt `clamping_library/library.json` und kopiert Quelldateien nach `clamping_library/geometries/`. Es werden versionierte Metadaten, explizite mm-Einheiten, relative Pfade und Prüfsummen gespeichert. Beim Neustart wird die Bibliothek wieder geladen. Änderungen bleiben bis zum Speichern im Speicher; **Neu laden / Verwerfen** und das Schließen berücksichtigen ungespeicherte Änderungen. Externe Änderungen an der Bibliothek werden beim Speichern erkannt. Nicht mehr referenzierte CAD-Assets werden nicht automatisch gelöscht. Der Ordner `clamping_library/cache/` enthält entbehrliche Vorschauen und ist von Git ausgeschlossen.

Bedienung der 3D-Ansicht: mit der linken Maustaste ziehen zum Drehen, Mausrad zum Zoomen. Pan ist mit Shift + linkem Ziehen, mittlerer Maustaste oder der Schaltfläche **Pan** und linkem Ziehen verfügbar. **Gesamtansicht** setzt die Ansicht zurück. **Kanten** schaltet bei STEP die abgetasteten CAD-Kanten, bei STL die erkannten Rand-/Knickscharfkanten ein/aus; es wird nicht das vollständige Dreiecksnetz überlagert.

**Zwei-Punkt-Messung:** STRG gedrückt halten und zwei sichtbare Oberflächenpunkte kurz anklicken, oder den Messmodus aktivieren und zweimal links klicken. Linkes Ziehen dreht die Ansicht auch im Messmodus und setzt dabei keinen Punkt. Angezeigt werden räumlicher Abstand und vorzeichenbehaftete Differenzen ΔX/ΔY/ΔZ in mm im aktuellen Bezugssystem. Ein dritter gültiger Klick beginnt eine neue Messung. Hintergrund, Achsen, Bezugsebene und Marker-/Kantenüberlagerungen liefern keine eigenen Messpunkte. Modell-, Lage- oder Sichtbarkeitsänderungen löschen die Messung. Gemessen wird auf dem tessellierten Vorschau-Mesh, ohne automatisches Einrasten auf exakte CAD-Kanten; die Anzeige ist kein Nachweis realer Messgenauigkeit.

**Verstellbare Spannbacke:** Im Baum die Backe auswählen und im Reiter **Teilkomponenten** „Linear verschiebbar“ aktivieren. Die Achse X/Y/Z bezieht sich auf das ursprüngliche gemeinsame CAD-System. Weg ab CAD-Ausgangslage in mm eingeben, optional Min-/Max-Grenzen festlegen und **Führung / Grenzen übernehmen** wählen. Anschließend aktualisiert die Wegangabe die Vorschau direkt. Die Quelle bleibt unverändert; die Führung und der aktuelle Weg werden als Parameter gespeichert. Grenzen sind vom Benutzer festzulegen und ersetzen keine Kollisionsprüfung. Der aktuelle Weg beschreibt eine manuell eingestellte Konfiguration, keine automatisch gemessene Backenstellung. Er ist zunächst eine gespeicherte Vorbelegung des Typs; später erkannte Exemplare benötigen jeweils ihren eigenen Stellungswert.

Die Reiterfolge lautet **Teilkomponenten → 1–2 Marker → 3–5 Auflage / Ursprung → Informationen**. **Informationen** bündelt Name, Notizen, Typkennung und Geometrie. **Teilkomponenten** enthält einen auswählbaren Baugruppenbaum, z. B. Spannbock → Bock → Spannbacke. Rechts erscheint die Führung der gewählten Komponente; **Untergeordnet unter** ändert die organisatorische Zuordnung. Sie vererbt keine Bewegungen: Führungen bleiben wie bisher unabhängig im ursprünglichen CAD-System. Bei alten Bibliotheken wird eine bewegliche Komponente einem eindeutig vorhandenen festen Grundkörper zugeordnet; ohne eindeutige Basis bleiben die Teile gleichrangig. Geometrie und Markerpose ändern sich dadurch nicht.

Die Schritte sind eingerahmte Bereiche. In Schritt 1 Dictionary, ID, Breite und **Trägerdicke** mit **Definition übernehmen** anwenden. Schritt 2 platziert den Marker numerisch oder über das Flächensymbol neben XYZ. Bereits definierte Marker folgen bestätigten XYZ-/Winkelwerten und Trägerwechseln sofort; **Marker übernehmen** ist nicht zusätzlich erforderlich. Schritt 3 bestimmt den Bezug, daneben wählt Schritt 4 die Auflage. Schritt 5 heißt **Im MainGUI testen**: **Bildtest aktiv** und **Montage / Bildtest übernehmen** geben lediglich den Typ für den separaten MainGUI-Bildtest frei; sie starten keine Messung. Danach **Bibliothek speichern**. Geometrie-/Markeränderungen deaktivieren diese Freigabe wieder. Tooltips an **?** und Controls enthalten echte Zeilenumbrüche; die Formulare benötigen keine Scrollbereiche.

Die Auflagewahl zeigt sofort eine transparente runde Spannplatte als **schematisches Symbol**. Form, Durchmesser und dargestellte Spannplattendicke sind keine neuen Zellenmaße. Bei Substratauflage erscheint zusätzlich eine rechteckige Platte; **Dicke (Vorschau)** legt nur deren angezeigten Z-Abstand fest. Ohne Eingabe ist auch diese Dicke ausdrücklich schematisch. Der Sitzungswert wird nicht gespeichert oder an die Messpipeline übergeben. Bei Offsetmontage bleibt nur die Spannplatte mit einem signierten **ΔZ** zur Kontaktfläche. Positive Offsets lassen das Spannmittel darüber schweben, negative führen unter die Oberfläche. Alle Hilfsplatten sind nicht auswählbar und werden keine Bibliothekskomponenten, Masken oder CAD-Ausgaben. Darstellung in F-mm, Kontaktfläche bei F-Z = 0.

Die Vorschauleiste verwendet Symbole für Kanten (Würfel), Zwei-Punkt-Messung (Lineal), Pan (Hand mit Doppelpfeil), Messung löschen (Lineal mit rotem X) und rechts Gesamtansicht. Tooltips und zugängliche Namen erklären jedes Symbol.

**3–5 Auflage / Ursprung:** Im Spannbockmodell ist die **untere Kontaktfläche** gemeint, mit der der Bock auf der viereckigen Spannplatte steht. Diese Fläche ist lokal F-Z = 0; bei direkter Montage fällt sie im realen Aufbau mit der **Oberseite der Spannplatte** zusammen. +Z zeigt von der Platte in den Spannbock. Die Plattendicke gehört nicht als zusätzlicher Z-Wert in diese lokale CAD-Bezugseingabe. Der XY-Ursprung ist frei wählbar; passt das CAD-System bereits, kann der Bezug ohne numerische Änderung übernommen werden. Die tatsächliche Kontaktebene und +Z-Richtung bleiben für die Höhenberechnung erforderlich.

Der Spannmittelbezug F wird als Position und Orientierung im ursprünglichen CAD-System G festgelegt. Numerische Werte mit **Bezug übernehmen** anwenden. Alternativ **3 Auflagepunkte wählen** und drei Punkte dieser ebenen Unterseite einer festen Komponente anklicken: P1 ist der Ursprung, P1→P2 bestimmt +X, das Kreuzprodukt mit P3 bestimmt +Z. Die Punkte müssen auf derselben Komponente und Ebene liegen und dürfen nicht kollinear sein. **+Z umkehren** korrigiert die Richtung. Der gewählte XY-Ursprung ist nicht automatisch der WOKS-Nullpunkt. Die dargestellte Ebene ist schematisch und besitzt keine zugesagten Spannplattenmaße. Eine als Auflageträger gewählte Komponente kann nicht gleichzeitig verschiebbar sein. Auswahl mit Esc abbrechen.

Der Fortschritt **0/3 → 3/3** und Ablehnungsgründe stehen direkt unter der Vorschau; gültige Punkte sind mit P1/P2 beschriftet. Nach dem dritten Punkt wird die gesamte Gruppe automatisch im neuen Bezug ausgerichtet und in der Gesamtansicht gezeigt. Das funktioniert auch bei räumlich verdrehter Ausgangsgeometrie. Doppelte Punkte werden ignoriert; bei einem kollinearen dritten Punkt bleiben die ersten beiden erhalten. Wenn eine angeklickte Komponente als beweglich eingetragen ist, erklärt ein Dialog den Konflikt und öffnet auf Wunsch **Teilkomponenten**. Für einen festen Bock dort **Linear verschiebbar** deaktivieren und **Führung / Grenzen übernehmen** wählen; dabei entfällt dessen bisheriger Verfahrweg. Eine gewünschte Backenführung an der Spannbacke anlegen. Danach die Drei-Punkt-Auswahl neu starten. Eine Führung wird durch den Hinweisdialog nicht automatisch geändert.

**1–2 Marker:** Dictionary, ID, Markerbreite ohne weißen Außenrand und gesamte Dicke bis zur Druckfläche selbst festlegen. XYZ beschreibt die **Mitte der unteren Trägerfläche** im Spannmittelbezug F; +Z zeigt zur Druckfläche. Diese liegt um `thickness_mm` entlang der lokalen Normale darüber. Der einfache 3D-Trägerkörper hat dieselbe Breite wie der Marker; abweichende Außenränder werden noch nicht modelliert. Das Flächensymbol übernimmt Punkt, Normale und Trägerkomponente; ein definierter Marker wird sofort platziert. Bei beweglichem Träger folgt der Marker dessen Weg; eine Ursprungsänderung erhält die physische CAD-Marker-Beziehung. Die Statushöhe `h` beschreibt die **Druckfläche einschließlich Dicke**. Bei bisher bereits an der Druckfläche gemessenen Koordinaten eine neue Dicke nicht doppelt einrechnen. Altdefinitionen haben Dicke 0 mm und behalten ihre Pose. Geneigte bzw. nach unten gerichtete Marker werden angezeigt und für den horizontalen Bildtest abgewiesen. Eine tatsächlich schiefe Montage bei horizontaler Definition wird nicht zuverlässig aus dem Bild erkannt; Breiten-/Kantenabweichungen im Prüfbericht sind unspezifische Hinweise.

Für die **direkte Montage auf der permanenten Spannplatte** zeigt der Editor zusätzlich `WOKS-Z der Markermitte = 20 mm + h`, mit `h` als lokaler Höhe über der unteren Kontaktfläche. Beispiel: h = 65 mm ergibt WOKS-Z = 85 mm. Die 20 mm stammen aus dem bisherigen Zellenmodell (`SPANNPLATTE_HEIGHT = 0.020 m`), nicht aus einer neuen Messung. Sie entsprechen der bisher modellierten Spannplattenoberseite; tatsächliche Plattenhöhe und WOKS-Bezug müssen zum Aufbau passen. Der gemeinsame Wert liegt in `workcell_geometry.py` und wird von Editor und Vision-Pipeline verwendet. Die Höhe wird genau einmal an dieser Bezugsgrenze addiert; die lokale Markerpose und die gespeicherte CAD-Referenz bleiben unverändert. Eine geneigte Markerfläche benötigt weiterhin ein geeignetes Pose-/Ebenenmodell.

Diese Montageannahme enthält **keine** zusätzliche Platte oder Auflage auf einem Substrat. Die bisherige Spanneisenpipeline behält ihren eigenen Bezug zur Schweißoberfläche: Spannplattenhöhe + Substratdicke + bestehender Markeraufbau. Eine zusätzliche Spannplatte und eine veränderte ChArUco-Montage werden später als bewusste Aufbau-/Referenzänderung behandelt. Die feste Spannplatte wird hier noch nicht als zusätzlicher Bibliothekseintrag verwaltet.

Die Bibliothek verwendet Schema 5 mit `Rz @ Ry @ Rx` (Grad), Bewegungsachse im CAD-System und mm-Translationen. Neu sind `components[].parent_component_id` (organisatorische Hierarchie), `marker.thickness_mm` und `marker_pose_origin = carrier_contact_center`. Montagebezug, Aktivierung und `image_test.offset_mm` bleiben erhalten. Schema 1–4 werden ohne automatisches Schreiben gelesen; alte Marker haben Dicke 0 mm. Erst bewusstes Speichern schreibt Schema 5. Auflage-/Definitionsänderungen zuerst übernehmen; auch live geänderte Platzierungen anschließend mit **Bibliothek speichern** sichern. Quellgeometrien werden nicht umgeschrieben.

Schritt 5 verbindet den **Start** aus MainGUI/Rhino mit dem Editor. Schritt **6a** ergänzt jetzt eine eigenständige Bildprüfung der Bibliotheksdefinitionen im MainGUI; produktive Maskierung (6b) und Rhino-Modellübergabe (6c) folgen erst nach ihrer Prüfung. Die bisherigen Analysebuttons heißen **Assistiert (Bestand)** und **Auto (Bestand)** und verwenden weiterhin ihre bisherigen Konturen. Der neue Bildtest verwendet ausschließlich die aktivierten Bibliothekseinträge, ohne Rückfall auf diese Konturen. Die Kamerafunktionen folgen separat.

### Bibliothek im Kamerabild prüfen – Schritt 6a

MainGUI und Editor nach dem Update einmal neu starten. Im Editor pro zu prüfendem Spannmittel:

1. Unter **1–2 Marker** Dictionary, ID, Markerbreite und Trägerdicke mit **Definition übernehmen** festlegen, dann die untere Trägerfläche in Schritt 2 live platzieren. Für einen geometrisch korrekten Messbetrieb müssen diese Angaben zur realen Montage passen; Hardwaremaße werden nicht automatisch ergänzt.
2. Unter **3–5 Auflage / Ursprung** die Kontaktfläche festlegen, in Schritt 4 **Spannplatte**, **Substrat** oder **Offset von Spannplatte** wählen. Bei Offset den Wert in mm eintragen; in Schritt 5 **Bildtest aktiv** einschalten. **Montage / Bildtest übernehmen** wählen.
3. **Bibliothek speichern**. Geometrie-, Marker-, Bezugs- und Wegänderungen deaktivieren den Bildtest wieder; danach bewusst erneut aktivieren. Kopien sind zunächst inaktiv. Gleiche aktive Dictionary-/ID-Zuordnungen an unterschiedliche Typen werden abgewiesen.
4. Im MainGUI ein Bild mit passender intrinsischer Kalibrierung und sichtbarem Szenen-ChArUco-Board aufnehmen. **Spannmittel → Bibliothek im Bild prüfen** wählen und die tatsächliche Substratdicke in mm eingeben. Die im Projekt vorhandene Nutzereinstellung `USE_TEST_IMAGE = True` lädt weiterhin das bestehende Testbild; für Aufnahmen des aktuellen Aufbaus den Testbildmodus wie bisher deaktivieren.

Für den vom Nutzer gewünschten grundlegenden Funktionstest bleibt das vorhandene Testbild ausdrücklich die Grundlage, auch wenn dessen Spannmittel nicht mit den Bibliotheksmodellen übereinstimmen. Dabei werden Marker-/Boarderkennung, Typzuordnung, Berechnung, Überlagerung und Prüfbericht getestet; räumliche Übereinstimmung und reale Messgenauigkeit werden so noch nicht bewertet.

Die Prüfung läuft im Hintergrund; Kamera-/Analysebedienung ist bis zum Abschluss gesperrt, die GUI bleibt ansprechbar. Sie lädt den gespeicherten Bibliotheksstand bei jedem Aufruf neu. Änderungen im noch ungespeicherten Editorentwurf werden nicht übernommen. Die Modellkonturen und Spannmittelachsen erscheinen im entzerrten Vollauflösungsbild; Previewzoom verändert keine Messkoordinaten. Ein wiederverwendetes Prüfberichtfenster zeigt Marker-/Spannmittelpositionen in WOKS-mm, Winkel, verwendete Markerhöhe, gespeicherte Backenwege, Markerbreite Soll/rückgerechnet und die vier rückgerechneten Kantenlängen. Große Abweichungen dienen der Fehlersuche, eine Genauigkeitstoleranz wird nicht behauptet.

Pro bekannter Markerhöhe wird die vorhandene `getWorkPlaneHomography(z)` verwendet; gleiche Höhen teilen sich eine Matrix innerhalb derselben Aufnahme. Markermitte wird aus den rückprojizierten Ecken gebildet, der Montageversatz samt Verdrehung genau einmal berücksichtigt. Direkte Montage: Marker-Z = 20 mm + lokale Markerhöhe. Substratauflage: Marker-Z = 20 mm + eingegebene Substratdicke + lokale Markerhöhe. **Offset von Spannplatte:** Marker-Z = 20 mm + Offset + lokale Markerhöhe. Ein positiver Offset hebt die Kontaktfläche, ein negativer senkt sie relativ zur Spannplattenoberseite. Er verschiebt die Auflage im WOKS; die lokale CAD-/Markerpose bleibt erhalten. Substratdicke wird im Offsetmodus nicht zusätzlich addiert. Ein gespeicherter Offset ist in den beiden anderen Modi unwirksam. Unter `derived_marker_height` werden die lokale Höhe und bei direkter bzw. Offsetmontage zusätzlich die berechnete absolute Höhe mit der zugrunde liegenden 20-mm-Aufbaureferenz gespeichert; bei Substratauflage bleibt der absolute Bibliothekswert offen, bis die Dicke der Aufnahme bekannt ist. Die Laufzeit berechnet aus den führenden Posen/Montageangaben neu und vertraut keinem unabhängig editierten abgeleiteten Wert. Der Prüfbericht nennt Montageart und ggf. den angewendeten Offset.

Unterstützt sind zunächst `DICT_5X5_100` und horizontal nach oben gerichtete Markerflächen; Z ist vorgegeben, Roll/Pitch werden nicht aus dem Bild bestimmt. Die Backenstellung wird aus der gespeicherten manuellen Konfiguration übernommen, nicht automatisch erkannt. Mehrere Exemplare derselben Typ-ID bleiben getrennte Instanzen, verwenden in diesem ersten Test aber dieselbe gespeicherte Konfiguration. Der Bildtest zeigt bewusst auch passende Marker außerhalb des bisherigen Platten-Bildfilters; er ist noch keine produktive Erkennung auf der Aufspannplatte. Fehlende/mehrdeutige Definitionen und fehlerhafte Geometrie werden gemeldet. Es werden weder neue Ausschlussmasken noch CAD-Daten erzeugt; **Kontur → CAD** bleibt nach dieser Prüfung gesperrt. Die bestehenden Mess-/Rhino-Ausgabeformate werden nicht umgedeutet.

Numerische und synthetische Bildtests sind in der unten genannten Testsammlung enthalten. Der zusätzliche native Lauf `.\.venv\Scripts\python.exe tests\check_clamping_image_gui.py` prüft die echte MainGUI einschließlich Worker, ChArUco-/ArUco-Erkennung, Modellüberlagerung, erneutem Aufruf und einzelnem Prüfbericht mit einer temporären Bibliothek und synthetischer Aufnahme. Er enumeriert/öffnet keine Kamera und schreibt keine Projektbibliothek oder CAD-Ausgabe. Ein Test am realen Aufbau mit verifizierten Markermaßen bleibt erforderlich.

Gezielte numerische Prüfungen des Editors:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_clamping*.py" -v
```

Ein separater nativer GUI-Test öffnet kurz ein Fenster und verwendet ausschließlich eine temporäre Testbibliothek: `.\.venv\Scripts\python.exe tests\check_clamping_gui.py`, optional mit `--hidpi` für einen zusätzlichen Qt-Skalierungsfaktor 1,5. Er prüft Messklicks, Drehen/Pan im Messmodus, Punktwahl für Bezug/Marker, Backenbewegung, Markerbindung und Speichern/Neuladen. Das ersetzt keine Kamera-/Rhino-/Referenzmessung.

Der zusätzliche Test `.\.venv\Scripts\python.exe tests\check_clamping_launch_gui.py` prüft den echten Prozessstarter mit drei externen Aktivierungsaufrufen, eine einzige Fensterinstanz, Wiederherstellung nach Minimieren und erhaltene ungespeicherte Änderungen. Die Rhino-/Eto-Anbindung ist mit nachgebildeten Schnittstellen geprüft; ein Start über den Button in Rhino selbst ist noch praktisch zu prüfen.

## Bedienablauf

1. Kamera im Hauptfenster auswählen.
2. Prüfen, ob für Kamera und Auflösung eine passende intrinsische Kalibrierdatei erkannt wird.
3. Falls keine geeignete Kalibrierung vorliegt, die integrierte Kamerakalibrierung starten, die erforderlichen ChArUco-Aufnahmen erfassen, den Reprojektionsfehler prüfen und das Ergebnis speichern.
4. Kamera aktualisieren oder erneut auswählen, falls die neu gespeicherte Kalibrierung nicht unmittelbar erkannt wird.
5. Aktuelle Aufspannsituation aufnehmen.
   Fehlt eine passende Kalibrierdatei, weist die Statusmeldung auf die zuerst erforderliche Kalibrierung der ausgewählten Kamera hin; die Analyse bleibt gesperrt.
6. Den **assistierten Modus** wählen und das Polygon der nutzbaren Schweißfläche markieren. Der automatische Modus dient Versuchen unter den untersuchten Bildbedingungen.
7. Dicke der Substratplatte eingeben.
8. Erkannte Koordinatenachsen, Polygonpunkte und Spanneisenmarker prüfen.
9. **Kontur → CAD** wählen, um die JSON-Daten zu schreiben und den Rhino-Import fortzusetzen.

## Kalibrierung und geometrische Referenzierung

Die aktuelle Implementierung verwendet zwei unterschiedliche ChArUco-Boards, die nicht verwechselt werden dürfen:

| Zweck                             | Felder | Feldlänge | Markerlänge | Dictionary    |
| --------------------------------- | -----: | --------: | ----------: | ------------- |
| Intrinsische Kamerakalibrierung   |  9 × 6 |     15 mm |       11 mm | `DICT_4X4_50` |
| Szenenpose und Werkebenenreferenz |  3 × 8 |     30 mm |     22,5 mm | `DICT_4X4_50` |

Die intrinsische Kalibrierung ist in die GUI integriert und gilt nur für die jeweilige Kamera, Auflösung, Fokuseinstellung und optische Anordnung.

Die Beziehung zwischen ChArUco- und Werkobjektkoordinatensystem ist anlagenspezifisch. Die in `visionPipeline.py` hinterlegten Werte beschreiben die untersuchte WAAM-Zelle. `coordinate_calibration.py` bestimmt aus korrespondierenden Soll- und Istpunkten eine ebene Korrektur und dient der erstmaligen Referenzierung einer anderen Anlage oder der erneuten Referenzierung nach einer relevanten mechanischen Änderung.

Die beigefügte `.npz`-Datei dokumentiert die untersuchte EMEET-SmartCam-Nova-4K-Konfiguration. Sie ist keine allgemeingültige Kalibrierdatei und darf nicht ungeprüft für eine andere Kamera, Auflösung, Fokuseinstellung oder Montageposition verwendet werden.

## Ausgabedaten

Die Vision-Anwendung erzeugt:

* `data.json`: Geometrie- und Metadaten für die Übergabe an Rhino;
* `spannsituation_ortho.png`: entzerrtes Referenzbild der Werkebene.

Das aktuelle JSON-Format verwendet Meter als geometrische Einheit und enthält:

* den gewählten Pipeline-Modus;
* Substratplattendicke und Höhe der Schweißebene;
* ArUco-ID, Position und Orientierung jedes erkannten Spanneisens;
* Polygonpunkte der nutzbaren Schweißfläche;
* Platzierungsdaten des entzerrten Referenzbilds.

Ein Beispiel im aktuellen Format befindet sich unter `examples/example_output.json`.

## Aufbau des Repositoriums

| Datei oder Verzeichnis      | Aufgabe                                                                           |
| --------------------------- | --------------------------------------------------------------------------------- |
| `mainGUI.py`                | Hauptoberfläche, Kameraauswahl, Bildaufnahme und assistierte Polygonerfassung     |
| `cameraCalibration.py`      | Integrierte intrinsische ChArUco-Kamerakalibrierung                               |
| `visionPipeline.py`         | Posenschätzung, Transformationen, Marker-Erkennung, Masken und Konturverarbeitung |
| `coordinate_calibration.py` | Erstmalige ebene Korrektur der Werkobjektreferenz                                 |
| `rhinoWAAMContour.py`       | Startet die externe GUI und erzeugt Rhino-Geometrien aus dem JSON-Ergebnis        |
| `clamping_management.py`   | Standalone-Start der Spannmittelbibliothek                                      |
| `clamping_launcher.py`     | Gemeinsamer asynchroner Prozessstart aus MainGUI und Rhino mit Projekt-venv       |
| `clamping_instance.py`     | Lokale Qt-Kommunikation und eine Editorinstanz pro Bibliothek                    |
| `rhinoClampingManagement.py` | Rhino-8-Startskript für einen separaten Verwaltungsbutton                       |
| `clamping_editor.py`       | Gruppierte Typ-/Komponentenverwaltung, Eigenschaftsformular und GUI-Abläufe       |
| `clamping_library.py`      | Versionierte JSON-Bibliothek mit verwalteten Quelldateien und Konfliktprüfung     |
| `clamping_geometry.py`     | STEP-/STL-Import mit Einheitenprüfung und Erhalt gemeinsamer CAD-Koordinaten      |
| `clamping_viewer.py`       | Eingebettete 3D-Ansicht mit Achsen und Komponentenanzeige                         |
| `clamping_measurement.py`  | Abstandsrechnung und Umrechnung logischer Klick- in Renderpixel                  |
| `clamping_transforms.py`   | CAD-/Auflage-/Komponenten-/Markertransformationen in mm                          |
| `clamping_properties.py`   | Bedienfelder für Führung, Auflagebezug und Markerplatzierung                     |
| `clamping_markers.py`      | Dictionary-/ID-/Maßvalidierung und ArUco-Textur                                   |
| `clamping_icons.py`        | Lokal gezeichnete Vektorsymbole für Vorschau- und Platzierungswerkzeuge           |
| `clamping_ui.py`           | Mehrzeilige Tooltips für die Editoroberfläche                                    |
| `workcell_geometry.py`     | Gemeinsame Höhe der festen Spannplattenoberseite im aktuellen WOKS-Modell        |
| `tests/test_clamping*.py`  | Import-, Bibliotheks- und Messwerkzeugprüfungen                                  |
| `requirements.txt`          | Externe Python-Abhängigkeiten                                                     |
| `install_requirements.bat`  | Einrichtung und Installation der lokalen virtuellen Umgebung                      |
| `icons/`                    | Für den GUI-Start erforderliche Symbole                                           |
| `media/`                    | Medien der README einschließlich der Prozessabbildung                             |
| `examples/`                 | Kleine Beispieldaten ohne vertrauliche Produktionsinformationen                   |

## Bekannte Grenzen

* Die automatische Konturpipeline ist auf die untersuchte 4K-Anordnung parametriert und bleibt experimentell.
* Im assistierten Modus muss der Bediener ein gültiges, nicht selbstschneidendes Polygon definieren.
* Die ebene Transformation setzt voraus, dass die ausgewählte Kontur auf der eingegebenen Substratoberfläche liegt.
* Die Spanneisengeometrien werden aus Markerpositionen und einer Lookup-Tabelle rekonstruiert. Markerposition, Markerhöhe, Spanneisenabmessungen und ID-Zuordnung müssen mit der Implementierung übereinstimmen.
* Unbekannte oder falsch zugeordnete Marker-IDs können fehlerhafte Störgeometrien erzeugen und müssen vor der Verwendung abgefangen oder geprüft werden.
* Die Werkobjektoffsets im Quellcode sind spezifisch für die untersuchte Zelle.
* Unterstützte Kameraparameter hängen vom jeweiligen Treiber ab.
* Die Software wurde nicht als Sicherheitskomponente entwickelt oder zertifiziert.

## Sicherheitshinweis

Das Repository enthält einen Forschungsprototyp. Erzeugte Koordinaten und CAD-Objekte müssen vor CAM-Programmierung, Roboterbewegung, Schweißen oder Kollisionsbewertung geprüft werden. Die Software ersetzt weder die Maschinensicherheit noch validierte Roboterprogramme, Prozessaufsicht oder ein sicherheitsgerichtetes Kollisionsvermeidungssystem.

## Zitierung

Die Zitationsmetadaten befinden sich in `CITATION.cff`. Eine Zenodo-DOI wird nach Veröffentlichung des ersten archivierten GitHub-Releases ergänzt.

Die zugehörige Bachelorarbeit erhält später eine separate institutionelle URN. Diese kann anschließend unter „Zugehörige Bachelorarbeit“ ergänzt werden; sie ersetzt nicht die DOI des Softwarestands.

## Lizenz

Die Software wird unter der GNU General Public License v3.0 veröffentlicht. Siehe [LICENSE](LICENSE).
