# BeamCaustic → Optical Simulation Platform: Analyse und Entwicklungsplan

Stand: 2026-12-06 · Phase 1 (Analyse) und Phase 2 (Spezifikation) · Status: **Entwurf zur Freigabe**

> **Zur Benennung.** Die Aufgabenstellung nennt die Ausgangssoftware „CaSi Cavity
> Simulator“. Im Repository liegt jedoch **BeamCaustic** (`beamcaustic/`), eine
> eigenständige Python-Implementierung, deren Referenztests
> (`tests/test_reference.py`) gegen die Werte eines Bildschirmfotos des
> PM-Faser-Aufbaus prüfen. Dieser Plan behandelt BeamCaustic als Ausgangsbasis.
> Code oder Oberfläche eines anderen Programms werden nicht übernommen.

---

## Teil 1 – Analyse der bestehenden Software (Phase 1)

### 1.1 Umfang und Architektur

| Modul | Zeilen* | Aufgabe | GUI-unabhängig |
|---|---|---|---|
| `beam.py` | ~110 | Startstrahl, `BeamState` (w, R, w0, z0, zR, Divergenz aus q) | ja |
| `elements.py` | ~220 | Linse, Spiegel, Platte, Faser als ABCD-Matrizen (x, y getrennt) | ja |
| `system.py` | ~190 | Positionsauflösung (absolut/relativ), Propagation, Kaustik | ja |
| `coupling.py` | ~130 | Überlapp Gauß ↔ Fasermode, Aufteilung Größe/Lage | ja |
| `optimize.py` | ~170 | Rastersuche + Nelder-Mead/L-BFGS-B (scipy) | ja |
| `io.py` | ~170 | JSON-Projekt, CSV-Export | ja |
| `plotting.py` | ~110 | gemeinsame Plot-Bausteine (Faser, Zoom) | ja (matplotlib) |
| `cli.py` | ~120 | `table`, `plot`, `csv` | ja |
| `gui.py` | ~1120 | PySide6-Oberfläche | nein |
| Tests | 31 | Referenzwerte, Grenzfälle, Kopplung, GUI-Smoke | – |

\* gerundet

**Bewertung:** Die geforderte Trennung von Physik und Oberfläche ist im Kern
bereits vorhanden: Alle Berechnungen laufen ohne Qt, die GUI ruft nur
`Setup.propagate()` auf. Das ist eine gute Basis für einen schrittweisen
Ausbau ohne Neuentwicklung.

### 1.2 Implementierte Physik und Konventionen

| Größe / Modell | Implementierung | Bewertung |
|---|---|---|
| q-Parameter | `q = (z − z0) + i·zR`, `1/q = 1/R − i·λ_eff/(π w²)` | korrekt (Kogelnik & Li 1966) |
| M² | eingebetteter Gaußstrahl, `λ_eff = M²·λ0` in zR und q | Standardmodell (Siegman); siehe 1.4 |
| Freiraum | q → q + d | korrekt, **nur n = 1** |
| Dünne Linse | [[1,0],[−1/f,1]], fx/fy getrennt | korrekt |
| Spiegel unter AOI | f_t = R·cosθ/2 (x), f_s = R/(2cosθ) (y), R > 0 fokussierend | korrekt; Vorzeichen nicht dokumentiert |
| Verkippte Platte | reduzierte Längen d_s = L/n, d_t = d_s·cos²θ/cos²θ' | korrekt, Test gegen Brewster-Fall |
| Verkettung | sequenziell q_{k+1} = M_k(q_k) in Ausbreitungsreihenfolge | physikalisch korrekt |
| Faserkopplung | Überlapp-Formel für flache Fasermode, λ_eff | korrekt für M² = 1 |
| Konvention q in Medien | „reduzierte“ Größen (q̂ = q/n, det M = 1) nur implizit in `Plate` | **nicht dokumentiert** |
| Einheiten | intern **mm** und **nm**, Divergenz rad | konsistent, aber nicht SI |

### 1.3 Gefundene Fehler und Schwächen

