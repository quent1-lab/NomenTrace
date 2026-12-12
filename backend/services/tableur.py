"""Outils communs aux classeurs Excel produits par Nomentrace."""

from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE


def cellule(valeur: Any) -> Any:
    """Valeur écrivable dans une cellule : un texte saisi avant le filtrage des caractères de
    contrôle (ou écrit hors de l'API) ne doit pas faire échouer tout le classeur."""
    return ILLEGAL_CHARACTERS_RE.sub("", valeur) if isinstance(valeur, str) else valeur


def neutraliser_formules(classeur: Workbook) -> None:
    """Écrit comme du texte toute valeur qui commence par « = ».

    openpyxl transforme en formule une chaîne commençant par « = ». Un texte saisi par un
    utilisateur (une désignation, un commentaire) deviendrait alors une formule exécutée à
    l'ouverture du classeur par un autre : aucune cellule exportée n'est une formule.
    """
    for feuille in classeur.worksheets:
        for ligne in feuille.iter_rows():
            for cellule in ligne:
                if cellule.data_type == "f":
                    cellule.data_type = "s"
