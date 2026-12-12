"""Instantané d'un jalon : copie de la base du projet, prise une fois, jamais modifiée (PLA-02).

L'instantané est demandé sur un jalon (administrateur du projet). Il est pris tout de suite si
la date du jalon est arrivée ou passée, sinon le jour venu : au démarrage du serveur et à la
première requête de chaque jour (`main.py`), ou dès qu'une modification avance la date du
jalon. La copie se fait par l'API de sauvegarde de sqlite3 dans un fichier temporaire, puis :

- passage en journal_mode=DELETE : le fichier se suffit, aucun -wal à côté ;
- date de référence (`date_reference`, migration 041) fixée au jour de la prise : retards et
  réceptions attendues y restent évalués à cette date ;
- table `instantane_contexte` : jalon, horodatage, ce que le projet lit dans la base commune
  (équipe, dossier, organisme, saisie du budget) et la synthèse du jour ;
- renommage en `jalons/<id>.db`, fichier passé en lecture seule.

Le jalon de la base vivante reçoit l'horodatage réel de la prise, la version du schéma et la
synthèse (v_pilotage et v_planning de la copie, pleine précision, en JSON). Une fois pris, la
date du jalon ne change plus (`planning.patch`) et la demande ne s'annule plus.
"""

import json
import logging
import os
import re
import sqlite3
import stat
import threading
from datetime import date, datetime
from pathlib import Path

from backend import db
from backend.erreurs import Conflit, Introuvable
from backend.services import budgets, journal, sauvegardes
from backend.services.projets import EmplacementsProjet

journal_log = logging.getLogger(__name__)

MOTIF_ID = re.compile(r"^JAL-\d+$")
AUTEUR_AUTOMATIQUE = "Nomentrace (prise automatique)"
# Une prise à la fois dans le processus : la demande d'un administrateur et le contrôle du
# jour ne copient pas deux fois le même jalon.
_verrou = threading.Lock()


def chemin_instantane(emp: EmplacementsProjet, jalon_id: str) -> Path:
    """Fichier de l'instantané ; l'identifiant est vérifié avant de servir de nom de fichier."""
    if not MOTIF_ID.match(jalon_id):
        raise Introuvable(f"Jalon « {jalon_id} » introuvable.")
    return emp.jalons / f"{jalon_id}.db"


def _jalon(conn: sqlite3.Connection, jalon_id: str) -> dict:
    ligne = db.fetch_one(conn, "SELECT * FROM jalon WHERE id = ?", (jalon_id,))
    if ligne is None:
        raise Introuvable(f"Jalon « {jalon_id} » introuvable.")
    return ligne


def contexte_commun(conn_comptes: sqlite3.Connection, code: str) -> dict:
    """Ce que le projet lit dans la base commune et qu'un instantané doit garder."""
    ligne = db.fetch_one(
        conn_comptes,
        "SELECT p.nom_equipe, p.dossier, d.nom AS nom_dossier, d.organisme,"
        " o.nom AS nom_organisme FROM projet p"
        " LEFT JOIN dossier d ON d.code = p.dossier"
        " LEFT JOIN organisme o ON o.code = d.organisme WHERE p.code = ?",
        (code,),
    ) or dict.fromkeys(("nom_equipe", "dossier", "nom_dossier", "organisme", "nom_organisme"))
    return {**ligne, "saisie_budget": budgets.saisie_du_dossier(conn_comptes, ligne["dossier"])}


def synthese(conn: sqlite3.Connection) -> dict:
    """Chiffres du projet en pleine précision : indicateurs de pilotage et avancement planning."""
    return {
        "pilotage": db.fetch_one(conn, "SELECT * FROM v_pilotage") or {},
        "planning": db.fetch_one(conn, "SELECT * FROM v_planning") or {},
    }


def _mettre_de_cote(fichier: Path) -> None:
    """Un fichier laissé sans prise enregistrée (arrêt brutal) part dans jalons/anciennes/."""
    anciennes = fichier.parent / "anciennes"
    anciennes.mkdir(parents=True, exist_ok=True)
    cible = anciennes / f"{fichier.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
    os.replace(fichier, cible)
    journal_log.warning("Instantané sans prise enregistrée mis de côté : %s", cible)


