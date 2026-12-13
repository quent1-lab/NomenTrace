"""Prix d'achat réel d'un composant (DON-04, décision du 2026-11-17).

Le PU relevé reste l'estimation de la fiche. La fiche montre à côté le dernier prix payé : celui
de la ligne engagée la plus récente qui porte un prix de devis (commande la plus récente, puis
ligne la plus récente). L'écart se lit à la pièce, en HT, pour comparer des lots différents. Le
relevé proposé est ce prix ramené au lot et à la base de saisie du composant (HT ou TTC) : il
n'est reporté sur la fiche que par une modification confirmée, jamais automatiquement.
"""

import sqlite3

from backend import db

_DERNIERE_LIGNE = (
    "SELECT l.commande_numero, l.pu_ht_devis, l.qte_par_lot, c.date_commande, c.fournisseur_nom"
    " FROM v_ligne_engagee l JOIN commande c ON c.numero = l.commande_numero"
    " WHERE l.composant_id = ? AND l.pu_ht_devis IS NOT NULL"
    " ORDER BY c.date_commande IS NULL, c.date_commande DESC, l.id DESC LIMIT 1"
)


def dernier_achat(conn: sqlite3.Connection, composant: dict) -> dict | None:
    """Dernier prix payé, écart au prix relevé et relevé proposé ; None sans ligne engagée
    à prix connu, ou pour un composant archivé. Pleine précision : l'arrondi est à la réponse."""
    if composant.get("archive"):
        return None
    ligne = db.fetch_one(conn, _DERNIERE_LIGNE, (composant["id"],))
    if ligne is None:
        return None
    pu_piece_ht = ligne["pu_ht_devis"] / ligne["qte_par_lot"]
    pu_ht = composant.get("pu_ht")
    taux = composant.get("taux_tva") or 0.0
    releve_ht = pu_piece_ht * composant["qte_par_lot"]
    return {
        "commande_numero": ligne["commande_numero"],
        "date_commande": ligne["date_commande"],
        "fournisseur_nom": ligne["fournisseur_nom"],
        "prix_lot_ht": ligne["pu_ht_devis"],
        "qte_par_lot": ligne["qte_par_lot"],
        "pu_piece_ht": pu_piece_ht,
        "ecart_piece_ht": None if pu_ht is None else pu_piece_ht - pu_ht,
        "releve_propose": releve_ht * (1 + taux)
        if composant["base_prix_releve"] == "TTC"
        else releve_ht,
    }
