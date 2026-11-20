# Implementierungsentwurf: Spannmittelbibliothek und Kameraeinstellungen

Stand: 20.11.2026. Schritte 1–5 sowie der erste prüfbare Teil 6a sind umgesetzt. Der Bildtest prüft Bibliotheksmarker und Modellüberlagerung im MainGUI. Produktive Modellmaskierung (6b) und Rhino-Modellübergabe (6c) bleiben spätere Schritte nach Nutzerprüfung. Die bisherigen Analyse-/Ausgabewege bleiben erhalten.

Aktuelle Bedienerweiterung: auswählbare organisatorische Komponentenhierarchie mit separat angezeigter Führung; eingerahmte Schritte; eigene Vektorsymbole für Vorschauwerkzeuge und Flächenwahl; Live-Platzierung bestätigter Markerkoordinaten; gespeicherte und in 3D dargestellte Trägerdicke. Schema 5 ergänzt Komponenten-Eltern und `marker.thickness_mm`, liest weiterhin Schema 1–4 ohne Schreiben. Die gespeicherte Markerpose bezeichnet die Mitte der unteren Trägerfläche; die Druckfläche folgt um die Dicke entlang der lokalen Normale. Alte Definitionen haben Dicke 0 und behalten ihre Geometrie. Unterordnungen vererben keine Bewegungen. Die transparente Platten-/Offsetvorschau ist schematisch und bleibt von Aufnahme-/CAD-Daten getrennt. Die Substratdicke für diese Vorschau ist ein ungespeicherter Sitzungswert. Tatsächliche Prüfung und offene Grenzen stehen in `PROJECT_CONTEXT.md`, Abschnitt 26; die folgenden Absätze dokumentieren auch historische Implementierungsstände.

## Aktueller Umsetzungsschritt

Schritt 6a: `clamping_mounting.py` und `clamping_image_test.py` implementieren benannte Auflagebezüge, individuelle Höhenhomographien, Marker-Montagekorrektur und Modellkanten-/Achsenprojektion. `runFixtureLibraryPreview()` in der bestehenden Pipeline nutzt deren unveränderte ChArUco-/WOKS-Geometrie und restauriert temporäre globale Zustände im Erfolgs-/Fehlerfall. Im MainGUI startet **Spannmittel → Bibliothek im Bild prüfen** einen Hintergrundlauf mit eingefrorener Aufnahme und gespeicherter Definition. Ein einzelner Prüfbericht zeigt numerische Ergebnisse und Annahmen. Die GUI-/Reportdarstellung ist mit synthetischer Aufnahme nativ geprüft. Bisherige Analysebuttons sind zur Unterscheidung als Bestand beschriftet; die neue Prüfung verwendet ausschließlich aktivierte Bibliothekseinträge und erzeugt keine Maske oder CAD-Ausgabe. So können Position und Montagekorrektur vor den nächsten Eingriffen geprüft werden.

Schema 5 enthält weiterhin die optionalen `image_test`-Angaben (Montageoberfläche, Aktivierung und `offset_mm`) sowie `derived_marker_height`. Schema 1–4 bleibt lesbar; erst explizites Speichern schreibt Schema 5. Alte Offset- und Trägerdickenwerte sind standardmäßig 0 mm; bestehende Aktivierungen bleiben erhalten. Keine Nutzerbibliothek wurde automatisch umgeschrieben. Der Editor bietet die Montagewahl/Aktivierung unter **3–5 Auflage / Ursprung**. **Offset von Spannplatte** setzt die Auflage auf `20 mm + Offset`; die lokale Höhe der bedruckten Markerfläche einschließlich Trägerdicke wird anschließend addiert, die Substratdicke in diesem Modus nicht. Nach Geometrie-/Marker-/Bezugs-/Wegänderung sowie bei Kopien wird die Aktivierung zurückgenommen. Unterstützt sind zunächst horizontale Marker mit +Z nach oben aus `DICT_5X5_100`, Z als Aufbauvorgabe und manuell gespeicherte Komponentenstellungen. Unterschiedliche aktive Typen mit gleichem Dictionary/ID werden abgewiesen; wiederholte Exemplare eines Typs bleiben getrennt. Der alte Platten-Bildfilter wird im ausdrücklich gekennzeichneten Bildtest nicht verwendet.

Bedienüberarbeitung vom 03.11.2026: Die Typenliste zeigt ein kleines echtes ArUco-Symbol mit ID in einer separaten Spalte rechts neben dem Namen. Eigenschaften sind kompakt ohne Scrollbereiche angeordnet: Schritte 1/2 (Markerdefinition und Platzierung) vor Schritten 3/4/5 (Bezug, zwei direkte Auflageoptionen, Montage/Bildtest). Erklärungen stehen als Tooltips an ?-Symbolen und Controls. Schritt 1 erhält die vorhandene Markerpose/-Trägerbindung. Die beiden Auflageoptionen stehen direkt unter den drei Bezugsbuttons und werden wie bisher ausdrücklich übernommen. Fachliche Bezugs-/Höhenanforderungen und Schema bleiben erhalten. Der Nutzer bestätigt bisher grundlegende Funktion am bestehenden Testbild und möchte dieses auch bei abweichender Modellgeometrie weiter nutzen; keine neue Messgenauigkeitsbestätigung. Details und Prüfergebnisse: `PROJECT_CONTEXT.md`, Abschnitt 24.

Nachfolgende Bedienergänzung: Die Auflage besitzt jetzt drei Optionen einschließlich des gespeicherten signierten mm-Offsets. **Bewegung** heißt **Teilkomponenten**; Allgemein und Geometrie sind im abschließenden Reiter **Informationen** zusammengefasst. `clamping_ui.py` formatiert Tooltips mit expliziten Zeilenumbrüchen einschließlich dynamischer Hilfen. Offset/Höhen/JSON-Rückwärtskompatibilität und Darstellung sind geprüft; Einzelheiten in `PROJECT_CONTEXT.md`, Abschnitt 25. Die vorstehende Beschreibung mit zwei Auflagen dokumentiert den vorherigen Bedienstand.

Prüfstand und Bedienfolge stehen in `PROJECT_CONTEXT.md`, Abschnitt 23, sowie in der README. Die nachfolgenden Abschnitte zu früheren Schritten und dem vollständigen Schritt-6-Vorschlag dokumentieren deren Vorgeschichte; 6b/6c sind weiter Entwürfe.

Schritt 5: `clamping_launcher.py` startet mit reiner Standardbibliothek asynchron die Projekt-venv, bereinigt übernommene Python-Umgebungspfade und schreibt ein Startprotokoll in den benutzerspezifischen Temp-Ordner. Der bestehende MainGUI-Button verwendet diesen Helfer; `rhinoClampingManagement.py` ist der separate Rhino-8-/Python-3-Einstieg mit demselben Helfer. Beide Aufrufer überwachen frühe Prozessfehler per GUI-Timer, ohne auf das Editorende zu warten. Der Editor lebt unabhängig vom MainGUI. Eine Toolbaränderung in der laufenden Rhino-Installation ist nicht erfolgt; das konkrete Buttonmakro steht in der README.

