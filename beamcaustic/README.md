# BeamCaustic

Python-Programm zur Berechnung der Ausbreitung Gaußscher Strahlen durch einen
optischen Aufbau aus Linsen, Spiegeln und planparallelen Platten bis zur
Einkopplung in eine Singlemode-Faser. Gerechnet
wird mit dem komplexen Strahlparameter *q* und ABCD-Matrizen, getrennt für die
x- und y-Achse. Die Strahlqualität geht über M² ein (eingebetteter Gaußstrahl
mit λ_eff = M²·λ).

![Oberfläche](docs/screenshot.png)

## Funktionen

- **Komponententabelle**: Name, Typ, Position, Referenz und Parameter direkt
  in der Tabelle bearbeiten. Dezimalkomma und Dezimalpunkt werden akzeptiert.
  - *Linse*: `f` oder `fx / fy` (Zylinderlinse: `100 / inf`)
  - *Spiegel*: `ROC / AOI`, unter Einfallswinkel astigmatisch
    (f_t = R·cosθ/2, f_s = R/(2·cosθ)); `ROC = 0` bedeutet Planspiegel
  - *Platte*: `Länge / Brechzahl / AOI`, verkippte Platten mit getrennter
    reduzierter Länge für die tangentiale und sagittale Ebene
  - *Faser*: `MFD [µm]` oder `MFD / MFD_y` (elliptisches Modenfeld). Die
    Fasertaille (Radius w_f = MFD/2) liegt an der Endfläche, die Wellenfront
    ist dort eben. Die Faser ist der Endpunkt des Strahlwegs: Komponenten
    dahinter werden mit einer Warnung ignoriert.
  - *Ref.*: `0` = Position absolut, `k` = Abstand zur Komponente Nr. `k`
- **Startstrahl** (Analyse → Strahl-Einstellungen): Wellenlänge, w0, Lage der
  Taille und M², optional astigmatisch mit getrennten Werten für x und y.
- **Kaustik-Plot**: ±w(z) mit Markierung der Komponenten und Taillen. Mit dem
  Schieberegler lässt sich die Position oder ein Parameter einer Komponente
  live verändern („Übernehmen“ schreibt den Wert in die Tabelle, „Verwerfen“
  setzt ihn zurück). Fährt man mit der Maus über den Plot, zeigt die
  Statusleiste z und w.
- **Beam-Info**: vor und hinter jeder Komponente Strahlradius, lokale
  Divergenz, Krümmungsradius, Lage und Radius der Taille sowie Rayleighlänge.
- **Faserkopplung** (siehe unten): Wirkungsgrad η in der Statusleiste, im
  Plot-Titel, in einer eigenen Tabelle neben der Beam-Info, im CSV-Export und
  in der Ausgabe von `beamcaustic table`. Im Plot ist die Faser violett
  markiert, das ideal angepasste Ziel-Modenfeld ist gestrichelt eingezeichnet,
  und rechts zeigt ein Zoom die letzten Mikrometer vor der Endfläche.
- **Kopplung optimieren** (Analyse → Kopplung optimieren…, Strg+K): Positionen
  und optional Brennweiten (bei Spiegeln ROC) gewählter Komponenten werden
  innerhalb einstellbarer Grenzen frei gegeben. Ablauf: grobe Rastersuche über
  den ganzen Bereich, danach lokale Optimierung (scipy, Nelder-Mead und
  L-BFGS-B) ab den besten Rasterpunkten. Das Ergebnis erscheint als Vorschau
  im Plot. „Übernehmen“ schreibt es in die Tabelle, „Verwerfen“ setzt es
  zurück.
- Speichern und Laden als JSON, Export der Beam-Info als CSV und des Plots als
  PNG, PDF oder SVG.

## Faserkopplung

