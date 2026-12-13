"""Inventaire d'un emplacement : les quantités comptées deviennent des mouvements (INT-08).

Pour chaque composant compté, l'écart avec le stock devient un mouvement « Inventaire »
(entrée ou sortie) ; sans écart, rien n'est écrit. La saisie porte le stock lu à l'écran :
s'il a changé entre-temps (une sortie de montage sur un autre poste), toute la demande est
refusée, sinon l'inventaire annulerait ce mouvement.
"""

import sqlite3
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier
from backend.services import composants, mouvements, rangement

TYPE_INVENTAIRE = "Inventaire"


def _ecart(conn: sqlite3.Connection, compte: dict[str, Any]) -> int:
    """Écart entre le compté et le stock, après contrôle du stock lu."""
    composant = composants.get_composant(conn, compte["composant_id"])
    stock = composant["stock_actuel"]
    if stock != compte["stock_lu"]:
        raise Conflit(
            f"{compte['composant_id']} : {stock} en stock, {compte['stock_lu']} lu(s) au début"
            " du comptage. Un mouvement est passé entre-temps : recharger la page et recompter."
        )
    return compte["qte_comptee"] - stock


def inventorier(conn: sqlite3.Connection, valeurs: dict[str, Any]) -> dict:
    """Enregistre un comptage, tout ou rien ; renvoie les mouvements créés."""
    comptes = valeurs["comptes"]
    identifiants = [c["composant_id"] for c in comptes]
    if len(set(identifiants)) != len(identifiants):
        raise ErreurMetier("Un composant est compté deux fois dans le même inventaire.")
    crees: list[dict] = []
    avertissements: list[str] = []
    with db.transaction(conn):
        for compte in comptes:
            ecart = _ecart(conn, compte)
            if ecart == 0:
                continue
            identifiant, alertes = mouvements.insert_mouvement(
                conn,
                {
                    "date": valeurs["date"],
                    "composant_id": compte["composant_id"],
                    "sens": "Entree" if ecart > 0 else "Sortie",
                    "type_mouvement": TYPE_INVENTAIRE,
                    "qte": abs(ecart),
                    "emplacement": rangement.get_emplacement(conn, compte["composant_id"]),
                    "par_qui": valeurs.get("par_qui"),
                    "commentaire": "Comptage",
                },
            )
            avertissements += alertes
            crees.append(
                db.fetch_one(conn, "SELECT * FROM mouvement_stock WHERE id = ?", (identifiant,))
            )
    return {"mouvements": crees, "avertissements": avertissements}
