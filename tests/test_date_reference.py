"""Date de référence : les calculs datés lisent `v_aujourdhui`, pas la date du jour en dur.

Dans la base d'un projet, la date de référence est vide et vaut aujourd'hui. Un instantané
d'un jalon la fixe à sa date de prise : retards et réceptions attendues y sont évalués à
cette date, pas au jour où on le consulte.
"""

import sqlite3
from datetime import date

from backend import db
from backend.services import planning_lecture, tableau_bord


def _fixer(conn: sqlite3.Connection, jour: str | None) -> None:
    conn.execute("UPDATE date_reference SET jour = ? WHERE id = 1", (jour,))


def _commande_annoncee(conn: sqlite3.Connection) -> None:
    """Commande passée, livraison et réception annoncées le 20/06/2026, rien de reçu."""
    conn.execute("INSERT OR IGNORE INTO bloc (code, nom, ordre) VALUES ('TST', 'Test', 1)")
    conn.execute(
        "INSERT INTO composant (id, bloc_code, fonction, designation, mode_appro, qte_besoin)"
        " VALUES ('T-TST-001', 'TST', 'Fonction', 'Composant', 'Achat', 2)"
    )
    conn.execute(
        "INSERT INTO commande (numero, type, statut, livraison_annoncee,"
        " date_reception_annoncee) VALUES ('CMD-001', 'Commande', 'Commande',"
        " '2026-06-20', '2026-06-20')"
    )
    conn.execute(
        "INSERT INTO ligne_commande (commande_numero, composant_id, qte_commandee,"
        " pu_ht_devis, statut_ligne) VALUES ('CMD-001', 'T-TST-001', 2, 10, 'Commandee')"
    )


def _etat(conn: sqlite3.Connection) -> tuple[int, int, int]:
    commande = db.fetch_one(conn, "SELECT en_retard FROM v_commande WHERE numero = 'CMD-001'")
    pilotage = db.fetch_one(conn, "SELECT nb_commandes_retard FROM v_pilotage")
    attendue = db.fetch_one(
        conn, "SELECT a_receptionner FROM v_reception_attendue WHERE numero = 'CMD-001'"
    )
    assert commande is not None and pilotage is not None and attendue is not None
    return commande["en_retard"], pilotage["nb_commandes_retard"], attendue["a_receptionner"]


def test_reference_vide_vaut_aujourd_hui(conn_vide: sqlite3.Connection) -> None:
    jour = conn_vide.execute("SELECT jour FROM v_aujourdhui").fetchone()[0]
    assert jour == date.today().isoformat()
    assert db.jour_reference(conn_vide) == date.today()


def test_retard_et_reception_evalues_a_la_date_de_reference(
    conn_vide: sqlite3.Connection,
) -> None:
    _commande_annoncee(conn_vide)
    _fixer(conn_vide, "2026-06-01")
    assert _etat(conn_vide) == (0, 0, 0)
    _fixer(conn_vide, "2026-07-01")
    assert _etat(conn_vide) == (1, 1, 1)


def test_reference_vide_garde_le_calcul_du_jour(conn_vide: sqlite3.Connection) -> None:
    """Sans date fixée, une livraison annoncée dans le passé est en retard (aujourd'hui)."""
    _commande_annoncee(conn_vide)
    assert _etat(conn_vide) == (1, 1, 1)


def test_tableau_de_bord_et_planning_dates_a_la_reference(
    conn_vide: sqlite3.Connection,
) -> None:
    _fixer(conn_vide, "2026-07-01")
    assert tableau_bord.get_tableau_bord(conn_vide)["date_du_jour"] == "2026-07-01"
    assert planning_lecture.get_planning(conn_vide)["date_du_jour"] == "2026-07-01"


def test_jeu_essai_inchange(conn_essai: sqlite3.Connection) -> None:
    """La date de référence vide ne change aucun chiffre du pilotage sur le jeu d'essai."""
    avant = db.fetch_one(conn_essai, "SELECT * FROM v_pilotage")
    _fixer(conn_essai, date.today().isoformat())
    apres = db.fetch_one(conn_essai, "SELECT * FROM v_pilotage")
    assert avant == apres