| ID | Schwere | Befund | Nachweis | Vorschlag |
|---|---|---|---|---|
| F1 | mittel | `Lens([f, 0])`: fy = 0 wird **still** als Einheitsmatrix gerechnet (keine Linse), statt abgewiesen zu werden. Nur fx wird validiert. | `Lens([100,0]).matrices()` → y-Matrix = Einheitsmatrix | `validate()` auch für fy; Test |
| F2 | mittel | Quellenangabe in `Plate`: „Kogelnik et al., Appl. Opt. 11, 1972“. Die Arbeit zu astigmatisch kompensierten Resonatoren erschien nach meinem Kenntnisstand in *IEEE J. Quantum Electron.* QE-8 (1972). Appl. Opt. 11 (1972) ist vermutlich mit Smith (SBS/SRS) verwechselt. | Code-Kommentar | Quelle prüfen (Crossref) und korrigieren |
| F3 | mittel | Schieberegler-Auflösung fest 0,1 Einheit (`_scale = 10`). Für die Faserposition (Toleranzen im µm-Bereich, z_R ≈ 15 µm im Beispiel) ist das zu grob. | `gui.py` | einheitenabhängige Schrittweite |
| F4 | niedrig | Freiraum nur mit n = 1. Medien (Fokus in Glas, Faser, Kristall) sind nicht abbildbar, nur Platten als reduzierte Länge. | `system.py` | Medium-Segmente (Phase 4) |
| F5 | niedrig | Kopplung: λ_eff = M²·λ0 im Phasenterm ist eine **Modellentscheidung** (dokumentiert in `coupling.py`), für M² > 1 nur Obergrenze. | `coupling.py` | als Näherung im Modellregister führen |
| F6 | niedrig | Keine Fresnel-Verluste, keine laterale/angulare Fehljustage in der Kopplung. | – | Phase 5 |
| F7 | niedrig | Vorzeichen- und Koordinatenkonventionen (R > 0 divergent, ROC > 0 konkav, x = tangential) stehen nirgends zentral. | – | Konventionsdokument (Phase 2b) |
| F8 | Hinweis | Die Kaustik sucht Segmente linear (O(N·Segmente)). Für heutige Aufbauten unkritisch, für Monte-Carlo mit 10⁵ Läufen relevant. | `system.py` | vektorisieren in Phase 7 |

Alle bisherigen Referenzwerte (`test_reference.py`) bleiben unverändert gültig.
Keiner der Befunde betrifft den Referenzaufbau.

### 1.4 Fachliche Anmerkungen zur Aufgabenstellung

Diese Punkte sollten vor der Implementierung festgelegt werden. Sonst würde
der Plan Formeln umsetzen, die in der vorgegebenen Form falsch oder
mehrdeutig sind.

1. **Matrixreihenfolge.** `M_total = M1·M2·…·Mn` stimmt nur, wenn M1 das
   **zuletzt** durchlaufene Element ist. Wird M1 zuerst durchlaufen, gilt
   `M_total = Mn·…·M2·M1`. Im Programm gilt Letzteres; die Spezifikation wird
   entsprechend formuliert und durch einen Test (Gesamtmatrix gegen
   elementweise q-Transformation) abgesichert.
2. **q in Medien.** `1/q = 1/R − i·λ0/(π n w²)` gilt für das „echte“ q im
   Medium. BeamCaustic arbeitet (implizit) mit reduzierten Größen
   q̂ = q/n, bei denen ABCD-Matrizen det = 1 haben und Grenzflächen keine
   eigene Matrix brauchen (Siegman, *Lasers*, Kap. 15). **Vorschlag:**
   reduzierte Konvention beibehalten, dokumentieren und bei der Ausgabe in
   physikalische Größen umrechnen.
3. **M² in ABCD.** Für den **zweiten-Moment-Strahlradius** (ISO 11146) ist das
   M²-Modell in verlustfreien, aberrationsfreien paraxialen ABCD-Systemen ohne
   Blenden nach meinem Kenntnisstand nicht nur eine Näherung, sondern exakt
   (Bélanger 1991; Siegman 1990). **Näherungen** sind dagegen: das
   Gauß-Intensitätsprofil I(r,z), die Gouy-Phase, die Faserkopplung und alles
   mit Blenden oder Aberrationen. Das Programm kennzeichnet genau diese
   Größen bei M² > 1 als Näherung bzw. Obergrenze.
