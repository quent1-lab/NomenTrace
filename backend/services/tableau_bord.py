"""Tableau de bord du projet : un état (démarrage, chiffrage, achats, montage) et les panneaux
qui le lisent, en un seul appel. Aucun calcul de montant ici : les vues font foi (DON-04)."""

import sqlite3
from datetime import date, timedelta

from backend import db
from backend.services import pilotage, planning_lecture, tableau_bord_a_traiter

NB_ECHEANCES = 12
NB_PLUS_GROS = 5


def get_phase(p: dict) -> str:
    """Démarrage sans composant, chiffrage sans commande engagée, achats tant qu'un achat
    n'est pas reçu, montage ensuite."""
    if not p.get("nb_composants"):
        return "demarrage"
    if not p.get("nb_commandes_engagees"):
        return "chiffrage"
    return "achats" if p.get("nb_achats_ouverts") else "montage"


def _achats(conn: sqlite3.Connection, jour: date) -> dict:
    """Composants par catégorie exclusive, et commandes en cours."""
    compte = db.fetch_one(
        conn,
        "SELECT COUNT(*) AS total,"
        " COUNT(CASE WHEN avancement = 'Recu' THEN 1 END) AS recus,"
        " COUNT(CASE WHEN avancement = 'Commande' THEN 1 END) AS en_commande,"
        " COUNT(CASE WHEN avancement = 'A commander' THEN 1 END) AS a_commander,"
        " COUNT(CASE WHEN mode_appro = 'Achat' AND qte_a_acheter = 0 THEN 1 END)"
        "   AS pris_au_stock,"
        " COUNT(CASE WHEN mode_appro <> 'Achat' THEN 1 END) AS hors_achat,"
        " COUNT(CASE WHEN mode_appro = 'Achat' AND pu_releve IS NOT NULL THEN 1 END)"
        "   AS chiffres,"
        " COUNT(CASE WHEN mode_appro = 'Achat' AND pu_releve IS NULL"
        "   AND qte_a_acheter > 0 THEN 1 END) AS sans_prix,"
        " COUNT(CASE WHEN qte_affectee > 0 THEN 1 END) AS affectes"
        " FROM v_composant",
    )
    receptions = db.fetch_one(
        conn,
        "SELECT COUNT(DISTINCT c.numero) AS n FROM commande c"
        " JOIN ligne_commande l ON l.commande_numero = c.numero"
        " WHERE c.archive = 0 AND c.type = 'Commande' AND c.statut IN ('Commande', 'Livre partiel')"
        " AND l.statut_ligne <> 'Annulee' AND l.qte_recue < l.qte_commandee"
        " AND COALESCE(c.date_reception_annoncee, c.livraison_annoncee) BETWEEN ? AND ?",
        (jour.isoformat(), (jour + timedelta(days=7)).isoformat()),
    )
    devis = db.fetch_one(
        conn,
        "SELECT COUNT(CASE WHEN statut = 'Devis demande' THEN 1 END) AS devis_demandes,"
        " COUNT(CASE WHEN statut = 'Devis recu' THEN 1 END) AS devis_recus FROM v_commande",
    )
    return {
        **(compte or {}),
        **(devis or {}),
        "receptions_7_jours": receptions["n"] if receptions else 0,
    }


def _devis_attente(conn: sqlite3.Connection) -> list[dict]:
    return db.fetch_all(
        conn,
        "SELECT numero, fournisseur_nom, nb_lignes, date_demande FROM v_commande"
        " WHERE statut = 'Devis demande' ORDER BY date_demande, numero LIMIT 4",
    )


def _depenses(conn: sqlite3.Connection) -> list[dict]:
    """Commandé cumulé par date de commande (sans date : en tête), montant réel s'il est connu."""
    lignes = db.fetch_all(
        conn,
        "SELECT COALESCE(date_commande, date_reception_devis, date_demande) AS date,"
        " TOTAL(COALESCE(montant_commande_ht, total_ht)) AS montant"
        " FROM v_commande WHERE engagee = 1 GROUP BY 1 ORDER BY 1",
    )
    cumul = 0.0
    for ligne in lignes:
        cumul += ligne["montant"]
        ligne["cumul"] = cumul
    return lignes


