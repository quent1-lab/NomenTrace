"""Tâches et sous-tâches du planning : création, modification, intervenants, enchaînement, pièces.

Une sous-tâche est rangée dans le lot de sa tâche. Les dates et l'avancement d'une tâche qui
a des sous-tâches sont déduits (vue v_tache) : ils ne se saisissent pas. Les listes
(intervenants, tâches précédentes, pièces attendues) se remplacent en entier et le journal
garde l'ancienne et la nouvelle liste.
"""

import sqlite3
from datetime import date
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import journal, planning, planning_lecture

COLONNES_TACHE: frozenset[str] = frozenset(
    {"nom", "debut", "fin", "avancement", "responsable_id", "ordre", "lot_id"}
)
# Ce qu'un contributeur sans la permission planning peut changer sur ses propres tâches.
CHAMPS_DU_RESPONSABLE: frozenset[str] = frozenset({"debut", "fin", "avancement", "intervenants"})
CHAMPS_DEDUITS: frozenset[str] = frozenset({"debut", "fin", "avancement"})


def a_sous_taches(conn: sqlite3.Connection, identifiant: str) -> bool:
    return (
        db.fetch_one(
            conn,
            "SELECT 1 FROM tache WHERE parent_id = ? AND archive = 0 LIMIT 1",
            (identifiant,),
        )
        is not None
    )


def _verifier_membres(conn: sqlite3.Connection, membres: list[str]) -> None:
    for membre in membres:
        planning.lire(conn, "membre", membre)


def _lot_de(conn: sqlite3.Connection, valeurs: dict[str, Any]) -> str:
    """Lot de la nouvelle tâche : celui de sa tâche mère pour une sous-tâche."""
    if valeurs.get("parent_id"):
        parent = planning.lire(conn, "tache", valeurs["parent_id"])
        if parent["parent_id"] is not None:
            raise ErreurMetier("Une sous-tâche ne peut pas avoir de sous-tâche.")
        return str(parent["lot_id"])
    if not valeurs.get("lot_id"):
        raise ErreurMetier("Une tâche appartient à un lot, ou à une tâche mère.")
    planning.lire(conn, "lot_planning", valeurs["lot_id"])
    return str(valeurs["lot_id"])


def create_tache(conn: sqlite3.Connection, valeurs: dict[str, Any]) -> dict:
    """Crée une tâche (ou une sous-tâche si `parent_id`), avec ses listes éventuelles."""
    with db.transaction(conn):
        lot = _lot_de(conn, valeurs)
        planning.verifier_dates(valeurs["debut"], valeurs["fin"])
        if valeurs.get("responsable_id"):
            _verifier_membres(conn, [valeurs["responsable_id"]])
        identifiant = planning.nouvel_id(conn, "tache")
        conn.execute(
            "INSERT INTO tache (id, lot_id, parent_id, nom, debut, fin, avancement,"
            " responsable_id, ordre) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifiant,
                lot,
                valeurs.get("parent_id"),
                valeurs["nom"],
                valeurs["debut"],
                valeurs["fin"],
                valeurs.get("avancement", 0),
                valeurs.get("responsable_id"),
                valeurs.get("ordre", 0),
            ),
        )
        journal.write_journal(conn, "tache", identifiant, "creation", None, valeurs["nom"])
        _appliquer_listes(conn, identifiant, valeurs)
    return get_tache(conn, identifiant)


def patch_tache(conn: sqlite3.Connection, identifiant: str, modifications: dict[str, Any]) -> dict:
    """Modifie une tâche ; dates et avancement refusés sur une tâche qui a des sous-tâches."""
    with db.transaction(conn):
        actuel = planning.lire(conn, "tache", identifiant)
        deduits = CHAMPS_DEDUITS & set(modifications)
        if deduits and a_sous_taches(conn, identifiant):
            raise ErreurMetier(
                "Les dates et l'avancement de cette tâche sont calculés à partir de ses"
                " sous-tâches : modifiez les sous-tâches."
            )
        if "lot_id" in modifications:
            if actuel["parent_id"]:
                raise ErreurMetier("Une sous-tâche reste dans le lot de sa tâche mère.")
            planning.lire(conn, "lot_planning", modifications["lot_id"])
        if modifications.get("responsable_id"):
            _verifier_membres(conn, [modifications["responsable_id"]])
        planning.verifier_dates(
            modifications.get("debut", actuel["debut"]), modifications.get("fin", actuel["fin"])
        )
        simples = {k: v for k, v in modifications.items() if k in COLONNES_TACHE}
        changes = journal.update_with_journal(conn, "tache", identifiant, simples, COLONNES_TACHE)
        if "lot_id" in changes:
            conn.execute(
                "UPDATE tache SET lot_id = ? WHERE parent_id = ?",
                (changes["lot_id"], identifiant),
            )
        listes = _appliquer_listes(conn, identifiant, modifications)
        if changes or listes:
            planning.toucher(conn, "tache", identifiant)
    return get_tache(conn, identifiant)


