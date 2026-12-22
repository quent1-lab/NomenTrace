"""Planning : structure (membres, pôles, lots, périodes, jalons), identifiants, archivage.

Chaque élément porte un identifiant texte stable (POL-001, LOT-001, TAC-0001…), qu'une copie
du planning garde. Les tâches vivent dans `planning_taches.py`, la lecture calculée dans
`planning_lecture.py`. Tout s'archive ; rien ne se supprime ici.
"""

import sqlite3
from datetime import datetime
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import calendrier, journal

# Préfixe et largeur du numéro de chaque table : liste blanche des tables du planning.
PREFIXES: dict[str, tuple[str, int]] = {
    "membre": ("MEM-", 3),
    "pole": ("POL-", 3),
    "lot_planning": ("LOT-", 3),
    "tache": ("TAC-", 4),
    "periode": ("PER-", 2),
    "jalon": ("JAL-", 3),
    "pause": ("PAU-", 2),
}
LIBELLES: dict[str, str] = {
    "membre": "Membre",
    "pole": "Pôle",
    "lot_planning": "Lot",
    "tache": "Tâche",
    "periode": "Période",
    "jalon": "Jalon",
    "pause": "Pause",
}
# Colonnes modifiables par l'API, table par table.
COLONNES: dict[str, frozenset[str]] = {
    "membre": frozenset({"nom"}),
    "pole": frozenset({"nom", "code_bloc", "ordre"}),
    "lot_planning": frozenset({"nom", "pole_id", "ordre"}),
    "periode": frozenset({"nom", "debut", "fin"}),
    "jalon": frozenset({"nom", "date", "pole_id"}),
    "pause": frozenset({"nom", "debut", "fin"}),
}
# Tables qui ont une colonne modifie_le.
HORODATEES: frozenset[str] = frozenset({"membre", "pole", "lot_planning", "tache", "jalon"})


def maintenant() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def nouvel_id(conn: sqlite3.Connection, table: str) -> str:
    """Identifiant suivant : le plus grand numéro de la table, plus un."""
    prefixe, largeur = PREFIXES[table]
    lignes = conn.execute(
        f"SELECT id FROM {table} WHERE id LIKE ?",  # noqa: S608 - table de PREFIXES
        (prefixe + "%",),
    ).fetchall()
    numeros = [
        int(ligne[0][len(prefixe) :]) for ligne in lignes if ligne[0][len(prefixe) :].isdigit()
    ]
    return f"{prefixe}{(max(numeros, default=0) + 1):0{largeur}d}"


def lire(conn: sqlite3.Connection, table: str, identifiant: str, actif: bool = True) -> dict:
    """Ligne d'une table du planning ; refus si absente, ou archivée quand `actif`."""
    if table not in PREFIXES:
        raise ValueError(f"Table hors planning : {table}")
    ligne = db.fetch_one(
        conn,
        f"SELECT * FROM {table} WHERE id = ?",  # noqa: S608 - table de PREFIXES
        (identifiant,),
    )
    if ligne is None:
        raise Introuvable(f"{LIBELLES[table]} « {identifiant} » introuvable.")
    if actif and ligne["archive"]:
        raise Conflit(f"{LIBELLES[table]} « {identifiant} » est archivé.")
    return ligne


# --- Cadre posé par le dossier (PLA-04, services/planning_dossier.py) ---------------------


def dossier_courant(conn: sqlite3.Connection) -> str | None:
    """Dossier dont le projet reçoit le cadre (verrou posé), sinon None."""
    ligne = conn.execute("SELECT actif, dossier FROM reglages_imposes WHERE id = 1").fetchone()
    return ligne[1] if ligne and ligne[0] else None


def exiger_du_projet(conn: sqlite3.Connection, table: str, ligne: dict) -> None:
    """Refus clair (avant le déclencheur) d'écrire un élément posé par le dossier courant."""
    if table not in ("periode", "jalon", "pause") or not ligne.get("dossier"):
        return
    if ligne["dossier"] == dossier_courant(conn):
        feminin = table != "jalon"
        quoi = {"periode": "La période", "pause": "La pause"}.get(table, "Le jalon")
        raise Conflit(
            f"{quoi} « {ligne['nom']} » est posé{'e' if feminin else ''} par le"
            f" dossier : {'elle' if feminin else 'il'} se règle dans les paramètres"
            " communs du dossier."
        )


def verifier_dates(debut: str, fin: str) -> None:
    if fin < debut:
        raise ErreurMetier(f"La fin ({fin}) précède le début ({debut}).")


