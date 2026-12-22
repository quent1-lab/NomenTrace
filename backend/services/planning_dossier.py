"""Cadre de planning posé par le dossier (PLA-04) : périodes et jalons communs.

Le gestionnaire de l'organisme les saisit dans la référence du dossier (`ref-<dossier>`), sous
les codes `D-PER-n` et `D-JAL-n`, numérotés par un compteur de la base commune qui ne redescend
jamais. La synchronisation des réglages imposés (propagation.py) les recopie dans chaque projet
du dossier, colonne `dossier` posée : le projet les lit sans pouvoir les modifier (déclencheurs
de la migration 048) et ajoute librement les siens.

Règles propres :
- un jalon dont l'instantané est pris dans un projet garde sa date et sa case dans ce projet ;
  la référence refuse d'ailleurs de changer cette date tant qu'un projet l'a pris ;
- l'instantané ne se coche dans la référence que pour une date à venir (après aujourd'hui) ;
  un projet qui reçoit un jalon déjà passé le reçoit sans prise automatique ;
- une ligne retirée de la référence est archivée dans les projets, jamais supprimée ;
- un code déjà porté dans le projet par un élément d'un autre dossier refuse l'accord.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import TYPE_CHECKING, Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier
from backend.services import calendrier, journal, planning

if TYPE_CHECKING:
    from backend.services.projets import Registre
    from backend.services.propagation import Rapport

# Colonnes recopiées de la référence, table par table (liste blanche des noms interpolés).
COLONNES: dict[str, tuple[str, ...]] = {
    "periode": ("nom", "debut", "fin", "archive"),
    "jalon": ("nom", "date", "instantane", "archive"),
    "pause": ("nom", "debut", "fin", "archive"),
}
PREFIXES: dict[str, str] = {"periode": "D-PER-", "jalon": "D-JAL-"}
COMPTEURS: dict[str, str] = {
    "periode": "compteur_periode",
    "jalon": "compteur_jalon",
    "pause": "compteur_pause",
}


# --- Lecture ------------------------------------------------------------------------------------


def _lignes_reference(conn: sqlite3.Connection, schema: str, table: str) -> dict[str, dict]:
    colonnes = ", ".join(("id", *COLONNES[table]))
    requete = f"SELECT {colonnes} FROM {schema}.{table} WHERE dossier IS NOT NULL"  # noqa: S608
    return {r["id"]: dict(r) for r in conn.execute(requete).fetchall()}


def contenu(conn: sqlite3.Connection, schema: str) -> dict[str, list[list[Any]]]:
    """Contenu de la référence pour l'empreinte ; vide quand le dossier ne pose rien, pour
    que l'empreinte des dossiers sans cadre reste celle d'avant la migration 048."""
    resultat: dict[str, list[list[Any]]] = {}
    for table, colonnes in COLONNES.items():
        lignes = _lignes_reference(conn, schema, table)
        if lignes:
            resultat[table] = [[i, *(lignes[i][c] for c in colonnes)] for i in sorted(lignes)]
    return resultat


def marquer(conn: sqlite3.Connection, lecture: dict) -> None:
    """Ajoute à la lecture du planning l'origine de chaque période et jalon, et les doublons de
    nom (élément du projet nommé comme un élément du dossier), signalés sans rien fusionner."""
    courant = planning.dossier_courant(conn)
    for cle in ("periodes", "jalons"):
        lignes = lecture.get(cle, [])
        noms = {
            ligne["nom"].strip().casefold()
            for ligne in lignes
            if courant and ligne.get("dossier") == courant
        }
        for ligne in lignes:
            du_dossier = bool(courant) and ligne.get("dossier") == courant
            ligne["du_dossier"] = du_dossier
            ligne["doublon_dossier"] = not du_dossier and ligne["nom"].strip().casefold() in noms
    lecture["dossier_planning"] = courant


# --- Synchronisation dans un projet (référence attachée sous `ref`) -----------------------------


def _accorder_ligne(
    conn: sqlite3.Connection, table: str, voulu: dict, actuel: dict, jour: str, rapport: Rapport
) -> None:
    changes = {c: voulu[c] for c in COLONNES[table] if voulu[c] != actuel[c]}
    if table == "jalon":
        if actuel["instantane_le"] is not None:
            if "date" in changes:
                rapport.signalements.append(
                    f"Jalon « {voulu['id']} » : date gardée au {actuel['date']}, son instantané"
                    " est pris dans ce projet."
                )
            changes.pop("date", None)
            changes.pop("instantane", None)
        elif "instantane" in changes and changes["instantane"] and voulu["date"] <= jour:
            changes.pop("instantane")
    if not changes:
        return
    affectations = ", ".join(f"{c} = ?" for c in changes)
    conn.execute(
        f"UPDATE main.{table} SET {affectations} WHERE id = ?",  # noqa: S608 - COLONNES
        [*changes.values(), voulu["id"]],
    )
    for colonne, valeur in changes.items():
        journal.write_journal(conn, table, voulu["id"], colonne, actuel[colonne], valeur)
    rapport.modifiees += 1


def _inserer(conn: sqlite3.Connection, table: str, dossier: str, voulu: dict, jour: str) -> None:
    valeurs = dict(voulu)
    if table == "jalon" and valeurs["instantane"] and valeurs["date"] <= jour:
        # Projet entré dans le dossier après la date : pas de prise à un autre jour que les autres.
        valeurs["instantane"] = 0
    colonnes = ("id", "dossier", *COLONNES[table])
    conn.execute(
        f"INSERT INTO main.{table} ({', '.join(colonnes)})"  # noqa: S608 - COLONNES
        f" VALUES ({', '.join('?' for _ in colonnes)})",
        [valeurs["id"], dossier, *(valeurs[c] for c in COLONNES[table])],
    )
    journal.write_journal(conn, table, voulu["id"], "creation", None, "copié du dossier")


def synchroniser(conn: sqlite3.Connection, dossier: str, jour: str, rapport: Rapport) -> None:
    """Accorde périodes, jalons et pauses du dossier dans le projet (verrou levé par l'appelant).

    Les pauses d'un ancien dossier sont archivées : elles s'ajouteraient aux nouvelles. Une tâche
    déjà terminée garde les dates qu'elle affichait.
    """
    avant = calendrier.feuilles(conn)
    for (identifiant,) in conn.execute(
        "SELECT id FROM main.pause WHERE archive = 0 AND dossier <> ?", (dossier,)
    ).fetchall():
        conn.execute("UPDATE main.pause SET archive = 1 WHERE id = ?", (identifiant,))
        journal.write_journal(conn, "pause", identifiant, "archive", 0, 1)
        rapport.desactivees += 1
    for table in COLONNES:
        voulues = _lignes_reference(conn, "ref", table)
        extra = ", instantane_le" if table == "jalon" else ""
        actuelles = {
            r["id"]: dict(r)
            for r in conn.execute(
                f"SELECT id, dossier, {', '.join(COLONNES[table])}{extra}"  # noqa: S608
                f" FROM main.{table}"
            ).fetchall()
        }
        etrangers = sorted(
            i for i in voulues if i in actuelles and actuelles[i]["dossier"] != dossier
        )
        if etrangers:
            raise Conflit(
                "Le projet porte déjà ces codes pour ses propres éléments ou ceux d'un autre"
                f" dossier : {', '.join(etrangers)}. Rien n'a été recopié."
            )
        for identifiant, voulu in voulues.items():
            if identifiant in actuelles:
                _accorder_ligne(conn, table, voulu, actuelles[identifiant], jour, rapport)
            else:
                _inserer(conn, table, dossier, voulu, jour)
                rapport.modifiees += 1
                rapport.ajoutees += 1
        for identifiant, actuel in actuelles.items():
            if (
                actuel["dossier"] == dossier
                and identifiant not in voulues
                and not actuel["archive"]
            ):
                conn.execute(
                    f"UPDATE main.{table} SET archive = 1 WHERE id = ?",  # noqa: S608
                    (identifiant,),
                )
                journal.write_journal(conn, table, identifiant, "archive", 0, 1)
                rapport.desactivees += 1
    calendrier.figer_terminees(conn, avant)


# --- Écriture dans la référence -----------------------------------------------------------------


def _jour(jour: date | None) -> str:
    return (jour or date.today()).isoformat()


def nouvel_id(
    conn: sqlite3.Connection, conn_comptes: sqlite3.Connection, dossier: str, table: str
) -> str:
    """Code suivant du dossier : compteur de la base commune, jamais redescendu."""
    # Le code d'une pause porte celui du dossier : passé d'un dossier à l'autre, un projet garde
    # les anciennes, archivées, sans que les codes se heurtent.
    prefixe = f"PAU-{dossier}-" if table == "pause" else PREFIXES[table]
    colonne = COMPTEURS[table]
    lignes = conn.execute(
        f"SELECT id FROM {table} WHERE id LIKE ?",  # noqa: S608 - table de COLONNES
        (prefixe + "%",),
    ).fetchall()
    presents = [int(r[0][len(prefixe) :]) for r in lignes if r[0][len(prefixe) :].isdigit()]
    with db.transaction(conn_comptes):
        ligne = conn_comptes.execute(
            f"SELECT {colonne} FROM dossier WHERE code = ?",  # noqa: S608 - COMPTEURS
            (dossier,),
        ).fetchone()
        if ligne is None:
            raise ErreurMetier(f"Dossier « {dossier} » introuvable.", 404)
        numero = max(ligne[0], *presents, 0) + 1
        conn_comptes.execute(
            f"UPDATE dossier SET {colonne} = ? WHERE code = ?",  # noqa: S608 - COMPTEURS
            (numero, dossier),
        )
    largeur = 3 if table == "jalon" else 2
    return f"{prefixe}{numero:0{largeur}d}"


def _verifier_instantane(date_jalon: str, jour: str) -> None:
    if date_jalon <= jour:
        raise ErreurMetier(
            "L'instantané de chaque projet se prévoit pour une date à venir : choisissez une"
            " date après aujourd'hui, ou décochez l'instantané."
        )


def create(
    conn: sqlite3.Connection,
    conn_comptes: sqlite3.Connection,
    dossier: str,
    table: str,
    valeurs: dict[str, Any],
) -> dict:
    """Crée une période ou un jalon du dossier dans la référence ; journalisé."""
    if table not in COLONNES:
        raise ErreurMetier("Le dossier ne pose que des périodes, des jalons et des pauses.", 403)
    if valeurs.get("pole_id") is not None:
        raise ErreurMetier("Un jalon du dossier est rattaché au projet, pas à un pôle.")
    colonnes = sorted(set(valeurs) & planning.COLONNES[table] - {"pole_id"})
    with db.transaction(conn):
        if table in ("periode", "pause"):
            planning.verifier_dates(valeurs["debut"], valeurs["fin"])
        identifiant = nouvel_id(conn, conn_comptes, dossier, table)
        champs = ["id", "dossier", *colonnes]
        conn.execute(
            f"INSERT INTO {table} ({', '.join(champs)})"  # noqa: S608 - listes blanches
            f" VALUES ({', '.join('?' for _ in champs)})",
            (identifiant, dossier, *(valeurs[c] for c in colonnes)),
        )
        journal.write_journal(conn, table, identifiant, "creation", None, valeurs.get("nom"))
    return planning.lire(conn, table, identifiant, actif=False)


def projets_ayant_pris(
    conn_comptes: sqlite3.Connection, registre: Registre, dossier: str, jalon_id: str
) -> list[str]:
    """Projets du dossier où l'instantané du jalon est pris ; un projet hors ligne compte
    comme l'ayant pris (on ne peut pas le savoir)."""
    from backend.services import reference

    pris: list[str] = []
    for code in reference.projets_du_dossier(conn_comptes, dossier):
        emp = registre.projets.get(code)
        if emp is None:
            pris.append(f"{code} (hors ligne)")
            continue
        lecture = db.connect(emp.base, creer=False)
        try:
            ligne = lecture.execute(
                "SELECT instantane_le FROM jalon WHERE id = ?", (jalon_id,)
            ).fetchone()
        finally:
            lecture.close()
        if ligne is not None and ligne[0] is not None:
            pris.append(code)
    return pris


def verifier_patch(
    conn: sqlite3.Connection,
    conn_comptes: sqlite3.Connection,
    registre: Registre,
    dossier: str,
    table: str,
    identifiant: str,
    modifications: dict[str, Any],
    jour: date | None = None,
) -> None:
    """Contrôles d'une modification dans la référence, avant écriture."""
    if table not in COLONNES:
        raise ErreurMetier("Le dossier ne pose que des périodes, des jalons et des pauses.", 403)
    if modifications.get("pole_id") is not None:
        raise ErreurMetier("Un jalon du dossier est rattaché au projet, pas à un pôle.")
    if table != "jalon" or "date" not in modifications:
        return
    actuel = planning.lire(conn, "jalon", identifiant)
    if modifications["date"] == actuel["date"]:
        return
    if actuel["instantane"]:
        _verifier_instantane(modifications["date"], _jour(jour))
    pris = projets_ayant_pris(conn_comptes, registre, dossier, identifiant)
    if pris:
        raise Conflit(
            f"La date du jalon « {actuel['nom']} » ne change plus : son instantané est déjà pris"
            f" dans {len(pris)} projet(s) ({', '.join(pris)}). Créez un autre jalon."
        )


def demander(conn: sqlite3.Connection, jalon_id: str, jour: date | None = None) -> dict:
    """Coche l'instantané d'un jalon du dossier : chaque projet le prendra à sa date."""
    with db.transaction(conn):
        jalon = planning.lire(conn, "jalon", jalon_id)
        _verifier_instantane(jalon["date"], _jour(jour))
        if not jalon["instantane"]:
            conn.execute("UPDATE jalon SET instantane = 1 WHERE id = ?", (jalon_id,))
            journal.write_journal(conn, "jalon", jalon_id, "instantane", 0, 1)
    return planning.lire(conn, "jalon", jalon_id, actif=False)


def annuler(conn: sqlite3.Connection, jalon_id: str, jour: date | None = None) -> dict:
    """Décoche l'instantané d'un jalon du dossier, tant que sa date n'est pas arrivée."""
    with db.transaction(conn):
        jalon = planning.lire(conn, "jalon", jalon_id)
        if jalon["instantane"] and jalon["date"] <= _jour(jour):
            raise Conflit(
                f"Le jalon « {jalon['nom']} » est arrivé à sa date : les projets ont pris leur"
                " instantané, il ne s'annule plus."
            )
        if jalon["instantane"]:
            conn.execute("UPDATE jalon SET instantane = 0 WHERE id = ?", (jalon_id,))
            journal.write_journal(conn, "jalon", jalon_id, "instantane", 1, 0)
    return planning.lire(conn, "jalon", jalon_id, actif=False)
