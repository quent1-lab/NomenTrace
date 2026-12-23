"""Registre des achats d'un dossier : toutes les commandes de ses projets, en une lecture.

Une commande propre à un projet est une ligne ; une commande commune en est une seule aussi,
avec la part de chaque projet. Les copies d'une commune ne sont jamais listées à part, ni
comptées deux fois : l'engagé du registre vaut la somme des engagés des projets, plus les frais
d'une commune passée qui n'a encore aucune ligne.

Lecture seule : aucune copie en retard n'est rattrapée ici (l'ouverture de la commune le fait).
Un responsable achats du dossier voit toutes les communes, et les commandes propres des seuls
projets où il a un accès ; les autres projets sont cités dans `fermes`. Un projet hors ligne ou
illisible est cité dans `hors_ligne` : les totaux sont alors partiels (`complet` faux).
"""

import logging
import sqlite3
from pathlib import Path
from typing import Any

from backend import db
from backend.erreurs import ErreurMetier
from backend.services import commandes, communes, communes_sync, comptes, hierarchie
from backend.services.droits import Utilisateur
from backend.services.projets import Registre

journal_log = logging.getLogger(__name__)

CHAMPS: tuple[str, ...] = (
    "numero",
    "type",
    "statut",
    "fournisseur_nom",
    "demande_par",
    "date_demande",
    "date_reception_devis",
    "date_commande",
    "livraison_annoncee",
    "date_reception_annoncee",
    "date_reception_reelle",
)
SQL_QUANTITES = """
SELECT commande_numero, SUM(qte_commandee) AS qte_commandee, SUM(qte_recue) AS qte_recue
FROM ligne_commande WHERE statut_ligne <> 'Annulee' GROUP BY commande_numero
"""


def _lire_projet(base: Path) -> list[dict]:
    """Commandes non archivées d'un projet, copies de communes comprises, avec leurs quantités."""
    conn = db.connect(base, creer=False)
    try:
        quantites = {q["commande_numero"]: q for q in db.fetch_all(conn, SQL_QUANTITES)}
        lignes = commandes.list_commandes(conn)
    finally:
        conn.close()
    for ligne in lignes:
        q = quantites.get(ligne["numero"], {})
        ligne["qte_commandee"] = q.get("qte_commandee") or 0
        ligne["qte_recue"] = q.get("qte_recue") or 0
    return lignes


def _montant(engagee: bool, reel: float | None, estime: float | None) -> dict[str, Any]:
    """Montant réel s'il est connu, sinon lignes et frais ; sa nature dit lequel."""
    nature = "Reel" if reel is not None else "Estime" if engagee else "Devis"
    return {"montant_ht": estime or 0.0 if reel is None else reel, "nature_montant": nature}


def _part(projet: str, nom: str, commande: dict) -> dict:
    return {
        "projet": projet,
        "nom": nom,
        "numero_local": commande["numero"],
        "statut": commande["statut"],
        "qte_commandee": commande["qte_commandee"],
        "qte_recue": commande["qte_recue"],
        "en_retard": commande["en_retard"],
        "a_receptionner": commande["a_receptionner"],
        "nb_lignes_a_recevoir": commande["nb_lignes_a_recevoir"],
        **_montant(
            bool(commande["engagee"]), commande["montant_commande_ht"], commande["total_ht"]
        ),
    }


def _ligne(
    en_tete: dict, parts: list[dict], commune: bool, manquants: list[str], montant: dict[str, Any]
) -> dict:
    """Une ligne du registre ; ses alertes et ses quantités sont celles de ses parts."""
    return {
        **{champ: en_tete[champ] for champ in CHAMPS},
        "commune": commune,
        "engagee": communes_sync.est_engagee(en_tete["type"], en_tete["statut"]),
        "en_retard": max((p["en_retard"] for p in parts), default=0),
        "a_receptionner": max((p["a_receptionner"] for p in parts), default=0),
        "nb_lignes_a_recevoir": sum(p["nb_lignes_a_recevoir"] for p in parts),
        "qte_commandee": sum(p["qte_commandee"] for p in parts),
        "qte_recue": sum(p["qte_recue"] for p in parts),
        **montant,
        "projets": parts,
        "manquants": manquants,
    }


def _lignes_communes(
    reference: Path, lues: dict[str, list[dict]], noms: dict[str, str]
) -> list[dict]:
    copies = {
        (projet, c["commune"]): c for projet, liste in lues.items() for c in liste if c["commune"]
    }
    ref = db.connect(reference, creer=False)
    try:
        en_tetes = db.fetch_all(ref, "SELECT * FROM commune WHERE archive = 0")
        participants = {
            c["numero"]: communes_sync.lire_participants(ref, c["numero"]) for c in en_tetes
        }
    finally:
        ref.close()
    lignes = []
    for c in en_tetes:
        presents = participants[c["numero"]]
        parts = [
            _part(p, noms.get(p, p), copies[p, c["numero"]])
            for p in presents
            if (p, c["numero"]) in copies
        ]
        manquants = [noms.get(p, p) for p in presents if p not in lues]
        en_tete = {**c, "statut": communes.statut_affiche(c)}
        engagee = communes_sync.est_engagee(en_tete["type"], en_tete["statut"])
        montant = _montant(engagee, c["montant_commande_ht"], c["estime_ht"])
        lignes.append(_ligne(en_tete, parts, True, manquants, montant))
    return lignes


