# BeamCaustic

Python-Programm zur Berechnung der Ausbreitung Gaußscher Strahlen durch einen
optischen Aufbau aus Linsen, Spiegeln und planparallelen Platten. Gerechnet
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
- Speichern und Laden als JSON, Export der Beam-Info als CSV und des Plots als
  PNG, PDF oder SVG.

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

Als Bibliothek:

```python
from beamcaustic import Beam, BeamAxis, Component, Lens, Setup

setup = Setup(Beam(514.527, BeamAxis(w0=0.15, z0=0, m2=1.1)),
              [Component("L1", Lens([250]), 505)])
for row in setup.propagate().rows:
    print(row.name, row.side, row.x.radius, row.x.waist_position)
```

## Tests

```bash
pytest
```

`tests/test_reference.py` prüft alle Werte des Beispielaufbaus
`examples/pm_faser_setup.json` (514,527 nm, w0 = 0,15 mm, M² = 1,1, Linsen mit
250 / 250 / −200 mm) gegen eine Referenzrechnung.