Kopplungswirkungsgrad aus dem Überlapp des Strahls mit dem Fasermode an der
Endfläche, pro Achse (w, R: Strahlradius und Krümmungsradius an der
Endfläche, w_f = MFD/2):

    η_x = 2 / sqrt((w/w_f + w_f/w)² + (π·w·w_f / (λ·R))²),    η = η_x · η_y

Mit der Strahltaille w0 und ihrem Abstand Δz zur Endfläche zerfällt derselbe
Wert exakt in zwei Faktoren (je Achse, η = η_Größe · η_Lage):

    η_Größe = 2 / (w0/w_f + w_f/w0)                           falsche Taillengröße
    η_Lage  = 1 / sqrt(1 + (λ·Δz / (π·(w0² + w_f²)))²)        falsche Taillenlage

Als λ wird wie bei der Ausbreitung λ_eff = M²·λ verwendet. Für M² = 1 ist das
der exakte Überlapp. Für M² > 1 zeigt das Programm einen Hinweis: Der Wert
ist dann nur eine Obergrenze (Näherung eines eingebetteten Gaußstrahls), weil
Anteile höherer Moden nicht in die Singlemode-Faser koppeln.

![Faserkopplung](docs/kopplung.png)

Beispiel: `examples/pm_faser_kopplung.json` ist der PM-Faser-Aufbau mit
Koppellinse (f = 11 mm) und Faser. **Der MFD von 3,3 µm ist ein Platzhalter**:
Bitte den echten MFD der eigenen Faser als Parameter der Komponente „Faser“
eintragen.

## Installation

```bash
pip install -e ".[test]"
```

## Start

Oberfläche:

```bash
beamcaustic examples/pm_faser_setup.json
```

Ohne Oberfläche:

```bash
beamcaustic table examples/pm_faser_setup.json
```

```bash
beamcaustic plot examples/pm_faser_setup.json -o kaustik.png
```

```bash
beamcaustic csv examples/pm_faser_setup.json -o beaminfo.csv
```

Mit Faser hängt `table` eine Tabelle zur Faserkopplung an (η gesamt und je
Achse, aufgeteilt nach Taillengröße und Taillenlage), `csv` einen eigenen
Block und `plot` den Zoom auf die Endfläche:

```bash
beamcaustic table examples/pm_faser_kopplung.json
```

Als Bibliothek:

```python
from beamcaustic import Beam, BeamAxis, Component, Lens, Setup

setup = Setup(Beam(514.527, BeamAxis(w0=0.15, z0=0, m2=1.1)),
              [Component("L1", Lens([250]), 505)])
for row in setup.propagate().rows:
    print(row.name, row.side, row.x.radius, row.x.waist_position)
```

Faserkopplung und Optimierer ohne Oberfläche:

```python
from beamcaustic import load_setup
from beamcaustic.optimize import Variable, optimize_coupling

setup = load_setup("examples/pm_faser_kopplung.json")
print(setup.propagate().coupling.summary())
# L3 (Index 2) zwischen 610 und 800 mm, Faserabstand (Index 5) 5–20 mm frei
res = optimize_coupling(setup, [Variable(2, "distance", 610, 800),
                                Variable(5, "distance", 5, 20)])
print(res.values, res.eta)
```

## Tests

```bash
pytest
```

`tests/test_coupling.py` prüft die Faserkopplung: perfekte Anpassung
ergibt η = 1, reine Fehlanpassung von Taillengröße oder Taillenlage stimmt mit
der analytischen Formel überein, der Optimierer findet eine bekannte Lösung
wieder, und JSON mit Faser übersteht Speichern und Laden.
`tests/test_gui.py` enthält Smoke-Tests der Oberfläche, auch für Kopplungsanzeige
und Optimierungsdialog (headless mit `QT_QPA_PLATFORM=offscreen`).

`tests/test_reference.py` prüft alle Werte des Beispielaufbaus
`examples/pm_faser_setup.json` (514,527 nm, w0 = 0,15 mm, M² = 1,1, Linsen mit
250 / 250 / −200 mm) gegen eine Referenzrechnung.