`clamping_instance.py` verwendet vorhandenes QtNetwork: QLockFile für atomare Instanzwahl, QLocalServer/QLocalSocket für Aktivierung. Eine Bibliothek besitzt je Benutzer eine laufende Instanz; die Kennung folgt dem kanonischen Bibliothekspfad. Gleichzeitig gestartete Clients und ein Neustart nach Prozessabbruch wurden geprüft. Wiederholtes Öffnen zeigt das vorhandene Fenster wieder an, ohne den Entwurf neu zu laden oder zu speichern. `clamping_management.py` lädt VTK/Editor erst nach erfolgreicher Instanzwahl. Der neue optionale CLI-Parameter `--library` ermöglicht getrennte Bibliotheken; normale GUI-/Rhino-Aufrufe verwenden dieselbe Projektbibliothek.

Prüfstand Schritt 5: 43 automatisierte Tests erfolgreich (bisherige 34 plus 6 Launcher- und 3 Instanztests). Reale QtCore-Unterprozesse prüfen vier gleichzeitige Starts und Wiederstart nach hart beendetem Testprozess; Tkinter-Callback und Rhino-/Eto-Starter sind mit isolierten bzw. nachgebildeten Schnittstellen geprüft. Der native GUI-Starttest verwendet den tatsächlichen Prozessstarter und drei echte CLI-Clients: dieselbe Fensterkennung, wiederhergestelltes minimiertes Fenster, aktives Fenster und unveränderter ungespeicherter Entwurf, kein zusätzliches Editorfenster, keine Bibliotheksdatei durch Aktivierung erzeugt; Prozesscode 0. Rhino selbst wurde nicht gestartet und sein Button bleibt praktisch zu prüfen. Kein neuer Paketbedarf, keine Mess-/CAD-Datenübergabe und keine Änderung an der Rhino-Konturübernahme.

Klarstellung vom 27.10.2026: Der Benutzer wählt im Bockmodell die untere Kontaktfläche, die auf der Oberseite der viereckigen Spannplatte liegt. F-Z = 0 beschreibt diese Kontaktfläche, nicht die Unterseite der Spannplatte und nicht den WOKS-Z-Nullpunkt. Die bisher modellierte Spannplattenoberseite liegt bei WOKS-Z = 20 mm. `workcell_geometry.py` ist nun die gemeinsame Quelle dieses unveränderten Aufbaureferenzwerts; `visionPipeline.SPANNPLATTE_HEIGHT` bleibt numerisch 0.020 m. Bei direkter Montage und F-+Z nach oben gilt für die Markermitte `z_W_mm = 20 + h_F_mm`. Das GUI zeigt beide Werte mit Montagebedingung. Die Addition verändert weder lokale Typgeometrie/Markerpose noch vorhandene Bibliotheksdateien und ersetzt keine WOKS-X/Y-/Winkelreferenzierung. Zusätzliche Platten, Substratauflage und geänderte ChArUco-Montage bleiben spätere Aufbauvarianten.

Prüfstand dieser Klarstellung: 34 numerische Tests erfolgreich, Pipelinekonstante weiterhin 0.020 m, nativer GUI-Test mit temporärer Bibliothek einschließlich Anzeige 65 mm lokal / 85 mm WOKS erfolgreich (Exitcode 0). Der Aufnahme-Statuspfad im MainGUI wurde mit der tatsächlichen Funktion und Dummy-Abhängigkeiten ohne Kamera-/GUI-Start geprüft: ohne Kalibrierdatei Kalibrierhinweis und gesperrte Analyse, mit Datei regulärer Status und freigegebene Analyse. Nutzer bestätigt ArUco-Erstellung und Persistenz; daraus wird keine neue Messgenauigkeits-/WOKS-Validierung abgeleitet.

Schritt 4 ergänzt `clamping_transforms.py`, `clamping_properties.py` und `clamping_markers.py`. Eine Komponente kann eine lineare Führung entlang CAD-X/Y/Z mit aktuellem Weg und optionalen eigenen Grenzen erhalten. Originalgeometrie und Cache bleiben unverschoben; Körper-/Kantenaktoren erhalten dieselbe Transformation. Die Markerbefestigung ist ausdrücklich an feste CAD-Geometrie oder eine Trägerkomponente gebunden; ein Backenmarker folgt deren Weg. Dies ist eine manuell konfigurierte Kinematik, keine automatische Erkennung der tatsächlichen Backenstellung.

Auflagebezug numerisch oder über drei Punkte derselben ebenen Fläche einer festen Komponente; P1/Ursprung, P1→P2/+X, Kreuzprodukt/+Z. Das ist keine topologische Auswahl einer vollständigen STEP-Fläche. Die Richtung wird sichtbar geprüft und kann umgekehrt werden. Markermitte/-orientierung numerisch in F oder aus Oberflächenpunkt/Normale, plus Dictionary/ID/reale Breite. Erst „Übernehmen“ aktualisiert die jeweilige Definition; anschließend Bibliothek speichern. Die Vorschau zeichnet einen echten ArUco-Marker samt Achsen. Eine Ursprungsänderung erhält die Marker-CAD-Beziehung. WOKS-Auflagehöhe und Messkettenintegration bleiben offen.

Navigation: kurze Klicks wählen Punkte; linkes Ziehen rotiert auch beim Messen oder der Punktwahl. Pan ist über Shift + links, mittlere Maustaste oder eigene Schaltfläche erreichbar. Modell-/Konfigurationsänderungen verwerfen alte Messpunkte. Unfertige Auswahlen werden beim Wechsel der Gruppe abgebrochen.

Schema 2 speichert `reference_in_cad` = T_G_from_F, optionalen festen Auflageträger, `motion` pro Komponente (Achse in G, q in mm, optionale Grenzen) und Markerpose im unbewegten Elternsystem mit expliziter Trägerkennung. Für alle Eulerwinkel gilt Rz @ Ry @ Rx (Grad). Schema 1 bleibt lesbar und unverändert, bis der Benutzer speichert. Duplizieren ordnet interne Auflage-/Marker-Trägerkennungen auf die neuen Komponenten um. Eine referenzierte Komponente lässt sich nicht unbemerkt löschen oder als Auflage gleichzeitig beweglich definieren. Native Testdefinitionen verwenden synthetische Markerwerte, keine bestätigte reale Tagzuordnung.

Prüfstand Schritt 4: 31 numerische Tests erfolgreich, einschließlich Transformationen, Rotationsreihenfolge/Gimbal-Lock, Bewegungsachse im CAD-System, Bindung des Markers an seine Komponente, erhaltener physischer Marker-CAD-Beziehung bei Ursprungswechsel, Schema-1→2-Migration und Trägerzuordnungen beim Duplizieren. Nativer GUI-Test mit realer Geräte-Pixelskalierung 2,0 und zusätzlich Faktor 1,5 (effektiv 3,0) erfolgreich, jeweils Prozesscode 0: bestehende Bibliotheks-/Messfunktionen, Drehen und Pan im Messmodus, Drei-Punkt-Auflage, Markerflächenpunkt, Backenweg, Vorschau ohne Quellmesh-Veränderung, Markerbindung und Speichern/Neuladen. Keine weiteren Pakete nötig; `pip check` erfolgreich. Die im Projekt inzwischen vorhandene Nutzerbibliothek blieb unverändert; Tests verwendeten temporäre Ordner.

Die folgenden Absätze beschreiben die abgeschlossenen Schritte 1–3 und den weiteren Gesamtentwurf.

Schritt 1 legte GUI und Import an. Der Nutzer hat anschließend Schritte 2 und 3 freigegeben und Gruppierung, Kanten und ein Messwerkzeug verlangt. `clamping_management.py` ist nun der kleine Startpunkt; `clamping_editor.py` enthält die weiterentwickelte Oberfläche. Unter einem Spannmitteltyp stehen seine Komponenten im Baum. Die beiden STEP-Dateien werden als „Spannbock“ gruppiert und behalten ihre gemeinsamen CAD-Koordinaten. Typen lassen sich anlegen, benennen, mit Notizen versehen, duplizieren, löschen und mit `clamping_library.py` speichern/neuladen. Der Editor arbeitet ohne Vision-/Rhino-Datenübergabe.

