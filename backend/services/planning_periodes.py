"""Remplacement des périodes des projets par celles du dossier (PLA-05).

Avant que le dossier pose un cadre de planning, chaque projet a créé ses périodes. Le
gestionnaire de l'organisme archive celles qui font double emploi, après aperçu : même nom qu'une
période du dossier (espaces et casse ignorés), ou début et fin chacun à un jour au plus de ceux
d'une même période du dossier. Les autres restent, et un projet peut toujours en ajouter.

Seules les périodes acceptées dans l'aperçu sont archivées, et seulement si elles font encore
double emploi au moment d'écrire. Rien n'est supprimé : le projet peut les désarchiver.
"""

import sqlite3
from datetime import date
from typing import Any

from backend import db
from backend.erreurs import ErreurMetier
from backend.services import communes, hierarchie, journal, reference
from backend.services.droits import Utilisateur
from backend.services.projets import Registre

ECART_JOURS = 1
SQL_PERIODES = (
    "SELECT id, nom, debut, fin, dossier FROM periode WHERE archive = 0 ORDER BY debut, id"
)


def _nom(texte: str) -> str:
    return " ".join(texte.split()).casefold()


def _ecart(a: str, b: str) -> int:
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def _raison(periode: dict, posee: dict) -> str | None:
    """Pourquoi la période du projet fait double emploi avec celle du dossier, ou None."""
    if _nom(periode["nom"]) == _nom(posee["nom"]):
        return "nom"
    if (
        _ecart(periode["debut"], posee["debut"]) <= ECART_JOURS
        and _ecart(periode["fin"], posee["fin"]) <= ECART_JOURS
    ):
        return "dates"
    return None


def _trier(periodes: list[dict], posees: list[dict]) -> tuple[list[dict], list[dict]]:
    """Périodes du projet à archiver, avec celle du dossier qui les remplace, et les autres."""
    a_archiver, gardees = [], []
    for periode in periodes:
        trouves = [(p, r) for p in posees if (r := _raison(periode, p))]
        propre = {cle: periode[cle] for cle in ("id", "nom", "debut", "fin")}
        if trouves:
            posee, raison = trouves[0]
            par = {cle: posee[cle] for cle in ("id", "nom", "debut", "fin")}
            a_archiver.append({**propre, "raison": raison, "remplacee_par": par})
        else:
            gardees.append(propre)
    return a_archiver, gardees


def _posees(registre: Registre, dossier: str) -> list[dict]:
    emp = registre.projets.get(reference.code_reference(dossier))
    if emp is None:
        raise ErreurMetier("La référence du dossier est hors ligne : réessayer plus tard.", 503)
    conn = db.connect(emp.base, creer=False)
    try:
        return [p for p in db.fetch_all(conn, SQL_PERIODES) if p["dossier"]]
    finally:
        conn.close()


def _du_projet(conn: sqlite3.Connection, dossier: str) -> list[dict]:
    return [p for p in db.fetch_all(conn, SQL_PERIODES) if p["dossier"] != dossier]


def _exiger(conn: sqlite3.Connection, compte: Utilisateur, code: str) -> None:
    dossier = hierarchie.get_dossier(conn, code)
    hierarchie.exiger_gestion(conn, compte, dossier["organisme"])


def apercu(conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, code: str) -> dict:
    """Par projet, les périodes qui seraient archivées et celles qui restent ; n'écrit rien."""
    _exiger(conn, compte, code)
    posees = _posees(registre, code)
    codes = reference.projets_du_dossier(conn, code)
    noms = communes.noms_des_projets(conn, codes)
    projets, hors_ligne = [], []
    for projet in codes:
        emp = registre.projets.get(projet)
        if emp is None:
            hors_ligne.append(noms[projet])
            continue
        lecture = db.connect(emp.base, creer=False)
        try:
            a_archiver, gardees = _trier(_du_projet(lecture, code), posees)
        finally:
            lecture.close()
        projets.append(
            {"projet": projet, "nom": noms[projet], "a_archiver": a_archiver, "gardees": gardees}
        )
    return {"posees": posees, "projets": projets, "hors_ligne": hors_ligne}


def appliquer(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    code: str,
    acceptees: list[dict[str, Any]],
) -> dict:
    """Archive les périodes acceptées, projet par projet (une transaction chacun)."""
    _exiger(conn, compte, code)
    posees = _posees(registre, code)
    membres = set(reference.projets_du_dossier(conn, code))
    par_projet: dict[str, set[str]] = {}
    for choix in acceptees:
        if choix["projet"] not in membres:
            raise ErreurMetier(f"Le projet « {choix['projet']} » n'est pas dans ce dossier.")
        par_projet.setdefault(choix["projet"], set()).add(choix["id"])
    archivees, ignorees = [], []
    for projet, ids in sorted(par_projet.items()):
        emp = registre.projets.get(projet)
        if emp is None:
            ignorees += [{"projet": projet, "id": i, "motif": "hors ligne"} for i in sorted(ids)]
            continue
        ecriture = db.connect(emp.base, compte.nom, creer=False)
        try:
            with db.transaction(ecriture):
                doubles = {p["id"] for p in _trier(_du_projet(ecriture, code), posees)[0]}
                for i in sorted(ids & doubles):
                    journal.update_with_journal(
                        ecriture, "periode", i, {"archive": 1}, frozenset({"archive"})
                    )
        finally:
            ecriture.close()
        archivees += [{"projet": projet, "id": i} for i in sorted(ids & doubles)]
        ignorees += [
            {"projet": projet, "id": i, "motif": "modifiée"} for i in sorted(ids - doubles)
        ]
    return {"archivees": archivees, "ignorees": ignorees}
