"""Einlesen der beiden Datenquellen.

* AGRIBALYSE (Datei "Détail par étape"): CSV oder Excel. Die Datei enthält
  KEINE Gesamtspalte für den Klimawert, sondern sechs Lebenszyklusstufen.
  Der Gesamtwert wird als Summe der sechs Stufen berechnet.
* ifeu 2020: PDF (Tabellen 1-5, kg CO2-Äq. pro kg) oder eine selbst
  erstellte CSV/Excel-Datei mit den Spalten Lebensmittel + Wert.
"""
from __future__ import annotations

import re
import unicodedata
import warnings
from pathlib import Path

import pandas as pd

# --------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------

def normalize(text: object) -> str:
    """Name vergleichbar machen: klein, ohne Akzente, "œ"->"oe", ohne Anführungszeichen."""
    s = str(text).lower().replace("œ", "oe").replace("æ", "ae")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[„“”\"]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _read_csv(path: Path) -> pd.DataFrame:
    """CSV lesen: UTF-8 (mit/ohne BOM); Trennzeichen ',' oder ';' automatisch."""
    df = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    if df.shape[1] == 1:  # wahrscheinlich Semikolon-getrennt
        df = pd.read_csv(path, encoding="utf-8-sig", sep=";", low_memory=False)
    return df


def _read_tables(path: Path) -> list[pd.DataFrame]:
    """Datei je nach Endung als eine (CSV) oder mehrere (Excel-Blätter) Tabellen lesen."""
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv", ".txt"}:
        return [_read_csv(path)]
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        return list(pd.read_excel(path, sheet_name=None).values())
    raise ValueError(f"Nicht unterstütztes Dateiformat: {path.suffix} ({path})")


# --------------------------------------------------------------------------
# AGRIBALYSE
# --------------------------------------------------------------------------

STUFEN = ("Agriculture", "Transformation", "Emballage", "Transport",
          "Supermarché et distribution", "Consommation")

# Spaltenname der Stufen; die Einheit steht ggf. in Klammern im Namen.
# Die Unterindikatoren ("émissions biogéniques/fossiles/...") passen bewusst NICHT.
_STUFE_RE = re.compile(
    r"^Changement climatique(?: \(kg CO2 eq/kg de produit\))? - (?P<stufe>"
    + "|".join(re.escape(s) for s in STUFEN) + r")$"
)
_GESAMT_RE = re.compile(r"^Changement climatique(?: \(kg CO2 eq/kg de produit\))?$")


def _agribalyse_columns(df: pd.DataFrame) -> dict[str, str] | None:
    """Stufe -> Spaltenname, oder None, wenn nicht alle sechs Stufen vorhanden sind."""
    found = {}
    for col in df.columns:
        m = _STUFE_RE.match(str(col).strip())
        if m:
            found[m.group("stufe")] = col
    return found if len(found) == len(STUFEN) else None


def load_agribalyse(path: str | Path) -> pd.DataFrame:
    """AGRIBALYSE lesen und je Produkt den Klimawert in kg CO2e/kg berechnen.

    Rückgabe-Spalten: agb_code, ciqual, name_fr, name_en, name_fr_norm,
    name_en_norm, co2_gesamt, co2_ohne_konsum, dqr_global plus die sechs Stufen.
    """
    path = Path(path)
    df = None
    cols = None
    for table in _read_tables(path):
        cols = _agribalyse_columns(table)
        if cols:
            df = table
            break
    if df is None:
        gefunden = [c for t in _read_tables(path) for c in t.columns
                    if "limatique" in str(c)][:10]
        raise ValueError(
            "In der AGRIBALYSE-Datei wurden die sechs Klima-Stufenspalten "
            "('Changement climatique - Agriculture', ... 'Consommation') nicht gefunden. "
            f"Gefundene Klima-Spalten (Auszug): {gefunden}"
        )

    for needed in ("Code AGB", "Nom du Produit en Français"):
        if needed not in df.columns:
            raise ValueError(f"Pflichtspalte '{needed}' fehlt in {path.name}.")

    stufen = pd.DataFrame({s: pd.to_numeric(df[c], errors="coerce") for s, c in cols.items()})
    out = pd.DataFrame({
        # "Code CIQUAL" ist NICHT eindeutig (23 Codes doppelt) -> "Code AGB" als Schlüssel
        "agb_code": df["Code AGB"].astype(str).str.strip(),
        "ciqual": df["Code CIQUAL"].astype(str).str.strip() if "Code CIQUAL" in df else "",
        "name_fr": df["Nom du Produit en Français"].astype(str),
        "name_en": df["LCI Name"].astype(str) if "LCI Name" in df else "",
    })
    out["name_fr_norm"] = out["name_fr"].map(normalize)
    out["name_en_norm"] = out["name_en"].map(normalize)
    # min_count=6: fehlt eine Stufe, wird der Wert NaN (nicht 0!) -> nichts erfunden
    out["co2_gesamt"] = stufen.sum(axis=1, min_count=len(STUFEN))
    out["co2_ohne_konsum"] = stufen.drop(columns=["Consommation"]).sum(axis=1, min_count=5)
    out["dqr_global"] = pd.to_numeric(df["DQR - Global"], errors="coerce") if "DQR - Global" in df else float("nan")
    out = pd.concat([out, stufen.add_prefix("stufe_")], axis=1)

    # Plausibilitätsprüfung: falls eine Gesamtspalte existiert, muss sie zur Summe passen
    gesamt_col = next((c for c in df.columns if _GESAMT_RE.match(str(c).strip())), None)
    if gesamt_col is not None:
        diff = (pd.to_numeric(df[gesamt_col], errors="coerce") - out["co2_gesamt"]).abs()
        if (diff > 0.05).any():
            warnings.warn(f"{int((diff > 0.05).sum())} Zeilen: Gesamtspalte weicht von der Stufensumme ab.")
    return out


# --------------------------------------------------------------------------
# ifeu 2020
# --------------------------------------------------------------------------

# Zeile einer Ergebnistabelle: "46 Linsen, getrocknet 1,2"
_ROW_RE = re.compile(r"^(?P<nr>\d{1,2})\s+(?P<name>[^\d%\s].*?)\s+(?P<wert>\d{1,2},\d)$")
# Fußnotenziffer klebt am Wert: "19 Palmfett62,9" (Name "Palmfett", Fußnote 6, Wert 2,9)
_GLUED_RE = re.compile(r"^(?P<nr>\d{1,2})\s+(?P<name>[^\d%\s].*?[^\W\d_])(?P<fn>\d)(?P<wert>\d,\d)$")
# Beginn einer Zeile, deren Wert erst in einer der nächsten Zeilen steht
_START_RE = re.compile(r"^(?P<nr>\d{1,2})\s+(?P<name>[^\d%\s].+)$")
_VALUE_ONLY_RE = re.compile(r"^(?P<wert>\d{1,2},\d)$")
_CAPTION_RE = re.compile(r"^Tabelle (?P<nr>\d):")
# Fußnotenziffer direkt hinter Buchstabe oder ")": "Rinder-Hackfleisch4"
_FOOTNOTE_RE = re.compile(r"(?<=[^\W\d_])\d$|(?<=\))\d$")

# Nur Tabellen 1-5 enthalten kg CO2-Äq. pro kg Lebensmittel.
# Tabelle 6 = pro Portion (Gerichte), Tabelle 7 = andere Fußabdrücke -> NICHT lesen.
IFEU_KG_TABELLEN = {1, 2, 3, 4, 5}


def _clean_ifeu_name(name: str) -> str:
    return _FOOTNOTE_RE.sub("", name.strip()).strip()


def _caption_year(lines: list[str], i: int) -> int | None:
    """Bezugsjahr aus der (mehrzeiligen) Tabellenüberschrift lesen.

    Die Überschrift ist umbrochen und enthält eingestreute Tiefstellungs-Ziffern
    ("CO2"), deshalb: ab dem Wort "jahr" die erste Jahreszahl 20xx nehmen.
    """
    seen_jahr = False
    for line in lines[i:i + 7]:
        if "jahr" in line.lower():
            seen_jahr = True
        if seen_jahr:
            m = re.search(r"\b(20\d{2})\b", line)
            if m:
                return int(m.group(1))
    return None


def _is_continuation(line: str) -> bool:
    """Ist die Zeile der zweite Teil eines umbrochenen Namens (und keine neue Tabellenzeile)?"""
    if not line or _CAPTION_RE.match(line) or line.startswith(("Nr.", "CO")):
        return False
    return not _START_RE.match(line)


def parse_ifeu_pages(pages: list[str]) -> pd.DataFrame:
    """Zeilen der ifeu-Tabellen 1-5 aus dem Text der PDF-Seiten gewinnen.

    Das PDF liefert umbrochene Namen als: Zeile 1 (Namensanfang), Zeile 2 (nur der
    Wert), Zeile 3 (Namensende). Auch der Fall "Wert am Ende von Zeile 2" wird erkannt.
    """
    rows: list[tuple] = []
    tabelle: int | None = None
    jahr: int | None = None

    def add(nr: int, name: str, wert: str, seite: int) -> None:
        rows.append((nr, tabelle, jahr, _clean_ifeu_name(name),
                     float(wert.replace(",", ".")), seite))

    for seite, text in enumerate(pages, start=1):
        lines = [ln.strip() for ln in (text or "").splitlines()]
        pending: dict | None = None  # {"nr", "name", "wert"} - Zeile mit umbrochenem Namen
        for i, line in enumerate(lines):
            cap = _CAPTION_RE.match(line)
            if cap:
                tabelle, jahr, pending = int(cap.group("nr")), _caption_year(lines, i), None
                continue
            if tabelle not in IFEU_KG_TABELLEN:
                continue

            if pending is not None:
                if pending["wert"] is None and _VALUE_ONLY_RE.match(line):
                    pending["wert"] = line            # Wert steht allein in der Folgezeile
                    continue
                if _is_continuation(line):
                    if pending["wert"] is None:       # Wert am Ende der Fortsetzungszeile
                        m = re.match(r"^(?P<rest>.+?)\s+(?P<wert>\d{1,2},\d)$", line)
                        if m:
                            add(pending["nr"], f"{pending['name']} {m.group('rest')}", m.group("wert"), seite)
                            pending = None
                            continue
                    else:                              # Wert schon bekannt: Zeile ergänzt den Namen
                        add(pending["nr"], f"{pending['name']} {line}", pending["wert"], seite)
                        pending = None
                        continue
                pending = None                         # keine Fortsetzung -> verwerfen

            m = _ROW_RE.match(line)
            name = None
            if not m:
                g = _GLUED_RE.match(line)
                if g:
                    m, name = g, g.group("name")
            if m:
                add(int(m.group("nr")), name or m.group("name"), m.group("wert"), seite)
                continue
            s = _START_RE.match(line)
            if s:
                pending = {"nr": int(s.group("nr")), "name": s.group("name"), "wert": None}

    df = pd.DataFrame(rows, columns=["nr", "tabelle", "bezugsjahr", "name", "kg_co2e_pro_kg", "seite"])
    df["name_norm"] = df["name"].map(normalize)
    return df


def _load_ifeu_pdf(path: Path) -> pd.DataFrame:
    import pdfplumber  # erst hier importieren: nur für PDF nötig

    with pdfplumber.open(path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
    df = parse_ifeu_pages(pages)
    if df.empty:
        raise ValueError(f"In {path.name} wurden keine ifeu-Tabellenzeilen erkannt (Tabellen 1-5).")
    # Die Studie nennt 188 bilanzierte Lebensmittel (Kapitel 3) -> Kontrolle
    if len(df) != 188:
        warnings.warn(f"ifeu-PDF: {len(df)} Zeilen erkannt, laut Studie sind es 188. "
                      "Bitte Parser/PDF-Version prüfen.")
    return df


_NAME_ALIASES = ("Lebensmittel", "Produkt", "Name", "name")
_VALUE_ALIASES = ("kg_CO2e_pro_kg", "kg CO2-Äq. / kg Lebensmittel", "Wert", "value", "kg_co2e_per_kg")


def _load_ifeu_table(path: Path) -> pd.DataFrame:
    """Selbst erstellte CSV/Excel-Datei mit den Spalten Lebensmittel + Wert (kg CO2e/kg)."""
    for table in _read_tables(path):
        name_col = next((c for c in table.columns if c in _NAME_ALIASES), None)
        val_col = next((c for c in table.columns if c in _VALUE_ALIASES), None)
        if name_col and val_col:
            values = table[val_col]
            if values.dtype == object:  # deutsches Dezimalkomma
                values = values.astype(str).str.replace(",", ".", regex=False)
            df = pd.DataFrame({
                "nr": range(1, len(table) + 1),
                "tabelle": pd.NA,
                "bezugsjahr": pd.NA,
                "name": table[name_col].astype(str),
                "kg_co2e_pro_kg": pd.to_numeric(values, errors="coerce"),
                "seite": pd.NA,
            })
            df["name_norm"] = df["name"].map(normalize)
            return df
    raise ValueError(
        f"{path.name}: erwartet Spalten {_NAME_ALIASES} und {_VALUE_ALIASES} (kg CO2e pro kg)."
    )


def load_ifeu(path: str | Path) -> pd.DataFrame:
    """ifeu-Werte lesen (PDF oder CSV/Excel). Spalte kg_co2e_pro_kg = kg CO2-Äq. pro kg."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return _load_ifeu_pdf(path)
    return _load_ifeu_table(path)