Die versionierte Bibliothek liegt in `clamping_library/library.json`; verwaltete, nach Inhalt benannte Geometrien in `geometries/`, regenerierbare Vorschauen in `cache/`. Speichern kopiert Quellen mit Integritätsprüfung und ersetzt die Bibliotheksdatei atomar; eine Speichersperre plus Vergleich des zuvor geladenen Dateistands verhindert stilles Überschreiben fremder Änderungen. Duplikate bekommen neue Typ-/Komponentenkennungen und dürfen dieselben unveränderlichen Quelldateien teilen. Löschen entfernt keine Assetdateien. Sichtbarkeitszustand und Messungen sind reine Ansichts-/Sitzungsdaten, keine dauerhaften Typmerkmale. Bei defekten oder unbekannten Bibliotheksversionen wird die Datei nicht automatisch ersetzt.

STEP-Kanten werden aus CAD-Kurven abgetastet; STL zeigt Rand-/Merkmalskanten. Die Schaltfläche „Kanten“ blendet sie ein/aus. STRG + zwei Oberflächenklicks oder der schaltbare Messmodus liefert Abstand und ΔX/ΔY/ΔZ in mm. Ein VTK-CellPicker berücksichtigt nur sichtbare Körperflächen, keine Achsen/Kantenüberlagerungen oder Hintergrundpunkte. Ein weiterer gültiger Klick startet die nächste Messung. `clamping_measurement.py` trennt die mathematische Abstandsrechnung und die Qt→VTK-Pixelumrechnung von der Oberfläche. Es gibt kein automatisches Einrasten an exakten CAD-Kanten.

Prüfstand Schritte 2/3: 16 numerische Tests für Geometrie, Cache, portable Gruppenpersistenz, Duplikate, Konflikte/Integrität, Distanz und HiDPI-Klickumrechnung erfolgreich. Der native GUI-Test `tests/check_clamping_gui.py` lief vollständig mit Qt-Skalierungsfaktoren 1,0 und 1,5 durch (Prozesscode 0): Testgruppe speichern/schließen/neuladen, Sichtbarkeit/Kanten, Suchfilter, reale STRG-Klicks auf ein bekanntes 50-mm-Prüfsegment, Duplizieren, Umbenennen, Verwerfen und Löschen. Die Tests verwenden eine temporäre Bibliothek. Dabei wurde die Mindesthöhe der 3D-Ansicht gesichert und die Messwertanzeige in der Höhe stabilisiert. Der Test muss den asynchronen Modellwechsel abwarten; Qt-Testposition (0,0) bezeichnet einen Standard-Mittelklick, daher wird ein konkreter Hintergrundpixel verwendet. Mesh-/Mausklick-Näherung ist keine metrologische Referenzprüfung.

Installiert und in `requirements.txt` festgehalten: PySide6-Essentials 6.12.0, PyVista 0.49.1, PyVistaQt 0.13.1, CadQuery 2.8.0, VTK 9.6.2. VTK wird wegen des direkten CellPicker-Imports nun auch als direkte Abhängigkeit geführt; es war bereits installiert. Essentials deckt die verwendeten Qt-Module ab; das vollständige PySide6-Paket ist dafür nicht erforderlich. Native CAD-Abhängigkeit: cadquery-ocp 7.9.3.1.1. Paketprüfung und nativer Windows-/OpenGL-Test erfolgreich.

Historischer Prüfstand von Schritt 1: Vier damalige Importprüfungen bestanden; zusätzlich wurden die erste Komponentenanzeige und das native Rendering mit beiden Nutzerdateien geprüft. Der aktuelle Prüfstand von Schritt 2/3 ist oben dokumentiert. Keine Hardware-/Rhino-/Messkettenprüfung.

Kamerafunktionen sind nun Nutzeranforderung (Fokus speichern/wiederherstellen, kurz fokussieren/locken, gemeinsamer Parameterdialog mit nur einer Fensterinstanz, Bildparameter einstellen). Auf ausdrückliche Rückfrage hat der Nutzer bestätigt: Umsetzung **nach Prüfung des Standalone-GUI**. In diesem Schritt wurden keine Kameraeinstellungen oder Kalibrierdateien verändert.

Weitere Präzisierung: Der Spannmittelbezug soll eine tatsächlich auf der Spannplatte aufliegende Fläche beschreiben, inklusive Flächenorientierung, und den Marker dazu in Beziehung setzen. Bei waagerechter Auflage und parallelem Marker ergibt sich dessen WOKS-Höhe aus Auflagehöhe plus Markerabstand; eine neue Homographie ist für jede benötigte Markerhöhe und aktuelle Board-/Kamerapose aufzubauen. Bei geneigter Markerfläche genügt eine bloße Z-Homographie nicht. Der hier sichtbare CAD-Ursprung ist noch keine bestätigte Auflagefläche.

Zur gewünschten 3D-Auswahl: Die Zwei-Punkt-Auswahl für Abstände ist umgesetzt. Verlässliche STEP-Flächenauswahl benötigt weiterhin die Zuordnung der Mesh-Dreiecke zu CAD-Flächen und eine definierte Normalen-/Achsenkonvention; sie folgt beim Auflage-/Markerwerkzeug. Mesh-Abstände sind Näherungen und keine automatisch exakte CAD-Kantenmessung.

## Zielbild der Spannmittelverwaltung

Ein eigenständig startbarer Editor öffnet sich sowohl über „Spannmittel / Verwalten“ im MainGUI als auch über einen separaten Rhino-Button. MainGUI bleibt bei Tkinter; der Editor verwendet PySide6 mit einer eingebetteten PyVistaQt-Vorschau. Die beiden Programme laufen in getrennten Prozessen mit jeweils eigener Ereignisschleife. Rhino benötigt keine Installation dieser Editorpakete in seiner eigenen Python-Laufzeit.

```text
┌──────────────────────┬──────────────────────────────────────────┐
│ Spannmittel          │ 3D-Vorschau                              │
│ [Suchen …]           │                                          │
│                      │ Spannmittel + farbige XYZ-Achsen          │
│ Spanneisen 14×100     │ ArUco-Marker + Markerachsen               │
│ Spanneisen 14×125     │ optionale Auflage-/Referenzebene          │
│ Spanneisen 14×160     │                                          │
│ Spannbock …          │ Drehen / Zoomen / Ansicht zurücksetzen    │
│                      ├──────────────────────────────────────────┤
│ [Neu] [Duplizieren]  │ Eigenschaften des ausgewählten Typs       │
│ [Löschen]            │ Allgemein | Geometrie | Bezug | Marker    │
│                      │                                          │
│                      │ XYZ und Orientierung numerisch bearbeiten│
│                      │ [Geometrie importieren] [Speichern]       │
└──────────────────────┴──────────────────────────────────────────┘
```

Bedienablauf: Typ anlegen → STL/STEP importieren → Importmaß prüfen → Spannmittelbezug festlegen → Markerposition und -orientierung definieren → Vorschau kontrollieren → speichern. Änderungen werden sofort als Vorschau angezeigt, persistent erst beim Speichern. Ungespeicherte Änderungen werden beim Wechseln/Schließen berücksichtigt. Numerische Eingaben sind der erste verlässliche Bedienweg; Flächen-/Punktauswahl in 3D folgt als Komfortfunktion.

