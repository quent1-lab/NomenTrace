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

Consultation (`ouvrir`) : l'adresse `/p/<code>/j/<id>/api/…` sert les routes de lecture sur
l'instantané, ouvert en `immutable=1` (`db.connect_lecture`). Un instantané d'un schéma plus
ancien que le code n'est jamais modifié : il est recopié puis migré par les mêmes migrations
que la base vivante dans `jalons/cache/<id>_<schéma>.db` (fichier temporaire renommé, une
migration à la fois par jalon), date de référence remise au jour de la prise ; la copie se
régénère à volonté.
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
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import budgets, journal, planning, sauvegardes
from backend.services.projets import EmplacementsInstantane, EmplacementsProjet

journal_log = logging.getLogger(__name__)

MOTIF_ID = re.compile(rf"^{db.MOTIF_ID_JALON}$")
AUTEUR_AUTOMATIQUE = "Nomentrace (prise automatique)"
# Une prise à la fois dans le processus : la demande d'un administrateur et le contrôle du
# jour ne copient pas deux fois le même jalon.
_verrou = threading.Lock()
# Copie de travail migrée : une seule migration à la fois par fichier produit.
_verrous_copie: dict[Path, threading.Lock] = {}
_verrou_registre = threading.Lock()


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


def contexte_enregistre(conn: sqlite3.Connection) -> dict | None:
    """Ce que l'instantané ouvert par `conn` a recopié de la base commune à la prise (nom
    d'équipe, dossier, organisme, saisie du budget) ; None hors d'un instantané."""
    if not db.table_existe(conn, "instantane_contexte"):
        return None
    return db.fetch_one(conn, "SELECT * FROM instantane_contexte")


def synthese(conn: sqlite3.Connection) -> dict:
    """Chiffres du projet en pleine précision : indicateurs de pilotage et avancement planning."""
    return {
        "pilotage": db.fetch_one(conn, "SELECT * FROM v_pilotage") or {},
        "planning": db.fetch_one(conn, "SELECT * FROM v_planning") or {},
    }


def _mettre_de_cote(fichier: Path, motif: str = "sans prise enregistrée") -> Path:
    """Range un instantané dans jalons/anciennes/, sans jamais écraser un fichier déjà rangé :
    un fichier laissé sans prise enregistrée (arrêt brutal), ou l'ancien d'un instantané refait.
    """
    anciennes = fichier.parent / "anciennes"
    anciennes.mkdir(parents=True, exist_ok=True)
    base = f"{fichier.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    cible = anciennes / f"{base}.db"
    rang = 1
    while cible.exists():
        rang += 1
        cible = anciennes / f"{base}_{rang}.db"
    os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
    os.replace(fichier, cible)
    os.chmod(cible, stat.S_IREAD)
    journal_log.warning("Instantané %s mis de côté : %s", motif, cible)
    return cible


def _copier(
    emp: EmplacementsProjet,
    jalon: dict,
    pris_le: str,
    contexte: dict,
    motif_ancien: str = "sans prise enregistrée",
) -> tuple[int, dict]:
    """Écrit le fichier de l'instantané ; renvoie sa version de schéma et sa synthèse.

    Un fichier déjà en place part dans jalons/anciennes/ (`motif_ancien` pour le journal).
    """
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
        _mettre_de_cote(fichier, motif_ancien)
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


