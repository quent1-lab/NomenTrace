"""Droits du planning en mode connecté : permission planning, responsable, lecteur, membres."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_comptes import (  # noqa: F401 - fixtures du mode connecté
    app,
    chemin_comptes,
    code_projet,
    connecter,
    creer_compte,
    scrypt_rapide,
)
from tests.test_instantanes import FUTUR, PASSE, _jalon
from tests.test_planning import _cree, _lot, _planning, _tache


def _structure(admin: TestClient, responsable: str = "ihm") -> tuple[str, str]:
    lot = _lot(admin)
    _planning(admin)  # les membres suivent les comptes du projet
    membres = {m["nom"]: m["id"] for m in _planning(admin)["membres"]}
    a_moi = _tache(admin, lot, "2026-12-01", "2026-12-10", responsable_id=membres[responsable])
    autre = _tache(admin, lot, "2026-12-01", "2026-12-10")
    return a_moi, autre


def test_contributeur_regle_ses_taches_seulement(app: FastAPI) -> None:  # noqa: F811
    creer_compte(app, "admin@ecole.test", "administrateur")
    creer_compte(app, "ihm@ecole.test", "contributeur", blocs=("IHM",))
    admin = connecter(app, "admin@ecole.test")
    a_moi, autre = _structure(admin)
    ihm = connecter(app, "ihm@ecole.test")
    assert ihm.patch(f"/api/planning/taches/{a_moi}", json={"avancement": 40}).status_code == 200
    assert ihm.patch(f"/api/planning/taches/{autre}", json={"avancement": 40}).status_code == 403
    assert ihm.patch(f"/api/planning/taches/{a_moi}", json={"nom": "x"}).status_code == 403
    assert ihm.post("/api/planning/poles", json={"nom": "P"}).status_code == 403
    assert _planning(ihm)["moi"] is not None


def test_permission_planning_ouvre_la_structure(app: FastAPI) -> None:  # noqa: F811
    creer_compte(app, "admin@ecole.test", "administrateur")
    creer_compte(app, "plan@ecole.test", "contributeur", permissions=("planning",))
    admin = connecter(app, "admin@ecole.test")
    _, autre = _structure(admin, "admin")
    plan = connecter(app, "plan@ecole.test")
    assert plan.post("/api/planning/poles", json={"nom": "P"}).status_code == 201
    assert plan.patch(f"/api/planning/taches/{autre}", json={"nom": "y"}).status_code == 200


def test_lecteur_lit_sans_ecrire(app: FastAPI) -> None:  # noqa: F811
    creer_compte(app, "admin@ecole.test", "administrateur")
    creer_compte(app, "lecteur@ecole.test", "lecteur")
    admin = connecter(app, "admin@ecole.test")
    a_moi, _ = _structure(admin, "admin")
    lecteur = connecter(app, "lecteur@ecole.test")
    assert lecteur.get("/api/planning").status_code == 200
    assert lecteur.patch(f"/api/planning/taches/{a_moi}", json={"avancement": 1}).status_code == 403


def test_membres_suivent_les_comptes(app: FastAPI) -> None:  # noqa: F811
    creer_compte(app, "admin@ecole.test", "administrateur")
    admin = connecter(app, "admin@ecole.test")
    _cree(admin, "membres", nom="Encadrant extérieur")
    noms = {m["nom"]: m["compte_id"] for m in _planning(admin)["membres"]}
    assert noms["admin"] is not None
    assert noms["Encadrant extérieur"] is None
    _planning(admin)
    assert len(_planning(admin)["membres"]) == 2


def test_reserve_a_l_administrateur(app: FastAPI) -> None:  # noqa: F811
    creer_compte(app, "admin@ecole.test", "administrateur")
    creer_compte(app, "plan@ecole.test", "contributeur", permissions=("planning",))
    admin = connecter(app, "admin@ecole.test")
    jalon = _jalon(admin, FUTUR)
    plan = connecter(app, "plan@ecole.test")
    assert plan.post(f"/api/planning/jalons/{jalon}/instantane").status_code == 403
    assert admin.post(f"/api/planning/jalons/{jalon}/instantane").status_code == 200
    assert plan.post(f"/api/planning/jalons/{jalon}/instantane/annuler").status_code == 403
    assert plan.post(f"/api/planning/jalons/{jalon}/instantane/refaire").status_code == 403
    # Les champs de l'instantané ne passent pas par la modification ordinaire.
    reponse = plan.patch(f"/api/planning/jalons/{jalon}", json={"instantane": 0})
    assert reponse.status_code == 422


def test_instantane_ne_recopie_pas_les_comptes(app: FastAPI) -> None:  # noqa: F811
    """Lire le planning d'un instantané en mode connecté n'y recopie pas les comptes (PLA-02)."""
    creer_compte(app, "admin@ecole.test", "administrateur")
    admin = connecter(app, "admin@ecole.test")
    _planning(admin)
    jalon = _jalon(admin, PASSE)
    assert admin.post(f"/api/planning/jalons/{jalon}/instantane").status_code == 200
    creer_compte(app, "nouveau@ecole.test", "lecteur")
    code = app.state.code_projet
    reponse = admin.get(f"/p/{code}/j/{jalon}/api/planning")
    assert reponse.status_code == 200, reponse.text
    assert [m["nom"] for m in reponse.json()["membres"]] == ["admin"]
    assert "nouveau" in [m["nom"] for m in _planning(admin)["membres"]]


def test_archiver_un_jalon_pris_reserve_a_l_administrateur(app: FastAPI) -> None:  # noqa: F811
    """Le serveur, pas seulement l'écran, réserve à l'administrateur l'archivage d'un jalon
    dont l'instantané est pris ; un jalon sans instantané reste à la permission planning."""
    creer_compte(app, "admin@ecole.test", "administrateur")
    creer_compte(app, "plan@ecole.test", "contributeur", permissions=("planning",))
    admin = connecter(app, "admin@ecole.test")
    pris = _jalon(admin, PASSE)
    assert admin.post(f"/api/planning/jalons/{pris}/instantane").status_code == 200
    libre = _jalon(admin, FUTUR, nom="Sans instantané")
    plan = connecter(app, "plan@ecole.test")
    assert plan.post(f"/api/planning/jalons/{pris}/archiver").status_code == 403
    assert plan.post(f"/api/planning/jalons/{libre}/archiver").status_code == 200
    assert admin.post(f"/api/planning/jalons/{pris}/archiver").status_code == 200
    assert plan.post(f"/api/planning/jalons/{pris}/desarchiver").status_code == 403
    assert admin.post(f"/api/planning/jalons/{pris}/desarchiver").status_code == 200