# --- Listes : intervenants, précédentes, pièces ------------------------------------------------


def _appliquer_listes(conn: sqlite3.Connection, identifiant: str, valeurs: dict[str, Any]) -> bool:
    change = False
    if valeurs.get("intervenants") is not None:
        change |= _set_intervenants(conn, identifiant, valeurs["intervenants"])
    if valeurs.get("precedentes") is not None:
        change |= _set_precedentes(conn, identifiant, valeurs["precedentes"])
    if valeurs.get("pieces") is not None:
        change |= _set_pieces(conn, identifiant, valeurs["pieces"])
    return change


def _remplacer(
    conn: sqlite3.Connection, identifiant: str, champ: str, avant: list[str], apres: list[str]
) -> bool:
    if sorted(avant) == sorted(apres):
        return False
    journal.write_journal(
        conn, "tache", identifiant, champ, ", ".join(sorted(avant)), ", ".join(sorted(apres))
    )
    return True


def _set_intervenants(conn: sqlite3.Connection, identifiant: str, membres: list[str]) -> bool:
    membres = sorted(set(membres))
    _verifier_membres(conn, membres)
    avant = [
        ligne["membre_id"]
        for ligne in db.fetch_all(
            conn, "SELECT membre_id FROM tache_intervenant WHERE tache_id = ?", (identifiant,)
        )
    ]
    if not _remplacer(conn, identifiant, "intervenants", avant, membres):
        return False
    conn.execute("DELETE FROM tache_intervenant WHERE tache_id = ?", (identifiant,))
    conn.executemany(
        "INSERT INTO tache_intervenant (tache_id, membre_id) VALUES (?, ?)",
        [(identifiant, m) for m in membres],
    )
    return True


def _cycle(conn: sqlite3.Connection, identifiant: str, precedentes: list[str]) -> str | None:
    """Une précédente qui, en remontant ses propres précédentes, retombe sur la tâche."""
    for depart in precedentes:
        vues, pile = set(), [depart]
        while pile:
            courant = pile.pop()
            if courant == identifiant:
                return depart
            if courant in vues:
                continue
            vues.add(courant)
            pile.extend(
                ligne["precedente_id"]
                for ligne in db.fetch_all(
                    conn,
                    "SELECT precedente_id FROM tache_dependance WHERE tache_id = ?",
                    (courant,),
                )
            )
    return None


def _set_precedentes(conn: sqlite3.Connection, identifiant: str, precedentes: list[str]) -> bool:
    precedentes = sorted(set(precedentes))
    for precedente in precedentes:
        if precedente == identifiant:
            raise ErreurMetier("Une tâche ne peut pas commencer après elle-même.")
        planning.lire(conn, "tache", precedente)
    boucle = _cycle(conn, identifiant, precedentes)
    if boucle:
        raise ErreurMetier(
            f"« {boucle} » commence déjà après cette tâche : l'enchaînement tournerait en rond."
        )
    avant = [
        ligne["precedente_id"]
        for ligne in db.fetch_all(
            conn, "SELECT precedente_id FROM tache_dependance WHERE tache_id = ?", (identifiant,)
        )
    ]
    if not _remplacer(conn, identifiant, "precedentes", avant, precedentes):
        return False
    conn.execute("DELETE FROM tache_dependance WHERE tache_id = ?", (identifiant,))
    conn.executemany(
        "INSERT INTO tache_dependance (tache_id, precedente_id) VALUES (?, ?)",
        [(identifiant, p) for p in precedentes],
    )
    return True


