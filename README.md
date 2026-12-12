# Quandes Food – Climate Data Comparison

Kleines Python-Programm für die Probeaufgabe (Quandes Food): Es liest die Klimawerte
(**kg CO₂e pro kg Lebensmittel**) für Rinderhackfleisch, rote Linsen (getrocknet) und
passierte Tomaten (Passata) direkt aus zwei lokalen Dateien und gibt eine Vergleichstabelle aus:

1. **AGRIBALYSE** (ADEME), Datei „Détail par étape“ (CSV, TSV oder Excel)
2. **ifeu 2020**, „Ökologische Fußabdrücke von Lebensmitteln und Gerichten in Deutschland“ (PDF; alternativ eigene CSV/TSV/Excel-Datei)

Es werden **keine Werte erfunden**: Was nicht (eindeutig) gefunden wird, erscheint als `n. v.`
mit einer Meldung unter der Tabelle.

## Projektstruktur

```text
quandes-food-climate-compare/
├── README.md
├── requirements.txt
├── compare.py        # Startpunkt: Suche, Tabelle, Ausgabe, CSV-Export
├── loaders.py        # Einlesen von AGRIBALYSE (CSV/TSV/Excel) und ifeu (PDF/CSV/TSV/Excel)
├── products.py       # Produkte, Synonyme (FR/EN/DE) und Zuordnungs-Hinweise
├── tests/
│   └── test_compare.py
├── data/             # Originaldaten lokal ablegen (werden nicht eingecheckt; Lizenz vor Veröffentlichung prüfen)
└── output/           # Ergebnis (vergleich.csv)
```

Der Ordner `data/` bleibt dank `.gitignore` leer (nur `.gitkeep`). Eine Lizenzdatei für den eigenen Code
(z. B. MIT) bitte selbst ergänzen.

## Voraussetzungen und Installation

Python 3.10 oder neuer:

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
```

## Ausführen / Start

Originaldateien in `data/` ablegen und starten (entweder mit Standardpfaden oder expliziter Pfadangabe):

```bash
python compare.py
```

oder mit expliziten Pfaden:

```bash
python compare.py \
  --agribalyse data/agribalyse-31-detail-par-etape.csv \
  --ifeu data/ifeu_2020_oekologische-fussabdruecke-von-lebensmitteln.pdf \
  --out output/vergleich.csv
