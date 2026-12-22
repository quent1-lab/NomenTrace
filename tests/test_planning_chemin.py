"""Chemin critique : la chaîne liée qui fixe la fin, et les marges en jours travaillés."""

import sqlite3
from datetime import date

import pytest

from backend.services import planning_lecture

JOUR = date(2027, 2, 1)


def _f(jour: int) -> str:
    return f"2027-02-{jour:02d}"


@pytest.fixture
def conn(conn_vide: sqlite3.Connection) -> sqlite3.Connection:
    conn_vide.execute("INSERT INTO pole (id, nom) VALUES ('P', 'P')")
    conn_vide.execute("INSERT INTO lot_planning (id, pole_id, nom) VALUES ('L', 'P', 'L')")
    return conn_vide


def _tache(
    conn: sqlite3.Connection,
    nom: str,
    debut: int,
    fin: int,
    apres: tuple[str, ...] = (),
    avancement: int = 0,
    mere: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO tache (id, lot_id, parent_id, nom, debut, fin, avancement)"
        " VALUES (?, 'L', ?, ?, ?, ?, ?)",
        (nom, mere, nom, _f(debut), _f(fin), avancement),
    )
    conn.executemany(
        "INSERT INTO tache_dependance (tache_id, precedente_id) VALUES (?, ?)",
        [(nom, p) for p in apres],
    )


def _lire(conn: sqlite3.Connection) -> tuple[dict, dict[str, dict]]:
    lecture = planning_lecture.get_planning(conn, JOUR)
    taches = {}
    for t in lecture["poles"][0]["lots"][0]["taches"]:
        taches[t["id"]] = t
        taches |= {s["id"]: s for s in t["sous_taches"]}
    return lecture["chemin_critique"], taches


def _liens(chemin: dict) -> dict[tuple[str, str], int]:
    return {(x["de"], x["vers"]): x["marge"] for x in chemin["liens"]}


def test_chaine_qui_fixe_la_fin(conn: sqlite3.Connection) -> None:
    """Conception 1-5 → usinage 6-12 → montage 15-18 ; commande 1-8 → montage a de la marge."""
    _tache(conn, "conception", 1, 5)
    _tache(conn, "usinage", 6, 12, ("conception",))
    _tache(conn, "commande", 1, 8)
    _tache(conn, "montage", 15, 18, ("usinage", "commande"))
    chemin, taches = _lire(conn)
    assert chemin["taches"] == ["conception", "usinage", "montage"]
    assert _liens(chemin) == {("conception", "usinage"): 0, ("usinage", "montage"): 2}
    assert chemin["fin"] == _f(18)
    assert {i: t["marge_jours"] for i, t in taches.items()} == {
        "conception": 2,
        "usinage": 2,
        "commande": 6,
        "montage": 0,
    }
    assert [i for i, t in taches.items() if t["critique"]] == ["conception", "usinage", "montage"]


def test_une_pause_ne_cree_pas_de_marge(conn: sqlite3.Connection) -> None:
    """Fin le 8, pause 9-14, reprise le 15 : aucun jour libre entre les deux."""
    _tache(conn, "a", 5, 8)
    _tache(conn, "b", 9, 11, ("a",))
    conn.execute(
        "INSERT INTO pause (id, nom, debut, fin, dossier) VALUES ('p', 'x', ?, ?, 'd')",
        (_f(9), _f(14)),
    )
    chemin, taches = _lire(conn)
    assert (taches["b"]["debut"], taches["b"]["fin"]) == (_f(15), _f(17))
    assert _liens(chemin) == {("a", "b"): 0}


def test_precedentes_a_egalite_et_conflit(conn: sqlite3.Connection) -> None:
    _tache(conn, "a", 1, 6)
    _tache(conn, "b", 3, 6)
    _tache(conn, "c", 5, 9, ("a", "b"))
    chemin, _ = _lire(conn)
    assert _liens(chemin) == {("a", "c"): -2, ("b", "c"): -2}


def test_taches_terminees_et_sans_lien(conn: sqlite3.Connection) -> None:
    """Une tâche finie ne retient plus rien ; une isolée qui finit après est signalée."""
    _tache(conn, "finie", 1, 5, avancement=100)
    _tache(conn, "a", 6, 8, ("finie",))
    _tache(conn, "seule", 1, 20)
    chemin, _ = _lire(conn)
    assert (chemin["etat"], chemin["taches"]) == ("sans_lien", [])
    _tache(conn, "b", 9, 10, ("a",))
    chemin, _ = _lire(conn)
    assert chemin["taches"] == ["a", "b"] and chemin["plus_tard"] == ["seule"]


def test_lien_sur_une_tache_mere(conn: sqlite3.Connection) -> None:
    """La sous-tâche qui finit le plus tard porte le chemin ; sa mère est marquée avec elle."""
    _tache(conn, "mere", 1, 2)
    _tache(conn, "s1", 1, 4, mere="mere")
    _tache(conn, "s2", 3, 7, mere="mere")
    _tache(conn, "suite", 8, 9, ("mere",))
    chemin, taches = _lire(conn)
    assert chemin["taches"] == ["s2", "suite"]
    assert taches["mere"]["critique"] is True and taches["s1"]["critique"] is False


def test_liens_en_boucle_par_une_sous_tache(conn: sqlite3.Connection) -> None:
    _tache(conn, "mere", 1, 2)
    _tache(conn, "s1", 1, 4, mere="mere")
    _tache(conn, "x", 5, 6, ("mere",))
    conn.execute("INSERT INTO tache_dependance (tache_id, precedente_id) VALUES ('s1', 'x')")
    chemin, _ = _lire(conn)
    assert (chemin["etat"], chemin["taches"]) == ("boucle", [])