4. **Intensitätsverteilung** `I = 2P/(πw²)·exp(−2r²/w²)` gilt nur für den
   TEM00-Strahl. Bei M² > 1 wird nur die Spitzenintensität als
   „gaußäquivalent“ (Näherung) ausgegeben, kein Profil.
5. **Laterale Fehljustage.** Die Formel
   `η = 4w1²w2²/(w1²+w2²)² · exp(−2Δx²/(w1²+w2²))` ist der rotationssymmetrische
   Fall mit **beiden Taillen in derselben Ebene** und ebenen Wellenfronten.
   Sie wird nur unter genau diesen Voraussetzungen verwendet, sonst die
   numerische 2D-Integration (Kreuzvalidierung beider im Test).
6. **Sellmeier.** In vielen Datenblättern ist λ in µm einzusetzen und Ci
   bereits quadriert (µm²); bei anderen ist Ci eine Resonanzwellenlänge. Die
   Datenbank speichert die Form explizit, um Verwechslungen zu vermeiden.
7. **SBS.** Einverstanden: kein universeller Schwellwert. Mindestens drei
   getrennte Modelle (Smith 1972 „Faktor 21“ ohne Pumpabbau; Varianten mit
   Polarisationsfaktor K und Linienbreitenkorrektur; numerische Lösung der
   gekoppelten Intensitätsgleichungen), jeweils mit Annahmen und
   Gültigkeitsbereich. Messwerte getrennt davon in einer eigenen Tabelle.

---

## Teil 2 – Technische Spezifikation (Phase 2)

### 2.1 Zielarchitektur (inkrementell aus dem Bestand)

```
beamcaustic/
  core/          # bestehende Physik, schrittweise verschoben, API bleibt kompatibel
    beam.py  elements.py  system.py  coupling.py
  physics/       # neue Modelle, je Funktion mit Modell-ID
    gaussian.py        # Gouy, BPP, Intensität, Leistungsdichte
    materials.py       # Sellmeier, Fresnel, Absorption
    fiber_coupling.py  # 2D-Überlapp, Fehljustage, Fresnel an Stirnfläche
    fiber_power.py     # Dämpfung dB ↔ linear, L_eff, A_eff
    sbs.py             # Schwellwertmodelle getrennt
  numerics/      # Integration, Optimierer, Monte-Carlo (ohne Physik)
  data/          # Material- und Faserdatenbank (JSON, versioniert, mit Quellen)
  references/    # Quellenregister + Modellregister (Gleichung ↔ Quelle)
  project/       # Projektdatei, Undo/Redo-Kommandos, Vergleich
  viz/           # Plotfunktionen ohne Qt (matplotlib)
  gui/           # PySide6, je Navigationspunkt ein Panel
tests/           # pro Modul; analytische Referenzfälle, Kreuzvalidierung
docs/models/     # generierte Modelldokumentation aus dem Register
```

Die bestehenden Importe (`from beamcaustic import Setup, Lens …`) und das
JSON-Format v1 bleiben lesbar; eine Migration auf v2 läuft automatisch.

### 2.2 Modell- und Quellenregister (Kern der Nachvollziehbarkeit)

Jede physikalische Funktion bekommt einen Registereintrag. Er wird im Code
neben der Funktion definiert und von einem Test auf Vollständigkeit geprüft:

```python
@model(
    id="GB-ZR-01",
    name="Rayleigh-Länge (eingebetteter Gaußstrahl)",
    meaning="Abstand von der Taille, in dem sich die Strahlfläche verdoppelt",
    equation=r"z_R = \pi n w_0^2 / (M^2 \lambda_0)",
    variables={"w0": ("Taillenradius (1/e², zweites Moment)", "m"),
               "n": ("Brechzahl des Mediums", "1"),
               "M2": ("Strahlqualitätsfaktor", "1"),
               "lambda0": ("Vakuumwellenlänge", "m")},
    sources=["SIEGMAN-1986", "ISO-11146-1"],
    validity="paraxial, w0 ≫ λ0, aberrationsfrei",
    approximations=["M² > 1: eingebetteter Gaußstrahl"],
    numerics="keine",
)
def rayleigh_length(w0, lambda0, n=1.0, m2=1.0): ...
```

- **Quellenregister** (`references/sources.json`): Titel, Autoren, Jahr, DOI,
  URL, Verlag/Zeitschrift, Status `verifiziert | nicht verifiziert`, zugeordnete
  Modell-IDs (rückwärts aus dem Modellregister erzeugt).
- **Regeln:** Ohne Quelle mit Status `verifiziert` kein Modell im Status
  „implementiert“. Gilt eine Gleichung aus Hersteller-Dokumentation, wird die
  konkrete Seite bzw. URL mit Abrufdatum gespeichert.
- **Unbekannte Parameter:** eigener Wert `Unknown` (nicht 0, nicht NaN als
  Stillschweigen). Rechnungen, die ihn brauchen, liefern ein Ergebnis mit
  Status „nicht berechenbar: Parameter X unbekannt“.

### 2.3 Einheiten

- **Intern SI** für alle neuen Module (m, W, rad, Hz), mit `pint`-freier,
  schlanker Umrechnungsschicht an der GUI/IO-Grenze.
- Bestehende mm/nm-API bleibt als dünne Fassade erhalten (Referenztests
  laufen unverändert).
- Test auf Dimensionskonsistenz: Jede Registergleichung wird mit
  Einheitenvektoren symbolisch geprüft.

### 2.4 Abdeckung der geforderten Module

Legende: ✅ vorhanden · 🟡 teilweise · ⬜ neu

| Modul | Stand | Vorhanden | Zu ergänzen (Auswahl) |
|---|---|---|---|
| A Setup Designer | 🟡 | Tabelle, Linse/Zylinderlinse, Spiegel (Plan/gekrümmt), Platte/Fenster, Faser | Drag-and-drop auf der Achse, dicke Linse/Asphäre (paraxial), Strahlteiler, Prisma, Kollimator/Objektiv als Baugruppe, Durchmesser (Clipping-Warnung) |
| B Gaußstrahl | 🟡 | w, w0, z0, zR, Divergenz, R, M² | Gouy-Phase, BPP, Leistung/Intensität, Durchmesser, Unterscheidung ideal/real |
| C ABCD | 🟡 | Freiraum, dünne Linse, Spiegel, Platte, q nach jedem Element | Medien mit n ≠ 1, Gesamtmatrix-Ausgabe, Fokussuche, Konventionsdoku, analytische Referenzfälle |
| D Materialien | ⬜ | – | Sellmeier, Fresnel, Absorption, Bereichsprüfung (keine Extrapolation) |
| E Faserkopplung | 🟡 | Überlapp (axial), Größe/Lage | 2D-Integral, lateral/angular x/y, Astigmatismus, Fresnel, Polarisation, MMF (nur geometrisch/NA, gekennzeichnet) |
| F Faserdatenbank | ⬜ | – | Editierbar, Parameter **je mit Referenzwellenlänge**, Datenblatt-Link, nur Herstellerwerte |
| G Visualisierung | 🟡 | Kaustik, Zoom, Export PNG/PDF/SVG/CSV | Profile, Überlagerung Strahl/Mode, Heatmaps, 3D, Vergleich, Messcursor |
| H Optimierung | 🟡 | Grid + Nelder-Mead + L-BFGS-B, Grenzen, Vorschau | weitere Zielfunktionen, Differential Evolution, Nebenbedingungen, Vergleich vorher/nachher |
| I Toleranzen | ⬜ | – | Sensitivität, Worst Case (deterministisch), Monte-Carlo (statistisch), klar getrennt |
| J Leistung in Faser | ⬜ | – | P(z), dB ↔ linear, L_eff, A_eff |
| K SBS | ⬜ | – | mehrere Schwellwertmodelle, Messwerte getrennt |
| UI 11 Bereiche | 🟡 | Hauptfenster | Navigation, Undo/Redo, Plausibilitätsprüfung mit physikalischer Erklärung |
| Doku/Quellen | 🟡 | README, Docstrings | Modell- und Quellenregister, generierte Doku |

