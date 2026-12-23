"""Lecture du planning avec ce qui dépend de la date du jour, reçue en paramètre.

Les vues donnent dates et avancement (sans arrondi) ; ce module ajoute :
- retard : fin prévue passée et avancement < 100 ;
- fin effective : aujourd'hui pour une tâche en retard, sa fin sinon ;
- conflit « commence trop tôt » : début ≤ la plus tardive des fins effectives des tâches
  précédentes (jours de calendrier) ;
- pièces attendues : composants liés (directement, ou affectés à l'ensemble cité et à ses
  sous-ensembles) encore « A commander » ou « Commande », signalées quand le début est à
  7 jours ou moins et que la tâche n'est pas finie ;
- réceptions prévues : commandes passées non reçues, à leur date annoncée (suivi
  du service achats, sinon livraison annoncée), avec les tâches qu'elles servent.
"""

import sqlite3
from datetime import date, timedelta

from backend import db
from backend.services import calendrier, planning_chemin

DELAI_PIECES_JOURS = 7
NON_RECU: tuple[str, ...] = ("A commander", "Commande")


def _jour(texte: str) -> date:
    return date.fromisoformat(texte)


def _taches(conn: sqlite3.Connection) -> dict[str, dict]:
    lignes = db.fetch_all(conn, "SELECT * FROM v_tache ORDER BY ordre, debut, id")
    for ligne in lignes:
        ligne["a_sous_taches"] = bool(ligne["a_sous_taches"])
    return {ligne["id"]: ligne for ligne in lignes}


def _listes(conn: sqlite3.Connection, taches: dict[str, dict]) -> None:
    for ligne in taches.values():
        ligne["intervenants"], ligne["precedentes"] = [], []
        ligne["pieces"] = {"composants": [], "ensembles": []}
    for lien in db.fetch_all(conn, "SELECT * FROM tache_intervenant ORDER BY membre_id"):
        if lien["tache_id"] in taches:
            taches[lien["tache_id"]]["intervenants"].append(lien["membre_id"])
    for lien in db.fetch_all(conn, "SELECT * FROM tache_dependance ORDER BY precedente_id"):
        if lien["tache_id"] in taches and lien["precedente_id"] in taches:
            taches[lien["tache_id"]]["precedentes"].append(lien["precedente_id"])
    for lien in db.fetch_all(conn, "SELECT * FROM tache_piece ORDER BY id"):
        if lien["tache_id"] in taches:
            cle = "composants" if lien["composant_id"] else "ensembles"
            taches[lien["tache_id"]]["pieces"][cle].append(
                lien["composant_id"] or lien["ensemble_code"]
            )


def _composants_lies(conn: sqlite3.Connection) -> dict[str, set[str]]:
    """Composants attendus par chaque tâche : liens directs et ensembles avec leurs branches."""
    lignes = db.fetch_all(
        conn,
        "WITH RECURSIVE branche(racine, code) AS ("
        "  SELECT code, code FROM ensemble"
        "  UNION SELECT b.racine, e.code FROM ensemble e JOIN branche b ON e.parent_code = b.code"
        ")"
        " SELECT p.tache_id, p.composant_id FROM tache_piece p WHERE p.composant_id IS NOT NULL"
        " UNION"
        " SELECT p.tache_id, a.composant_id FROM tache_piece p"
        " JOIN branche b ON b.racine = p.ensemble_code"
        " JOIN affectation a ON a.ensemble_code = b.code",
    )
    lies: dict[str, set[str]] = {}
    for ligne in lignes:
        lies.setdefault(ligne["tache_id"], set()).add(ligne["composant_id"])
    return lies


def _calculer(conn: sqlite3.Connection, taches: dict[str, dict], jour: date) -> None:
    lies = _composants_lies(conn)
    tous = sorted({c for ids in lies.values() for c in ids})
    avancement_composant: dict[str, str] = {}
    if tous:
        marques = ", ".join("?" for _ in tous)
        for ligne in db.fetch_all(
            conn,
            f"SELECT id, designation, avancement FROM v_composant WHERE id IN ({marques})",  # noqa: S608
            tuple(tous),
        ):
            avancement_composant[ligne["id"]] = ligne["avancement"]
    for t in taches.values():
        t["en_retard"] = _jour(t["fin"]) < jour and (t["avancement"] or 0) < 100
        t["fin_effective"] = jour.isoformat() if t["en_retard"] else t["fin"]
    for t in taches.values():
        t["conflit"] = None
        fins = [(taches[p]["fin_effective"], p) for p in t["precedentes"]]
        if fins:
            fin, precedente = max(fins)
            if t["debut"] <= fin:
                t["conflit"] = {
                    "precedente_id": precedente,
                    "fin_precedente": fin,
                    "jours": (_jour(fin) - _jour(t["debut"])).days + 1,
                }
        manquants = sorted(
            c for c in lies.get(t["id"], set()) if avancement_composant.get(c) in NON_RECU
        )
        t["pieces_manquantes"] = manquants
        t["attend_pieces"] = bool(manquants) and (
            (_jour(t["debut"]) - jour).days <= DELAI_PIECES_JOURS and (t["avancement"] or 0) < 100
        )