def refaire(
    conn: sqlite3.Connection,
    emp: EmplacementsProjet,
    conn_comptes: sqlite3.Connection,
    jalon_id: str,
) -> dict:
    """Remplace l'instantané pris d'un jalon par une prise de l'état actuel.

    L'ancien fichier part dans jalons/anciennes/ (gardé dans les sauvegardes, jamais
    consultable à l'écran) ; la date du jalon ne change pas ; `instantane_premier_le` garde la
    toute première prise. Refusé sur un jalon archivé ou sans instantané pris.
    """
    with _verrou:
        jalon = _jalon(conn, jalon_id)
        if jalon["instantane_le"] is None:
            raise Conflit(f"Le jalon « {jalon_id} » n'a pas encore d'instantané à refaire.")
        if jalon["archive"]:
            raise Conflit(f"Jalon « {jalon_id} » est archivé : désarchivez-le d'abord.")
        pris_le = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        contexte = contexte_commun(conn_comptes, emp.code)
        version, resume = _copier(emp, jalon, pris_le, contexte, "refait, ancien")
        _effacer_copies(emp.jalons, jalon_id)
        with db.transaction(conn):
            conn.execute(
                "UPDATE jalon SET instantane_le = ?, instantane_schema = ?,"
                " instantane_synthese = ?,"
                " instantane_premier_le = COALESCE(instantane_premier_le, ?) WHERE id = ?",
                (
                    pris_le,
                    version,
                    json.dumps(resume, ensure_ascii=False),
                    jalon["instantane_le"],
                    jalon_id,
                ),
            )
            journal.write_journal(
                conn, "jalon", jalon_id, "instantane_le", jalon["instantane_le"], pris_le
            )
    journal_log.info("Instantané du jalon %s refait (projet %s)", jalon_id, emp.code)
    return _jalon(conn, jalon_id)


def _effacer_copies(dossier: Path, jalon_id: str) -> None:
    """Efface les copies de travail migrées d'un instantané remplacé (elles se régénèrent)."""
    cache = dossier / "cache"
    if not cache.is_dir():
        return
    for fichier in cache.glob(f"{jalon_id}_*.db"):
        trouve = MOTIF_COPIE.match(fichier.name)
        if trouve is None or trouve.group(1) != jalon_id:
            continue
        try:
            os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
            fichier.unlink()
        except OSError as erreur:
            journal_log.warning("Copie de travail %s non effacée : %s", fichier, erreur)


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
    planning.exiger_du_projet(conn, "jalon", jalon)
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
        planning.exiger_du_projet(conn, "jalon", jalon)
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


# --- Consultation en lecture seule ----------------------------------------------------------


def ouvrir(emp: EmplacementsProjet, jalon_id: str) -> EmplacementsInstantane:
    """Emplacements de l'instantané d'un jalon, prêt à lire au schéma du code.

    Introuvable si le jalon n'a pas d'instantané pris ; 409 si l'instantané vient d'une version
    plus récente de Nomentrace.
    """
    fichier = chemin_instantane(emp, jalon_id)
    conn = db.connect(emp.base, creer=False)
    try:
        jalon = _jalon(conn, jalon_id)
    finally:
        conn.close()
    if jalon["instantane_le"] is None or not fichier.exists():
        raise Introuvable(f"Le jalon « {jalon_id} » n'a pas d'instantané.")
    base = _a_jour(fichier, jalon["instantane_le"][:10])
    return EmplacementsInstantane(emp.code, base, emp.echange, jalon_id, emp.jalons)


def _a_jour(fichier: Path, jour: str) -> Path:
    """L'instantané lui-même s'il est au schéma du code, sinon sa copie de travail migrée."""
    lecture = db.connect_lecture(fichier)
    try:
        version = db.get_version_schema(lecture)
    finally:
        lecture.close()
    derniere = max((numero for numero, _ in db.list_migrations()), default=0)
    if version > derniere:
        raise ErreurMetier(
            f"Cet instantané a été pris au schéma {version}, plus récent que cette version de"
            f" Nomentrace (schéma {derniere}) : il se lira après la mise à jour.",
            409,
        )
    if version == derniere:
        return fichier
    copie = fichier.parent / "cache" / f"{fichier.stem}_{derniere:03d}.db"
    with _verrou_registre:
        verrou = _verrous_copie.setdefault(copie, threading.Lock())
    with verrou:
        if not copie.exists():
            _migrer(fichier, copie, jour)
    return copie


