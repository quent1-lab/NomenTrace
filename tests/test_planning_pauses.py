"""Pauses du dossier (PLA-05) : tout ce qui suit le premier jour d'une pause glisse de sa longueur.

Exemple validé, pause du 9 au 14 février 2027 : 5-14 → 5-20 ; 11-12 → 17-18 ; 13-14 → 19-20 ;
16-20 → 22-26 ; une tâche finie le 8 ne bouge pas.
"""

import random
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.services import calendrier
from tests.test_comptes import PROJET, connecter
from tests.test_hierarchie import creer_dossier, membre_organisme, ranger
from tests.test_planning_dossier import (  # noqa: F401  (fixtures reprises)
    REF,
    app,
    code_projet,
    gestion,
    scrypt_rapide,
)
from tests.test_reference import lire

API = f"/p/{PROJET}/api/planning"
APERCU = "/api/dossiers/epreuve/planning/pauses/apercu"
DATES = "SELECT id, debut, fin FROM v_tache_feuille ORDER BY id"
SAISIES = "SELECT id, debut, fin FROM tache ORDER BY id"


def _f(jour: int) -> str:
    return f"2027-02-{jour:02d}"


def _poster(client: TestClient, url: str, corps: dict) -> str:
    reponse = client.post(url, json=corps)
    assert reponse.status_code == 201, reponse.text
    return reponse.json()["id"]


def _lot(client: TestClient) -> str:
    pole = _poster(client, f"{API}/poles", {"nom": "Mécanique"})
    return _poster(client, f"{API}/lots", {"nom": "Châssis", "pole_id": pole})


def _tache(client: TestClient, lot: str, debut: str, fin: str, **plus: object) -> str:
    corps = {"nom": f"{debut} {fin}", "lot_id": lot, "debut": debut, "fin": fin, **plus}
    return _poster(client, f"{API}/taches", corps)


def _pause(client: TestClient, debut: str, fin: str) -> str:
    corps = {"nom": "Vacances", "debut": debut, "fin": fin}
    return _poster(client, f"/p/{REF}/api/planning/pauses", corps)


def _dates(app: FastAPI) -> dict[str, tuple[str, str]]:  # noqa: F811
    return {i: (d, f) for i, d, f in lire(app, PROJET, DATES)}


@pytest.fixture
def exemple(gestion: TestClient) -> dict[str, str]:  # noqa: F811
    lot = _lot(gestion)
    bornes = {"avant": (4, 8), "coupee": (5, 14), "a": (11, 12), "b": (13, 14), "suite": (16, 20)}
    return {cle: _tache(gestion, lot, _f(d), _f(f)) for cle, (d, f) in bornes.items()}


def test_tout_ce_qui_suit_la_pause_glisse(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
    exemple: dict[str, str],
) -> None:
    saisies = lire(app, PROJET, SAISIES)
    pause = _pause(gestion, _f(9), _f(14))
    assert _dates(app) == {
        exemple["avant"]: (_f(4), _f(8)),
        exemple["coupee"]: (_f(5), _f(20)),
        exemple["a"]: (_f(17), _f(18)),
        exemple["b"]: (_f(19), _f(20)),
        exemple["suite"]: (_f(22), _f(26)),
    }
    # Durées de travail et dates enregistrées intactes ; pause retirée, tout revient.
    durees = "SELECT duree FROM v_tache_feuille ORDER BY id"
    assert [r[0] for r in lire(app, PROJET, durees)] == [5, 10, 2, 2, 5]
    assert lire(app, PROJET, SAISIES) == saisies
    assert gestion.post(f"/p/{REF}/api/planning/pauses/{pause}/archiver").status_code == 200
    assert lire(app, PROJET, DATES) == saisies


def test_pauses_qui_se_chevauchent_ou_se_suivent(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
    exemple: dict[str, str],
) -> None:
    """9-12 et 11-14 ferment 6 jours, pas 8 ; une seconde pause les 22 et 23 s'ajoute."""
    _pause(gestion, _f(9), _f(12))
    _pause(gestion, _f(11), _f(14))
    assert _dates(app)[exemple["suite"]] == (_f(22), _f(26))
    _pause(gestion, _f(22), _f(23))
    assert _dates(app)[exemple["suite"]] == (_f(24), _f(28))
    assert _dates(app)[exemple["coupee"]] == (_f(5), _f(20))