def _receptions(conn: sqlite3.Connection, taches: dict[str, dict], jour: date) -> list[dict]:
    """Commandes passées, non reçues, à date annoncée, avec les tâches qu'elles servent."""
    commandes = db.fetch_all(
        conn,
        "SELECT c.numero, c.fournisseur_nom,"
        " COALESCE(c.date_reception_annoncee, c.livraison_annoncee) AS date_prevue,"
        " GROUP_CONCAT(DISTINCT l.composant_id) AS composants"
        " FROM commande c JOIN ligne_commande l ON l.commande_numero = c.numero"
        " WHERE c.archive = 0 AND c.type = 'Commande' AND c.statut IN ('Commande', 'Livre partiel')"
        " AND c.date_reception_reelle IS NULL AND l.statut_ligne <> 'Annulee'"
        " AND l.qte_recue < l.qte_commandee"
        " AND COALESCE(c.date_reception_annoncee, c.livraison_annoncee) IS NOT NULL"
        " GROUP BY c.numero ORDER BY date_prevue, c.numero",
    )
    lies = _composants_lies(conn)
    resultat = []
    for c in commandes:
        composants = set((c.pop("composants") or "").split(","))
        servies = sorted(t_id for t_id, ids in lies.items() if t_id in taches and ids & composants)
        debut = min((taches[t]["debut"] for t in servies), default=None)
        if _jour(c["date_prevue"]) < jour:
            etat = "retard"
        elif debut is not None and c["date_prevue"] > debut:
            etat = "apres_debut"
        else:
            etat = "a_temps"
        resultat.append({**c, "taches": servies, "etat": etat})
    return resultat


def get_planning(conn: sqlite3.Connection, jour: date | None = None) -> dict:
    """Tout le planning non archivé, en arbre, avec les calculs datés au `jour` donné."""
    jour = jour or db.jour_reference(conn)
    taches = _taches(conn)
    _listes(conn, taches)
    _calculer(conn, taches, jour)
    chemin = planning_chemin.marquer(taches, calendrier.Calendrier(conn))
    lots = db.fetch_all(conn, "SELECT * FROM v_lot_planning ORDER BY ordre, nom")
    poles = db.fetch_all(conn, "SELECT * FROM v_pole ORDER BY ordre, nom")
    for lot in lots:
        lot["taches"] = [
            t for t in taches.values() if t["lot_id"] == lot["id"] and t["parent_id"] is None
        ]
        for t in lot["taches"]:
            t["sous_taches"] = [s for s in taches.values() if s["parent_id"] == t["id"]]
    for pole in poles:
        pole["lots"] = [lot for lot in lots if lot["pole_id"] == pole["id"]]
    return {
        "date_du_jour": jour.isoformat(),
        "avancement": db.fetch_one(conn, "SELECT * FROM v_planning"),
        "poles": poles,
        "chemin_critique": chemin,
        "periodes": db.fetch_all(conn, "SELECT * FROM periode WHERE archive = 0 ORDER BY debut"),
        "pauses": db.fetch_all(conn, "SELECT * FROM pause WHERE archive = 0 ORDER BY debut"),
        "jalons": db.fetch_all(conn, "SELECT * FROM jalon WHERE archive = 0 ORDER BY date"),
        "membres": db.fetch_all(
            conn, "SELECT id, nom, compte_id FROM membre WHERE archive = 0 ORDER BY nom"
        ),
        "receptions": _receptions(conn, taches, jour),
    }


def decalage_suivantes(conn: sqlite3.Connection, identifiant: str, jour: date) -> list[dict]:
    """Aperçu de « Décaler les suivantes » : nouvelles dates des tâches qui en dépendent,
    en chaîne, pour qu'aucune ne commence avant la fin effective de ses précédentes."""
    taches = _taches(conn)
    _listes(conn, taches)
    _calculer(conn, taches, jour)
    if identifiant not in taches:
        return []
    suivantes: dict[str, list[str]] = {}
    for t in taches.values():
        for p in t["precedentes"]:
            suivantes.setdefault(p, []).append(t["id"])
    pauses = calendrier.Calendrier(conn)
    # En dates enregistrées, sans pause : une tâche décalée garde sa durée de travail.
    fins = {t_id: pauses.fin_au_plus_tard(t["fin_effective"]) for t_id, t in taches.items()}
    debuts = {t_id: pauses.debut_au_plus_tot(t["debut"]) for t_id, t in taches.items()}
    aujourdhui = pauses.fin_au_plus_tard(jour.isoformat())
    decalages: dict[str, dict] = {}
    file = list(suivantes.get(identifiant, []))
    while file:
        t_id = file.pop(0)
        t = taches[t_id]
        if t["a_sous_taches"]:
            continue
        borne = max(fins[p] for p in t["precedentes"])
        if debuts[t_id] <= borne:
            # Jours travaillés : les dates d'une tâche figée comptent aussi ses jours de pause.
            duree = timedelta(days=round(t["duree"]) - 1)
            debut_saisi = (_jour(borne) + timedelta(days=1)).isoformat()
            fin_saisie = (_jour(debut_saisi) + duree).isoformat()
            debut = pauses.afficher(debut_saisi)
            decalages[t_id] = {
                "id": t_id,
                "nom": t["nom"],
                "debut": debut,
                "fin": pauses.afficher(fin_saisie),
                "jours": (_jour(debut) - _jour(t["debut"])).days,
                "debut_saisi": debut_saisi,
                "fin_saisie": fin_saisie,
            }
            # Non terminée, elle ne finit pas avant aujourd'hui, où qu'elle ait été décalée.
            finie = (t["avancement"] or 0) >= 100
            debuts[t_id] = debut_saisi
            fins[t_id] = fin_saisie if finie else max(fin_saisie, aujourdhui)
            file.extend(suivantes.get(t_id, []))
    return list(decalages.values())
