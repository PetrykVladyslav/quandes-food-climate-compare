from pathlib import Path
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare import build_table, format_for_print
from products import Candidate, Product


def test_missing_values_are_visible_in_print_table():
    product = Product(
        key="x", label_de="Testprodukt", label_en="Test",
        agribalyse=(Candidate(patterns=(r"not found",), code=None),),
        ifeu=(Candidate(patterns=(r"not found",)),),
    )
    agb = pd.DataFrame(columns=["agb_code", "name_fr_norm", "name_en_norm", "co2_gesamt", "co2_ohne_konsum", "name_fr"])
    ifeu = pd.DataFrame(columns=["name_norm", "kg_co2e_pro_kg", "name"])
    table, notes = build_table(agb, ifeu, products=(product,))
    rendered = format_for_print(table)
    assert "n. v." in rendered
    assert len(notes) == 2