### 2.5 Phasenplan mit Abnahmekriterien

Jede Phase endet mit grünen Tests, aktualisierter Modelldoku und einem
Commit. „Implementiert“ heißt: getestet **und** dokumentiert.

| Phase | Inhalt | Abnahme (Auswahl) |
|---|---|---|
| **2b** | Modell-/Quellenregister, Konventionsdokument, `Unknown`-Typ, Einheitenschicht; Fix F1, F2, F7 | Registertest: jedes Modell vollständig; alle Quellen verifiziert oder als „nicht verifiziert“ markiert |
| **3** | Modul B: Gouy, BPP, Intensität, Leistung; ideal vs. real | analytische Fälle (z = zR → w = √2·w0, ψ = π/4; ∫I dA = P numerisch < 1e-9) |
| **4** | Modul C (Medien, Gesamtmatrix, Fokus) + D (Sellmeier, Fresnel) | Gesamtmatrix = elementweise q; Abbildungsgleichung; Fresnel R+T = 1; Sellmeier gegen Tabellenwerte der Quelle; Abweisung außerhalb des Bereichs |
| **5** | Modul E + F | 2D-Integral = analytische Formeln (axial, lateral, angular) < 1e-6; Faserdatenbank ohne geschätzte Werte |
| **6** | Modul G + Navigation (11 Bereiche), Drag-and-drop, Undo/Redo | GUI-Smoke-Tests je Bereich; Exporte enthalten Eingabeparameter |
| **7** | Modul H (Zielfunktionen, DE) + I (Sensitivität, Worst Case, Monte-Carlo) | Optimierer findet bekannte Lösungen; MC mit festem Seed reproduzierbar; Konvergenztest |
| **8** | Modul J + K | P(z), L_eff gegen Handrechnung; SBS-Modelle reproduzieren die Beispiele ihrer Quellen |
| **9** | Integration, Gesamtdoku, Validierungsbericht | vollständiger Testlauf, generierte Modelldoku ohne Lücken |

### 2.6 Abhängigkeiten und Risiken

| Risiko | Auswirkung | Gegenmaßnahme |
|---|---|---|
| **Quellen nicht verifizierbar** aus dieser Sitzung (Crossref/DOI-Dienste vom Netzwerk gesperrt, siehe unten) | Verstoß gegen „keine erfundenen Quellen“ | Status `nicht verifiziert`, bis geprüft; Netzwerkfreigabe für `api.crossref.org` oder Prüfung durch Sie |
| Materialkonstanten/Faserdaten nur aus Datenblättern | Daten dürfen nicht aus dem Gedächtnis kommen | Datenbank startet **leer** bzw. nur mit Einträgen, deren Quelle im Repo geprüft ist; Import-Assistent für Datenblattwerte |
| Umfang (11 Module) | lange Laufzeit, Regressionsgefahr | strikte Phasen, Referenztests bleiben Pflicht |
| Neue Abhängigkeiten (3D: z. B. pyqtgraph/OpenGL oder VTK) | Installation, Headless-Tests | 3D zunächst mit matplotlib `mplot3d`; Wechsel nur nach Freigabe |
| Einheitenwechsel mm → SI | subtile Faktor-1000-Fehler | Fassade + Dimensionstests + unveränderte Referenztests |
| GUI-Monolith `gui.py` (> 1000 Zeilen) | schwer wartbar | Aufteilung in `gui/`-Panels in Phase 6 |
| Projektort: Das Repo heißt `scientific-german-writing` (Schreib-Skill) | Vermischung zweier Projekte | eigenes Repository empfohlen (Entscheidung durch Sie) |