def _set_pieces(conn: sqlite3.Connection, identifiant: str, pieces: dict[str, list[str]]) -> bool:
    composants = sorted(set(pieces.get("composants") or []))
    ensembles = sorted(set(pieces.get("ensembles") or []))
    for composant in composants:
        if db.fetch_one(conn, "SELECT 1 FROM composant WHERE id = ?", (composant,)) is None:
            raise Introuvable(f"Composant « {composant} » introuvable.")
    for ensemble in ensembles:
        if db.fetch_one(conn, "SELECT 1 FROM ensemble WHERE code = ?", (ensemble,)) is None:
            raise Introuvable(f"Ensemble « {ensemble} » introuvable.")
    lignes = db.fetch_all(
        conn,
        "SELECT composant_id, ensemble_code FROM tache_piece WHERE tache_id = ?",
        (identifiant,),
    )
    avant = [lien["composant_id"] or f"ensemble {lien['ensemble_code']}" for lien in lignes]
    apres = composants + [f"ensemble {e}" for e in ensembles]
    if not _remplacer(conn, identifiant, "pieces", avant, apres):
        return False
    conn.execute("DELETE FROM tache_piece WHERE tache_id = ?", (identifiant,))
    conn.executemany(
        "INSERT INTO tache_piece (tache_id, composant_id) VALUES (?, ?)",
        [(identifiant, c) for c in composants],
    )
    conn.executemany(
        "INSERT INTO tache_piece (tache_id, ensemble_code) VALUES (?, ?)",
        [(identifiant, e) for e in ensembles],
    )
    return True


# --- Lecture et droits fins ------------------------------------------------------------------


def get_tache(conn: sqlite3.Connection, identifiant: str) -> dict:
    """Tâche telle que saisie, avec ses listes."""
    ligne = planning.lire(conn, "tache", identifiant, actif=False)
    ligne["intervenants"] = [
        lien["membre_id"]
        for lien in db.fetch_all(
            conn,
            "SELECT membre_id FROM tache_intervenant WHERE tache_id = ? ORDER BY membre_id",
            (identifiant,),
        )
    ]
    ligne["precedentes"] = [
        lien["precedente_id"]
        for lien in db.fetch_all(
            conn,
            "SELECT precedente_id FROM tache_dependance WHERE tache_id = ? ORDER BY precedente_id",
            (identifiant,),
        )
    ]
    pieces = db.fetch_all(
        conn,
        "SELECT composant_id, ensemble_code FROM tache_piece WHERE tache_id = ?",
        (identifiant,),
    )
    ligne["pieces"] = {
        "composants": sorted(p["composant_id"] for p in pieces if p["composant_id"]),
        "ensembles": sorted(p["ensemble_code"] for p in pieces if p["ensemble_code"]),
    }
    return ligne


def est_concerne(conn: sqlite3.Connection, identifiant: str, membre: str | None) -> bool:
    """Le membre est responsable ou intervenant de cette tâche."""
    if membre is None:
        return False
    ligne = db.fetch_one(
        conn,
        "SELECT 1 FROM tache t WHERE t.id = ? AND (t.responsable_id = ?"
        " OR EXISTS (SELECT 1 FROM tache_intervenant i WHERE i.tache_id = t.id"
        " AND i.membre_id = ?))",
        (identifiant, membre, membre),
    )
    return ligne is not None


def refuser_si_archivee(conn: sqlite3.Connection, identifiant: str) -> None:
    if planning.lire(conn, "tache", identifiant, actif=False)["archive"]:
        raise Conflit(f"Tâche « {identifiant} » est archivée.")


def decaler_suivantes(conn: sqlite3.Connection, identifiant: str, jour: date) -> list[dict]:
    """Applique l'aperçu de `planning_lecture.decalage_suivantes`, tout ou rien."""
    with db.transaction(conn):
        decalages = planning_lecture.decalage_suivantes(conn, identifiant, jour)
        for d in decalages:
            journal.update_with_journal(
                conn, "tache", d["id"], {"debut": d["debut"], "fin": d["fin"]}, COLONNES_TACHE
            )
            planning.toucher(conn, "tache", d["id"])
    return decalages
