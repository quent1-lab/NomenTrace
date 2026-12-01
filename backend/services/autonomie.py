"""Autonomie des projets d'un dossier (ACH-11) : familles de réglages imposées ou libres.

Le choix vit dans la base commune (`dossier.<famille>_libres`), réglé par la gestion de
l'organisme depuis la page du dossier. Imposé → libre est toujours permis : chaque projet
garde sa copie, qu'il modifie ensuite. Libre → imposé est refusé si l'accord à la référence
changerait une seule ligne existante d'un projet (synchronisation à blanc) ; la
synchronisation refait ce contrôle dans la transaction de chaque projet.
"""

import logging
import sqlite3

from backend import db
from backend.erreurs import Conflit
from backend.services import hierarchie, propagation, reference
from backend.services.droits import Utilisateur
from backend.services.projets import Registre

journal_log = logging.getLogger(__name__)

LIBELLES: dict[str, str] = {
    "blocs": "blocs",
    "listes": "listes de valeurs",
    "attributs": "attributs",
    "etablissement": "établissement",
}
# Colonnes de la table dossier, une par famille : liste blanche des noms interpolés.
COLONNES: dict[str, str] = {f: f"{f}_libres" for f in propagation.FAMILLES}


def _ecarts(
    conn: sqlite3.Connection, registre: Registre, dossier: str, retours: frozenset[str]
) -> list[str]:
    ref = registre.projets.get(reference.code_reference(dossier))
    ecarts: list[str] = []
    for code in reference.projets_du_dossier(conn, dossier):
        emp = registre.projets.get(code)
        if emp is None or ref is None:
            ecarts.append(f"projet « {code} » hors ligne")
            continue
        for famille, nombre in propagation.simuler_retour(emp.base, ref.base, retours).items():
            if nombre:
                ecarts.append(f"projet « {code} », {LIBELLES[famille]} : {nombre} ligne(s)")
    return ecarts


def regler(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    dossier: str,
    voulu: dict[str, bool],
) -> frozenset[str]:
    """Écrit le choix de la gestion ; renvoie les familles qui reviennent à « imposé »."""
    ligne = hierarchie.get_dossier(conn, dossier)
    hierarchie.exiger_gestion(conn, compte, ligne["organisme"])
    actuelles = reference.libres_du_dossier(conn, dossier)
    retours = frozenset(f for f, libre in voulu.items() if not libre and f in actuelles)
    if retours:
        ecarts = _ecarts(conn, registre, dossier, retours)
        if ecarts:
            raise Conflit(
                "Retour à « imposé » refusé : des projets ont leurs propres réglages, que"
                " l'alignement sur le dossier modifierait ou retirerait ("
                + " ; ".join(ecarts)
                + "). Les aligner d'abord sur les paramètres communs, ou laisser libre."
            )
    with db.transaction(conn):
        for famille, libre in voulu.items():
            conn.execute(
                f"UPDATE dossier SET {COLONNES[famille]} = ? WHERE code = ?",  # noqa: S608
                (int(libre), dossier),
            )
    journal_log.info(
        "Autonomie du dossier %s réglée par %s : %s",
        dossier,
        compte.nom,
        ", ".join(f"{f} {'libre' if v else 'imposé'}" for f, v in sorted(voulu.items())),
    )
    return retours
