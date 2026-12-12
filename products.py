"""Produktdefinitionen für den Vergleich AGRIBALYSE <-> ifeu.

Hier steht, WELCHE Einträge der beiden Quellen zu welchem Produkt gehören.
Nichts davon sind Zahlenwerte – die Werte werden ausschließlich aus den
Dateien gelesen (keine erfundenen Werte).

Namen werden vor dem Vergleich normalisiert (Kleinbuchstaben, ohne Akzente,
"œ" -> "oe"), deshalb stehen die Muster hier in normalisierter Form.
Mehrere Muster pro Eintrag decken unterschiedliche Bezeichnungen derselben
Ware ab (Französisch / Englisch bei AGRIBALYSE, Deutsch bei ifeu).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """Ein möglicher Eintrag einer Datenbank für ein Produkt."""

    patterns: tuple[str, ...]      # Regex auf den normalisierten Namen (voller Treffer)
    code: str | None = None        # AGRIBALYSE: bevorzugter "Code AGB" (nur Abkürzung)
    match: str = "Näherung"        # "exakt" | "Näherung" | "Gruppenwert"
    note: str = ""                 # Hinweis für die Ausgabe


@dataclass(frozen=True)
class Product:
    key: str
    label_de: str
    label_en: str
    agribalyse: tuple[Candidate, ...]
    ifeu: tuple[Candidate, ...]


PRODUCTS: tuple[Product, ...] = (
    Product(
        key="ground_beef",
        label_de="Rinderhackfleisch",
        label_en="Ground beef",
        agribalyse=(
            Candidate(
                patterns=(r"boeuf, steak hache 15% mg, cru",
                          r"beef, minced steak, 15% fat, raw"),
                code="6254",
                match="Näherung",
                note="reines Hackfleisch (steak haché); Wert für alle Fettstufen identisch",
            ),
            Candidate(
                patterns=(
                    r"hache a base de boeuf ou preparation de viande hachee de boeuf, 15% mg, cru",
                    r"burger, beef based, 15% fat, raw",
                ),
                code="6260",
                match="Näherung",
                note="Fleischzubereitung (LCI: 'beef based'); Zusammensetzung nicht belegt",
            ),
        ),
        ifeu=(
            Candidate(
                patterns=(r"rinder-?hackfleisch",),
                match="exakt",
                note="konventionell, Marktdurchschnitt DE; Spanne laut Studie 7-26",
            ),
        ),
    ),
    Product(
        key="red_lentils",
        label_de="Rote Linsen, getrocknet",
        label_en="Red lentils, dried",
        agribalyse=(
            Candidate(
                patterns=(r"lentille corail, seche",
                          r"lentil, pink or red, dried"),
                code="20535",
                match="exakt",
                note="Wert für alle getrockneten Linsensorten identisch",
            ),
        ),
        ifeu=(
            Candidate(
                patterns=(r"linsen, getrocknet",),
                match="Gruppenwert",
                note="alle Linsen, rote Linsen nicht separat ausgewiesen",
            ),
        ),
    ),
    Product(
        key="passata",
        label_de="Passierte Tomaten (Passata)",
        label_en="Passata / sieved tomatoes",
        agribalyse=(
            Candidate(
                patterns=(r"tomate, puree, appertisee",
                          r"tomato puree, canned"),
                code="20170",
                match="Näherung",
                note="Konserve (appertisé); keine Passata-Position vorhanden",
            ),
            Candidate(
                patterns=(r"tomate, coulis, appertise \(puree de tomates mi-reduite a 11%\)",
                          r"tomato coulis, canned \(tomato puree semi-reduced 11%\)"),
                code="20260",
                match="Näherung",
                note="Coulis, Trockenmasse 11 % (Passata-Gehalt nicht bestätigt)",
            ),
        ),
        ifeu=(
            Candidate(patterns=(r"tomaten, passiert, verbundkarton",), match="exakt",
                      note="Verpackung: Verbundkarton"),
            Candidate(patterns=(r"tomaten, passiert, dose",), match="exakt",
                      note="Verpackung: Dose"),
            Candidate(patterns=(r"tomaten, passiert, glas",), match="exakt",
                      note="Verpackung: Glas"),
        ),
    ),
)