```

**Unterstützte Formate:**
* **AGRIBALYSE:** `CSV`, `TSV`, `XLSX` / `XLSM` / `XLS`
* **ifeu:** `PDF` oder `CSV` / `TSV` / Excel-Tabelle (`XLSX` / `XLSM` / `XLS`) mit den Spalten `Lebensmittel` und `kg_CO2e_pro_kg`

Das Ergebnis wird auf der Konsole ausgegeben und als `output/vergleich.csv` gespeichert
(`;`-getrennt, Dezimalkomma, UTF-8 mit BOM und `n. v.` für fehlende Werte – öffnet sich direkt in deutschem Excel).

**Exit-Codes:**
* `0`: alle gesuchten Werte gefunden
* `1`: mindestens ein erwarteter Eintrag/Wert fehlt
* `2`: Datei, Format oder Einlesen fehlerhaft

## Verwendete Spalten, Einheiten und Methodik

**AGRIBALYSE** (Datei „Détail par étape“, eine Zeile pro Produkt):

| Spalte | Verwendung |
|---|---|
| `Code AGB` | eindeutiger Schlüssel (**nicht** `Code CIQUAL`: 23 Codes kommen mehrfach vor) |
| `Nom du Produit en Français`, `LCI Name` | Namenssuche (FR und EN) |
| `Changement climatique - Agriculture` / `Transformation` / `Emballage` / `Transport` / `Supermarché et distribution` / `Consommation` | die sechs Lebenszyklusstufen |
| `DQR - Global` | Datenqualität (wird eingelesen, nicht ausgegeben) |

* **Berechnung:** Die Datei hat **keine Gesamtspalte** – die sechs AGRIBALYSE-Stufen werden addiert (kg CO₂e pro kg Produkt; Einheit über ADEME-Portalwerte bestätigt, z. B. 17,5 für Ciqual 6260 und 0,825 für Ciqual 20260). Fehlt eine Stufe, wird kein Gesamtwert ausgegeben (`NaN`, nicht 0). Die Unterindikatoren (biogen/fossil/Landnutzung) werden nicht verwendet.
* **Systemgrenze „ohne Konsum“:** `AGRIBALYSE ohne Konsum` ist die Summe der ersten fünf Stufen und kann für einen Vergleich mit einer Systemgrenze an der Supermarktkasse hilfreich sein. Es handelt sich dabei um keine zusätzliche veröffentlichte Gesamtkennzahl.

**ifeu 2020** (PDF & Tabellen):
* Es werden nur die **Tabellen 1–5** gelesen (kg CO₂-Äq. pro kg Lebensmittel, „an der Supermarktkasse“, Bezugsjahr 2019). Tabelle 6 (pro Portion) und Tabelle 7 (andere Fußabdrücke) werden bewusst ignoriert.
* Das deutsche Dezimalkomma wird umgewandelt, Fußnotenziffern (z. B. `Rinder-Hackfleisch4`) werden entfernt, umbrochene Namen werden zusammengesetzt.
* Das PDF-Parsing hängt von der Textstruktur der konkreten PDF ab und muss anhand der Originaltabellen kontrolliert werden.
* **Eigene CSV/TSV/Excel-Dateien:** Ein Zahlenwert aus einer eigenen ifeu-Tabelle (`Lebensmittel`, `kg_CO2e_pro_kg`) wird als kg CO₂e/kg interpretiert. Diese Einheit muss der Benutzer anhand der Originalquelle prüfen.

**Excel-Hinweise:** Bei Excel-Dateien wird das erste Blatt genommen, das die benötigten Spalten enthält (Kopfzeile muss in Zeile 1 stehen). Mit einer *originalen* ADEME-Excel-Datei wurde das nicht getestet, nur mit einer aus dem Original-Layout nachgebauten Testdatei.

## Zuordnung der Produkte

| Produkt | AGRIBALYSE | ifeu |
|---|---|---|
| Rinderhackfleisch | `Bœuf, steak haché 15% MG, cru` (nächstliegend, Näherung); Alternative `Haché à base de bœuf ou Préparation de viande hachée de boeuf, 15% MG, cru` | `Rinder-Hackfleisch` (exakt) |
| Rote Linsen, getrocknet | `Lentille corail, sèche` (exakt) | `Linsen, getrocknet` (Gruppenwert aller Linsen) |
| Passata | `Tomate, purée, appertisée` und `Tomate, coulis, appertisé (…11%)` (Näherung, Konserve) | `Tomaten, passiert` in Verbundkarton / Dose / Glas (exakt) |

Die Zuordnung steht in `products.py` und lässt sich dort ändern oder um Synonyme erweitern. **Wichtig:** Die Zuordnungen enthalten Näherungen und Gruppenwerte und dürfen nicht als exakte Produktübereinstimmungen bezeichnet werden. Gesucht wird zuerst über den `Code AGB` (nur gültig, wenn auch der Name passt), danach über den Namen. Bei 0 Treffern oder mehr als einem Treffer wird nichts ausgewählt, sondern eine Meldung ausgegeben.

## Ergebnisse und manuelle Prüfung vor Abgabe

Erwartete Referenzwerte mit den Originaldateien (AGRIBALYSE-Datei „…31-detail-par-etape“, ifeu-PDF):

| Produkt | AGRIBALYSE | ifeu |
|---|---|---|
| Rinderhackfleisch | 35,72 (steak haché) / 17,53 (Zubereitung) | 9,2 |
| Rote Linsen, getrocknet | 0,58 | 1,2 |
| Passata | 0,82 (beide Einträge identisch) | 1,6 / 1,8 / 1,9 (Karton / Dose / Glas) |

**Checkliste zur Prüfung vor der Abgabe:**

1. **Automatisierte Tests ausführen:**
   * Mit künstlichen Daten: `pytest`
   * Mit den tatsächlichen Originaldateien: `AGB_FILE=data/agribalyse-….csv IFEU_FILE=data/ifeu_….pdf pytest` (ohne diese Dateien kann die Kompatibilität mit dem konkreten Datenexport nicht bestätigt werden).
2. **Produktzuordnungen kontrollieren:** Für jede Zuordnung den exakten Produktnamen in der Quelldatei gegenprüfen.
3. **Stichprobe AGRIBALYSE:** In der Datei alle sechs Stufenwerte einer Zeile (z. B. Code AGB `20535`) von Hand addieren und mit der Ausgabe des Skripts vergleichen; zusätzlich auf https://agribalyse.ademe.fr/app/aliments/6260 den Wert „Changement climatique“ ansehen.
4. **ifeu-Vollständigkeit & PDF-Zeilen prüfen:** Das Programm warnt, wenn nicht genau **188** Zeilen erkannt werden (laut Studie wurden 188 Lebensmittel bilanziert). Jede erkannte Zeile im Original-PDF gegenprüfen – insbesondere umbrochene Zeilen, Tabellenwechsel sowie Tabelle 1 (S. 9, Nr. 46), Tabelle 1 (S. 10, Nr. 77–79) und Tabelle 3 (S. 13, Nr. 16).
5. **Metadaten & Version belegen:** Einheiten, Systemgrenze, Bezugsjahr und Lizenz anhand der Primärdokumente manuell verifizieren. Insbesondere prüfen, ob die heruntergeladene AGRIBALYSE-Datei tatsächlich **Version 3.2** ist – ein Dateiname allein (z. B. „…31…“) beweist die Version nicht.

## Grenzen und Lizenzhinweise

* Beide Quellen unterscheiden sich in Markt (Frankreich / Deutschland), Bezugsjahr und Methodik; die Werte sind nur bedingt direkt vergleichbar.
* Das Programm kann Bezugsjahr, Systemgrenze und Lizenz nicht aus jeder AGRIBALYSE-Datei zuverlässig ableiten – diese Metadaten müssen in der Quelldokumentation geprüft werden.
* **AGRIBALYSE:** Bezugsjahr der Daten je Produkt in der Datei nicht enthalten; Lizenz: Licence Ouverte 2.0 (laut Datensatz „AGRIBALYSE – Synthèse“ auf data.gouv.fr, für „Détail par étape“ separat prüfen).
* **ifeu:** Lizenz im PDF nicht angegeben; Werte sind auf eine Nachkommastelle gerundet.
* **Veröffentlichung (z. B. GitHub):** Vor dem Hochladen von Quelldateien muss die jeweilige Lizenz geprüft werden. Im Zweifel nur den eigenen Code veröffentlichen und auf die Originaldateien verlinken.