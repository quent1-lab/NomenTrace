"""Emplacement des composants : où sont rangées les pièces (migration 045, INT-08).

Un composant a un seul emplacement. On le change sans mouvement de stock (« Ranger dans… »,
tracé au journal), ou par une entrée de stock qui en porte un : la dernière saisie fait foi.
Une sortie ne déplace pas le composant : son emplacement dit d'où les pièces sont prises.
"""

import sqlite3
from itertools import groupby

from backend import db
from backend.erreurs import ErreurMetier
from backend.services import composants, journal

CHAMPS = frozenset({"emplacement"})
# Rangements renvoyés au plus par l'onglet Mouvements (les plus récents).
LIMITE_RANGEMENTS = 500


def normalize(emplacement: str | None) -> str | None:
    """Emplacement nettoyé de ses espaces ; vide vaut absent."""
    texte = (emplacement or "").strip()
    return texte or None


def set_emplacement(conn: sqlite3.Connection, composant: str, emplacement: str | None) -> bool:
    """Change l'emplacement d'un composant, journalisé ; renvoie vrai s'il a changé.

    Doit être appelée dans une transaction.
    """
    modifie = journal.update_with_journal(
        conn, "composant", composant, {"emplacement": normalize(emplacement)}, CHAMPS
    )
    return bool(modifie)


def apply_entree(
    conn: sqlite3.Connection, composant: str, emplacement: str | None, si_vide: bool = False
) -> None:
    """Une entrée de stock qui porte un emplacement y range le composant.

    Un emplacement vide ne change rien. Avec `si_vide`, seul un composant encore sans
    emplacement est rangé (emplacement d'une livraison entière, pas d'une ligne).
    """
    texte = normalize(emplacement)
    if texte is None:
        return
    if si_vide:
        actuel = db.fetch_one(conn, "SELECT emplacement FROM composant WHERE id = ?", (composant,))
        if actuel is None or actuel["emplacement"]:
            return
    set_emplacement(conn, composant, texte)


def ranger(conn: sqlite3.Connection, identifiants: list[str], emplacement: str | None) -> dict:
    """Range des composants dans un emplacement (vide : le retire), sans mouvement de stock.

    Tout ou rien : un composant introuvable ou archivé refuse toute la demande.
    """
    uniques = list(dict.fromkeys(identifiants))
    if not uniques:
        raise ErreurMetier("Aucun composant à ranger.")
    with db.transaction(conn):
        for identifiant in uniques:
            composants.get_composant(conn, identifiant)
        modifies = [i for i in uniques if set_emplacement(conn, i, emplacement)]
    return {"emplacement": normalize(emplacement), "modifies": modifies}


def get_emplacement(conn: sqlite3.Connection, composant: str) -> str | None:
    """Emplacement actuel d'un composant (archivé compris)."""
    ligne = db.fetch_one(conn, "SELECT emplacement FROM composant WHERE id = ?", (composant,))
    return ligne["emplacement"] if ligne else None


def list_rangements(conn: sqlite3.Connection, composant: str | None = None) -> list[dict]:
    """Changements d'emplacement lus au journal, regroupés par saisie (même seconde, même
    auteur, même emplacement), les plus récents en premier."""
    lignes = db.fetch_all(
        conn,
        "SELECT horodatage, utilisateur, nouvelle_valeur, cle_cible FROM journal"
        " WHERE table_cible = 'composant' AND champ = 'emplacement'"
        " AND (? IS NULL OR cle_cible = ?) ORDER BY id DESC LIMIT ?",
        (composant, composant, LIMITE_RANGEMENTS),
    )

    def cle(ligne: dict) -> tuple:
        return (ligne["horodatage"], ligne["utilisateur"], ligne["nouvelle_valeur"])

    return [
        {
            "horodatage": horodatage,
            "utilisateur": utilisateur,
            "emplacement": emplacement,
            "composants": sorted(ligne["cle_cible"] for ligne in groupe),
        }
        for (horodatage, utilisateur, emplacement), groupe in groupby(lignes, key=cle)
    ]
