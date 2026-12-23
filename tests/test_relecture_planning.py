"""Pauses, dates et chemin critique : défauts relevés à la relecture de la v1.29."""

import sqlite3
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.services import planning_lecture
from tests.test_comptes import PROJET
from tests.test_hierarchie import creer_dossier, ranger
from tests.test_planning_chemin import _lire as lire_chemin
from tests.test_planning_chemin import _tache as tache_en_base
from tests.test_planning_chemin import conn  # noqa: F401
from tests.test_planning_dossier import (  # noqa: F401  (fixtures reprises)
    REF,
    app,
    code_projet,
    gestion,
    scrypt_rapide,
)
from tests.test_planning_pauses import APERCU, API, _dates, _f, _lot, _pause, _tache
from tests.test_reference import lire


@pytest.mark.parametrize(("debut", "fin"), [(16, 20), (2, 5)])
def test_pause_deplacee_hors_de_ses_anciennes_dates(
    gestion: TestClient,  # noqa: F811
    debut: int,
    fin: int,
) -> None:
    """Début et fin s'écrivent ensemble : pas d'état intermédiaire où la fin précède le début."""
    url = f"/p/{REF}/api/planning/pauses/{_pause(gestion, _f(9), _f(14))}"
    reponse = gestion.patch(url, json={"debut": _f(debut), "fin": _f(fin)})
    assert reponse.status_code == 200, reponse.text
    assert (reponse.json()["debut"], reponse.json()["fin"]) == (_f(debut), _f(fin))


@pytest.mark.parametrize("fin", ["2027-13-01", "2027-02-30"])
def test_date_qui_n_existe_pas_refusee(gestion: TestClient, fin: str) -> None:  # noqa: F811
    corps = {"nom": "Vacances", "debut": _f(9), "fin": fin}
    assert gestion.post(f"/p/{REF}/api/planning/pauses", json=corps).status_code == 422
    assert gestion.post(APERCU, json={"debut": _f(9), "fin": fin}).status_code == 422
    assert gestion.get(f"{API}").status_code == 200