def _migrer(fichier: Path, copie: Path, jour: str) -> None:
    """Recopie l'instantané, le migre et le range en lecture seule ; l'original reste intact."""
    copie.parent.mkdir(parents=True, exist_ok=True)
    temporaire = copie.with_name(f".{copie.name}.tmp")
    temporaire.unlink(missing_ok=True)
    source = db.connect_lecture(fichier)
    cible = sqlite3.connect(temporaire, isolation_level=None)
    try:
        source.backup(cible)
        source.close()
        cible.execute("PRAGMA foreign_keys = ON")
        db.apply_migrations(cible)
        # Une base antérieure à la migration 041 reçoit sa date de référence à cette occasion.
        cible.execute("UPDATE date_reference SET jour = ? WHERE id = 1", (jour,))
        cible.execute("PRAGMA journal_mode = DELETE")
    except sqlite3.Error:
        cible.close()
        temporaire.unlink(missing_ok=True)
        journal_log.exception("Migration de l'instantané %s en échec", fichier)
        raise
    finally:
        source.close()
    cible.close()
    os.replace(temporaire, copie)
    os.chmod(copie, stat.S_IREAD)
    journal_log.info("Copie de travail de l'instantané %s migrée : %s", fichier.name, copie)


# --- Protection : documents cités, rapprochement des fichiers et des lignes ------------------

MOTIF_COPIE = re.compile(rf"^({db.MOTIF_ID_JALON})_(\d{{3}})\.db$")


def fichiers(dossier: Path) -> list[Path]:
    """Instantanés d'un projet, ceux mis de côté compris (`jalons/anciennes/`)."""
    if not dossier.is_dir():
        return []
    trouves = [f for f in dossier.glob("*JAL-*.db") if MOTIF_ID.match(f.stem)]
    anciennes = dossier / "anciennes"
    if anciennes.is_dir():
        trouves.extend(anciennes.glob("*JAL-*.db"))
    return sorted(trouves)


def empreintes_citees(dossier: Path) -> set[str]:
    """Empreintes des documents que citent les instantanés : la corbeille garde leurs fichiers.

    Un instantané illisible est journalisé et ignoré.
    """
    empreintes: set[str] = set()
    for fichier in fichiers(dossier):
        try:
            lecture = db.connect_lecture(fichier)
            try:
                empreintes.update(r[0] for r in lecture.execute("SELECT empreinte FROM document"))
            finally:
                lecture.close()
        except sqlite3.Error as erreur:
            journal_log.error("Instantané %s illisible : %s", fichier, erreur)
    return empreintes


def _contexte(fichier: Path) -> tuple[dict, int] | None:
    """Contexte enregistré à la prise et version du schéma ; None si le fichier est illisible."""
    try:
        lecture = db.connect_lecture(fichier)
        try:
            if not db.table_existe(lecture, "instantane_contexte"):
                return None
            ligne = db.fetch_one(lecture, "SELECT * FROM instantane_contexte")
            version = db.get_version_schema(lecture)
        finally:
            lecture.close()
    except sqlite3.Error as erreur:
        journal_log.error("Instantané %s illisible : %s", fichier, erreur)
        return None
    return (ligne, version) if ligne is not None else None


def _rapprocher_fichier(conn: sqlite3.Connection, fichier: Path) -> str:
    """« accorde », « rattache » ou « de_cote » selon la ligne du jalon de même identifiant."""
    lu = _contexte(fichier)
    ligne = db.fetch_one(conn, "SELECT * FROM jalon WHERE id = ?", (fichier.stem,))
    if lu is not None and ligne is not None:
        contexte, version = lu
        if ligne["instantane_le"] == contexte["pris_le"]:
            return "accorde"
        if ligne["instantane_le"] is None and ligne["date"] == contexte["jalon_date"]:
            with db.transaction(conn):
                conn.execute(
                    "UPDATE jalon SET instantane = 1, instantane_le = ?, instantane_schema = ?,"
                    " instantane_synthese = ? WHERE id = ?",
                    (contexte["pris_le"], version, contexte["synthese"], fichier.stem),
                )
                journal.write_journal(
                    conn, "jalon", fichier.stem, "instantane_le", None, contexte["pris_le"]
                )
            journal_log.warning("Instantané %s rattaché à son jalon", fichier)
            return "rattache"
    _mettre_de_cote(fichier)
    return "de_cote"


