"""Robustes Einlesen von AGRIBALYSE- und ifeu-Daten."""
from __future__ import annotations

import csv
import re
import unicodedata
import warnings
from pathlib import Path

import pandas as pd


def normalize(text: object) -> str:
    """Normalisiert Produktnamen; fehlende Werte bleiben leer statt 'nan'."""
    if pd.isna(text):
        return ""
    s = str(text).lower().replace("œ", "oe").replace("æ", "ae").replace("₂", "2")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[„“”\"]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _read_csv(path: Path) -> pd.DataFrame:
    """Liest CSV/TSV mit passendem Trennzeichen und Dezimalkomma."""
    suffix = path.suffix.lower()
    if suffix == ".tsv":
        sep, decimal = "\t", "."
    else:
        # Für AGRIBALYSE-/deutsche Exportdateien ist ';' häufig.
        # Die Kopfzeile reicht zur Trennzeichen-Erkennung.
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(8192)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            sep = dialect.delimiter
        except csv.Error:
            sep = ","
        decimal = "," if sep == ";" else "."
    return pd.read_csv(
        path, encoding="utf-8-sig", sep=sep, decimal=decimal,
        low_memory=False, dtype={"Code AGB": "string", "Code CIQUAL": "string"}
    )


def _read_tables(path: Path) -> list[pd.DataFrame]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv", ".txt"}:
        return [_read_csv(path)]
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        return list(pd.read_excel(path, sheet_name=None).values())
    raise ValueError(f"Nicht unterstütztes Dateiformat: {path.suffix} ({path})")


STUFEN = ("Agriculture", "Transformation", "Emballage", "Transport",
          "Supermarché et distribution", "Consommation")


def _canonical_column_name(value: object) -> str:
    name = str(value).strip().replace("CO₂", "CO2").replace("₂", "2")
    name = re.sub(r"\s+", " ", name)
    return name


_STUFE_RE = re.compile(
    r"^Changement climatique(?: \(kg CO2 eq/kg de produit\))? - (?P<stufe>"
    + "|".join(re.escape(s) for s in STUFEN) + r")$",
    re.IGNORECASE
)
_GESAMT_RE = re.compile(r"^Changement climatique(?: \(kg CO2 eq/kg de produit\))?$", re.IGNORECASE)


def _agribalyse_columns(df: pd.DataFrame) -> dict[str, str] | None:
    found = {}
    for col in df.columns:
        m = _STUFE_RE.match(_canonical_column_name(col))
        if m:
            found[m.group("stufe")] = col
    return found if len(found) == len(STUFEN) else None


def _to_numeric(series: pd.Series) -> pd.Series:
    """Konvertiert Zahlen mit Punkt oder Dezimalkomma ohne Tausender-Raten."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    cleaned = series.astype("string").str.strip()
    # Dezimalkomma wird nur ersetzt; Tausendertrennzeichen werden bewusst
    # nicht erraten, damit z. B. '1.234,5' nicht still falsch interpretiert wird.
    cleaned = cleaned.str.replace(",", ".", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


def load_agribalyse(path: str | Path) -> pd.DataFrame:
    """Liest die sechs Klimastufen und berechnet Gesamt- sowie Kassenwert."""
    path = Path(path)
    tables = _read_tables(path)
    df = next((t for t in tables if _agribalyse_columns(t)), None)
    if df is None:
        found = [c for t in tables for c in t.columns if "limatique" in str(c).lower()][:10]
        raise ValueError(
            "Die sechs AGRIBALYSE-Klimastufen wurden nicht gefunden. "
            f"Gefundene Klima-Spalten (Auszug): {found}"
        )
    cols = _agribalyse_columns(df)
    for needed in ("Code AGB", "Nom du Produit en Français"):
        if needed not in df.columns:
            raise ValueError(f"Pflichtspalte '{needed}' fehlt in {path.name}.")

    stages = pd.DataFrame({stage: _to_numeric(df[col]) for stage, col in cols.items()})
    if stages.isna().all(axis=None):
        raise ValueError("Alle AGRIBALYSE-Klimawerte sind leer oder nicht numerisch.")
    out = pd.DataFrame({
        "agb_code": df["Code AGB"].astype("string").str.strip(),
        "ciqual": df["Code CIQUAL"].astype("string").str.strip() if "Code CIQUAL" in df else "",
        "name_fr": df["Nom du Produit en Français"].fillna("").astype(str),
        "name_en": df["LCI Name"].fillna("").astype(str) if "LCI Name" in df else "",
    })
    out["name_fr_norm"] = out["name_fr"].map(normalize)
    out["name_en_norm"] = out["name_en"].map(normalize)
    out["co2_gesamt"] = stages.sum(axis=1, min_count=len(STUFEN))
    out["co2_ohne_konsum"] = stages.drop(columns=["Consommation"]).sum(axis=1, min_count=5)
    out["dqr_global"] = _to_numeric(df["DQR - Global"]) if "DQR - Global" in df else float("nan")
    out = pd.concat([out, stages.add_prefix("stufe_")], axis=1)

    total_col = next((c for c in df.columns if _GESAMT_RE.match(_canonical_column_name(c))), None)
    if total_col is not None:
        diff = (_to_numeric(df[total_col]) - out["co2_gesamt"]).abs()
        if (diff > 0.05).any():
            warnings.warn(f"{int((diff > 0.05).sum())} Zeilen: Gesamtspalte weicht von der Summe der sechs Stufen ab.")
    missing = int(out["co2_gesamt"].isna().sum())
    if missing:
        warnings.warn(f"{missing} AGRIBALYSE-Zeilen haben mindestens eine fehlende/ungültige Klimastufe.")
    return out


_ROW_RE = re.compile(r"^(?P<nr>\d{1,2})\s+(?P<name>[^\d%\s].*?)\s+(?P<wert>\d{1,2},\d)$")
_GLUED_RE = re.compile(r"^(?P<nr>\d{1,2})\s+(?P<name>[^\d%\s].*?[^\W\d_])(?P<fn>\d)(?P<wert>\d,\d)$")
_START_RE = re.compile(r"^(?P<nr>\d{1,2})\s+(?P<name>[^\d%\s].+)$")
_VALUE_ONLY_RE = re.compile(r"^(?P<wert>\d{1,2},\d)$")
_CAPTION_RE = re.compile(r"^Tabelle (?P<nr>\d):")
_FOOTNOTE_RE = re.compile(r"(?<=[^\W\d_])\d$|(?<=\))\d$")
IFEU_KG_TABELLEN = {1, 2, 3, 4, 5}


def _clean_ifeu_name(name: str) -> str:
    return _FOOTNOTE_RE.sub("", name.strip()).strip()


def _caption_year(lines: list[str], i: int) -> int | None:
    seen_year = False
    for line in lines[i:i + 7]:
        if "jahr" in line.lower():
            seen_year = True
        if seen_year:
            match = re.search(r"\b(20\d{2})\b", line)
            if match:
                return int(match.group(1))
    return None


def _is_continuation(line: str) -> bool:
    if not line or _CAPTION_RE.match(line) or line.startswith(("Nr.", "CO")):
        return False
    return not _START_RE.match(line)


def parse_ifeu_pages(pages: list[str]) -> pd.DataFrame:
    """Extrahiert Tabellen 1–5; unvollständige Einträge werden nicht still verworfen."""
    rows: list[tuple] = []
    table_no: int | None = None
    year: int | None = None
    pending: dict | None = None

    def add(number: int, name: str, value: str, page_no: int) -> None:
        rows.append((number, table_no, year, _clean_ifeu_name(name),
                     float(value.replace(",", ".")), page_no))

    for page_no, page_text in enumerate(pages, start=1):
        lines = [line.strip() for line in (page_text or "").splitlines()]
        for line_index, line in enumerate(lines):
            caption = _CAPTION_RE.match(line)
            if caption:
                # Offenen Datensatz vor einer neuen Tabelle nicht verlieren.
                if pending is not None:
                    warnings.warn(f"Unvollständiger ifeu-Eintrag vor Tabelle {caption.group('nr')} verworfen.")
                table_no = int(caption.group("nr"))
                year = _caption_year(lines, line_index)
                pending = None
                continue
            if table_no not in IFEU_KG_TABELLEN:
                continue

            if pending is not None:
                if pending["value"] is None and _VALUE_ONLY_RE.match(line):
                    pending["value"] = line
                    continue
                if _is_continuation(line):
                    if pending["value"] is None:
                        match = re.match(r"^(?P<rest>.+?)\s+(?P<value>\d{1,2},\d)$", line)
                        if match:
                            add(pending["nr"], f"{pending['name']} {match.group('rest')}", match.group("value"), page_no)
                            pending = None
                            continue
                    else:
                        add(pending["nr"], f"{pending['name']} {line}", pending["value"], page_no)
                        pending = None
                        continue
                # Ein neuer nummerierter Eintrag beginnt: den alten nicht verschlucken.
                warnings.warn(f"Unvollständiger ifeu-Eintrag '{pending['name']}' auf/ab Seite {page_no} verworfen.")
                pending = None

            match = _ROW_RE.match(line)
            name = None
            if not match:
                glued = _GLUED_RE.match(line)
                if glued:
                    match, name = glued, glued.group("name")
            if match:
                add(int(match.group("nr")), name or match.group("name"), match.group("wert"), page_no)
                continue
            start = _START_RE.match(line)
            if start:
                pending = {"nr": int(start.group("nr")), "name": start.group("name"), "value": None}

    if pending is not None:
        warnings.warn(f"Letzter unvollständiger ifeu-Eintrag '{pending['name']}' wurde nicht übernommen.")

    result = pd.DataFrame(rows, columns=["nr", "tabelle", "bezugsjahr", "name", "kg_co2e_pro_kg", "seite"])
    result["name_norm"] = result["name"].map(normalize)
    return result


def _load_ifeu_pdf(path: Path) -> pd.DataFrame:
    try:
        import pdfplumber
    except ImportError as exc:
        raise ValueError("Für PDF-Dateien fehlt pdfplumber. Installation: pip install pdfplumber") from exc
    with pdfplumber.open(path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
    result = parse_ifeu_pages(pages)
    if result.empty:
        raise ValueError(f"In {path.name} wurden keine ifeu-Tabellenzeilen erkannt (Tabellen 1–5).")
    if len(result) != 188:
        warnings.warn(f"ifeu-PDF: {len(result)} Zeilen erkannt; erwartet werden laut Projektdokumentation 188. PDF/Parser manuell prüfen.")
    return result


_NAME_ALIASES = ("Lebensmittel", "Produkt", "Name", "name")
_VALUE_ALIASES = ("kg_CO2e_pro_kg", "kg CO2-Äq. / kg Lebensmittel", "Wert", "value", "kg_co2e_per_kg")


def _load_ifeu_table(path: Path) -> pd.DataFrame:
    for table in _read_tables(path):
        name_col = next((c for c in table.columns if c in _NAME_ALIASES), None)
        value_col = next((c for c in table.columns if c in _VALUE_ALIASES), None)
        if name_col is not None and value_col is not None:
            values = _to_numeric(table[value_col])
            result = pd.DataFrame({
                "nr": range(1, len(table) + 1),
                "tabelle": pd.NA,
                "bezugsjahr": pd.NA,
                "name": table[name_col].fillna("").astype(str),
                "kg_co2e_pro_kg": values,
                "seite": pd.NA,
            })
            result["name_norm"] = result["name"].map(normalize)
            if result["kg_co2e_pro_kg"].isna().all():
                raise ValueError(f"{path.name}: Wertespalte enthält keine gültigen Zahlen.")
            if result["kg_co2e_pro_kg"].isna().any():
                warnings.warn(f"{path.name}: {int(result['kg_co2e_pro_kg'].isna().sum())} Werte sind leer/ungültig.")
            return result
    raise ValueError(f"{path.name}: erwartet Spalten {_NAME_ALIASES} und {_VALUE_ALIASES} (kg CO2e pro kg).")


def load_ifeu(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return _load_ifeu_pdf(path)
    return _load_ifeu_table(path)