### 2.7 Vorläufiges Quellenverzeichnis (Status: **nicht verifiziert**)

Die folgenden Angaben stammen aus meinem Fachwissen. Die Prüfung über
Crossref war in dieser Sitzung nicht möglich, weil das Netzwerk den Dienst
sperrt. **Keine dieser Angaben gilt als geprüft**, bis DOI und Metadaten
bestätigt sind.

| ID | Quelle | DOI (zu prüfen) | Für Modelle |
|---|---|---|---|
| KOGELNIK-LI-1966 | H. Kogelnik, T. Li, „Laser Beams and Resonators“, Appl. Opt. 5, 1550 (1966) | 10.1364/AO.5.001550 | q-Parameter, ABCD, Gaußstrahl |
| SIEGMAN-1986 | A. E. Siegman, *Lasers*, University Science Books (1986) | – (Buch) | ABCD, reduzierte Größen, Gouy |
| KOGELNIK-1972 | H. Kogelnik et al., „Astigmatically compensated cavities for CW dye lasers“, IEEE J. Quantum Electron. 8, 373 (1972) | 10.1109/JQE.1972.1076964 | Spiegel unter AOI, verkippte Platte |
| BELANGER-1991 | P. A. Bélanger, „Beam propagation and the ABCD ray matrices“, Opt. Lett. 16, 196 (1991) | 10.1364/OL.16.000196 | M²-ABCD-Gesetz |
| ISO-11146-1 | ISO 11146-1, Strahlbreiten, Divergenz, Beugungsmaßzahl | – (Norm) | M², zweites Moment |
| MALITSON-1965 | I. H. Malitson, „Interspecimen comparison of the refractive index of fused silica“, JOSA 55, 1205 (1965) | 10.1364/JOSA.55.001205 | Sellmeier Quarzglas |
| MARCUSE-1977 | D. Marcuse, „Loss analysis of single-mode fiber splices“, Bell Syst. Tech. J. 56, 703 (1977) | 10.1002/j.1538-7305.1977.tb00534.x | Gauß-Näherung Fasermode, Fehljustage |
| JOYCE-1984 | W. B. Joyce, B. C. DeLoach, „Alignment of Gaussian beams“, Appl. Opt. 23, 4187 (1984) | 10.1364/AO.23.004187 | Kopplung bei Fehljustage |
| SMITH-1972 | R. G. Smith, „Optical power handling capacity of low loss optical fibers as determined by stimulated Raman and Brillouin scattering“, Appl. Opt. 11, 2489 (1972) | 10.1364/AO.11.002489 | SBS-Schwelle (Faktor 21) |
| KOBYAKOV-2010 | A. Kobyakov, M. Sauer, D. Chowdhury, „Stimulated Brillouin scattering in optical fibers“, Adv. Opt. Photon. 2, 1 (2010) | 10.1364/AOP.2.000001 | SBS-Modelle, Linienbreite, Polarisation |
| AGRAWAL-NFO | G. P. Agrawal, *Nonlinear Fiber Optics*, Academic Press (Auflage festzulegen) | – (Buch) | L_eff, A_eff, SBS |
| ITU-G652 | ITU-T G.652 (Ausgabe festzulegen) | – (Norm) | SMF-Kenngrößen (nur als Referenz, keine Faserdaten) |

---

## Teil 3 – Benötigte Entscheidungen

1. **Reihenfolge:** Ihre Masterarbeit behandelt SBS in Singlemode-Fasern. Vorschlag: nach Phase 2b
   und 3 zuerst **E (Faserkopplung mit Fehljustage)**, **J (Leistung in Faser)** und **K (SBS)**,
   danach Materialien, Toleranzen, 3D und die Komplett-Oberfläche.
2. **Ablageort:** im aktuellen Repo weiterentwickeln oder eigenes Repository.
3. **Quellenprüfung:** Netzwerkfreigabe für `api.crossref.org`, damit DOIs automatisch geprüft
   werden können, oder Prüfung durch Sie.
4. **Konvention q in Medien:** reduzierte Größen (Vorschlag, wie bisher) oder physikalisches q.