def _verifier_references(conn: sqlite3.Connection, table: str, valeurs: dict[str, Any]) -> None:
    if valeurs.get("pole_id") is not None:
        lire(conn, "pole", valeurs["pole_id"])
    if valeurs.get("code_bloc") is not None:
        bloc = db.fetch_one(
            conn, "SELECT archive FROM bloc WHERE code = ?", (valeurs["code_bloc"],)
        )
        if bloc is None:
            raise Introuvable(f"Bloc « {valeurs['code_bloc']} » introuvable.")
    if table == "lot_planning" and "pole_id" in valeurs and valeurs["pole_id"] is None:
        raise ErreurMetier("Un lot appartient à un pôle.")


def create(conn: sqlite3.Connection, table: str, valeurs: dict[str, Any]) -> dict:
    """Crée un membre, un pôle, un lot, une période ou un jalon ; journalisé."""
    colonnes = sorted(set(valeurs) & COLONNES[table])
    with db.transaction(conn):
        _verifier_references(conn, table, valeurs)
        if table == "periode":
            verifier_dates(valeurs["debut"], valeurs["fin"])
        identifiant = nouvel_id(conn, table)
        champs = ["id", *colonnes]
        conn.execute(
            f"INSERT INTO {table} ({', '.join(champs)})"  # noqa: S608 - listes blanches
            f" VALUES ({', '.join('?' for _ in champs)})",
            (identifiant, *(valeurs[c] for c in colonnes)),
        )
        journal.write_journal(conn, table, identifiant, "creation", None, valeurs.get("nom"))
    return lire(conn, table, identifiant, actif=False)


def patch(
    conn: sqlite3.Connection, table: str, identifiant: str, modifications: dict[str, Any]
) -> dict:
    """Modifie un élément de structure, champ par champ, journalisé."""
    with db.transaction(conn):
        actuel = lire(conn, table, identifiant)
        exiger_du_projet(conn, table, actuel)
        _verifier_references(conn, table, modifications)
        if (
            table == "jalon"
            and actuel["instantane_le"] is not None
            and modifications.get("date", actuel["date"]) != actuel["date"]
        ):
            raise Conflit(
                f"L'instantané du jalon « {identifiant} » a été pris le"
                f" {actuel['instantane_le'][:10]} : sa date ne change plus."
            )
        if table in ("periode", "pause"):
            verifier_dates(
                modifications.get("debut", actuel["debut"]), modifications.get("fin", actuel["fin"])
            )
        avant = calendrier.feuilles(conn) if table == "pause" else {}
        changes = journal.update_with_journal(
            conn, table, identifiant, modifications, COLONNES[table]
        )
        if table == "pause":
            calendrier.figer_terminees(conn, avant)
        if changes and table in HORODATEES:
            toucher(conn, table, identifiant)
    return lire(conn, table, identifiant, actif=False)


def toucher(conn: sqlite3.Connection, table: str, identifiant: str) -> None:
    conn.execute(
        f"UPDATE {table} SET modifie_le = ? WHERE id = ?",  # noqa: S608 - table de PREFIXES
        (maintenant(), identifiant),
    )


# Enfants actifs qui empêchent d'archiver : (table enfant, colonne, libellé).
_ENFANTS: dict[str, tuple[str, str, str]] = {
    "pole": ("lot_planning", "pole_id", "lot(s)"),
    "lot_planning": ("tache", "lot_id", "tâche(s)"),
}
# Parent qui doit être actif pour désarchiver : (table parent, colonne).
_PARENTS: dict[str, tuple[str, str]] = {
    "lot_planning": ("pole", "pole_id"),
    "tache": ("lot_planning", "lot_id"),
}


def archiver(conn: sqlite3.Connection, table: str, identifiant: str) -> None:
    """Archive un élément ; un pôle ou un lot qui a encore des enfants actifs est refusé."""
    with db.transaction(conn):
        exiger_du_projet(conn, table, lire(conn, table, identifiant))
        if table in _ENFANTS:
            enfant, colonne, libelle = _ENFANTS[table]
            nombre = conn.execute(
                f"SELECT COUNT(*) FROM {enfant} WHERE {colonne} = ? AND archive = 0",  # noqa: S608
                (identifiant,),
            ).fetchone()[0]
            if nombre:
                raise Conflit(
                    f"{LIBELLES[table]} « {identifiant} » contient encore {nombre} {libelle} :"
                    " archivez-les d'abord."
                )
        avant = calendrier.feuilles(conn) if table == "pause" else {}
        journal.update_with_journal(
            conn, table, identifiant, {"archive": 1}, frozenset({"archive"})
        )
        if table == "pause":
            calendrier.figer_terminees(conn, avant)
        if table in HORODATEES:
            toucher(conn, table, identifiant)