def _remettre(dossier: Path, jalon_id: str, pris_le: str) -> bool:
    """Remet en place l'instantané rangé dans jalons/anciennes/ qui porte la prise enregistrée
    du jalon (base restaurée d'avant un « Refaire ») ; False s'il n'y en a aucun."""
    anciennes = dossier / "anciennes"
    if not anciennes.is_dir():
        return False
    for fichier in sorted(anciennes.glob(f"{jalon_id}_*.db")):
        lu = _contexte(fichier)
        if lu is None or lu[0]["jalon_id"] != jalon_id or lu[0]["pris_le"] != pris_le:
            continue
        cible = dossier / f"{jalon_id}.db"
        os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
        os.replace(fichier, cible)
        os.chmod(cible, stat.S_IREAD)
        _effacer_copies(dossier, jalon_id)  # copies migrées du fichier refait, plus valables
        journal_log.warning("Instantané %s remis en place pour le jalon %s", fichier, jalon_id)
        return True
    return False


def _purger_copies(dossier: Path) -> int:
    """Efface les copies de travail d'un autre schéma, d'un instantané disparu, ou interrompues."""
    cache = dossier / "cache"
    if not cache.is_dir():
        return 0
    derniere = max((numero for numero, _ in db.list_migrations()), default=0)
    effacees = 0
    for fichier in cache.iterdir():
        trouve = MOTIF_COPIE.match(fichier.name)
        perimee = trouve is not None and (
            int(trouve.group(2)) != derniere or not (dossier / f"{trouve.group(1)}.db").is_file()
        )
        interrompue = fichier.name.startswith(".") and fichier.name.endswith(".tmp")
        if fichier.is_file() and (perimee or interrompue):
            try:
                os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
                fichier.unlink()
                effacees += 1
            except OSError as erreur:
                journal_log.warning("Copie de travail %s non effacée : %s", fichier, erreur)
    return effacees


def rapprocher(emp: EmplacementsProjet) -> dict:
    """Accorde les fichiers d'instantanés et les jalons, au démarrage et après une restauration.

    Un fichier dont le jalon n'a pas de prise enregistrée (base restaurée d'avant la prise) y est
    rattaché si le jalon porte la même date qu'à la prise ; sinon il part dans
    `jalons/anciennes/`, jamais effacé. Un jalon dont l'instantané manque reprend le fichier de
    `jalons/anciennes/` qui porte sa prise (base restaurée d'avant un « Refaire ») ; à défaut,
    il garde sa prise enregistrée (il ne se reprend pas) : c'est journalisé.
    """
    dossier = emp.jalons
    resultat: dict = {
        "rattaches": [],
        "mis_de_cote": [],
        "remis": [],
        "absents": [],
        "copies_effacees": 0,
    }
    conn = db.connect(emp.base, AUTEUR_AUTOMATIQUE, creer=False)
    try:
        with _verrou:
            for fichier in fichiers(dossier):
                if fichier.parent != dossier:
                    continue
                issue = _rapprocher_fichier(conn, fichier)
                if issue == "rattache":
                    resultat["rattaches"].append(fichier.stem)
                elif issue == "de_cote":
                    resultat["mis_de_cote"].append(fichier.stem)
            for jalon_id, pris_le in conn.execute(
                "SELECT id, instantane_le FROM jalon WHERE instantane_le IS NOT NULL ORDER BY id"
            ).fetchall():
                if (dossier / f"{jalon_id}.db").is_file():
                    continue
                if _remettre(dossier, jalon_id, pris_le):
                    resultat["remis"].append(jalon_id)
                else:
                    resultat["absents"].append(jalon_id)
                    journal_log.error("Instantané du jalon %s absent (%s)", jalon_id, emp.code)
    finally:
        conn.close()
    resultat["copies_effacees"] = _purger_copies(dossier)
    return resultat
