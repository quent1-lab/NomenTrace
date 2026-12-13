"""Somme d'un attribut nombre par ensemble (cumulée avec les sous-ensembles), par bloc et pour
le projet (DON-05). Les calculs vivent dans les vues v_ensemble_attribut et v_attribut_projet
(migration 047) ; ce module les range dans l'ordre de l'arbre et complète les absents.
"""

import sqlite3
from typing import Any

from backend import db
from backend.erreurs import ErreurMetier
from backend.services import attributs, ensembles_arbre

VIDE: dict[str, float] = {
    "somme": 0.0,
    "nb_pieces_sans_valeur": 0.0,
    "nb_pieces_sans_objet": 0.0,
    "nb_pieces": 0.0,
}


def _attribut_nombre(conn: sqlite3.Connection, code: str) -> dict:
    attribut = attributs.get_attribut(conn, code)
    if attribut["type"] != "nombre":
        raise ErreurMetier(f"« {attribut['libelle']} » n'est pas un attribut de type nombre.")
    return attribut


def get_projet(conn: sqlite3.Connection, code: str) -> dict[str, Any]:
    """Total du besoin, part hors ensemble et pièces sans valeur, pour un attribut nombre."""
    ligne = db.fetch_one(conn, "SELECT * FROM v_attribut_projet WHERE attribut_code = ?", (code,))
    if ligne is None:
        return {
            "somme": 0.0,
            "nb_pieces_sans_valeur": 0.0,
            "somme_hors_ensemble": 0.0,
            "nb_pieces_sans_valeur_hors_ensemble": 0.0,
        }
    ligne.pop("attribut_code")
    return ligne


def get_par_ensemble(conn: sqlite3.Connection, code: str) -> dict[str, Any]:
    """Chaque ensemble non archivé, dans l'ordre de l'arbre, avec sa somme cumulée."""
    attribut = _attribut_nombre(conn, code)
    sommes = {
        ligne.pop("ensemble_code"): ligne
        for ligne in db.fetch_all(
            conn,
            "SELECT ensemble_code, somme, nb_pieces_sans_valeur, nb_pieces_sans_objet,"
            " nb_pieces FROM v_ensemble_attribut WHERE attribut_code = ?",
            (code,),
        )
    }
    noeuds = [
        {
            "code": e["code"],
            "nom": e["nom"],
            "parent_code": e["parent_code"],
            "niveau": e["niveau"],
            **sommes.get(e["code"], VIDE),
        }
        for e in ensembles_arbre.list_ensembles(conn)
    ]
    return {"attribut": attribut, "projet": get_projet(conn, code), "ensembles": noeuds}


def get_par_bloc(conn: sqlite3.Connection, code: str) -> dict[str, Any]:
    """Chaque bloc non archivé : Σ qte_besoin × valeur et pièces sans valeur."""
    attribut = _attribut_nombre(conn, code)
    blocs = db.fetch_all(
        conn,
        "SELECT b.code, b.nom,"
        " TOTAL(va.qte_besoin * va.valeur_nombre) AS somme,"
        " TOTAL(CASE WHEN va.valeur_nombre IS NULL AND va.sans_objet = 0"
        "       THEN va.qte_besoin END) AS nb_pieces_sans_valeur,"
        " TOTAL(va.qte_besoin) AS nb_pieces"
        " FROM bloc b"
        " LEFT JOIN v_attribut_composant va"
        "   ON va.bloc_code = b.code AND va.attribut_code = ?"
        " WHERE b.archive = 0"
        " GROUP BY b.code ORDER BY b.ordre, b.code",
        (code,),
    )
    return {"attribut": attribut, "projet": get_projet(conn, code), "blocs": blocs}