## Datenhaltung: Beschreibung plus echte Geometrie

JSON bleibt geeignet für Metadaten, Zuordnungen und Transformationen. Die komplexe Spannbockgeometrie liegt in einer eigenen Datei, nicht als Liste normierter 2D-Punkte im JSON.

Vorgeschlagene Ablage:

```text
clamping_library/
    library.json
    geometries/
        <type_id>/source.step oder source.stl
    cache/
        <type_id>/preview.vtp
```

Der Cache ist regenerierbar. Quellgeometrien werden kontrolliert in die Bibliothek kopiert; relative Pfade machen die Bibliothek transportierbar. Dateinamen werden intern vergeben, keine ungeprüften Namen/Pfade aus importierten Daten verwenden. Speichern erfolgt atomar; ein Schreibkonflikt wird erkannt, statt fremde Änderungen still zu überschreiben. Eine Bibliotheksrevision wird später im Mess-/CAD-Export referenziert oder als benötigter Definitionsstand mitgegeben.

Ein Typ enthält mindestens:

| Bereich | Inhalt |
| --- | --- |
| Identität | stabile Typkennung, Name, Schema-/Definitionsversion |
| Geometrie | relativer Dateipfad, Quellformat, explizite Maßeinheit, Integritätskennung |
| Bezug | Transformation CAD-Modell → Spannmittelkoordinaten |
| Marker | Dictionary, Typ-ID-Zuordnung, reale Markerbreite ohne Außenrand, Transformation Marker → Spannmittel |
| Aufbau | Bezugsfläche/Auflage, Aufstellhöhe und Montagebezug, erforderliche Marker-/Kollisionsinformationen |
| Vision | geeignete Maskierungsgeometrie bzw. Verfahren zu ihrer Ableitung; unterstütztes Posemodell |

STL-Einheit beim Import ausdrücklich bestätigen; bekannte Abmessungen in der Vorschau prüfen. STEP-Einheiten kontrolliert auswerten/konvertieren. Vorschlag für die Bibliotheksbearbeitung: mm und ausdrücklich benannte Winkel in Grad. Die Vision-Pipeline und exportierten Raumkoordinaten bleiben in m. Die Umrechnung erfolgt beim Laden in die Vision-Domäne; Rhino erhält seine dokumentierte Umrechnung nach mm. Keine stillschweigende Änderung des bisherigen Ausgabeformats.

Ein Eintrag ist ein Spannmitteltyp. Mehrere erkannte Exemplare desselben Typs behalten eigene Instanzen/Posen. Unbekannte Marker bleiben ohne willkürliche Ersatzgeometrie. Bearbeitungen an der Bibliothek werden während eines Messdurchlaufs nicht unbemerkt übernommen; ein Durchlauf arbeitet mit einem festen Definitionsstand.

## Module und Aufgaben

| Vorgeschlagene Datei | Verantwortung |
| --- | --- |
| `clamping_management.py` | Startpunkt des eigenständigen Editors, QApplication, Fensteraufbau und Instanzaktivierung |
| `clamping_library.py` | Laden, Validieren und Speichern der Definitionen; möglichst Standardbibliothek, ohne Qt-/VTK-/Rhino-Imports |
| `clamping_geometry.py` | STL-/STEP-Import, Einheiten, Vorschau-Mesh und Cache |
| `clamping_viewer.py` | QtInteractor, Modell-/Markeranzeige, Achsen und Kameraansichten |
| `clamping_transforms.py` | dokumentierte Transformationen und Umrechnungsgrenzen ohne UI-Abhängigkeit |
| `rhinoClampingManagement.py` | kleiner Rhino-Launcher für denselben externen Editor |

Die endgültige Dateiaufteilung kann mit dem Umfang wachsen; keine umfangreiche Klassenhierarchie vorab nötig. Die Wiederverwendung erfolgt inzwischen über eine lokale Qt-Verbindung mit QLocalServer/QLocalSocket. Die Launcher starten/aktivieren den Editor asynchron; Tkinter und Rhino warten nicht blockierend auf sein Ende. Ungespeicherte Änderungen bleiben im Editor. Das MainGUI liest in Schritt 5 noch keine Definitionen; die spätere Datenübergabe soll einen bewusst gewählten gespeicherten Definitionsstand verwenden.

## Ursprung und Markerbezug

Der Benutzer definiert den Spannmittelursprung relativ zur unveränderten CAD-Geometrie. Das Programm berechnet daraus die Transformation CAD → Spannmittel. Markerposition und Orientierung werden ausdrücklich im Spannmittelkoordinatensystem angezeigt. Wird nur der Ursprung neu definiert, bleibt die physische Lage von CAD und Marker zueinander erhalten; ihre Koordinaten werden passend umgerechnet. „Marker versetzen“ ist eine eigene Aktion. Damit ist klar, was eine Ursprungskorrektur fachlich bedeutet.

Intern homogene Transformationen verwenden, keine wiederholte Änderung der Meshpunkte. Benennung: `T_Ziel_from_Quelle`, mit Quelle/Ziel, Translationseinheit und Rotationskonvention. Für die Oberfläche eine feste dokumentierte Euler-Konvention wählen; intern Matrizen verwenden.

Mit C = Kamera, W = WOKS, M = Marker, F = Spannmittel, G = CAD-Geometrie gilt bei einer künftig geschätzten vollen Markerpose:

```text
T_W_from_F = inverse(T_C_from_W) @ T_C_from_M @ inverse(T_F_from_M)
T_W_from_G = T_W_from_F @ T_F_from_G
```

Alle Translationen dieser Rechnung sind m. Die gespeicherten Bibliothekstranslationen in mm werden davor konvertiert. Marker-Eckenreihenfolge/-achsen werden an der OpenCV-Konvention geprüft; die bisherigen 180°-Korrekturen dürfen nicht zusätzlich zur neuen Markertransformation angewendet werden.

## Umsetzung in überprüfbaren Etappen

