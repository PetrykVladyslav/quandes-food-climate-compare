# quandes-food-climate-compare

Kleines Python-Programm für die Probeaufgabe (Quandes Food): Es liest die Klimawerte
(**kg CO₂e pro kg Lebensmittel**) für Rinderhackfleisch, rote Linsen (getrocknet) und
passierte Tomaten (Passata) direkt aus zwei lokalen Dateien und gibt eine Vergleichstabelle aus:

1. **AGRIBALYSE** (ADEME), Datei „Détail par étape“ (CSV oder Excel)
2. **ifeu 2020**, „Ökologische Fußabdrücke von Lebensmitteln und Gerichten in Deutschland“ (PDF; alternativ eigene CSV/Excel-Datei)

Es werden **keine Werte erfunden**: Was nicht (eindeutig) gefunden wird, erscheint als `n. v.`
mit einer Meldung unter der Tabelle.

## Projektstruktur

```
quandes-food-climate-compare/
├── README.md
├── requirements.txt
├── compare.py        # Startpunkt: Suche, Tabelle, Ausgabe, CSV-Export
├── loaders.py        # Einlesen von AGRIBALYSE (CSV/Excel) und ifeu (PDF/CSV/Excel)
├── products.py       # Produkte, Synonyme (FR/EN/DE) und Zuordnungs-Hinweise
├── tests/
│   └── test_compare.py
├── data/             # hier die Quelldateien ablegen (werden nicht eingecheckt)
└── output/           # Ergebnis (vergleich.csv)
```

## Voraussetzungen und Installation

Python 3.10 oder neuer.

```bash
python -m venv .venv
source .venv/bin/activate 
pip install -r requirements.txt
```

## Ausführen

Dateien in `data/` ablegen und starten:

```bash
python compare.py
```

oder Pfade explizit angeben:

```bash
python compare.py \
  --agribalyse data/agribalyse-31-detail-par-etape.csv \
  --ifeu data/ifeu_2020_oekologische-fussabdruecke-von-lebensmitteln.pdf \
  --out output/vergleich.csv
```

Das Ergebnis wird auf der Konsole ausgegeben und als CSV gespeichert
(`;`-getrennt, Dezimalkomma, UTF-8 mit BOM – öffnet sich direkt in deutschem Excel).

Exit-Codes: `0` = alles gefunden, `1` = mindestens ein erwarteter Eintrag fehlt, `2` = Datei fehlt/ungültig.

## Verwendete Spalten und Einheiten

**AGRIBALYSE** (Datei „Détail par étape“, eine Zeile pro Produkt):

| Spalte | Verwendung |
|---|---|
| `Code AGB` | eindeutiger Schlüssel (**nicht** `Code CIQUAL`: 23 Codes kommen mehrfach vor) |
| `Nom du Produit en Français`, `LCI Name` | Namenssuche (FR und EN) |
| `Changement climatique - Agriculture` / `Transformation` / `Emballage` / `Transport` / `Supermarché et distribution` / `Consommation` | die sechs Lebenszyklusstufen |
| `DQR - Global` | Datenqualität (wird eingelesen, nicht ausgegeben) |

Die Datei hat **keine Gesamtspalte**. Der Klimawert ist die **Summe der sechs Stufen** in
kg CO₂e pro kg Produkt (die Einheit steht nicht im Spaltenkopf; sie wurde über die ADEME-Portalwerte
bestätigt, z. B. 17,5 für Ciqual 6260 und 0,825 für Ciqual 20260). Zusätzlich wird „ohne Konsum“ ausgegeben
(Summe der ersten fünf Stufen), weil die ifeu-Systemgrenze „Supermarktkasse“ keinen Konsum enthält.
Fehlt eine Stufe, ist das Ergebnis `NaN` (nicht 0). Die Unterindikatoren (biogen/fossil/Landnutzung) werden nicht verwendet.

**ifeu 2020** (PDF): Es werden nur die **Tabellen 1–5** gelesen (kg CO₂-Äq. pro kg Lebensmittel, „an der
Supermarktkasse“, Bezugsjahr 2019). Tabelle 6 (pro Portion) und Tabelle 7 (andere Fußabdrücke) werden bewusst ignoriert.
Das deutsche Dezimalkomma wird umgewandelt, Fußnotenziffern (z. B. `Rinder-Hackfleisch4`) werden entfernt,
umbrochene Namen werden zusammengesetzt. Eigene CSV/Excel-Dateien: Spalten `Lebensmittel` und `kg_CO2e_pro_kg`.

