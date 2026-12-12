"""Tests mit kleinen künstlichen Daten (keine Originaldateien nötig).

Optionaler Integrationstest: setzt man die Umgebungsvariablen AGB_FILE und
IFEU_FILE, wird zusätzlich gegen die echten Dateien geprüft.
"""
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from compare import build_table, find_agribalyse  # noqa: E402
from loaders import STUFEN, load_agribalyse, load_ifeu, normalize, parse_ifeu_pages  # noqa: E402
from products import Candidate, PRODUCTS  # noqa: E402


def _agb_frame(rows):
    """Minimale AGRIBALYSE-Tabelle im Originalformat (Stufenspalten)."""
    data = {"Code AGB": [], "Code CIQUAL": [], "Nom du Produit en Français": [], "LCI Name": []}
    data.update({f"Changement climatique - {s}": [] for s in STUFEN})
    for code, name, lci, stufen in rows:
        data["Code AGB"].append(code); data["Code CIQUAL"].append(code)
        data["Nom du Produit en Français"].append(name); data["LCI Name"].append(lci)
        for s, v in zip(STUFEN, stufen):
            data[f"Changement climatique - {s}"].append(v)
    return pd.DataFrame(data)


ROWS = [
    ("20535", "Lentille corail, sèche", "Lentil, pink or red, dried", [0.141, 0.0006, 0.129, 0.244, 0.0669, 0.0]),
    ("6254", "Bœuf, steak haché 15% MG, cru", "Beef, minced steak, 15% fat, raw", [34.7, 0.251, 0.401, 0.321, 0.0406, 0.00683]),
]


def test_normalize_handles_accents_and_ligature():
    assert normalize("Bœuf, steak haché 15% MG, cru") == "boeuf, steak hache 15% mg, cru"
    assert normalize("„Winter-Tomate“") == "winter-tomate"


def test_agribalyse_total_is_sum_of_stages(tmp_path):
    p = tmp_path / "agb.csv"
    _agb_frame(ROWS).to_csv(p, index=False, encoding="utf-8-sig")
    df = load_agribalyse(p).set_index("agb_code")
    assert df.loc["20535", "co2_gesamt"] == pytest.approx(0.5815, abs=1e-4)
    assert df.loc["20535", "co2_ohne_konsum"] == pytest.approx(0.5815, abs=1e-4)  # Konsum = 0


def test_missing_stage_gives_nan_not_zero(tmp_path):
    frame = _agb_frame(ROWS)
    frame.loc[0, "Changement climatique - Transport"] = None
    p = tmp_path / "agb.csv"
    frame.to_csv(p, index=False)
    assert pd.isna(load_agribalyse(p).set_index("agb_code").loc["20535", "co2_gesamt"])


def test_wrong_columns_give_clear_error(tmp_path):
    p = tmp_path / "bad.csv"
    pd.DataFrame({"a": [1]}).to_csv(p, index=False)
    with pytest.raises(ValueError, match="Klima-Stufenspalten"):
        load_agribalyse(p)


def test_ifeu_parser_handles_footnotes_wraps_and_ignores_other_tables():
    pages = [
        "Tabelle 3: CO2-Fußabdrücke ... Bezugsjahr:\n2019.\n"
        "16 Rinder-Hackfleisch4 9,2\n17 Rinder-Hackfleisch (Bio)4 15,1\n"
        "23 Schokolade, Vollmilchschokolade, Tafel,\n4,1\n35 % Kakaogehalt\n"
        "19 Palmfett62,9",
        "Tabelle 7: Phosphat ...\n25 Rinder-Hackfleisch 50 5 15.000 6",   # darf nicht gelesen werden
    ]
    df = parse_ifeu_pages(pages)
    got = dict(zip(df["name"], df["kg_co2e_pro_kg"]))
    assert got["Rinder-Hackfleisch"] == 9.2
    assert got["Rinder-Hackfleisch (Bio)"] == 15.1
    assert got["Schokolade, Vollmilchschokolade, Tafel, 35 % Kakaogehalt"] == 4.1
    assert got["Palmfett"] == 2.9
    assert len(df) == 4 and set(df["tabelle"]) == {3}


def test_missing_product_is_reported_and_not_invented():
    agb = pd.DataFrame({"agb_code": [], "name_fr_norm": [], "name_en_norm": []})
    m = find_agribalyse(agb, Candidate(patterns=(r"lentille corail, seche",), code="20535"))
    assert m.row is None and "kein Eintrag" in m.message


def test_ambiguous_match_is_not_guessed():
    agb = pd.DataFrame({"agb_code": ["1", "2"], "name_fr_norm": ["x", "x"], "name_en_norm": ["", ""]})
    m = find_agribalyse(agb, Candidate(patterns=(r"x",)))
    assert m.row is None and "mehrdeutig" in m.message


def test_build_table_marks_missing_values_as_nan(tmp_path):
    p = tmp_path / "agb.csv"
    _agb_frame(ROWS).to_csv(p, index=False)
    agb = load_agribalyse(p)
    ifeu = pd.DataFrame({"name": ["Linsen, getrocknet"], "name_norm": ["linsen, getrocknet"],
                         "kg_co2e_pro_kg": [1.2]})
    table, notes = build_table(agb, ifeu)
    lentil = table[table["Produkt"] == "Rote Linsen, getrocknet"].iloc[0]
    assert lentil["ifeu kg CO2e/kg"] == 1.2
    passata = table[table["Produkt"].str.contains("Passata")]
    assert passata["AGRIBALYSE kg CO2e/kg"].isna().all()          # nicht in Testdaten -> NaN
    assert any("NICHT GEFUNDEN" in n for n in notes)


@pytest.mark.skipif(not (os.getenv("AGB_FILE") and os.getenv("IFEU_FILE")), reason="Originaldateien nicht angegeben")
def test_real_files_known_values():
    table, _ = build_table(load_agribalyse(os.environ["AGB_FILE"]), load_ifeu(os.environ["IFEU_FILE"]))
    r = table.set_index("Produkt")
    assert r.loc["Rinderhackfleisch", "AGRIBALYSE kg CO2e/kg"] == pytest.approx(35.72, abs=0.01)
    assert r.loc["Rinderhackfleisch", "ifeu kg CO2e/kg"] == 9.2
    assert r.loc["Rote Linsen, getrocknet", "AGRIBALYSE kg CO2e/kg"] == pytest.approx(0.58, abs=0.01)
    assert r.loc["Rote Linsen, getrocknet", "ifeu kg CO2e/kg"] == 1.2