def _copier(emp: EmplacementsProjet, jalon: dict, pris_le: str, contexte: dict) -> tuple[int, dict]:
    """Écrit le fichier de l'instantané ; renvoie sa version de schéma et sa synthèse."""
    fichier = chemin_instantane(emp, jalon["id"])
    fichier.parent.mkdir(parents=True, exist_ok=True)
    temporaire = fichier.with_name(f".{fichier.name}.tmp")
    temporaire.unlink(missing_ok=True)
    copie = sqlite3.connect(temporaire)
    copie.row_factory = sqlite3.Row
    try:
        sauvegardes.copier_base(emp.base, copie)
        copie.execute("PRAGMA journal_mode = DELETE")
        with copie:
            copie.execute("UPDATE date_reference SET jour = ? WHERE id = 1", (pris_le[:10],))
            resume = synthese(copie)
            copie.execute(
                "CREATE TABLE instantane_contexte (jalon_id TEXT, jalon_nom TEXT,"
                " jalon_date TEXT, pris_le TEXT, nom_equipe TEXT, dossier TEXT,"
                " nom_dossier TEXT, organisme TEXT, nom_organisme TEXT, saisie_budget TEXT,"
                " synthese TEXT)"
            )
            copie.execute(
                "INSERT INTO instantane_contexte VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    jalon["id"],
                    jalon["nom"],
                    jalon["date"],
                    pris_le,
                    contexte["nom_equipe"],
                    contexte["dossier"],
                    contexte["nom_dossier"],
                    contexte["organisme"],
                    contexte["nom_organisme"],
                    contexte["saisie_budget"],
                    json.dumps(resume, ensure_ascii=False),
                ),
            )
        version = db.get_version_schema(copie)
    finally:
        copie.close()
    if fichier.exists():
        _mettre_de_cote(fichier)
    os.replace(temporaire, fichier)
    os.chmod(fichier, stat.S_IREAD)
    return version, resume


def prendre(
    conn: sqlite3.Connection,
    emp: EmplacementsProjet,
    conn_comptes: sqlite3.Connection,
    jalon_id: str,
) -> dict:
    """Prend l'instantané d'un jalon maintenant ; refusé s'il est déjà pris."""
    with _verrou:
        jalon = _jalon(conn, jalon_id)
        if jalon["instantane_le"] is not None:
            raise Conflit(
                f"L'instantané du jalon « {jalon_id} » a déjà été pris le"
                f" {jalon['instantane_le'][:10]}."
            )
        pris_le = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        version, resume = _copier(emp, jalon, pris_le, contexte_commun(conn_comptes, emp.code))
        with db.transaction(conn):
            conn.execute(
                "UPDATE jalon SET instantane = 1, instantane_le = ?, instantane_schema = ?,"
                " instantane_synthese = ? WHERE id = ?",
                (pris_le, version, json.dumps(resume, ensure_ascii=False), jalon_id),
            )
            journal.write_journal(conn, "jalon", jalon_id, "instantane_le", None, pris_le)
    journal_log.info("Instantané du jalon %s pris (projet %s)", jalon_id, emp.code)
    return _jalon(conn, jalon_id)


def demander(
    conn: sqlite3.Connection,
    emp: EmplacementsProjet,
    conn_comptes: sqlite3.Connection,
    jalon_id: str,
    jour: date | None = None,
) -> dict:
    """Demande l'instantané d'un jalon : pris tout de suite si sa date est arrivée."""
    jour = jour or date.today()
    jalon = _jalon(conn, jalon_id)
    if jalon["archive"]:
        raise Conflit(f"Jalon « {jalon_id} » est archivé.")
    if jalon["instantane_le"] is not None:
        raise Conflit(f"L'instantané du jalon « {jalon_id} » a déjà été pris.")
    if not jalon["instantane"]:
        with db.transaction(conn):
            conn.execute("UPDATE jalon SET instantane = 1 WHERE id = ?", (jalon_id,))
            journal.write_journal(conn, "jalon", jalon_id, "instantane", 0, 1)
    if jalon["date"] <= jour.isoformat():
        return prendre(conn, emp, conn_comptes, jalon_id)
    return _jalon(conn, jalon_id)


def annuler(conn: sqlite3.Connection, jalon_id: str) -> dict:
    """Retire un instantané prévu ; refusé une fois pris."""
    with db.transaction(conn):
        jalon = _jalon(conn, jalon_id)
        if jalon["instantane_le"] is not None:
            raise Conflit(
                f"L'instantané du jalon « {jalon_id} » est déjà pris : il ne s'annule plus."
            )
        if jalon["instantane"]:
            conn.execute("UPDATE jalon SET instantane = 0 WHERE id = ?", (jalon_id,))
            journal.write_journal(conn, "jalon", jalon_id, "instantane", 1, 0)
    return _jalon(conn, jalon_id)


def prendre_dus(
    emp: EmplacementsProjet,
    conn_comptes: sqlite3.Connection,
    jour: date | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[str]:
    """Prend les instantanés prévus dont la date est arrivée ; renvoie les jalons pris.

    Un échec est journalisé sans empêcher les autres.
    """
    jour = jour or date.today()
    propre = conn is None
    conn = conn or db.connect(emp.base, AUTEUR_AUTOMATIQUE, creer=False)
    pris: list[str] = []
    try:
        dus = conn.execute(
            "SELECT id FROM jalon WHERE instantane = 1 AND instantane_le IS NULL"
            " AND archive = 0 AND date <= ? ORDER BY date, id",
            (jour.isoformat(),),
        ).fetchall()
        for (jalon_id,) in dus:
            try:
                prendre(conn, emp, conn_comptes, jalon_id)
                pris.append(jalon_id)
            except (OSError, sqlite3.Error) as erreur:
                journal_log.error("Instantané du jalon %s non pris : %s", jalon_id, erreur)
    finally:
        if propre:
            conn.close()
    return pris