| Etappe | Umsetzung | Sichtbares Ergebnis / Abnahme |
| --- | --- | --- |
| 0 – Pakete prüfen | Versionen und Windows-Pakete für lokale Python-Version prüfen; isolierter Import-/Renderingversuch mit PySide6, PyVista/PyVistaQt, CadQuery. Direkte Abhängigkeiten erst danach passend pinnen. | Ein STEP- und ein STL-Modell werden mit bekannten Maßen geladen und dargestellt. Keine bestätigte Kompatibilität allein aus der Dokumentation ableiten. |
| 1 – Bibliothek | Versioniertes Schema und Validierung; bestehende IDs 60–62 verlustfrei übernehmen. Bisherige parametrische Spanneisengeometrie weiterhin ermöglichen. | Bibliothek lässt sich speichern/laden; alte Konturen und Korrekturen stimmen mit beiden bisherigen Lookups überein. |
| 2 – Editor | Liste, Neu/Duplizieren/Löschen, Eigenschaftsformular, Speichern/Verwerfen. Zunächst ohne Kamera oder Messpipeline. | Gespeicherter Typ ist nach Neustart identisch vorhanden; fehlerhafte Definitionen werden verständlich abgewiesen. |
| 3 – Geometrie und Vorschau | STL lesen, STEP über CadQuery tessellieren, Original erhalten, Vorschau-Mesh zwischenspeichern. Achsen, Markertextur und Bezugsebene anzeigen. | Drehen/Zoomen, Einheiten und Modellgröße stimmen; Änderungen an Bezug/Marker werden direkt sichtbar. Lange Importe blockieren die Oberfläche nicht; Rendering bleibt im GUI-Thread. |
| 4 – Präzise Platzierung | XYZ/Rotation für Ursprung und Marker, Markermaß/Dictionary/ID; optional später Anklicken einer Fläche/Punktes mit Normalenrichtung. | Bekannte CAD-/Markerpunkte bleiben nach Speichern/Laden korrekt; eine Ursprungskorrektur verschiebt die physische Markerplatzierung nicht versehentlich. |
| 5 – Start aus MainGUI/Rhino | Platzhalter an den externen Editor anbinden; zusätzlicher Rhino-Launcher; vorhandene Editorinstanz aktivieren. | Beide Einstiegspunkte öffnen denselben Bibliotheksstand, ohne eine zweite Qt-Ereignisschleife in Tkinter oder Rhino einzubetten. |
| 6 – Messpipeline und Rhino | Gemeinsame Definition statt doppelter Lookups verwenden; neues Spannbock-Pose-/Maskenmodell und Geometrieimport integrieren; Schemaerweiterung explizit versionieren. | Derselbe gemessene Typ hat in Vision und Rhino dieselbe Lage, Orientierung und Abmessung. Alte Typen und Beispieldaten bleiben lesbar. |
| 7 – Prüfung am Aufbau | Synthetische und reale Referenzprüfungen mit alten Typen/neuem Spannbock, mehreren gleichen Typ-IDs, Höhen und Orientierungen. | Softwarekonsistenz getrennt von realer Messabweichung/Wiederholstreuung belegt; keine Genauigkeitszusage allein aus der Vorschau. |

Empfohlener erster freizugebender Umfang: Etappen 0–5 als eigenständig nutzbarer Editor. Die Erkennung verwendet den neuen Spannbock erst nach der gesondert validierten Etappe 6; ein gespeicherter Eintrag allein macht ihn noch nicht automatisch messbar.

## Spannbock: notwendige Anpassung der Messkette

Der aktuelle Code legt alle Spanneisenmarker auf eine gemeinsame horizontale Höhe und rekonstruiert in Rhino ein extrudiertes 2D-Polygon. Beides passt nicht automatisch zum Spannbock. Seine Basis kann beispielsweise auf der Aufspannplatte liegen, während die bisherigen Spanneisen relativ zur Substratoberfläche modelliert sind; der tatsächliche Bezug muss aufgenommen werden.

Für einen auf bekannter Ebene stehenden Spannbock mit horizontalem Marker ist eine typabhängige Markerhöhe bei weiter ebener Auswertung eine schlanke Option. Bei geneigtem/seitlichem Marker ist stattdessen eine volle Markerpose nötig, etwa PnP mit bekannten Markerecken und realer Markergröße. Die endgültige Wahl erfolgt nach Klärung der realen Montage. Ein einzelner ebener Marker kann mehrdeutige/instabile Posen liefern: Kandidaten anhand Vorwärtsprojektion, Auflage-/Höhenbedingungen und plausibler Orientierung prüfen; unklare Ergebnisse abweisen. Mehrere Marker wären eine spätere Erweiterung, keine Vorbedingung für den Editor.

Ein 3D-Spannbock darf nicht einfach als flaches Polygon auf Markerhöhe maskiert werden. Für die Kameraansicht wird die passend transformierte 3D-Geometrie projiziert bzw. gerendert; die Behandlung verdeckter Schweißflächen und die geometrische Belegungs-/Kollisionshülle sind getrennte Aufgaben. Eine bloße 2D-Draufsicht kann bei hohen Körpern und schräger Kamera die Bildverdeckung verfehlen. Die vorhandene Schweißflächenrückprojektion bleibt auf ihrer definierten Ebene; die Erweiterung ist keine allgemeine 3D-Bauteilvermessung.

Rhino soll die echte Modellgeometrie bzw. bewusst gewählte Kollisionsgeometrie mit derselben Transformation platzieren. STEP/BRep und STL/Mesh bleiben unterscheidbar. Den Rhino-Importweg, Einheit und Layer an einem Referenzmodell praktisch prüfen. CAD-Lage und Maschinen-/TCP-Sicherheit sind dadurch nicht automatisch validiert.

## Prüfungen und noch benötigte Angaben

- Rein numerisch: Transformationen mit bekannten Punkten, Inversen, Rotationen, mm/m, Vorwärts-/Rückprojektion und verschiedene Markerhöhen.
- Daten: Bibliotheksversionen, fehlende Geometrien, fehlerhafte Werte, unbekannte IDs, mehrfach erkannte Typ-IDs, lesbare Altdaten und konsistenter Definitionsstand.
- Fachliche Regression: alte Konturen/180°-Korrektur, assistierter Modus, Vision/Rhino-Lage und neue Geometrie einschließlich Verdeckung bei erhöhten Bauteilen.
- Praktisch getrennt: Editor/Rendering unter Windows, Start aus Rhino, Kamera und Referenzmessungen. Erwartete Genauigkeit und Akzeptanzgrenzen aus Anforderungen ableiten, nicht vorgeben.
- Vor Freigabe des neuen Typs im Messbetrieb nötig: reale CAD-Datei, deren Einheit, gewünschter Ursprung/Achsen, Basisbezug, Marker-Dictionary/-ID/-breite und gemessene Montageposition/-orientierung einschließlich Markerträger. Fehlende Angaben nicht durch Standardwerte ersetzen.

## Kameraeinstellungen: separater vorgeschlagener Entwicklungspfad

Bestätigte Nutzergrenze: Auflösung, Bildausschnitt und digitale Skalierung bleiben unverändert; Webcams haben laut Nutzer keinen optischen Zoom. Das beseitigt nicht den Einfluss einer veränderten Fokuslage auf die Intrinsik. Der Nutzer beschreibt den Fokus als fixiert; im ausgelesenen Code fordert `CAM_PARAMETER` hingegen Autofokus 1 an und gibt keinen manuellen Fokuswert vor. Ob/wo das Gerät tatsächlich fokussiert oder gelockt ist, muss am gelieferten Zustand geprüft werden.

Vorgeschlagener Bedienablauf:

```text
Kamera wählen → Livebild → Beleuchtung/Belichtung einstellen
→ am Arbeitsabstand fokussieren → Fokus sperren und prüfen
→ mit diesem Fokus kalibrieren → mit diesem Fokus messen
```

Bei neuem Fokus: vorhandene Kalibrierung als ungeprüft für diesen Zustand behandeln; je nach nachgewiesenem Einfluss neu kalibrieren oder eine zuvor unabhängig bestätigte Zuordnung verwenden. Die Stärke des Fokus-Einflusses ist kameraspezifisch; Schärfe allein bestätigt die geometrische Gültigkeit nicht.

