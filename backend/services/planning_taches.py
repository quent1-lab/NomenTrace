"""Tâches et sous-tâches du planning : création, modification, intervenants, enchaînement, pièces.

Une sous-tâche est rangée dans le lot de sa tâche. Les dates et l'avancement d'une tâche qui
a des sous-tâches sont déduits (vue v_tache) : ils ne se saisissent pas. Les listes
(intervenants, tâches précédentes, pièces attendues) se remplacent en entier et le journal
garde l'ancienne et la nouvelle liste.

Les dates reçues et rendues sont celles du calendrier réel, pauses comprises ; la conversion vers
les dates enregistrées se fait ici (calendrier.py).
"""

import sqlite3
from datetime import date
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import calendrier, journal, planning, planning_lecture

COLONNES_TACHE: frozenset[str] = frozenset(
    {"nom", "avancement", "responsable_id", "ordre", "lot_id"}
)
# Ce qu'un contributeur sans la permission planning peut changer sur ses propres tâches.
CHAMPS_DU_RESPONSABLE: frozenset[str] = frozenset(
    {"debut", "fin", "debut_lu", "fin_lue", "avancement", "intervenants"}
)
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
        pauses = calendrier.Calendrier(conn)
        identifiant = planning.nouvel_id(conn, "tache")
        conn.execute(
            "INSERT INTO tache (id, lot_id, parent_id, nom, debut, fin, avancement,"
            " responsable_id, ordre) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifiant,
                lot,
                valeurs.get("parent_id"),
                valeurs["nom"],
                pauses.enregistrer(valeurs["debut"]),
                pauses.enregistrer(valeurs["fin"]),
                valeurs.get("avancement", 0),
                valeurs.get("responsable_id"),
                valeurs.get("ordre", 0),
            ),
        )
        journal.write_journal(conn, "tache", identifiant, "creation", None, valeurs["nom"])
        _appliquer_listes(conn, identifiant, valeurs)
    return get_tache(conn, identifiant)


def _dates_a_enregistrer(
    conn: sqlite3.Connection, actuel: dict, modifications: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, tuple[str, str]]]:
    """Colonnes de dates à écrire, et changements affichés à journaliser {champ: (avant, après)}.

    Une date égale à celle affichée n'est pas une modification : la date enregistrée ne bouge pas.
    """
    pauses = calendrier.Calendrier(conn)
    debut, fin = calendrier.dates_affichees(pauses, actuel)
    nouveau_debut = modifications.get("debut") or debut
    nouvelle_fin = modifications.get("fin") or fin
    saisies = {"debut", "fin"} & set(modifications)
    lues = (modifications.get("debut_lu") or debut, modifications.get("fin_lue") or fin)
    if saisies and lues != (debut, fin):
        raise Conflit(
            "Les dates de cette tâche ont changé depuis l'ouverture de sa fiche : elle va"
            f" maintenant du {debut} au {fin}. Rechargez la page avant de la modifier."
        )
    planning.verifier_dates(nouveau_debut, nouvelle_fin)
    changes = {
        champ: (avant, apres)
        for champ, avant, apres in (("debut", debut, nouveau_debut), ("fin", fin, nouvelle_fin))
        if avant != apres
    }
    avancement = modifications.get("avancement")
    terminee = (actuel["avancement"] if avancement is None else avancement) >= 100
    if actuel["hors_pauses"] and not terminee:
        # Rouverte : elle rejoint le calendrier commun, au jour travaillé le plus proche ; une date
        # tapée un jour de pause est refusée, comme ailleurs. Le journal dit les dates retenues.
        placer_debut = pauses.enregistrer if "debut" in changes else pauses.debut_au_plus_tot
        placer_fin = pauses.enregistrer if "fin" in changes else pauses.fin_au_plus_tard
        enregistre = placer_debut(nouveau_debut)
        dates = {
            "debut": enregistre,
            "fin": max(enregistre, placer_fin(nouvelle_fin)),
            "hors_pauses": 0,
        }
        retenues = {c: pauses.afficher(dates[c]) for c in ("debut", "fin")}
        lues = {"debut": debut, "fin": fin}
        return dates, {c: (lues[c], r) for c, r in retenues.items() if r != lues[c]}
    if actuel["hors_pauses"]:
        dates = {champ: apres for champ, (_, apres) in changes.items()}
        for tapee in dates.values():
            pauses.enregistrer(tapee)  # Refuse un jour de pause ; la date, elle, reste réelle.
        if dates:
            dates["duree_figee"] = pauses.jours_travailles(nouveau_debut, nouvelle_fin)
        return dates, changes
    return {champ: pauses.enregistrer(apres) for champ, (_, apres) in changes.items()}, changes


def _ecrire_dates(
    conn: sqlite3.Connection,
    identifiant: str,
    dates: dict[str, Any],
    changes: dict[str, tuple[str, str]],
) -> None:
    # En une instruction : la contrainte « fin ≥ début » ne voit pas d'état intermédiaire.
    conn.execute(
        "UPDATE tache SET debut = COALESCE(?, debut), fin = COALESCE(?, fin),"
        " hors_pauses = COALESCE(?, hors_pauses), duree_figee = COALESCE(?, duree_figee)"
        " WHERE id = ?",
        (*(dates.get(c) for c in ("debut", "fin", "hors_pauses", "duree_figee")), identifiant),
    )
    for champ, (avant, apres) in changes.items():
        journal.write_journal(conn, "tache", identifiant, champ, avant, apres)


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
        dates, dates_changees = _dates_a_enregistrer(conn, actuel, modifications)
        simples = {k: v for k, v in modifications.items() if k in COLONNES_TACHE}
        changes = journal.update_with_journal(conn, "tache", identifiant, simples, COLONNES_TACHE)
        if dates:
            _ecrire_dates(conn, identifiant, dates, dates_changees)
        if "lot_id" in changes:
            conn.execute(
                "UPDATE tache SET lot_id = ? WHERE parent_id = ?",
                (changes["lot_id"], identifiant),
            )
        listes = _appliquer_listes(conn, identifiant, modifications)
        if changes or listes or dates:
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
    """Tâche avec ses listes ; `debut` et `fin` sont les dates affichées, `debut_saisi` et
    `fin_saisie` celles d'avant les pauses."""
    ligne = planning.lire(conn, "tache", identifiant, actif=False)
    ligne["debut_saisi"], ligne["fin_saisie"] = ligne["debut"], ligne["fin"]
    affichees = calendrier.dates_affichees(calendrier.Calendrier(conn), ligne)
    ligne["debut"], ligne["fin"] = affichees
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


def decaler_suivantes(conn: sqlite3.Connection, identifiant: str, jour: date) -> list[dict]:
    """Applique l'aperçu de `planning_lecture.decalage_suivantes`, tout ou rien."""
    with db.transaction(conn):
        decalages = planning_lecture.decalage_suivantes(conn, identifiant, jour)
        avant = calendrier.feuilles(conn)
        for d in decalages:
            dates = {"debut": d.pop("debut_saisi"), "fin": d.pop("fin_saisie"), "hors_pauses": 0}
            changes = {c: (avant[d["id"]][c], d[c]) for c in ("debut", "fin")}
            _ecrire_dates(conn, d["id"], dates, changes)
            planning.toucher(conn, "tache", d["id"])
    return decalages
