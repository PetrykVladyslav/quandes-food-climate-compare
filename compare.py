#!/usr/bin/env python3
"""Vergleich der Klimawerte (kg CO2e/kg) aus AGRIBALYSE und ifeu 2020."""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from loaders import load_agribalyse, load_ifeu
from products import PRODUCTS, Candidate

NA_TEXT = "n. v."


@dataclass
class Match:
    row: pd.Series | None
    message: str = ""


def _full_match(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.fullmatch(pattern, text or "") for pattern in patterns)


def find_agribalyse(df: pd.DataFrame, cand: Candidate) -> Match:
    required = {"agb_code", "name_fr_norm", "name_en_norm"}
    if not required.issubset(df.columns):
        return Match(None, f"interne Datenstruktur unvollständig: {sorted(required - set(df.columns))}")
    if cand.code is not None:
        hit = df[df["agb_code"].astype(str) == cand.code]
        if len(hit) == 1:
            row = hit.iloc[0]
            if _full_match(cand.patterns, row["name_fr_norm"]) or _full_match(cand.patterns, row["name_en_norm"]):
                return Match(row)
    mask = df["name_fr_norm"].map(lambda value: _full_match(cand.patterns, value)) | \
           df["name_en_norm"].map(lambda value: _full_match(cand.patterns, value))
    hits = df[mask]
    if len(hits) == 1:
        return Match(hits.iloc[0], "per Namen gefunden (Code AGB passte nicht)")
    if len(hits) == 0:
        return Match(None, "kein Eintrag mit passendem Namen/Code gefunden")
    codes = ", ".join(hits["agb_code"].astype(str).tolist())
    return Match(None, f"mehrdeutig: {len(hits)} Treffer ({codes}) - Muster präzisieren")


def find_ifeu(df: pd.DataFrame, cand: Candidate) -> Match:
    if not {"name_norm", "kg_co2e_pro_kg"}.issubset(df.columns):
        return Match(None, "interne ifeu-Datenstruktur unvollständig")
    hits = df[df["name_norm"].map(lambda value: _full_match(cand.patterns, value))]
    if len(hits) == 1:
        return Match(hits.iloc[0])
    if len(hits) == 0:
        return Match(None, "kein Eintrag mit passendem Namen gefunden")
    return Match(None, f"mehrdeutig: {len(hits)} Treffer - Muster präzisieren")


def build_table(agb: pd.DataFrame, ifeu: pd.DataFrame, products=PRODUCTS) -> tuple[pd.DataFrame, list[str]]:
    rows: list[dict] = []
    notes: list[str] = []
    for product in products:
        count = max(len(product.agribalyse), len(product.ifeu))
        for index in range(count):
            ac = product.agribalyse[index] if index < len(product.agribalyse) else None
            ic = product.ifeu[index] if index < len(product.ifeu) else None
            am = find_agribalyse(agb, ac) if ac else None
            im = find_ifeu(ifeu, ic) if ic else None
            row = {
                "Produkt": product.label_de if index == 0 else f"  ({product.label_de}, Variante {index + 1})",
                "AGRIBALYSE-Eintrag": (am.row["name_fr"] if am and am.row is not None else NA_TEXT) if am else "–",
                "AGRIBALYSE kg CO2e/kg": am.row["co2_gesamt"] if am and am.row is not None else float("nan"),
                "AGRIBALYSE ohne Konsum": am.row["co2_ohne_konsum"] if am and am.row is not None else float("nan"),
                "ifeu-Eintrag": (im.row["name"] if im and im.row is not None else NA_TEXT) if im else "–",
                "ifeu kg CO2e/kg": im.row["kg_co2e_pro_kg"] if im and im.row is not None else float("nan"),
                "Zuordnung AGRIBALYSE": ac.match if ac else "-",
                "Zuordnung ifeu": ic.match if ic else "-",
            }
            rows.append(row)
            for source, candidate, match in (("AGRIBALYSE", ac, am), ("ifeu", ic, im)):
                if candidate is None:
                    continue
                if match is None or match.row is None:
                    message = match.message if match else "kein Suchkandidat definiert"
                    notes.append(f"[{product.label_de}] {source}: NICHT GEFUNDEN - {message}")
                    continue
                if match.message:
                    notes.append(f"[{product.label_de}] {source}: {match.message}")
                value_column = "AGRIBALYSE kg CO2e/kg" if source == "AGRIBALYSE" else "ifeu kg CO2e/kg"
                if pd.isna(row[value_column]):
                    notes.append(f"[{product.label_de}] {source}: Eintrag gefunden, aber Wert fehlt/ungültig")
                if candidate.note:
                    notes.append(f"[{product.label_de}] {source}: {candidate.note}")
    return pd.DataFrame(rows), notes


