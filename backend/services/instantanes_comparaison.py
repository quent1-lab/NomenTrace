"""Comparaison de deux états du projet : un instantané de jalon contre l'état actuel, ou deux
instantanés (PLA-02).

Chaque état est lu dans sa propre base, par ses propres vues : un instantané d'un schéma plus
ancien l'est sur sa copie migrée (`instantanes.ouvrir`), donc avec les règles de calcul
d'aujourd'hui, et ses retards à la date de sa prise. La synthèse reprend les indicateurs de
`v_pilotage` et l'avancement de `v_planning` ; les différences portent sur les composants et
les tâches non archivés, par identifiant, sur une liste fermée de champs. Aucun arrondi ici :
la route arrondit la réponse une seule fois.
"""

import sqlite3
from collections.abc import Callable
from typing import Any

from backend import db
from backend.services import instantanes
from backend.services.projets import EmplacementsProjet

# Indicateurs de la synthèse, dans l'ordre d'affichage : (clé, vue, colonne).
SYNTHESE: tuple[tuple[str, str, str], ...] = (
    ("nb_composants", "v_pilotage", "nb_composants"),
    ("cout_ht", "v_pilotage", "cout_ht"),
    ("montant_engage_ht", "v_pilotage", "montant_engage_ht"),
    ("recu_ht", "v_pilotage", "recu_ht"),
    ("estimation_finale_ht", "v_pilotage", "estimation_finale_ht"),
    ("avancement_appro_pct", "v_pilotage", "avancement_appro_pct"),
    ("avancement_planning_pct", "v_planning", "avancement"),
)
# Champs comparés, dans l'ordre d'affichage. Les montants à 0,01 près, le reste à l'identique.
CHAMPS_COMPOSANT: tuple[str, ...] = (
    "designation",
    "qte_besoin",
    "qte_rechange",
    "pu_ht",
    "fournisseur_nom",
    "mode_appro",
    "statut_appro",
    "avancement",
)
CHAMPS_TACHE: tuple[str, ...] = ("nom", "debut", "fin", "avancement")
MONTANTS: frozenset[str] = frozenset({"pu_ht"})
TOLERANCE_MONTANT: float = 0.01
TOLERANCE_AVANCEMENT: float = 1e-6

REQUETE_COMPOSANTS = (
    "SELECT id, designation, qte_besoin, qte_rechange, pu_ht, fournisseur_nom, mode_appro,"
    " statut_appro, avancement FROM v_composant WHERE archive = 0"
)
REQUETE_TACHES = "SELECT id, nom, debut, fin, avancement FROM v_tache"
REQUETES_VUES: dict[str, str] = {
    "v_pilotage": "SELECT * FROM v_pilotage",
    "v_planning": "SELECT * FROM v_planning",
}


def _etat(emp: EmplacementsProjet, jalon_id: str | None) -> tuple[sqlite3.Connection, dict]:
    """Connexion à la base d'un état et sa description ; l'état actuel si pas de jalon."""
    if jalon_id is None:
        conn = db.connect(emp.base, creer=False)
        return conn, {"jalon_id": None, "jour": db.jour_reference(conn).isoformat()}
    base = instantanes.ouvrir(emp, jalon_id).base
    vivante = db.connect(emp.base, creer=False)
    try:
        jalon = db.fetch_one(
            vivante, "SELECT id, nom, date, instantane_le FROM jalon WHERE id = ?", (jalon_id,)
        )
    finally:
        vivante.close()
    description = {
        "jalon_id": jalon_id,
        "nom": jalon["nom"],
        "date_jalon": jalon["date"],
        "jour": jalon["instantane_le"][:10],
        "instantane_le": jalon["instantane_le"],
    }
    return db.connect(base, creer=False), description


def _ecart(avant: Any, apres: Any) -> Any:
    return None if avant is None or apres is None else apres - avant


def synthese(avant: sqlite3.Connection, apres: sqlite3.Connection) -> list[dict]:
    """Indicateurs des deux états et leur écart (maintenant moins avant)."""
    lignes = {}
    for conn, cote in ((avant, "avant"), (apres, "apres")):
        vues = {vue: db.fetch_one(conn, requete) or {} for vue, requete in REQUETES_VUES.items()}
        lignes[cote] = {cle: vues[vue].get(colonne) for cle, vue, colonne in SYNTHESE}
    return [
        {
            "cle": cle,
            "avant": lignes["avant"][cle],
            "apres": lignes["apres"][cle],
            "ecart": _ecart(lignes["avant"][cle], lignes["apres"][cle]),
        }
        for cle, _, _ in SYNTHESE
    ]


def _egal(champ: str, avant: Any, apres: Any) -> bool:
    if isinstance(avant, int | float) and isinstance(apres, int | float):
        tolerance = TOLERANCE_MONTANT if champ in MONTANTS else TOLERANCE_AVANCEMENT
        return abs(apres - avant) < tolerance
    return avant == apres


def _changements(champs: tuple[str, ...], avant: dict, apres: dict) -> list[dict]:
    return [
        {"champ": champ, "avant": avant[champ], "apres": apres[champ]}
        for champ in champs
        if not _egal(champ, avant[champ], apres[champ])
    ]


def _differences(
    avant: dict[str, dict],
    apres: dict[str, dict],
    champs: tuple[str, ...],
    retire: Callable[[str], dict],
) -> list[dict]:
    """Lignes nouvelles, retirées ou modifiées, triées par identifiant."""
    resultat = []
    for identifiant in sorted(avant.keys() | apres.keys()):
        if identifiant not in avant:
            resultat.append({**apres[identifiant], "nature": "nouveau", "changements": []})
        elif identifiant not in apres:
            resultat.append(
                {**avant[identifiant], "nature": "retire", "changements": []} | retire(identifiant)
            )
        elif changes := _changements(champs, avant[identifiant], apres[identifiant]):
            resultat.append({**apres[identifiant], "nature": "modifie", "changements": changes})
    return resultat


def _lignes(conn: sqlite3.Connection, requete: str) -> dict[str, dict]:
    return {ligne["id"]: ligne for ligne in db.fetch_all(conn, requete)}


def _motif_composant(conn: sqlite3.Connection) -> Callable[[str], dict]:
    """Composant absent de l'état d'après : archivé s'il y figure encore, sinon supprimé."""

    def motif(identifiant: str) -> dict:
        present = conn.execute("SELECT 1 FROM composant WHERE id = ?", (identifiant,)).fetchone()
        return {"motif": "archive" if present else "supprime"}

    return motif


def compare(emp: EmplacementsProjet, avant: str, apres: str | None = None) -> dict:
    """Compare l'instantané `avant` à l'instantané `apres`, ou à l'état actuel."""
    conn_avant, etat_avant = _etat(emp, avant)
    try:
        conn_apres, etat_apres = _etat(emp, apres)
        try:
            return {
                "avant": etat_avant,
                "apres": etat_apres,
                "synthese": synthese(conn_avant, conn_apres),
                "composants": _differences(
                    _lignes(conn_avant, REQUETE_COMPOSANTS),
                    _lignes(conn_apres, REQUETE_COMPOSANTS),
                    CHAMPS_COMPOSANT,
                    _motif_composant(conn_apres),
                ),
                "taches": _differences(
                    _lignes(conn_avant, REQUETE_TACHES),
                    _lignes(conn_apres, REQUETE_TACHES),
                    CHAMPS_TACHE,
                    lambda _identifiant: {},
                ),
            }
        finally:
            conn_apres.close()
    finally:
        conn_avant.close()
