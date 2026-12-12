"""Liste « À traiter » du tableau de bord : seulement ce qui n'est pas à zéro, du plus grave
au moins grave, chaque point avec ses premières lignes et le lien vers la liste filtrée.
Les composants sans ensemble ne sont pas un point à traiter (état normal) : une note."""

import sqlite3
from datetime import date
from urllib.parse import quote

from backend import db

NB_DETAILS = 6
# Libellés écrits au pluriel ; un seul élément prend le singulier (« 1 commande en retard »).
SINGULIERS: dict[str, str] = {
    "commandes en retard": "commande en retard",
    "composants bloquants pas encore reçus": "composant bloquant pas encore reçu",
    "réceptions à valider": "réception à valider",
    "composants avec un écart d'affectation": "composant avec un écart d'affectation",
    "composants sans prix relevé": "composant sans prix relevé",
    "composants à commander": "composant à commander",
    "fournisseurs à valider": "fournisseur à valider",
    "devis reçus à valider": "devis reçu à valider",
    "ensembles montés à valider": "ensemble monté à valider",
}


def _point(
    cle: str, niveau: str, libelle: str, lien: str, details: list[dict], nombre: int
) -> dict:
    return {
        "cle": cle,
        "niveau": niveau,
        "nombre": nombre,
        "libelle": SINGULIERS.get(libelle, libelle) if nombre == 1 else libelle,
        "lien": lien,
        "details": details[:NB_DETAILS],
    }


def _commandes_retard(conn: sqlite3.Connection, jour: date) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT numero, fournisseur_nom, livraison_annoncee FROM v_commande"
        " WHERE en_retard = 1 ORDER BY livraison_annoncee, numero",
    )
    details = [
        {
            "texte": f"{c['numero']} · {c['fournisseur_nom'] or 'sans fournisseur'}",
            "valeur": f"{(jour - date.fromisoformat(c['livraison_annoncee'])).days} j",
            "lien": f"/achats/{c['numero']}",
            "alerte": True,
        }
        for c in lignes
    ]
    if not lignes:
        return None
    return _point(
        "retard", "alerte", "commandes en retard", "/achats?retard=1", details, len(lignes)
    )


def _bloquants(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT id, designation, avancement FROM v_composant"
        " WHERE criticite = 'Bloquant' AND avancement IN ('A commander', 'Commande') ORDER BY id",
    )
    if not lignes:
        return None
    details = [
        {
            "texte": f"{c['id']} · {c['designation']}",
            "valeur": "à commander" if c["avancement"] == "A commander" else "commandé",
            "lien": f"/composants?fiche={c['id']}",
        }
        for c in lignes
    ]
    return _point(
        "bloquants",
        "alerte",
        "composants bloquants pas encore reçus",
        "/composants?criticite=Bloquant",
        details,
        len(lignes),
    )


def _receptions(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT c.numero, c.fournisseur_nom, c.statut,"
        " COALESCE(c.date_reception_reelle, c.date_reception_annoncee) AS date"
        " FROM v_reception_attendue r JOIN commande c ON c.numero = r.numero"
        " WHERE r.a_receptionner = 1 AND c.archive = 0 ORDER BY date, c.numero",
    )
    if not lignes:
        return None
    details = [
        {
            "texte": f"{c['numero']} · {c['fournisseur_nom'] or 'sans fournisseur'}",
            "valeur": "livrée" if c["statut"] == "Livre" else "attendue",
            "date": c["date"],
            "lien": f"/achats/{c['numero']}",
        }
        for c in lignes
    ]
    return _point(
        "receptions",
        "surveiller",
        "réceptions à valider",
        "/achats?recevoir=1",
        details,
        len(lignes),
    )


def _ecarts(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT id, designation, qte_besoin, qte_affectee FROM v_composant"
        " WHERE nb_ensembles > 0 AND ecart_affectation <> 0 ORDER BY id",
    )
    if not lignes:
        return None
    details = [
        {
            "texte": f"{c['id']} · {c['designation']}",
            "valeur": f"besoin {c['qte_besoin']}, affecté {c['qte_affectee']}",
            "lien": f"/composants?fiche={c['id']}",
        }
        for c in lignes
    ]
    return _point(
        "ecarts",
        "surveiller",
        "composants avec un écart d'affectation",
        "/composants?ecart_affectation=1",
        details,
        len(lignes),
    )