def desarchiver(conn: sqlite3.Connection, table: str, identifiant: str) -> None:
    """Remet un élément en service ; refusé si son parent est archivé."""
    with db.transaction(conn):
        ligne = lire(conn, table, identifiant, actif=False)
        exiger_du_projet(conn, table, ligne)
        if table in _PARENTS:
            parent, colonne = _PARENTS[table]
            lire(conn, parent, ligne[colonne])
        if table == "tache" and ligne["parent_id"]:
            lire(conn, "tache", ligne["parent_id"])
        avant = calendrier.feuilles(conn) if table == "pause" else {}
        journal.unarchive(conn, table, identifiant)
        if table == "pause":
            calendrier.figer_terminees(conn, avant)
        if table in HORODATEES:
            toucher(conn, table, identifiant)


# Les éléments archivés par le dossier courant ne se désarchivent que dans ses paramètres communs :
# ils ne sont pas listés dans le projet (PLA-04).
_ARCHIVES: dict[str, str] = {
    "membres": "SELECT id, nom, NULL AS parent FROM membre WHERE archive = 1",
    "poles": "SELECT id, nom, NULL AS parent FROM pole WHERE archive = 1",
    "lots": "SELECT l.id, l.nom, p.nom AS parent FROM lot_planning l"
    " JOIN pole p ON p.id = l.pole_id WHERE l.archive = 1",
    "taches": "SELECT t.id, t.nom, COALESCE(m.nom, l.nom) AS parent, t.debut, t.fin, t.hors_pauses"
    " FROM tache t"
    " LEFT JOIN tache m ON m.id = t.parent_id"
    " LEFT JOIN lot_planning l ON l.id = COALESCE(t.lot_id, m.lot_id) WHERE t.archive = 1",
    "periodes": "SELECT id, nom, NULL AS parent, debut, fin FROM periode WHERE archive = 1"
    " AND COALESCE(dossier, '') <> COALESCE((SELECT dossier FROM reglages_imposes"
    " WHERE id = 1 AND actif = 1), '#')",
    "jalons": "SELECT id, nom, NULL AS parent, date, instantane_le FROM jalon WHERE archive = 1"
    " AND COALESCE(dossier, '') <> COALESCE((SELECT dossier FROM reglages_imposes"
    " WHERE id = 1 AND actif = 1), '#')",
    "pauses": "SELECT id, nom, NULL AS parent, debut, fin FROM pause WHERE archive = 1"
    " AND dossier <> COALESCE((SELECT dossier FROM reglages_imposes"
    " WHERE id = 1 AND actif = 1), '#')",
}


def list_archives(conn: sqlite3.Connection) -> dict[str, list[dict]]:
    """Éléments archivés du planning, par sorte, avec le nom de leur parent (lot, tâche, pôle)."""
    archives = {
        sorte: db.fetch_all(conn, requete + " ORDER BY 1") for sorte, requete in _ARCHIVES.items()
    }
    pauses = calendrier.Calendrier(conn)
    for tache in archives["taches"]:
        tache["debut"], tache["fin"] = calendrier.dates_affichees(pauses, tache)
        del tache["hors_pauses"]
    return archives


# --- Membres --------------------------------------------------------------------------------


def sync_membres(conn: sqlite3.Connection, comptes: list[dict]) -> None:
    """Membres tirés des comptes du projet : ajoute les absents, suit les changements de nom.

    `comptes` : [{id, nom}] des comptes qui ont accès au projet. Un membre dont le compte perd
    son accès reste (il peut porter des tâches) ; rien n'est archivé ici.
    """
    with db.transaction(conn):
        connus = {
            ligne["compte_id"]: ligne
            for ligne in db.fetch_all(conn, "SELECT * FROM membre WHERE compte_id IS NOT NULL")
        }
        for compte in comptes:
            membre = connus.get(compte["id"])
            if membre is None:
                identifiant = nouvel_id(conn, "membre")
                conn.execute(
                    "INSERT INTO membre (id, nom, compte_id) VALUES (?, ?, ?)",
                    (identifiant, compte["nom"], compte["id"]),
                )
                journal.write_journal(conn, "membre", identifiant, "creation", None, compte["nom"])
            elif membre["nom"] != compte["nom"]:
                journal.update_with_journal(
                    conn, "membre", membre["id"], {"nom": compte["nom"]}, COLONNES["membre"]
                )


def membre_du_compte(conn: sqlite3.Connection, compte_id: int | None) -> str | None:
    """Identifiant du membre qui représente ce compte, s'il existe."""
    if compte_id is None:
        return None
    ligne = db.fetch_one(conn, "SELECT id FROM membre WHERE compte_id = ?", (compte_id,))
    return ligne["id"] if ligne else None