1. Gemeinsamen Kameradienst und Profil für MainGUI/Kalibrierung einführen; Besitz, Wiederöffnen und tatsächliche Werte prüfen. Die bisherigen hardcodierten Werte nicht auf jedes Modell anwenden.
2. Gemeinsamen Parameterdialog an beiden Stellen anbieten. Manuelle Werte, Automatik, Standardwert und nicht unterstützte Eigenschaften sichtbar unterscheiden.
3. Zunächst „Automatische Belichtung/Weißabgleich“ nur für bestätigte Gerätefähigkeiten anbieten. Automatischer Kontrast/Helligkeit sind keine universellen OpenCV-Kamerafunktionen. Ein eigener Optimierer wäre ein separates Verfahren mit Bewertung von Übersteuerung, Rauschen und Featurequalität; ein helles Vorschaubild allein ist kein Zielkriterium für Messqualität.
4. „Fokussieren“ und „Fokus sperren“ mit Rücklesung/Status implementieren, sofern unterstützt. Die Kamera beim Vermessen nicht unbeabsichtigt erneut automatisch fokussieren lassen.
5. Klickfokus nur nach Prüfung von Kamera/Treiber/API: OpenCVs allgemeine Fokus-/Autofokuswerte bieten keinen allgemeinen Fokuspunkt. Native Windows-ROI-Unterstützung ist geräteabhängig. Ersatzweise kann bei manuell steuerbarem Fokus ein ausgewählter Bildbereich als Schärfemaß für eine eigene Fokussuche dienen; Zeitlimit, Beleuchtungsabhängigkeit, Rauschen und Abbruch beachten. Das verändert den Fokus des gesamten Bildes, nicht nur eines Bildbereichs.
6. Fokuszustand und relevante bestätigte/angeforderte Einstellungen als Kalibrierungsmetadaten und Aufnahmeprotokoll dokumentieren, automatische Regelungen mit ihrem Modus. Kein pauschaler Neukalibrierungszwang für jede rein photometrische Änderung.

Empfehlung zur Platzierung: Der eigentliche Fokus-/Parameterdialog ist gemeinsam. Das Kalibrier-Livebild ist ein natürlicher erster Zugang, weil das MainGUI bisher vorwiegend Einzelbilder anzeigt. Im MainGUI kann später derselbe Dialog eine Livevorschau öffnen; Klickfokus ist nicht auf einem alten Einzelbild ohne frische Kamerarückmeldung auszuführen. Die vorhandene Polygoninteraktion darf dabei keine konkurrierende Klickfunktion erhalten.

## Dokumentationsgrundlage