Excel-Dateien (`.xlsx`) werden unterstützt; es wird das erste Blatt genommen, das die benötigten Spalten enthält
(Kopfzeile muss in Zeile 1 stehen). Mit einer *originalen* ADEME-Excel-Datei wurde das nicht getestet,
nur mit einer aus dem Original-Layout nachgebauten Testdatei.

## Zuordnung der Produkte

| Produkt | AGRIBALYSE | ifeu |
|---|---|---|
| Rinderhackfleisch | `Bœuf, steak haché 15% MG, cru` (nächstliegend, Näherung); Alternative `Haché à base de bœuf ou Préparation de viande hachée de boeuf, 15% MG, cru` | `Rinder-Hackfleisch` (exakt) |
| Rote Linsen, getrocknet | `Lentille corail, sèche` (exakt) | `Linsen, getrocknet` (Gruppenwert aller Linsen) |
| Passata | `Tomate, purée, appertisée` und `Tomate, coulis, appertisé (…11%)` (Näherung, Konserve) | `Tomaten, passiert` in Verbundkarton / Dose / Glas (exakt) |

Die Zuordnung steht in `products.py` und lässt sich dort ändern oder um Synonyme erweitern. Gesucht wird
zuerst über den `Code AGB` (nur gültig, wenn auch der Name passt), danach über den Namen. Bei 0 Treffern
oder mehr als einem Treffer wird nichts ausgewählt, sondern eine Meldung ausgegeben.

## Ergebnisse prüfen

Erwartete Werte mit den Originaldateien (AGRIBALYSE-Datei „…31-detail-par-etape“, ifeu-PDF):

| Produkt | AGRIBALYSE | ifeu |
|---|---|---|
| Rinderhackfleisch | 35,72 (steak haché) / 17,53 (Zubereitung) | 9,2 |
| Rote Linsen, getrocknet | 0,58 | 1,2 |
| Passata | 0,82 (beide Einträge identisch) | 1,6 / 1,8 / 1,9 (Karton / Dose / Glas) |

1. **Tests:** `pytest` (künstliche Daten). Mit Originaldateien zusätzlich:
   `AGB_FILE=data/agribalyse-….csv IFEU_FILE=data/ifeu_….pdf pytest`
2. **ifeu-Vollständigkeit:** Das Programm warnt, wenn nicht genau **188** Zeilen erkannt werden
   (laut Studie wurden 188 Lebensmittel bilanziert).
3. **Stichprobe AGRIBALYSE:** In der CSV die sechs Stufenwerte einer Zeile (z. B. Code AGB `20535`) von Hand addieren
   und mit der Ausgabe vergleichen; zusätzlich auf https://agribalyse.ademe.fr/app/aliments/6260 den Wert
   „Changement climatique“ ansehen.
4. **Stichprobe ifeu:** Tabelle 1 (S. 9, Nr. 46), Tabelle 1 (S. 10, Nr. 77–79), Tabelle 3 (S. 13, Nr. 16) im PDF nachsehen.
5. **Version prüfen:** Die AGRIBALYSE-Datei enthält keine Versionsangabe, der Dateiname lautet „…31…“. Vor der Abgabe
   auf der Download-Seite (data.gouv.fr) bestätigen, dass es Version 3.2 ist.

## Grenzen

* Beide Quellen unterscheiden sich in Markt (Frankreich / Deutschland), Bezugsjahr und Methodik; die Werte sind nur bedingt direkt vergleichbar.
* AGRIBALYSE: Bezugsjahr der Daten je Produkt in der Datei nicht enthalten; Lizenz: Licence Ouverte 2.0 (laut Datensatz „AGRIBALYSE – Synthèse“ auf data.gouv.fr, für „Détail par étape“ separat prüfen).
* ifeu: Lizenz im PDF nicht angegeben – Quelldateien daher nicht im Repository.
* `ifeu`-Werte sind auf eine Nachkommastelle gerundet.

```

Der Ordner `data/` bleibt dank `.gitignore` leer (nur `.gitkeep`). Eine Lizenzdatei für den eigenen Code
(z. B. MIT) bitte selbst ergänzen.
