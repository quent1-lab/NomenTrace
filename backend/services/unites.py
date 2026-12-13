"""Unités des attributs nombre : lecture d'une saisie avec son unité, conversion dans l'unité
de l'attribut.

Une valeur est toujours rangée dans l'unité de l'attribut (la Masse en g : « 0,35 kg » est
rangé 350). Seules les familles ci-dessous se convertissent ; une unité hors famille ne
s'accepte que telle quelle. Une unité tapée qui n'est ni celle de l'attribut ni de sa famille
est refusée : « 25 W » n'est pas une masse. La même table vit dans `static/js/unites.js`,
pour l'affichage à l'unité la plus grande ; les deux se modifient ensemble.
"""

import re

from backend.erreurs import ErreurMetier

# Facteur de chaque unité par rapport à la première de sa famille.
FAMILLES: tuple[dict[str, float], ...] = (
    {"mg": 1e-3, "g": 1.0, "kg": 1e3, "t": 1e6},
    {"mW": 1e-3, "W": 1.0, "kW": 1e3, "MW": 1e6},
    {"mV": 1e-3, "V": 1.0, "kV": 1e3},
    {"µA": 1e-6, "mA": 1e-3, "A": 1.0},
    {"mWh": 1e-3, "Wh": 1.0, "kWh": 1e3, "MWh": 1e6},
    {"mAh": 1e-3, "Ah": 1.0},
)
MOTIF: re.Pattern[str] = re.compile(r"^([-+]?\d+(?:\.\d+)?)(.*)$")


def famille(unite: str | None) -> dict[str, float] | None:
    """Famille d'une unité (exacte, sinon sans casse si un seul symbole correspond)."""
    symbole = _symbole(unite or "", None)
    return next((f for f in FAMILLES if symbole in f), None)


def _symbole(texte: str, familles: tuple[dict[str, float], ...] | None) -> str | None:
    """Symbole connu d'une unité tapée : exact d'abord, puis sans casse s'il est unique."""
    candidates = familles or FAMILLES
    for f in candidates:
        if texte in f:
            return texte
    proches = [s for f in candidates for s in f if s.lower() == texte.lower()]
    return proches[0] if len(proches) == 1 else None


def _decouper(brut: str) -> tuple[float, str] | None:
    texte = re.sub(r"[\s  ]", "", brut).replace(",", ".")
    correspondance = MOTIF.match(texte)
    if correspondance is None or re.search(r"\d", correspondance.group(2)):
        return None
    return float(correspondance.group(1)), correspondance.group(2)


def lire(brut: str, unite: str | None) -> float | None:
    """Nombre d'une saisie, converti dans `unite` ; None s'il est illisible.

    ErreurMetier si l'unité tapée n'est pas celle de l'attribut ni de sa famille.
    """
    morceaux = _decouper(str(brut))
    if morceaux is None:
        return None
    nombre, tapee = morceaux
    if not tapee or not unite:
        return nombre
    if tapee.lower() == re.sub(r"\s", "", unite).lower():
        return nombre
    f = famille(unite)
    symbole_attribut = _symbole(unite, None)
    symbole_tape = _symbole(tapee, (f,)) if f else None
    if f is None or symbole_tape is None or symbole_attribut is None:
        raise ErreurMetier(f"« {brut} » : l'unité « {tapee} » ne se convertit pas en {unite}.")
    # 12 chiffres significatifs : 0,085 kg donne 85 et non 85,00000000000001.
    return float(f"{nombre * f[symbole_tape] / f[symbole_attribut]:.12g}")


def facteur(ancienne: str | None, nouvelle: str | None) -> float | None:
    """Multiplicateur d'une valeur quand l'unité passe de `ancienne` à `nouvelle` (g → kg :
    0,001) ; None si les deux unités ne sont pas de la même famille."""
    a = _symbole((ancienne or "").strip(), None)
    n = _symbole((nouvelle or "").strip(), None)
    f = famille(a)
    if a is None or n is None or f is None or n not in f:
        return None
    return f[a] / f[n]


def connue(unite: str | None) -> bool:
    """Vrai si l'unité appartient à une famille convertible."""
    return famille((unite or "").strip()) is not None