- [PyVistaQt: QtInteractor und Ereignisschleife](https://qt.pyvista.org/usage.html)
- [CadQuery: Import/Export, STEP und Mesh](https://cadquery.readthedocs.io/en/latest/importexport.html)
- [Qt: lokale Prozesskommunikation](https://doc.qt.io/qtforpython-6/PySide6/QtNetwork/QLocalServer.html)
- [OpenCV 4.13: Marker-/PnP-Pose](https://docs.opencv.org/4.13.0/d5/d1f/calib3d_solvePnP.html)
- [Kalibrierpraxis: Fokus beibehalten](https://calib.io/blogs/knowledge-base/calibration-best-practices)
- [OpenCV: geräte-/backendabhängige Kameraeigenschaften](https://docs.opencv.org/4.13.0/d4/d15/group__videoio__flags__base.html)
- [Windows: erweiterte Kamerasteuerung und ROI](https://learn.microsoft.com/en-us/windows-hardware/drivers/stream/extended-camera-control-properties)

Diese Dokumentation belegt mögliche APIs; Paketkombination, konkrete Webcam-Fähigkeiten, geometrisches Modell und Rhino-Import sind noch praktisch zu prüfen.

## Konkretisierung von Schritt 6: Vorschlag zur Prüfung, noch nicht freigegeben

Nutzerauftrag: Vor Implementierung genau erklären, wie die bestehende Markerpositionserkennung das Bibliotheksformat nutzen kann. Bestehende Erkennung gezielt erweitern; kein Austausch des Verfahrens. Gewünscht sind je Definition ArUco-ID, reale Breite, Modellpfade und Markerhöhe über WOKS. Dieser Abschnitt ist ein Vorschlag, keine bereits implementierte Schnittstelle oder neue Freigabe.

### Vorhandene Anknüpfungspunkte

- `visionPipeline.detect_aruco()` erkennt `DICT_5X5_100`, filtert anhand `CLAMP_POLYGON_LUT` und der erweiterten Aufspannplattenmaske und bestimmt Markerzentrum/Yaw über die Homographie einer bislang globalen Spanneisenebene.
- `getWorkPlaneHomography(z)` unterstützt bereits eine vorgegebene WOKS-Höhe; die Schweißebene bleibt ein eigener bestehender Pfad.
- `createSpanneisenMask()` verwendet bisher normierte 2D-Polygone, globale Markerbreite und dieselbe globale Höhenebene.
- `createCADPositions()` exportiert bei Bestands-Spanneisen X/Y des Markers, aber Z der Schweißebene, nicht dessen Markerhöhe. Dieses Feld darf nicht still umgedeutet werden.
- Rhino benutzt seine eigene Bestands-Lookuptabelle und extrudiert die 2D-Kontur pauschal um 20 mm. Ein Bibliotheksmodell braucht stattdessen die eigenen Komponenten und ihre Transformationen.
- Die Bibliothek enthält bereits Dictionary/ID/Breite, relative Modellpfade/Prüfsummen, CAD-Auflagebezug und vollständige Markerpose mit Trägerbindung sowie lineare Führungen. Montagebezug zum WOKS und eine für die Messpipeline freigegebene Typzuordnung fehlen noch.

### Erforderliche Definition und Montagebezug

1. Stabile Typkennung, Name, Schema/Revision, explizite Einheiten und aktive Zuordnung `(Dictionary, ID)` zu genau einer Definition. Mehrere erkannte Exemplare dieses Typs sind weiterhin erlaubt; sie erhalten eigene Instanzkennungen.
2. Reale Markerbreite einschließlich schwarzem Markerrand, ohne weißen Außenrand; Markermitte und +X/+Y/+Z-Konvention wie im Editor. Breite wird nicht als nachträglicher Skalierungsfaktor zur Anpassung eines korrekt bemaßten CAD-Modells missbraucht.
3. Vollständige Markerpose relativ zum Auflage-/Spannmittelbezug F: XYZ und Orientierung, ggf. über Trägerbewegung abgeleitet. Nur Markerhöhe und Dateipfad würden das Modell noch nicht korrekt positionieren.
4. Vollständige Komponentenliste, relative Quellpfade/Prüfsummen, Einheit/Quellmaßstab und Transformationen/Führungsstellungen. Fehlender Auflagebezug ist ein unfertiger Entwurf, kein bestätigter CAD=WOKS-Bezug.
5. Expliziter Montagebezug: direkte Spannplattenauflage oder z. B. Schweißplattenoberseite. Die Markerhöhe zum WOKS ist ein Aufbauwert, keine überall gültige unveränderliche Typeigenschaft. Für direkte Montage mit F-+Z nach oben gilt `z_marker_W_mm = z_support_top_W_mm + h_marker_F_mm`; bisheriger Zellenmodellwert der ersten Größe: 20 mm, nicht neu vermessen. Bei Substratauflage kommt deren tatsächliche Dicke hinzu. Die Bestands-Spanneisen behalten zunächst ihren bisherigen Höhenpfad.
6. Die gewünschte numerische WOKS-Markerhöhe kann für einen festgelegten Aufbau mitgespeichert werden, aber ausdrücklich als abgeleiteter Wert zusammen mit Montagebezug/Aufbauwerten. Beim Speichern bzw. vor Verwendung neu ableiten und auf Konsistenz prüfen, statt zwei unabhängig editierbare Höhen zu führen. Die Messausgabe speichert immer die tatsächlich verwendete absolute Höhe und den Aufbaustand. Homographiematrizen werden je Aufnahme aus der aktuellen ChArUco-Pose berechnet, nicht als dauerhaft gültige Bibliotheksdaten gespeichert.

### 6a: Bibliothek und Höhen an die bestehende Positionserkennung anbinden

Eine kleine gemeinsame Laufzeitdefinition/Adapter zwischen `LibraryStore` und Vision verwenden, ohne den Qt-Editor in die Pipeline zu importieren. Bibliothek und Geometrien einmal je Messlauf als unveränderlichen Stand laden/prüfen. Zunächst bestehendes Fixture-Dictionary beibehalten; andere im Editor mögliche Dictionaries nur ausdrücklich unterstützt aktivieren. Ein unbekanntes oder mehrdeutiges Mapping wird gemeldet und nicht durch eine beliebige Kontur ersetzt.

Marker-Eckendetektion, ChArUco-Referenz und Entzerrung bleiben die Grundlage. Nach Typzuordnung dessen Montagehöhe bestimmen und `getWorkPlaneHomography(z_marker)` aufrufen. Unterschiedliche Höhen erhalten getrennte Matrizen; identische Höhen können innerhalb derselben Aufnahme dieselben Matrizen verwenden. So entfallen die globale Höhe und Breite für Bibliothekstypen, nicht das bisherige Messprinzip.

Den bestehenden Platten-Bildfilter beim hohen Bock gezielt prüfen: Er akzeptiert bisher nur Markermittelpunkte innerhalb der um pauschal 80 Pixel erweiterten Plattenmaske, noch vor der Höhenrückrechnung. Durch perspektivischen Höhenversatz kann ein hoher Marker außerhalb dieses Bildbereichs liegen, obwohl der Bock auf der Platte steht. Bei Bedarf nur für Bibliothekstypen die Prüfung nach deren Höhen-/Montagerückrechnung am fachlich richtigen Auflagebezug ausführen oder den Filter geometrisch höhenabhängig gestalten. Ein pauschal größerer Pixelrand ist kein allgemein gültiges Geometriemodell; physische Plattenreferenz zuerst prüfen. Der Bestandsvergleich muss eine entsprechende Änderung separat ausweisen.

Die vier Markerecken mit der zugehörigen inversen Homographie zurückrechnen; im Bibliothekspfad deren Mittelpunkt in der metrischen Ebene bestimmen, +X aus der dekodierten Kantenreihenfolge. Der bisherige Bildmittelwert ist unter Perspektive nicht allgemein der projizierte geometrische Mittelpunkt. Diese kleine geometrische Präzisierung separat testen; der Bestandsvergleich muss offen ausweisen, falls später auch der alte Pfad entsprechend korrigiert werden soll. Die reale Markerbreite dient zusätzlich zur Plausibilitätsprüfung der rückgerechneten Kantenlängen; Grenzwerte erst begründen/festlegen.

Aus Markerposition/Yaw und bekannter Marker-Montagepose folgt die Spannmittelpose. Mit W = WOKS, F = Spannmittelbezug, M = Marker und Spaltenvektoren: `T_W_from_F = T_W_from_M @ inverse(T_F_from_M)`. Das ist eine Montagekorrektur auf dem bestehenden ebenen Platzierungsmodell, keine neue freie 6D-Objekterkennung. Marker-/Auflageflächen und Richtungen müssen dazu die gewählte ebene Konfiguration erfüllen. Die bisherige pauschale 180°-Korrektur wird nur für Bestandsdefinitionen verwendet; bei Bibliotheksmodellen gilt die gespeicherte Montageorientierung genau einmal.

Für reproduzierbare Vergleiche bleibt der Bestandsmodus zunächst verfügbar. Aktivierung der Bibliothekszuordnungen muss bewusst erfolgen; bei überlappenden IDs keine automatische Vorrangregel. Bibliotheksentwürfe ohne gültigen Messbezug werden nicht durch Vorschau-Defaults messfähig.

### 6b: Bildmaskierung aus dem Modell

Für neue Typen die Komponenten mit derselben Pose und denselben Führungsstellungen wie für den späteren CAD-Export in WOKS transformieren. Einmalig erzeugte/verifizierte Meshdaten aus dem vorhandenen Import-/Cachepfad verwenden, nicht STEP bei jedem Bild neu tessellieren. Die 3D-Dreiecke über die aktuelle Kamerapose in das entzerrte Messbild projizieren und ihre Bildflächen vereinigen. `point3d_to_pixel()`/die vorhandene Kameratransformation sind Ausgangspunkt; gleiche Kameramatrix und bei entzerrtem Bild keine erneute Verzerrung.

Nicht alle Modellpunkte mit der Marker-Homographie projizieren: Sie haben unterschiedliche Z-Koordinaten. Eine reale 3D-Vorwärtsprojektion ist nötig. Bestandskonturen und bisherige Maskenerweiterungen bleiben im Bestandszweig zunächst erhalten. Die neue Maske ist eine Ausschlussmaske für Bildauswertung, kein geprüfter Fräs-/Roboter-Sicherheitsabstand. Assistierte Polygoninteraktion und experimentelle Automatik getrennt prüfen.

### 6c: Messausgabe und Rhino

Definitionen/Bibliothek und erkannte Instanzen bleiben getrennte Dateien bzw. Datenbereiche. Die versioniert ergänzte Messausgabe enthält pro Bibliotheksinstanz Typ-/Instanzkennung, Dictionary/ID, tatsächlich verwendete Markerhöhe, Marker- und Spannmittelpose mit eindeutigen Rahmen/Einheiten sowie Komponentenstellungen und referenzierte Geometrie/Prüfsummen. Den verwendeten Definitionsstand bzw. notwendigen Snapshot mitgeben, damit Rhino nicht nach einer zwischenzeitlichen Bibliotheksänderung ein anderes Modell lädt. Bestandsfelder und insbesondere ihr Z-Sinn bleiben unverändert. Neue Ausgabe nur mit passend erweitertem Rhino-Leser verwenden; Format-/Fähigkeitsprüfung bei der Übergabe vorsehen.

Rhino liest die fertige Instanzlage aus der Messausgabe und importiert die zugehörigen STEP-/STL-Komponenten. Es berechnet weder neue Markerwinkel noch Homographien. Komponentenbewegung und CAD-Auflagekorrektur werden genau einmal verkettet, die bestehende globale Extrusionshöhe gilt nicht für importierte 3D-Modelle. Pipeline-Schnittstelle in m; Editor/Modelle und Rhino-Arbeitspfad in mm, Umrechnung an expliziter Grenze einschließlich aller Translationen. Vor Auswahl eines konkreten Rhino-Importaufrufs reale Rhino-8-API, Dokumenteinheit und Rückgabe der importierten Objekte prüfen. Der echte Rhino-Import wurde bisher nicht praktisch geprüft.

### Vor Freigabe zu klärende Punkte

- Die am 27.10.2026 vorgefundene aktuelle Bibliothek verwendet ID 60 für den Bock und 61 für ein Spanneisen, jeweils `DICT_5X5_100`/22,5 mm. Die Bestandsdefinitionen verwenden 60–62 für drei andere/festgelegte Spanneisenkonturen und global 30 mm. Dasselbe `(Dictionary, ID)` kann im selben Lauf nicht zwei verschiedene Definitionen bezeichnen. Freie bestätigte IDs oder bewusst ersetzte Bestandszuordnungen festlegen.
- Bock: gespeicherte lokale Marker-Z-Koordinate aktuell 0 mm bei identischem CAD-/Auflagebezug; direkte Montage ergäbe damit 20 mm WOKS. Das ist ein Datenbefund, keine Bestätigung realer Markerhöhe oder Montage. Reale Position/Orientierung/Breite prüfen. Beim Bibliotheks-Spanneisen fehlt aktuell noch der Auflagebezug.
- Der einfache Höhen-Homographiepfad setzt Marker parallel zur WOKS-XY-Ebene und einen entsprechend eben aufgestellten Spannmittelbezug voraus. Ein geneigter/seitlicher Marker wird zunächst als nicht unterstützt gemeldet; eine Einzelhöhe beschreibt nicht seine gesamte Ebene. Allgemeine 3D-Pose ist eine gesonderte Erweiterung.
- Ein Marker am festen Bock liefert nicht die Backenstellung. Der gespeicherte q-Wert ist eine manuelle Konfiguration und pro erkannter Instanz zu bestätigen bzw. zuzuweisen. Unterschiedlich eingestellte Exemplare mit gleicher Typ-ID dürfen nicht unbemerkt dieselbe Stellung erhalten. Ein zweiter Marker oder eigenständige Backenerkennung wäre ein späterer Auftrag. Insbesondere ein Marker auf der beweglichen Backe mit unbekanntem q liefert noch keine vollständige Lage des gesamten Aufbaus.

### Vorgeschlagene Abnahme

Je Teilschritt getrennte Prüfung: (a) gleiche Bilder und Kalibrierungen im Bestandsmodus gegen gesicherten bisherigen Stand; (b) synthetische bekannte Marker-/Montageposen, mehrere parallele Höhen und Vorwärts-/Rückprojektion, Offset/Yaw, Einheiten und Mittelpunkt; (c) wiederholte Typ-IDs als unabhängige Instanzen, aktive Zuordnungskonflikte/Unbekannte/fehlende Dateien; (d) bildliche Modellüberlagerung, Maske und CAD-Komponenten aus identischem Instanzstand einschließlich Backe; (e) echter Rhino-Import und unabhängige reale Referenzmessung. Numerische/GUI-Prüfungen ersetzen keinen Genauigkeitsnachweis am Aufbau.

Fachliche Dokumentationsbasis: [OpenCV 4.13 Homographien](https://docs.opencv.org/4.13.0/d9/dab/tutorial_homography.html), [ArUco und Markerkoordinaten](https://docs.opencv.org/4.13.0/d5/dae/tutorial_aruco_detection.html), [3D-Projektion](https://docs.opencv.org/4.13.0/d9/d0c/group__calib3d.html). In dieser Beratung wurde keine dieser Änderungen implementiert und kein neuer Laufzeit-/Hardwaretest ausgeführt.

## Ergänzende Beratung: einheitliche Testbibliothek und automatische Bildmaskierung

Der Nutzer erwägt, die alten normierten Spanneisenkonturen vorübergehend zu pausieren und ausschließlich die neue Bibliothek zu testen; ein detaillierteres Spanneisenmodell ist bereits eingetragen. Das ist eine erwogene Änderung des Testkonzepts, noch kein Implementierungsauftrag. Empfehlung: einheitlicher neuer Bibliotheksbetrieb für den Test, Bestandsstand als reproduzierbare Rückkehr-/Vergleichsbasis sichern; keine gleichzeitig aktiv gepflegten zweiten Typdefinitionen und keine stille Ersatzgeometrie aus den Alt-Lookups. Damit entfällt im neuen Testbetrieb die parallele Zuordnung derselben IDs an alte und neue Typen; physisch verwendete Tags müssen trotzdem zur neuen Zuordnung passen. Die obige Empfehlung eines zunächst wählbaren Bestandsmodus ist damit eine Alternative, keine Voraussetzung des neuen Entwurfs.

Konkreter Codeanschluss: `runVisionPipeline()` bildet bereits `auto_edge_mask = spannplatte_edge_mask AND NOT spanneisen_mask`. `runAutoPipeline()` berechnet Canny auf dem vollständigen beleuchtungskorrigierten Graubild, löscht danach die Kantenpixel außerhalb der gültigen Suchmaske und ruft erst anschließend Hough auf. Nur für die Debuganzeige wird das Graubild selbst maskiert. Dieses Verhalten soll bei Anbindung der neuen Modellmaske erhalten bleiben, damit nicht neu eingeführte schwarze Bildflächen künstliche Canny-Randkanten erzeugen. Die Schnittstelle bleibt eine binäre Bildmaske in voller Capture-Auflösung mit identischem Bildkoordinatensystem.

Vorgeschlagene Maskenerzeugung je erkannter Instanz: Modellkomponenten aus derselben Definition wie für Rhino laden, Führungsstellung und Spannmittelpose anwenden, 3D-Oberflächen mit der bekannten Kamerageometrie ins entzerrte Bild projizieren, projizierte Dreiecke flächig rasterisieren und alle Komponenten-/Instanzmasken vereinigen. Es entstehen gefüllte Bildflächen und keine bloßen CAD-Kanten. Perspektivische Silhouette statt senkrechtem WOKS-Fußabdruck oder Projektion aller Punkte auf die Markerhöhe verwenden. Für einen ersten konservativen Bildausschluss können eingeschlossene kleine Öffnungen je Instanz gefüllt werden; dies ist eine ausdrücklich zu prüfende Maskierungsstrategie, kein genauer Nachbau sichtbarer Freiflächen. Keine gemeinsame konvexe Hülle über mehrere Spannmittel bilden, die dazwischen freie Plattenbereiche verschließen würde.

Anschließend Maskenrand über morphologische Dilatation ergänzen. Die bestehende 45×45-Pixel-Dilatation ist ein verfügbarer Vergleichs-Ausgangspunkt, kein bestätigter Rand für neue Geometrien oder ein Sicherheitsabstand in mm. Reale Schatten werden nicht aus einer reinen Geometrieprojektion bestimmt. Randgröße, Beleuchtung und Modell-/Posenabweichung müssen anhand des Bildes bewertet werden. Zu große Masken entfernen ebenfalls echte Substratkanten; eine unter dem Spannmittel verdeckte Kante wird durch Maskieren nicht wieder sichtbar. Die bestehende Viereck-/Linienpaarannahme der Automatik und deren experimenteller Status bleiben bestehen.

Empfehlung für die erste Abnahme: unverändertes entzerrtes Bild mit farbigen Modellkonturen, gefüllter Modellmaske, zusätzlichem Maskenrand und verbleibendem Suchbereich anzeigen. Erst wenn Position/Orientierung/Höhen/Backenstellung und Silhouette zum realen Bild passen, Canny-/Hough-Ergebnis bewerten. Eine falsche oder unbekannte Backenstellung und ein nicht erkannter bzw. unvollständig definierter Typ dürfen nicht unbemerkt als korrekt maskiertes Spannmittel gelten. Das aktuelle Bibliotheks-Spanneisen hat noch keinen Auflagebezug; dieser ist für den Messbetrieb festzulegen. Für die Maskierung können aus der einzigen CAD-Definition abgeleitete, geprüfte und zwischengespeicherte Meshdaten verwendet werden; eine zweite manuell gepflegte 2D-Kontur ist nicht nötig. Vereinfachung nur mit Vergleich der projizierten Silhouette, nicht mit ungeprüftem Entfernen relevanter Außenkontur.

Nur Beratung und Dokumentation, kein Programmcode und keine Nutzerbibliothek verändert. Keine neuen Laufzeit-, Bild- oder Hardwaretests durchgeführt. Dokumentationsabgleich: [OpenCV 4.13 3D-Projektion](https://docs.opencv.org/4.13.0/d9/d0c/group__calib3d.html), [morphologische Operationen](https://docs.opencv.org/4.13.0/d9/d61/tutorial_py_morphological_ops.html).