def _lignes_propres(lues: dict[str, list[dict]], noms: dict[str, str]) -> list[dict]:
    lignes = []
    for projet, liste in lues.items():
        for c in liste:
            if c["commune"]:
                continue
            part = _part(projet, noms[projet], c)
            montant = {cle: part[cle] for cle in ("montant_ht", "nature_montant")}
            lignes.append(_ligne(c, [part], False, [], montant))
    return lignes


def _totaux(lignes: list[dict]) -> dict[str, Any]:
    engagees = [x for x in lignes if x["engagee"]]
    devis = [x for x in lignes if not x["engagee"] and x["statut"] != "Refuse"]
    return {
        "nb": len(lignes),
        "nb_en_retard": sum(1 for x in lignes if x["en_retard"]),
        "nb_a_receptionner": sum(1 for x in lignes if x["a_receptionner"]),
        "engage_ht": sum(x["montant_ht"] for x in engagees),
        "dont_estime_ht": sum(x["montant_ht"] for x in engagees if x["nature_montant"] != "Reel"),
        "devis_ht": sum(x["montant_ht"] for x in devis),
    }


def _alertes(lignes: list[dict]) -> list[dict]:
    """Commandes en retard ou à réceptionner, la livraison la plus ancienne d'abord. Une commune
    n'y est qu'une fois, avec les équipes dont la part est en alerte."""
    alertes = [
        {
            "numero": x["numero"],
            "fournisseur_nom": x["fournisseur_nom"],
            "livraison_annoncee": x["livraison_annoncee"],
            "commune": x["commune"],
            "en_retard": bool(x["en_retard"]),
            "a_receptionner": bool(x["a_receptionner"]),
            "projets": [
                {cle: p[cle] for cle in ("projet", "nom")}
                for p in x["projets"]
                if p["en_retard"] or p["a_receptionner"]
            ],
        }
        for x in lignes
        if x["en_retard"] or x["a_receptionner"]
    ]
    return sorted(alertes, key=lambda a: (a["livraison_annoncee"] or "9999", a["numero"]))


def _a_acces(conn: sqlite3.Connection, compte: Utilisateur, projet: str) -> bool:
    if compte.admin_serveur:
        return True
    return comptes.get_utilisateur(conn, compte.id or 0, projet).role is not None


def resume(
    conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, code: str
) -> dict | None:
    """Totaux et commandes en alerte pour la carte d'un dossier ; None si sa référence est
    hors ligne."""
    try:
        lu = get_registre(conn, registre, compte, code)
    except (ErreurMetier, sqlite3.Error) as erreur:
        journal_log.error("Achats du dossier « %s » illisibles : %s", code, erreur)
        return None
    return {**lu["totaux"], "complet": lu["complet"], "alertes": _alertes(lu["commandes"])}


def get_registre(
    conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, code: str
) -> dict:
    """Commandes propres et communes du dossier, les plus récentes d'abord, et leurs totaux."""
    dossier = hierarchie.get_dossier(conn, code)
    hierarchie.exiger_vue_dossier(conn, compte, dossier)
    emp = communes.emplacements(conn, registre, dossier)
    noms = communes.noms_des_projets(conn, sorted({*emp.projets, *emp.hors_ligne}))
    hors_ligne = set(emp.hors_ligne)
    lues: dict[str, list[dict]] = {}
    for projet, base in emp.projets.items():
        try:
            lues[projet] = _lire_projet(base)
        except sqlite3.Error as erreur:
            journal_log.error("Commandes du projet « %s » illisibles : %s", projet, erreur)
            hors_ligne.add(projet)
    fermes = {p for p in noms if not _a_acces(conn, compte, p)}
    lignes = _lignes_communes(emp.reference, lues, noms) + _lignes_propres(
        {p: liste for p, liste in lues.items() if p not in fermes}, noms
    )
    lignes.sort(
        key=lambda x: (x["date_commande"] or x["date_demande"] or "", x["numero"]), reverse=True
    )
    return {
        "dossier": code,
        "nom": dossier["nom"],
        "acheteur": communes.peut_acheter(conn, compte, dossier),
        "projets": [{"code": p, "nom": noms[p]} for p in sorted(noms, key=noms.__getitem__)],
        "hors_ligne": sorted(noms[p] for p in hors_ligne),
        "fermes": sorted(noms[p] for p in fermes),
        "complet": not hors_ligne and not fermes,
        "totaux": _totaux(lignes),
        "commandes": lignes,
    }
