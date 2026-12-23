"""Arrondi des valeurs renvoyées : appliqué une seule fois, à la sortie de l'API ou de l'export."""

from typing import Any

DECIMALES: int = 2
# Valeurs d'attributs (tension, résistance…) : ce ne sont pas des montants, jamais arrondies.
CLES_NON_ARRONDIES: frozenset[str] = frozenset({"attributs", "attribut", "valeur"})
# Prix d'un lot repris dans une saisie, puis multiplié par les lots (1 € TTC, 120 lots : 100 € HT,
# et non 99,60 €). L'interface l'affiche à deux décimales ; les exports gardent deux décimales.
DECIMALES_PRIX: int = 6
CLES_PRIX_LOT: frozenset[str] = frozenset({"prix_lot_ht", "pu_ht_devis"})


def round_value(cle: str, valeur: Any) -> Any:
    """Arrondit un réel à deux décimales, sauf les taux (0.055 doit rester 0.055)."""
    if isinstance(valeur, float) and not cle.startswith("taux") and cle not in CLES_NON_ARRONDIES:
        return round(valeur, DECIMALES)
    return valeur


def round_output(donnees: Any) -> Any:
    """Arrondit récursivement les réels d'un dictionnaire ou d'une liste de dictionnaires."""
    if isinstance(donnees, list):
        return [round_output(element) for element in donnees]
    if isinstance(donnees, dict):
        return {
            cle: v
            if cle in CLES_NON_ARRONDIES
            else round_output(v)
            if isinstance(v, dict | list)
            else round(v, DECIMALES_PRIX)
            if cle in CLES_PRIX_LOT and isinstance(v, float)
            else round_value(cle, v)
            for cle, v in donnees.items()
        }
    return donnees
