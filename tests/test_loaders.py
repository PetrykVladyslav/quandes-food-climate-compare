from pathlib import Path
import sys
import warnings

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from loaders import STUFEN, load_agribalyse, load_ifeu, parse_ifeu_pages, normalize


def make_agb(path: Path, sep=";"):
    row = {
        "Code AGB": "000123",
        "Code CIQUAL": "001234",
        "Nom du Produit en Français": "Lentille corail, sèche",
        "LCI Name": "Lentil, pink or red, dried",
        "DQR - Global": "2,1",
    }
    for i, stage in enumerate(STUFEN, start=1):
        row[f"Changement climatique - {stage}"] = f"{i},5"
    pd.DataFrame([row]).to_csv(path, sep=sep, index=False, encoding="utf-8-sig")


def test_semicolon_decimal_comma_and_leading_zero_code(tmp_path):
    path = tmp_path / "agribalyse.csv"
    make_agb(path)
    df = load_agribalyse(path)
    assert df.loc[0, "agb_code"] == "000123"
    assert df.loc[0, "co2_gesamt"] == pytest.approx(sum(i + .5 for i in range(1, 7)))
    assert df.loc[0, "co2_ohne_konsum"] == pytest.approx(sum(i + .5 for i in range(1, 6)))


def test_tsv_is_read_as_tsv(tmp_path):
    path = tmp_path / "ifeu.tsv"
    pd.DataFrame({"Lebensmittel": ["Linsen, getrocknet"], "kg_CO2e_pro_kg": ["1.2"]}).to_csv(path, sep="\t", index=False)
    df = load_ifeu(path)
    assert df.loc[0, "kg_co2e_pro_kg"] == pytest.approx(1.2)


def test_ifeu_csv_decimal_comma(tmp_path):
    path = tmp_path / "ifeu.csv"
    path.write_text("Lebensmittel;kg_CO2e_pro_kg\nLinsen, getrocknet;1,2\n", encoding="utf-8")
    df = load_ifeu(path)
    assert df.loc[0, "kg_co2e_pro_kg"] == pytest.approx(1.2)


def test_missing_stage_does_not_become_zero(tmp_path):
    path = tmp_path / "agribalyse.csv"
    make_agb(path)
    data = pd.read_csv(path, sep=";", encoding="utf-8-sig")
    data.loc[0, "Changement climatique - Transport"] = ""
    data.to_csv(path, sep=";", index=False, encoding="utf-8-sig")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = load_agribalyse(path)
    assert pd.isna(df.loc[0, "co2_gesamt"])


def test_ifeu_record_can_continue_on_next_page():
    pages = [
        "Tabelle 1: Klimawirkung Bezugsjahr\n2019\n46 Rinder-",
        "9,2\nHackfleisch4",
    ]
    df = parse_ifeu_pages(pages)
    assert len(df) == 1
    assert df.loc[0, "name"] == "Rinder- Hackfleisch"
    assert df.loc[0, "kg_co2e_pro_kg"] == pytest.approx(9.2)
    assert df.loc[0, "bezugsjahr"] == 2019


def test_normalize_missing_value():
    assert normalize(float("nan")) == ""

