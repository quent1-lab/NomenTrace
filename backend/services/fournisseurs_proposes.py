"""Fournisseur proposé depuis un projet rangé : ajouté « à valider » à la liste de l'organisme.

La liste d'un projet rangé est la copie de celle de son organisme (déclencheurs de la
migration 024) : le projet n'y écrit pas. Il propose : le nom part dans la référence de
l'organisme au statut « A valider », puis chaque projet de l'organisme est accordé, le
proposant compris. Un gestionnaire de l'organisme complète la fiche et la valide.

L'appelant ne tient aucune transaction ouverte sur la base du projet : l'accord l'écrit.
"""

import logging
import sqlite3
from pathlib import Path
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier
from backend.services import droits, fournisseurs, import_depots, journal, reference
from backend.services.fournisseurs_communs import FOURNISSEUR
from backend.services.fournisseurs_liste import cle_nom
from backend.services.projets import Registre

journal_log = logging.getLogger(__name__)

A_VALIDER = "A valider"
_COLONNES = frozenset(FOURNISSEUR.colonnes) - {"statut", "archive"}


def liste_du_projet(conn: sqlite3.Connection, registre: Registre, code: str) -> Path | None:
    """Base de la liste de l'organisme du projet, ou None s'il n'est rangé dans aucun."""
    ligne = conn.execute("SELECT dossier FROM projet WHERE code = ?", (code,)).fetchone()
    if ligne is None or ligne[0] is None:
        return None
    return reference._liste_organisme(conn, registre, ligne[0])


def _ajouter(liste: Path, fiches: list[dict[str, Any]], code: str, auteur: str) -> list[str]:
    """Écrit les fiches absentes de la liste (nom normalisé), un archivé homonyme réactivé."""
    conn = db.connect(liste, auteur, creer=False)
    ajoutes: list[str] = []
    try:
        with db.transaction(conn):
            connus = {
                cle_nom(ligne["nom"]): ligne
                for ligne in db.fetch_all(conn, "SELECT nom, archive FROM fournisseur")
            }
            for fiche in fiches:
                existant = connus.get(cle_nom(fiche["nom"]))
                if existant is not None:
                    if existant["archive"]:
                        conn.execute(
                            "UPDATE fournisseur SET archive = 0 WHERE nom = ?", (existant["nom"],)
                        )
                        journal.write_journal(conn, "fournisseur", existant["nom"], "archive", 1, 0)
                        ajoutes.append(existant["nom"])
                    continue
                ligne = {c: v for c, v in fiche.items() if c in _COLONNES and v is not None}
                ligne.update(nom=fiche["nom"], statut=A_VALIDER)
                db.insert_row(conn, "fournisseur", ligne)
                journal.write_journal(
                    conn, "fournisseur", fiche["nom"], "creation", None, f"proposé par {code}"
                )
                connus[cle_nom(fiche["nom"])] = {"nom": fiche["nom"], "archive": 0}
                ajoutes.append(fiche["nom"])
    finally:
        conn.close()
    return ajoutes


def proposer(
    conn: sqlite3.Connection,
    registre: Registre,
    code: str,
    fiches: list[dict[str, Any]],
    auteur: str,
) -> list[str]:
    """Propose les fournisseurs à l'organisme du projet et accorde tous ses projets.

    `conn` est la base commune. Renvoie les noms ajoutés ou réactivés dans la liste ; vide si
    le projet n'est rangé dans aucun organisme ou si tous y sont déjà.
    """
    liste = liste_du_projet(conn, registre, code)
    if liste is None or not fiches:
        return []
    ajoutes = _ajouter(liste, fiches, code, auteur)
    if ajoutes:
        organisme = conn.execute(
            "SELECT d.organisme FROM projet p JOIN dossier d ON d.code = p.dossier"
            " WHERE p.code = ?",
            (code,),
        ).fetchone()[0]
        resultats = reference.propager_organisme(conn, registre, organisme)
        echecs = {projet: r["erreur"] for projet, r in resultats.items() if "erreur" in r}
        if code in echecs:
            raise ErreurMetier(
                "Fournisseur ajouté à la liste de l'organisme, mais la liste du projet n'a pas"
                f" pu être mise à jour : {echecs[code]}",
                503,
            )
        journal_log.info(
            "Fournisseur(s) proposé(s) par %s à l'organisme %s : %s",
            code,
            organisme,
            ", ".join(ajoutes),
        )
    return ajoutes


def create_depuis_projet(
    conn: sqlite3.Connection,
    conn_comptes: sqlite3.Connection,
    registre: Registre,
    code: str,
    utilisateur: droits.Utilisateur,
    valeurs: dict[str, Any],
) -> dict:
    """Fournisseur saisi dans un projet : créé sur place, ou proposé à l'organisme s'il est rangé.

    Hors organisme, un contributeur le crée « à valider ». Dans un organisme, le proposer
    demande la permission achats (l'administrateur du projet l'a d'office).
    """
    if liste_du_projet(conn_comptes, registre, code) is None:
        if not utilisateur.admin:
            valeurs["statut"] = A_VALIDER
        return fournisseurs.create_fournisseur(conn, valeurs)
    if not utilisateur.a_permission(droits.ACHATS):
        raise droits.AccesRefuse(
            "Proposer un fournisseur à l'organisme demande la permission achats."
        )
    homonyme = fournisseurs.homonyme(conn, valeurs["nom"])
    if homonyme is not None:
        raise Conflit(f"Le fournisseur « {homonyme} » existe déjà.")
    ajoutes = proposer(conn_comptes, registre, code, [valeurs], db.auteur(conn) or code)
    if not ajoutes:
        raise Conflit(f"Le fournisseur « {valeurs['nom']} » est déjà dans la liste de l'organisme.")
    return fournisseurs.get_fournisseur(conn, ajoutes[0])


def proposer_depuis_depot(
    conn: sqlite3.Connection,
    conn_comptes: sqlite3.Connection,
    registre: Registre,
    code: str,
    depot: int,
    decisions: dict[str, dict],
    utilisateur: droits.Utilisateur | None,
) -> set[str]:
    """Avant l'application d'un import : propose les nouveaux fournisseurs retenus.

    Rien pour un utilisateur sans la permission achats : l'application refusera ses lignes.
    Renvoie les noms normalisés des fournisseurs désormais présents grâce à la proposition.
    """
    if utilisateur is not None and not utilisateur.a_permission(droits.ACHATS):
        return set()
    fiches = [
        {"nom": ligne["donnees"]["entite"]["nom"]}
        for ligne in import_depots.list_lignes(conn, depot)
        if ligne["categorie"] == "NOUVELLE_ENTITE"
        and ligne["donnees"]["entite"]["type"] == "fournisseur"
        and decisions.get(str(ligne["id"]), {}).get("action") == "creer"
    ]
    if not fiches:
        return set()
    auteur = db.auteur(conn) or code
    proposes = proposer(conn_comptes, registre, code, fiches, auteur)
    return {cle_nom(nom) for nom in proposes}
