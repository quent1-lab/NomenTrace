"""Fournisseurs d'un projet rangé : toute fiche passe par la base de l'organisme.

Organisme imposé : la liste du projet est la copie de celle de l'organisme (migration 024).
Le projet propose : le nom part dans la base au statut « A valider », puis chaque projet de
l'organisme est accordé, le proposant compris.

Organisme libre (ACH-11b) : chaque projet tient sa liste, puisée dans la base. Un nom de la
base y est copié ; un nom nouveau entre d'abord dans la base « A valider », puis dans le
projet. Une modification de fiche faite depuis un projet est écrite dans la base, puis
accordée dans les projets qui détiennent ce fournisseur.

Un gestionnaire de l'organisme complète la fiche et la valide. L'appelant ne tient aucune
transaction ouverte sur la base du projet.
"""

import logging
import sqlite3
from pathlib import Path
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier
from backend.services import (
    droits,
    fournisseurs,
    fournisseurs_communs,
    import_depots,
    journal,
    reference,
)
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


def _organisme(conn: sqlite3.Connection, code: str) -> str | None:
    ligne = conn.execute(
        "SELECT d.organisme FROM projet p JOIN dossier d ON d.code = p.dossier WHERE p.code = ?",
        (code,),
    ).fetchone()
    return ligne[0] if ligne else None


def _placer(registre: Registre, code: str, liste: Path, noms: list[str], auteur: str) -> list[str]:
    """Organisme libre : met dans la liste du projet les fiches de la base (une transaction)."""
    emp = registre.projets.get(code)
    if emp is None:
        raise ErreurMetier(f"Le projet « {code} » est hors ligne.", 503)
    conn = db.connect(emp.base, auteur, creer=False)
    places: list[str] = []
    try:
        with db.transaction(conn):
            for nom in noms:
                fiche = fournisseurs_communs.fiche_de_la_base(liste, nom)
                if fiche is None:
                    raise ErreurMetier(f"Fournisseur « {nom} » absent de la base de l'organisme.")
                places.append(fournisseurs_communs.placer_fiche(conn, fiche, "base de l'organisme"))
    finally:
        conn.close()
    return places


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
    """Propose les fournisseurs à l'organisme du projet, puis les met dans la liste du projet.

    `conn` est la base commune. Imposé : renvoie les noms ajoutés ou réactivés dans la base,
    après accord de tous les projets. Libre : renvoie les noms mis dans la liste du projet,
    qu'ils soient nouveaux dans la base ou qu'elle les ait déjà. Vide hors organisme.
    """
    liste = liste_du_projet(conn, registre, code)
    if liste is None or not fiches:
        return []
    ajoutes = _ajouter(liste, fiches, code, auteur)
    organisme = _organisme(conn, code)
    if reference.fournisseurs_libres(conn, organisme):
        if ajoutes:
            journal_log.info(
                "Fournisseur(s) ajouté(s) par %s à la base de %s : %s",
                code,
                organisme,
                ", ".join(ajoutes),
            )
        return _placer(registre, code, liste, [f["nom"] for f in fiches], auteur)
    if ajoutes:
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


def noms_de_la_base(
    conn: sqlite3.Connection, conn_comptes: sqlite3.Connection, registre: Registre, code: str
) -> list[str]:
    """Organisme libre : fournisseurs de la base que le projet n'a pas encore (à proposer)."""
    liste = liste_du_projet(conn_comptes, registre, code)
    if liste is None or not reference.fournisseurs_libres(
        conn_comptes, _organisme(conn_comptes, code)
    ):
        return []
    presents = {cle_nom(ligne[0]) for ligne in conn.execute("SELECT nom FROM fournisseur")}
    lecture = db.connect(liste, creer=False)
    try:
        noms = [
            ligne[0]
            for ligne in lecture.execute(
                "SELECT nom FROM fournisseur WHERE archive = 0 ORDER BY nom"
            ).fetchall()
        ]
    finally:
        lecture.close()
    return [nom for nom in noms if cle_nom(nom) not in presents]


def exiger_non_detenu(
    conn_comptes: sqlite3.Connection, registre: Registre, code: str, nom: str
) -> None:
    """Base d'un organisme libre : un fournisseur détenu par un projet n'en est pas supprimé.

    La fiche resterait orpheline dans ces projets, sans plus d'accord possible.
    """
    if not code.startswith(reference.PREFIXE_ORGANISME):
        return
    organisme = code.removeprefix(reference.PREFIXE_ORGANISME)
    if not reference.fournisseurs_libres(conn_comptes, organisme):
        return
    cle = cle_nom(nom)
    detenteurs = []
    for dossier in reference.dossiers_de_l_organisme(conn_comptes, organisme):
        for projet in reference.projets_du_dossier(conn_comptes, dossier):
            emp = registre.projets.get(projet)
            if emp is None:
                detenteurs.append(f"{projet} (hors ligne)")
                continue
            lecture = db.connect(emp.base, creer=False)
            try:
                noms = [ligne[0] for ligne in lecture.execute("SELECT nom FROM fournisseur")]
            finally:
                lecture.close()
            if any(cle_nom(n) == cle for n in noms):
                detenteurs.append(projet)
    if detenteurs:
        raise Conflit(
            f"Le fournisseur « {nom} » est dans la liste de projets de l'organisme"
            f" ({', '.join(detenteurs)}) : l'archiver plutôt que le supprimer."
        )


def patch_depuis_projet(
    conn: sqlite3.Connection,
    conn_comptes: sqlite3.Connection,
    registre: Registre,
    code: str,
    utilisateur: droits.Utilisateur,
    nom: str,
    modifications: dict[str, Any],
) -> dict:
    """Fiche modifiée depuis un projet : sur place hors organisme, dans la base sinon.

    Dans un organisme, le statut ne se règle que sur sa page. Organisme libre : la fiche est
    écrite dans la base (permission achats), puis accordée dans les projets qui la
    détiennent ; organisme imposé : refusé, la fiche se règle sur la page de l'organisme.
    """
    liste = liste_du_projet(conn_comptes, registre, code)
    if liste is None:
        droits.exiger_statut_fournisseur(conn, utilisateur, nom, modifications.get("statut"))
        return fournisseurs.patch_fournisseur(conn, nom, modifications)
    actuel = fournisseurs.get_fournisseur(conn, nom)
    if modifications.get("statut", actuel["statut"]) != actuel["statut"]:
        raise droits.AccesRefuse(
            "La validation d'un fournisseur se fait sur la page de l'organisme."
        )
    modifications = {c: v for c, v in modifications.items() if c != "statut"}
    organisme = _organisme(conn_comptes, code)
    if not reference.fournisseurs_libres(conn_comptes, organisme):
        raise Conflit("Les fournisseurs se règlent dans la liste de l'organisme.")
    if not utilisateur.a_permission(droits.ACHATS):
        raise droits.AccesRefuse("Modifier un fournisseur demande la permission achats.")
    base = db.connect(liste, db.auteur(conn) or code, creer=False)
    try:
        fournisseurs.patch_fournisseur(base, nom, modifications)
    finally:
        base.close()
    reference.propager_fiches(conn_comptes, registre, organisme or "")
    return fournisseurs.get_fournisseur(conn, modifications.get("nom", nom))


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