def test_dates_tapees_apres_la_pause(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    """La date tapée est la date réelle : elle se relit telle quelle."""
    lot = _lot(gestion)
    _pause(gestion, _f(9), _f(14))
    t = _tache(gestion, lot, _f(5), _f(20))
    assert _dates(app)[t] == (_f(5), _f(20))
    assert lire(app, PROJET, SAISIES) == [(t, _f(5), _f(14))]
    # Seule la fin change : le début enregistré ne bouge pas, 12 jours de travail.
    assert gestion.patch(f"{API}/taches/{t}", json={"fin": _f(22)}).json()["fin"] == _f(22)
    assert lire(app, PROJET, SAISIES) == [(t, _f(5), _f(16))]
    # Renvoyer les dates affichées ou changer le nom n'écrit aucune date.
    corps = {"nom": "Usinage", "debut": _f(5), "fin": _f(22), "debut_lu": _f(5), "fin_lue": _f(22)}
    assert gestion.patch(f"{API}/taches/{t}", json=corps).status_code == 200
    assert lire(app, PROJET, SAISIES) == [(t, _f(5), _f(16))]
    lue = gestion.get(f"{API}/taches/{t}").json()
    assert (lue["debut"], lue["fin"], lue["fin_saisie"]) == (_f(5), _f(22), _f(16))


def test_jour_de_pause_refuse_avec_les_jours_possibles(gestion: TestClient) -> None:  # noqa: F811
    lot = _lot(gestion)
    _pause(gestion, _f(9), _f(14))
    corps = {"nom": "x", "lot_id": lot, "debut": _f(11), "fin": _f(20)}
    refus = gestion.post(f"{API}/taches", json=corps)
    assert refus.status_code == 400
    assert "08/02/2027" in refus.json()["erreur"] and "15/02/2027" in refus.json()["erreur"]


def test_fiche_ouverte_avant_le_changement_de_pause(
    gestion: TestClient,  # noqa: F811
    exemple: dict[str, str],
) -> None:
    url = f"{API}/taches/{exemple['coupee']}"
    _pause(gestion, _f(9), _f(14))
    corps = {"fin": _f(21), "debut_lu": _f(5), "fin_lue": _f(14)}
    assert gestion.patch(url, json=corps).status_code == 409
    assert gestion.patch(url, json={**corps, "fin_lue": _f(20)}).json()["fin"] == _f(21)


def test_tache_terminee_garde_ses_dates_puis_rejoint_le_calendrier(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
) -> None:
    lot = _lot(gestion)
    finie = _tache(gestion, lot, _f(5), _f(14), avancement=100)
    _pause(gestion, _f(9), _f(14))
    assert _dates(app)[finie] == (_f(5), _f(14))
    # Une tâche terminée après la pause ne saute pas : 5-20 reste 5-20.
    autre = _tache(gestion, lot, _f(5), _f(20))
    gestion.patch(f"{API}/taches/{autre}", json={"avancement": 100})
    assert _dates(app)[autre] == (_f(5), _f(20))
    # Rouverte, la première reprend un calendrier normal : 5-8 travaillés, fin avant la pause.
    assert gestion.patch(f"{API}/taches/{finie}", json={"avancement": 50}).status_code == 200
    assert _dates(app)[finie] == (_f(5), _f(8))


def test_decaler_les_suivantes_garde_la_duree(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
) -> None:
    """Précédente finie le 7 ; la suivante, 5-8 (4 jours), repart le 8 et saute la pause."""
    lot = _lot(gestion)
    _pause(gestion, _f(9), _f(14))
    a = _tache(gestion, lot, _f(1), _f(7))
    b = _tache(gestion, lot, _f(5), _f(8), precedentes=[a])
    url = f"{API}/taches/{a}/decalage"
    (apercu,) = gestion.get(url, params={"jour": _f(1)}).json()
    assert (apercu["id"], apercu["debut"], apercu["fin"]) == (b, _f(8), _f(17))
    assert gestion.post(url, params={"jour": _f(1)}).status_code == 200
    assert _dates(app)[b] == (_f(8), _f(17))
    assert lire(app, PROJET, "SELECT duree FROM v_tache_feuille WHERE id = ?", (b,))[0][0] == 4


def test_apercu_n_ecrit_rien_et_montre_les_jalons_depasses(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
    exemple: dict[str, str],
) -> None:
    _poster(gestion, f"{API}/jalons", {"nom": "Revue", "date": _f(24)})
    avant = lire(app, PROJET, DATES)
    vue = gestion.post(APERCU, json={"debut": _f(9), "fin": _f(14)}).json()
    projet = {p["projet"]: p for p in vue["projets"]}[PROJET]
    assert [t["id"] for t in projet["taches"]] == [
        exemple[c] for c in ("coupee", "a", "b", "suite")
    ]
    assert (projet["fin_avant"], projet["fin_apres"]) == (_f(20), _f(26))
    assert [(j["nom"], len(j["taches"])) for j in projet["jalons_depasses"]] == [("Revue", 1)]
    assert lire(app, PROJET, DATES) == avant
    assert lire(app, PROJET, "SELECT COUNT(*) FROM pause") == [(0,)]
    pause = _pause(gestion, _f(9), _f(14))
    retrait = gestion.post(APERCU, json={"id": pause, "retirer": True}).json()
    projet = {p["projet"]: p for p in retrait["projets"]}[PROJET]
    assert projet["fin_apres"] == _f(20)


def test_droits_et_verrou(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    membre_organisme(app, "achats@ecole.test", "meca", "achats_stock")
    achats = connecter(app, "achats@ecole.test")
    corps = {"nom": "x", "debut": _f(9), "fin": _f(14)}
    assert achats.post(APERCU, json={"debut": _f(9), "fin": _f(14)}).status_code == 403
    assert achats.post(f"/p/{REF}/api/planning/pauses", json=corps).status_code == 403
    assert gestion.post(f"{API}/pauses", json=corps).status_code == 403
    pause = _pause(gestion, _f(9), _f(14))
    assert gestion.patch(f"{API}/pauses/{pause}", json={"fin": _f(10)}).status_code == 409
    assert gestion.post(f"{API}/pauses/{pause}/archiver").status_code == 409


def test_changer_de_dossier_remplace_les_pauses(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
    exemple: dict[str, str],
) -> None:
    """Les pauses de l'ancien dossier ne s'ajoutent pas à celles du nouveau."""
    _pause(gestion, _f(9), _f(14))
    creer_dossier(app, "meca", {"code": "autre", "nom": "Autre"})
    corps = {"nom": "Pont", "debut": _f(9), "fin": _f(10)}
    _poster(gestion, "/p/ref-autre/api/planning/pauses", corps)
    ranger(app, PROJET, {"dossier": "autre", "nom_equipe": "Alpha"})
    actives = lire(app, PROJET, "SELECT dossier, debut, fin FROM pause WHERE archive = 0")
    assert actives == [("autre", _f(9), _f(10))]
    assert _dates(app)[exemple["suite"]] == (_f(18), _f(22))


def test_vue_et_python_donnent_les_memes_dates(conn_vide: sqlite3.Connection) -> None:
    """200 tâches et 5 pauses au hasard, contre un comptage jour par jour."""
    tirage = random.Random(5)
    origine = date(2026, 9, 1)
    conn_vide.execute("INSERT INTO pole (id, nom) VALUES ('POL-1', 'P')")
    conn_vide.execute("INSERT INTO lot_planning (id, pole_id, nom) VALUES ('LOT-1', 'POL-1', 'L')")
    saisies = {}
    for n in range(200):
        debut = origine + timedelta(days=tirage.randrange(300))
        fin = debut + timedelta(days=tirage.randrange(25))
        saisies[f"T{n}"] = (debut, fin)
        conn_vide.execute(
            "INSERT INTO tache (id, lot_id, nom, debut, fin) VALUES (?, 'LOT-1', 'x', ?, ?)",
            (f"T{n}", str(debut), str(fin)),
        )
    fermes: set[date] = set()
    for n in range(5):
        debut = origine + timedelta(days=tirage.randrange(320))
        jours = tirage.randrange(1, 16)
        fermes |= {debut + timedelta(days=k) for k in range(jours)}
        conn_vide.execute(
            "INSERT INTO pause (id, nom, debut, fin, dossier) VALUES (?, 'x', ?, ?, 'd')",
            (f"P{n}", str(debut), str(debut + timedelta(days=jours - 1))),
        )
    # n-ième jour travaillé depuis l'origine = date enregistrée d'indice n.
    travailles = [j for n in range(500) if (j := origine + timedelta(days=n)) not in fermes]
    pauses = calendrier.Calendrier(conn_vide)
    for ligne in calendrier.feuilles(conn_vide).values():
        debut, fin = saisies[ligne["id"]]
        attendu = tuple(str(travailles[(j - origine).days]) for j in (debut, fin))
        assert (ligne["debut"], ligne["fin"]) == attendu
        assert (pauses.afficher(str(debut)), pauses.afficher(str(fin))) == attendu
        assert tuple(pauses.enregistrer(a) for a in attendu) == (str(debut), str(fin))
