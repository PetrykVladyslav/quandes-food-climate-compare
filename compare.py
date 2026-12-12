#!/usr/bin/env python3
"""Vergleich der Klimawerte (kg CO2e/kg) aus AGRIBALYSE und ifeu 2020.

Aufruf:
    python compare.py --agribalyse data/agribalyse-31-detail-par-etape.csv \
                      --ifeu data/ifeu_2020_oekologische-fussabdruecke-von-lebensmitteln.pdf

Alle Werte stammen ausschließlich aus den Dateien. Wird ein Produkt nicht
(eindeutig) gefunden, steht in der Tabelle "n. v." und darunter eine Meldung.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from loaders import load_agribalyse, load_ifeu
from products import PRODUCTS, Candidate, Product

NA_TEXT = "n. v."


@dataclass
class Match:
    """Ergebnis der Suche nach einem Eintrag."""

    row: pd.Series | None
    message: str = ""     # Hinweis/Fehlermeldung für den Benutzer


def _full_match(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.fullmatch(p, text) for p in patterns)


def find_agribalyse(df: pd.DataFrame, cand: Candidate) -> Match:
    """Eintrag in AGRIBALYSE suchen: erst über den Code AGB, sonst über den Namen.

    Der Code wird nur akzeptiert, wenn auch der Name (FR oder EN) zum Muster
    passt - so fällt auf, wenn eine andere Dateiversion andere Codes nutzt.
    """
    if cand.code is not None:
        hit = df[df["agb_code"] == cand.code]
        if len(hit) == 1:
            r = hit.iloc[0]
            if _full_match(cand.patterns, r["name_fr_norm"]) or _full_match(cand.patterns, r["name_en_norm"]):
                return Match(r)
    # Fallback: Namenssuche in der französischen UND englischen Bezeichnung
    mask = df["name_fr_norm"].map(lambda t: _full_match(cand.patterns, t)) | \
           df["name_en_norm"].map(lambda t: _full_match(cand.patterns, t))
    hits = df[mask]
    if len(hits) == 1:
        return Match(hits.iloc[0], "per Namen gefunden (Code AGB passte nicht)")
    if len(hits) == 0:
        return Match(None, "kein Eintrag mit passendem Namen/Code gefunden")
    return Match(None, f"mehrdeutig: {len(hits)} Treffer ({', '.join(hits['agb_code'])}) - bitte Muster präzisieren")


def find_ifeu(df: pd.DataFrame, cand: Candidate) -> Match:
    """Eintrag in der ifeu-Tabelle über den normalisierten Namen suchen."""
    hits = df[df["name_norm"].map(lambda t: _full_match(cand.patterns, t))]
    if len(hits) == 1:
        return Match(hits.iloc[0])
    if len(hits) == 0:
        return Match(None, "kein Eintrag mit passendem Namen gefunden")
    return Match(None, f"mehrdeutig: {len(hits)} Treffer - bitte Muster präzisieren")


def build_table(agb: pd.DataFrame, ifeu: pd.DataFrame, products=PRODUCTS) -> tuple[pd.DataFrame, list[str]]:
    """Vergleichstabelle (eine Zeile je Kombination) und Liste der Meldungen bauen."""
    rows: list[dict] = []
    notes: list[str] = []
    for p in products:
        n = max(len(p.agribalyse), len(p.ifeu))
        for i in range(n):
            ac = p.agribalyse[i] if i < len(p.agribalyse) else None
            ic = p.ifeu[i] if i < len(p.ifeu) else None
            am = find_agribalyse(agb, ac) if ac else None
            im = find_ifeu(ifeu, ic) if ic else None

            row = {
                "Produkt": p.label_de if i == 0 else f"  ({p.label_de}, Variante {i + 1})",
                "AGRIBALYSE-Eintrag": (am.row["name_fr"] if am.row is not None else NA_TEXT) if am else "–",
                "AGRIBALYSE kg CO2e/kg": am.row["co2_gesamt"] if am and am.row is not None else float("nan"),
                "AGRIBALYSE ohne Konsum": am.row["co2_ohne_konsum"] if am and am.row is not None else float("nan"),
                "ifeu-Eintrag": (im.row["name"] if im.row is not None else NA_TEXT) if im else "–",
                "ifeu kg CO2e/kg": im.row["kg_co2e_pro_kg"] if im and im.row is not None else float("nan"),
                "Zuordnung AGRIBALYSE": ac.match if ac else "-",
                "Zuordnung ifeu": ic.match if ic else "-",
            }
            rows.append(row)

            # Meldungen sammeln (fehlende Produkte, Hinweise zur Zuordnung)
            for quelle, cand, m in (("AGRIBALYSE", ac, am), ("ifeu", ic, im)):
                if cand is None:
                    continue
                if m.row is None:
                    notes.append(f"[{p.label_de}] {quelle}: NICHT GEFUNDEN - {m.message}")
                else:
                    if m.message:
                        notes.append(f"[{p.label_de}] {quelle}: {m.message}")
                    if pd.isna(row["AGRIBALYSE kg CO2e/kg"] if quelle == "AGRIBALYSE" else row["ifeu kg CO2e/kg"]):
                        notes.append(f"[{p.label_de}] {quelle}: Eintrag gefunden, aber Wert fehlt/ungültig")
                    if cand.note:
                        notes.append(f"[{p.label_de}] {quelle}: {cand.note}")
    return pd.DataFrame(rows), notes


def format_for_print(table: pd.DataFrame) -> str:
    """Tabelle lesbar ausgeben: AGRIBALYSE 2 Nachkommastellen, ifeu 1 (wie veröffentlicht)."""
    shown = table.copy()
    for col, nd in (("AGRIBALYSE kg CO2e/kg", 2), ("AGRIBALYSE ohne Konsum", 2), ("ifeu kg CO2e/kg", 1)):
        shown[col] = shown[col].map(lambda v, nd=nd: NA_TEXT if pd.isna(v) else f"{v:.{nd}f}")
    # Zeilen ohne Kandidaten (z. B. Variante 2 nur in einer Quelle) mit "–" statt "n. v." anzeigen
    for entry, cols in (("AGRIBALYSE-Eintrag", ("AGRIBALYSE kg CO2e/kg", "AGRIBALYSE ohne Konsum")),
                        ("ifeu-Eintrag", ("ifeu kg CO2e/kg",))):
        shown.loc[shown[entry] == "–", list(cols)] = "–"
    return shown.to_string(index=False)


def _find_default(folder: Path, patterns: tuple[str, ...]) -> Path | None:
    for pattern in patterns:
        files = sorted(folder.glob(pattern))
        if files:
            return files[0]
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Klimawerte (kg CO2e/kg): AGRIBALYSE vs. ifeu 2020")
    ap.add_argument("--agribalyse", type=Path, help="AGRIBALYSE-Datei (CSV oder Excel)")
    ap.add_argument("--ifeu", type=Path, help="ifeu-Datei (PDF oder CSV/Excel)")
    ap.add_argument("--out", type=Path, default=Path("output/vergleich.csv"), help="Ergebnis-CSV")
    args = ap.parse_args(argv)

    data = Path("data")
    agb_path = args.agribalyse or _find_default(data, ("agribalyse*.csv", "agribalyse*.xlsx", "AGRIBALYSE*.xlsx"))
    ifeu_path = args.ifeu or _find_default(data, ("ifeu*.pdf", "ifeu*.csv", "ifeu*.xlsx"))
    for label, path in (("AGRIBALYSE", agb_path), ("ifeu", ifeu_path)):
        if path is None or not Path(path).is_file():
            print(f"FEHLER: {label}-Datei nicht gefunden ({path}). Pfad mit --{label.lower()} angeben "
                  f"oder Datei in data/ ablegen.", file=sys.stderr)
            return 2

    try:
        agb = load_agribalyse(agb_path)
        ifeu = load_ifeu(ifeu_path)
    except (ValueError, OSError) as exc:
        print(f"FEHLER beim Einlesen: {exc}", file=sys.stderr)
        return 2

    table, notes = build_table(agb, ifeu)
    print(f"AGRIBALYSE: {len(agb)} Produkte aus {Path(agb_path).name}")
    print(f"ifeu:       {len(ifeu)} Einträge aus {Path(ifeu_path).name}\n")
    print(format_for_print(table))
    print("\nHinweise:")
    for n in notes:
        print(f"  - {n}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Semikolon + Dezimalkomma + BOM: lässt sich direkt in deutschem Excel öffnen
    table.to_csv(args.out, index=False, sep=";", decimal=",", encoding="utf-8-sig")
    print(f"\nTabelle gespeichert: {args.out}")

    # Exit-Code 1, wenn ein erwarteter Eintrag fehlt (leere Zellen ohne Kandidaten zählen nicht)
    incomplete = any("NICHT GEFUNDEN" in n or "Wert fehlt" in n for n in notes)
    return 1 if incomplete else 0


if __name__ == "__main__":
    sys.exit(main())