def _plus_gros(conn: sqlite3.Connection) -> list[dict]:
    return db.fetch_all(
        conn,
        "SELECT id, designation, bloc_code, total_ht FROM v_composant"
        " WHERE total_ht > 0 ORDER BY total_ht DESC LIMIT ?",
        (NB_PLUS_GROS,),
    )


def _montage(conn: sqlite3.Connection) -> list[dict]:
    """Ensembles qui ont des pièces affectées : statut et part des pièces montées."""
    return db.fetch_all(
        conn,
        "SELECT e.code, e.nom, e.statut_montage,"
        " TOTAL(MIN(MAX(ec.qte_montee, 0), ec.qte_affectee)) * 100.0"
        "   / NULLIF(TOTAL(ec.qte_affectee), 0) AS pct_monte"
        " FROM ensemble e JOIN v_ensemble_composant ec ON ec.ensemble_code = e.code"
        " WHERE e.archive = 0"
        " GROUP BY e.code ORDER BY e.ordre, e.code",
    )


def _planning(conn: sqlite3.Connection, jour: date) -> dict:
    """Prochains jalons et réceptions annoncées, tâches en retard ou en attente de pièces."""
    donnees = planning_lecture.get_planning(conn, jour)
    feuilles = [
        s if s else t
        for pole in donnees["poles"]
        for lot in pole["lots"]
        for t in lot["taches"]
        for s in (t["sous_taches"] or [None])
    ]
    echeances = [
        {"type": "jalon", "date": j["date"], "nom": j["nom"], "id": j["id"]}
        for j in donnees["jalons"]
        if j["date"] >= jour.isoformat()
    ] + [
        {
            "type": "reception",
            "date": r["date_prevue"],
            "nom": r["numero"],
            "detail": r["fournisseur_nom"],
        }
        for r in donnees["receptions"]
        if r["date_prevue"] >= jour.isoformat()
    ]
    echeances.sort(key=lambda e: (e["date"], e["type"]))
    return {
        "avancement": (donnees["avancement"] or {}).get("avancement"),
        "echeances": echeances[:NB_ECHEANCES],
        "taches_retard": sum(1 for t in feuilles if t.get("en_retard")),
        "attendent_pieces": sum(1 for t in feuilles if t.get("attend_pieces")),
        "vide": not donnees["poles"] and not donnees["jalons"],
        "nb_membres": len(donnees["membres"]),
    }


def _demarrage(conn: sqlite3.Connection, p: dict) -> dict:
    blocs = db.fetch_all(conn, "SELECT nom FROM bloc WHERE archive = 0 ORDER BY ordre, code")
    return {
        "blocs": [b["nom"] for b in blocs],
        "budget": p.get("budget_ht"),
        "composants": p.get("nb_composants", 0),
        "ensembles": p.get("nb_ensembles", 0),
    }


def get_tableau_bord(conn: sqlite3.Connection, jour: date | None = None) -> dict:
    """Tout ce que lit l'écran d'accueil du projet."""
    jour = jour or db.jour_reference(conn)
    p = pilotage.get_pilotage(conn)
    p["nb_achats_ouverts"] = conn.execute(
        "SELECT COUNT(*) FROM v_composant WHERE avancement IN ('A commander', 'Commande')"
    ).fetchone()[0]
    phase = get_phase(p)
    return {
        "phase": phase,
        "date_du_jour": jour.isoformat(),
        "pilotage": p,
        "blocs": db.fetch_all(conn, "SELECT * FROM v_bloc WHERE archive = 0 ORDER BY ordre, code"),
        "achats": _achats(conn, jour),
        "a_traiter": tableau_bord_a_traiter.get_a_traiter(conn, phase, jour),
        "planning": _planning(conn, jour),
        "depenses": _depenses(conn),
        "plus_gros": _plus_gros(conn) if phase == "chiffrage" else [],
        "devis_attente": _devis_attente(conn) if phase == "chiffrage" else [],
        "montage": _montage(conn) if phase == "montage" else [],
        "demarrage": _demarrage(conn, p) if phase == "demarrage" else None,
    }