def test_tache_figee_garde_son_poids(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    """Dix jours travaillés en restent dix, que la pause traversée reste ou soit retirée."""
    lot = _lot(gestion)
    pause = _pause(gestion, _f(9), _f(14))
    finie = _tache(gestion, lot, _f(5), _f(20), avancement=100)
    _tache(gestion, lot, _f(22), "2027-03-03")
    duree = "SELECT duree FROM v_tache_feuille ORDER BY id LIMIT 1"
    avancement = "SELECT avancement FROM v_planning"
    assert lire(app, PROJET, duree) == [(10,)]
    assert lire(app, PROJET, avancement) == [(50,)]
    _pause(gestion, _f(2), _f(3))
    assert _dates(app)[finie] == (_f(5), _f(20))
    assert lire(app, PROJET, duree) == [(10,)]
    assert lire(app, PROJET, avancement) == [(50,)]
    assert gestion.post(f"/p/{REF}/api/planning/pauses/{pause}/archiver").status_code == 200
    assert _dates(app)[finie] == (_f(5), _f(20))
    assert lire(app, PROJET, duree) == [(10,)]
    # Dates corrigées à la main : la durée suit les nouvelles dates.
    assert gestion.patch(f"{API}/taches/{finie}", json={"fin": _f(6)}).status_code == 200
    assert lire(app, PROJET, duree) == [(2,)]


def test_pause_d_un_ancien_dossier_ne_se_reactive_pas(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
) -> None:
    ancienne = _pause(gestion, _f(9), _f(14))
    creer_dossier(app, "meca", {"code": "autre", "nom": "Autre"})
    ranger(app, PROJET, {"dossier": "autre", "nom_equipe": "Alpha"})
    url = f"{API}/pauses/{ancienne}"
    assert gestion.post(f"{url}/desarchiver").status_code == 403
    assert gestion.patch(url, json={"fin": _f(20)}).status_code == 403
    assert gestion.get(f"{API}/archives").json()["pauses"] == []
    assert lire(app, PROJET, "SELECT archive, fin FROM pause") == [(1, _f(14))]


def test_pause_retiree_se_remet_depuis_le_dossier(gestion: TestClient) -> None:  # noqa: F811
    url = f"/p/{REF}/api/planning"
    pause = _pause(gestion, _f(9), _f(14))
    assert gestion.post(f"{url}/pauses/{pause}/archiver").status_code == 200
    assert [p["id"] for p in gestion.get(f"{url}/archives").json()["pauses"]] == [pause]
    assert gestion.post(f"{url}/pauses/{pause}/desarchiver").status_code == 200


def test_tache_rouverte_a_une_date_de_pause(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    """La date tapée un jour de pause est refusée ; le journal dit la date vraiment retenue."""
    finie = _tache(gestion, _lot(gestion), _f(5), _f(14), avancement=100)
    _pause(gestion, _f(9), _f(14))
    url = f"{API}/taches/{finie}"
    assert gestion.patch(url, json={"avancement": 50, "fin": _f(12)}).status_code == 400
    assert _dates(app)[finie] == (_f(5), _f(14))
    assert gestion.patch(url, json={"avancement": 50}).json()["fin"] == _f(8)
    journal = "SELECT ancienne_valeur, nouvelle_valeur FROM journal WHERE cle_cible = '{}'"
    fins = lire(app, PROJET, journal.format(finie) + " AND champ = 'fin'")
    assert fins == [(_f(14), _f(8))]


def test_retard_d_une_precedente_dans_la_chaine(conn: sqlite3.Connection) -> None:  # noqa: F811
    """Une précédente en retard retient la suite jusqu'à aujourd'hui, comme le conflit signalé."""
    tache_en_base(conn, "a", 1, 5)
    tache_en_base(conn, "b", 8, 12, ("a",))
    chemin, _ = lire_chemin(conn)
    assert [x["marge"] for x in chemin["liens"]] == [2]
    lecture = planning_lecture.get_planning(conn, date(2027, 2, 9))
    (lien,) = lecture["chemin_critique"]["liens"]
    (b,) = [t for t in lecture["poles"][0]["lots"][0]["taches"] if t["id"] == "b"]
    assert b["conflit"]["jours"] == 2 and lien["marge"] == -2


def test_apercu_malgre_une_base_illisible(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    base = app.state.registre.projets["beta"].base
    for journal in base.parent.glob(f"{base.name}-*"):
        journal.unlink()
    base.write_bytes(b"illisible" * 2000)
    reponse = gestion.post(APERCU, json={"debut": _f(9), "fin": _f(14)})
    assert reponse.status_code == 200, reponse.text
    assert len(reponse.json()["hors_ligne"]) == 1
    assert [p["projet"] for p in reponse.json()["projets"]] == [PROJET]


def test_tache_figee_corrigee_ou_decalee(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    """Une fin tapée un jour de pause est refusée ; décalée, la tâche garde ses dix jours."""
    lot = _lot(gestion)
    _pause(gestion, _f(9), _f(14))
    finie = _tache(gestion, lot, _f(5), _f(20), avancement=100)
    _pause(gestion, _f(2), _f(3))
    url = f"{API}/taches/{finie}"
    assert gestion.patch(url, json={"fin": _f(12)}).status_code == 400
    assert _dates(app)[finie] == (_f(5), _f(20))
    avant = _tache(gestion, lot, _f(4), _f(6))
    assert gestion.patch(url, json={"precedentes": [avant]}).status_code == 200
    assert gestion.post(f"{API}/taches/{avant}/decalage").status_code == 200
    duree = "SELECT duree FROM v_tache_feuille ORDER BY id LIMIT 1"
    assert lire(app, PROJET, duree) == [(10,)]
    assert _dates(app)[finie][0] == _f(7)