def format_for_print(table: pd.DataFrame) -> str:
    shown = table.copy()
    for column, decimals in (("AGRIBALYSE kg CO2e/kg", 2),
                             ("AGRIBALYSE ohne Konsum", 2),
                             ("ifeu kg CO2e/kg", 1)):
        shown[column] = shown[column].map(
            lambda value, nd=decimals: NA_TEXT if pd.isna(value) else f"{value:.{nd}f}"
        )
    for entry, columns in (
        ("AGRIBALYSE-Eintrag", ("AGRIBALYSE kg CO2e/kg", "AGRIBALYSE ohne Konsum")),
        ("ifeu-Eintrag", ("ifeu kg CO2e/kg",)),
    ):
        shown.loc[shown[entry] == "–", list(columns)] = "–"
    return shown.to_string(index=False)


def _find_default(folder: Path, patterns: tuple[str, ...]) -> Path | None:
    found: list[Path] = []
    for pattern in patterns:
        found.extend(folder.glob(pattern))
    unique = sorted(set(found))
    if len(unique) > 1:
        raise ValueError(f"Mehrere passende Dateien in {folder}: {', '.join(p.name for p in unique)}. Bitte Dateipfad explizit angeben.")
    return unique[0] if unique else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Klimawerte (kg CO2e/kg): AGRIBALYSE vs. ifeu 2020")
    parser.add_argument("--agribalyse", type=Path, help="AGRIBALYSE-Datei (CSV/TSV/Excel)")
    parser.add_argument("--ifeu", type=Path, help="ifeu-Datei (PDF/CSV/TSV/Excel)")
    parser.add_argument("--out", type=Path, default=Path("output/vergleich.csv"), help="Ergebnis-CSV")
    args = parser.parse_args(argv)

    try:
        data_folder = Path("data")
        agb_path = args.agribalyse or _find_default(data_folder, ("agribalyse*.csv", "agribalyse*.tsv", "agribalyse*.xlsx", "AGRIBALYSE*.xlsx"))
        ifeu_path = args.ifeu or _find_default(data_folder, ("ifeu*.pdf", "ifeu*.csv", "ifeu*.tsv", "ifeu*.xlsx"))
        for label, path in (("AGRIBALYSE", agb_path), ("ifeu", ifeu_path)):
            if path is None or not Path(path).is_file():
                print(f"FEHLER: {label}-Datei nicht gefunden ({path}). Bitte --{label.lower()} angeben oder Datei eindeutig in data/ ablegen.", file=sys.stderr)
                return 2

        agb = load_agribalyse(agb_path)
        ifeu = load_ifeu(ifeu_path)
        table, notes = build_table(agb, ifeu)
        print(f"AGRIBALYSE: {len(agb)} Produkte aus {Path(agb_path).name}")
        print(f"ifeu:       {len(ifeu)} Einträge aus {Path(ifeu_path).name}\n")
        print(format_for_print(table))
        print("\nHinweise:")
        for note in notes:
            print(f"  - {note}")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(args.out, index=False, sep=";", decimal=",", encoding="utf-8-sig", na_rep=NA_TEXT)
        print(f"\nTabelle gespeichert: {args.out}")
        incomplete = any("NICHT GEFUNDEN" in note or "Wert fehlt" in note for note in notes)
        return 1 if incomplete else 0
    except (ValueError, OSError, ImportError, pd.errors.ParserError, PermissionError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