def _sans_prix(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT b.code, b.nom, COUNT(*) AS n FROM v_composant v JOIN bloc b ON b.code = v.bloc_code"
        " WHERE v.sans_prix_a_commander = 1 GROUP BY b.code ORDER BY n DESC, b.ordre",
    )
    total = sum(b["n"] for b in lignes)
    if not total:
        return None
    details = [
        {
            "texte": f"Bloc {b['nom']}",
            "valeur": str(b["n"]),
            "lien": f"/composants?a_chiffrer=1&bloc={b['code']}",
        }
        for b in lignes
    ]
    return _point(
        "sans_prix",
        "surveiller",
        "composants sans prix relevé",
        "/composants?a_chiffrer=1",
        details,
        total,
    )


def _a_commander(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT fournisseur_nom, COUNT(*) AS n, TOTAL(reste_a_commander_ht) AS montant"
        " FROM v_composant WHERE avancement = 'A commander'"
        " GROUP BY fournisseur_nom ORDER BY n DESC, fournisseur_nom",
    )
    total = sum(f["n"] for f in lignes)
    if not total:
        return None
    details = [
        {
            "texte": f"{f['n']} chez {f['fournisseur_nom'] or 'fournisseur à choisir'}",
            "montant": f["montant"],
            "lien": "/composants?a_commander=1"
            + (f"&fournisseur={quote(f['fournisseur_nom'])}" if f["fournisseur_nom"] else ""),
        }
        for f in lignes
    ]
    return _point(
        "a_commander",
        "info",
        "composants à commander",
        "/composants?a_commander=1",
        details,
        total,
    )


def _fournisseurs(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn, "SELECT nom FROM fournisseur WHERE archive = 0 AND statut = 'A valider' ORDER BY nom"
    )
    if not lignes:
        return None
    details = [
        {"texte": f["nom"], "lien": f"/fournisseurs/{quote(f['nom'], safe='')}"} for f in lignes
    ]
    return _point(
        "fournisseurs",
        "surveiller",
        "fournisseurs à valider",
        "/parametres?onglet=fournisseurs&statut=a_valider",
        details,
        len(lignes),
    )


def _devis_recus(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT numero, fournisseur_nom, nb_lignes, date_reception_devis FROM v_commande"
        " WHERE statut = 'Devis recu' ORDER BY numero",
    )
    if not lignes:
        return None
    details = [
        {
            "texte": f"{c['fournisseur_nom'] or 'sans fournisseur'} · {c['nb_lignes']} lignes",
            "date": c["date_reception_devis"],
            "lien": f"/achats/{c['numero']}",
        }
        for c in lignes
    ]
    return _point(
        "devis",
        "info",
        "devis reçus à valider",
        "/achats?statut=Devis%20recu",
        details,
        len(lignes),
    )


def _montes(conn: sqlite3.Connection) -> dict | None:
    lignes = db.fetch_all(
        conn,
        "SELECT code, nom FROM ensemble WHERE archive = 0 AND statut_montage = 'Monte'"
        " ORDER BY ordre, code",
    )
    if not lignes:
        return None
    details = [{"texte": e["nom"], "lien": f"/ensembles/{e['code']}/montage"} for e in lignes]
    return _point(
        "montes", "surveiller", "ensembles montés à valider", "/ensembles", details, len(lignes)
    )


# Points lus selon l'état du projet, dans l'ordre d'affichage.
POINTS = {
    "demarrage": (),
    "chiffrage": (_sans_prix, _fournisseurs, _devis_recus, _bloquants, _ecarts),
    "achats": (
        _commandes_retard,
        _bloquants,
        _receptions,
        _ecarts,
        _sans_prix,
        _fournisseurs,
        _a_commander,
    ),
    "montage": (_commandes_retard, _receptions, _montes, _ecarts, _fournisseurs),
}


def get_a_traiter(conn: sqlite3.Connection, phase: str, jour: date) -> dict:
    """Points non nuls de l'état, et le nombre de composants sans ensemble (note)."""
    points = []
    for lire in POINTS[phase]:
        point = lire(conn, jour) if lire is _commandes_retard else lire(conn)
        if point:
            points.append(point)
    non_affectes = conn.execute("SELECT COUNT(*) FROM v_composant WHERE qte_affectee = 0")
    return {"points": points, "non_affectes": non_affectes.fetchone()[0]}
