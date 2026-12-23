"""Calendrier des pauses du planning (PLA-05) : dates enregistrées, dates affichées.

Une date enregistrée ignore les pauses ; une date affichée est celle du calendrier réel. Tout ce
qui suit le premier jour d'une pause est repoussé de sa longueur : la durée, l'ordre et les
écarts des tâches ne changent pas. La vue `v_tache_feuille` fait la même projection en SQL ; ce
module sert aux écritures, aux tâches archivées et au décalage des suivantes.

Une tâche `hors_pauses` était terminée à l'arrivée d'une pause : ses dates enregistrées sont ses
dates réelles, sans projection, tant qu'elle reste terminée, et `duree_figee` garde ses jours
travaillés, que ces dates ne disent plus si elles traversaient une pause.
"""

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from backend import db
from backend.erreurs import ErreurMetier
from backend.services import journal

SQL_FEUILLES = "SELECT id, debut, fin, avancement, duree FROM v_tache_feuille"


@dataclass(frozen=True)
class Pause:
    """Pauses qui se touchent, réunies ; `seuil` : première date enregistrée repoussée."""

    debut: date
    fin: date
    longueur: int
    seuil: date


def _jour(texte: str) -> date:
    return date.fromisoformat(texte)


def _fr(jour: date) -> str:
    return jour.strftime("%d/%m/%Y")


class Calendrier:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.pauses: list[Pause] = []
        avant = 0
        for ligne in db.fetch_all(conn, "SELECT * FROM v_pause_reunie ORDER BY debut"):
            debut = _jour(ligne["debut"])
            self.pauses.append(
                Pause(debut, _jour(ligne["fin"]), ligne["longueur"], debut - timedelta(days=avant))
            )
            avant += ligne["longueur"]

    def afficher(self, enregistree: str) -> str:
        jour = _jour(enregistree)
        return (
            jour + timedelta(days=sum(p.longueur for p in self.pauses if p.seuil <= jour))
        ).isoformat()

    def _pause_du(self, jour: date) -> Pause | None:
        return next((p for p in self.pauses if p.debut <= jour <= p.fin), None)

    def _sans_pauses(self, jour: date) -> date:
        return jour - timedelta(days=sum(p.longueur for p in self.pauses if p.fin < jour))

    def enregistrer(self, affichee: str) -> str:
        """Date à enregistrer pour une date tapée ; un jour de pause est refusé."""
        jour = _jour(affichee)
        pause = self._pause_du(jour)
        if pause:
            un_jour = timedelta(days=1)
            raise ErreurMetier(
                f"Le {_fr(jour)} tombe pendant une pause du dossier (du {_fr(pause.debut)} au"
                f" {_fr(pause.fin)}) : choisissez le {_fr(pause.debut - un_jour)} ou le"
                f" {_fr(pause.fin + un_jour)}."
            )
        return self._sans_pauses(jour).isoformat()

    def jours_travailles(self, debut: str, fin: str) -> int:
        """Jours entre deux dates affichées, bornes comprises, pauses exclues ; un au moins."""
        premier, dernier = _jour(debut), _jour(fin)
        en_pause = sum(
            max(0, (min(p.fin, dernier) - max(p.debut, premier)).days + 1) for p in self.pauses
        )
        return max(1, (dernier - premier).days + 1 - en_pause)

    def debut_au_plus_tot(self, affichee: str) -> str:
        """Date enregistrée du premier jour travaillé à partir de cette date affichée."""
        jour = _jour(affichee)
        pause = self._pause_du(jour)
        return pause.seuil.isoformat() if pause else self._sans_pauses(jour).isoformat()

    def fin_au_plus_tard(self, affichee: str) -> str:
        """Date enregistrée du dernier jour travaillé jusqu'à cette date affichée."""
        jour = _jour(affichee)
        pause = self._pause_du(jour)
        if pause:
            return (pause.seuil - timedelta(days=1)).isoformat()
        return self._sans_pauses(jour).isoformat()


def dates_affichees(calendrier: Calendrier, tache: dict[str, Any]) -> tuple[str, str]:
    """Dates affichées d'une ligne de `tache`, archivée ou non."""
    if tache["hors_pauses"]:
        return tache["debut"], tache["fin"]
    return calendrier.afficher(tache["debut"]), calendrier.afficher(tache["fin"])


def feuilles(conn: sqlite3.Connection) -> dict[str, dict]:
    """Dates affichées des tâches sans sous-tâche, par identifiant."""
    return {f["id"]: f for f in db.fetch_all(conn, SQL_FEUILLES)}


def figer_terminees(conn: sqlite3.Connection, avant: dict[str, dict]) -> list[str]:
    """Après un changement de pause, rend leurs dates d'`avant` aux tâches déjà terminées.

    Dans la transaction de l'appelant. Le journal garde la trace du marquage.
    """
    figees = []
    for identifiant, apres in feuilles(conn).items():
        t = avant.get(identifiant)
        if t is None or t["avancement"] < 100:
            continue
        if (t["debut"], t["fin"]) == (apres["debut"], apres["fin"]):
            continue
        conn.execute(
            "UPDATE tache SET debut = ?, fin = ?, hors_pauses = 1, duree_figee = ? WHERE id = ?",
            (t["debut"], t["fin"], round(t["duree"]), identifiant),
        )
        journal.write_journal(conn, "tache", identifiant, "hors_pauses", 0, 1)
        figees.append(identifiant)
    return figees
