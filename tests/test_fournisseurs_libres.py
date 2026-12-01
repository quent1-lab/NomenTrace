"""Fournisseurs libres dans un organisme (ACH-11b).

Un organisme, deux dossiers, trois projets : essai et beta dans « epreuve », gamma dans
« autre ». Grandeurs suivies : la liste de chaque projet et la base de l'organisme (nom,
statut, archivage, fiche), le refus ou l'acceptation de chaque écriture.
"""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services import authentification
from tests.test_communes import ajouter, ligne
from tests.test_comptes import PROJET, connecter, creer_compte, navigateur
from tests.test_fournisseurs_communs import ORG, composant
from tests.test_hierarchie import creer_dossier, creer_organisme, creer_projet, ranger, serveur
from tests.test_reference import lire

NOUVEAU = "Atelier Inconnu"
FICHE = "SELECT nom, statut, archive, contact FROM fournisseur WHERE nom = ?"
NOMS = "SELECT nom FROM fournisseur WHERE archive = 0 ORDER BY nom"


@pytest.fixture(autouse=True)
def scrypt_rapide(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(authentification, "SCRYPT_N", 2**10)


@pytest.fixture
def code_projet() -> str:
    return PROJET


@pytest.fixture
def app(
    conn_essai: sqlite3.Connection, dossier_data: Path, dossier_echange: Path
) -> Iterator[FastAPI]:
    conn_essai.close()
    application = create_app(
        dossier_data,
        dossier_echange=dossier_echange,
        mode_local=False,
        chemin_comptes=dossier_data / "comptes.db",
        code_projet=PROJET,
    )
    with navigateur(application):
        creer_organisme(application, "meca", "Mécatronique")
        creer_dossier(application, "meca", {"code": "epreuve", "nom": "Épreuve 2027"})
        creer_dossier(application, "meca", {"code": "autre", "nom": "Autre"})
        ranger(application, PROJET, {"dossier": "epreuve", "nom_equipe": "Alpha"})
        client = serveur(application)
        creer_projet(client)
        creer_projet(client, "gamma", "autre")
        application.state.client_gestion = client
        yield application


@pytest.fixture
def gestion(app: FastAPI) -> TestClient:
    return app.state.client_gestion


def liberer(client: TestClient, libre: bool = True) -> object:
    return client.patch("/api/organismes/meca", json={"fournisseurs_libres": libre})


def achats(app: FastAPI, projet: str = PROJET) -> TestClient:
    identifiant = f"achats-{projet}@ecole.test"
    creer_compte(app, identifiant, "contributeur", ("ALI",), ("achats",), projet)
    return connecter(app, identifiant)


def test_chaque_projet_tient_sa_liste(app: FastAPI, gestion: TestClient) -> None:
    reponse = liberer(gestion)
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["fournisseurs_libres"] is True
    essai = achats(app)
    cree = essai.post(f"/p/{PROJET}/api/fournisseurs", json={"nom": NOUVEAU, "contact": "a@x"})
    assert cree.status_code == 201, cree.text
    assert lire(app, PROJET, FICHE, (NOUVEAU,)) == [(NOUVEAU, "A valider", 0, "a@x")]
    assert lire(app, ORG, FICHE, (NOUVEAU,)) == [(NOUVEAU, "A valider", 0, "a@x")]
    for autre in ("beta", "gamma"):
        assert lire(app, autre, FICHE, (NOUVEAU,)) == [], autre
    # Beta saisit le même nom autrement écrit : il reçoit la fiche de la base, sans doublon.
    beta = achats(app, "beta")
    repris = beta.post("/p/beta/api/fournisseurs", json={"nom": "atelier  INCONNU"})
    assert repris.status_code == 201, repris.text
    assert repris.json()["nom"] == NOUVEAU
    assert lire(app, "beta", FICHE, (NOUVEAU,)) == [(NOUVEAU, "A valider", 0, "a@x")]
    assert lire(
        app,
        ORG,
        "SELECT COUNT(*) FROM fournisseur WHERE lower(replace(nom, ' ', '')) = 'atelierinconnu'",
    ) == [(1,)]


def test_fiche_commune_et_statut_a_l_organisme(app: FastAPI, gestion: TestClient) -> None:
    liberer(gestion)
    essai, beta = achats(app), achats(app, "beta")
    essai.post(f"/p/{PROJET}/api/fournisseurs", json={"nom": NOUVEAU})
    beta.post("/p/beta/api/fournisseurs", json={"nom": NOUVEAU})
    modif = beta.patch(f"/p/beta/api/fournisseurs/{NOUVEAU}", json={"contact": "devis@x"})
    assert modif.status_code == 200, modif.text
    for code in (ORG, PROJET, "beta"):
        assert lire(app, code, FICHE, (NOUVEAU,)) == [(NOUVEAU, "A valider", 0, "devis@x")], code
    assert lire(app, "gamma", FICHE, (NOUVEAU,)) == []
    statut = essai.patch(f"/p/{PROJET}/api/fournisseurs/{NOUVEAU}", json={"statut": "Valide"})
    assert statut.status_code == 403, statut.text
    # Validé sur la page de l'organisme : le statut descend dans les projets qui l'ont.
    valide = gestion.patch(f"/p/{ORG}/api/fournisseurs/{NOUVEAU}", json={"statut": "Valide"})
    assert valide.status_code == 200, valide.text
    assert lire(app, "beta", FICHE, (NOUVEAU,)) == [(NOUVEAU, "Valide", 0, "devis@x")]


def test_retrait_local_et_retour_a_impose(app: FastAPI, gestion: TestClient) -> None:
    liberer(gestion)
    retire = gestion.post(f"/p/{PROJET}/api/fournisseurs/Farnell/archiver")
    assert retire.status_code == 200, retire.text
    assert lire(app, PROJET, FICHE, ("Farnell",))[0][2] == 1
    assert lire(app, ORG, FICHE, ("Farnell",))[0][2] == 0
    assert lire(app, "beta", FICHE, ("Farnell",))[0][2] == 0
    # La fiche reste commune : modifiée dans la base, elle change aussi chez essai, qui
    # garde son retrait.
    gestion.patch(f"/p/{ORG}/api/fournisseurs/Farnell", json={"contact": "pro@farnell"})
    assert lire(app, PROJET, FICHE, ("Farnell",))[0][2:] == (1, "pro@farnell")
    refuse = liberer(gestion, False)
    assert refuse.status_code == 409, refuse.text
    assert PROJET in refuse.json()["erreur"]
    assert lire(app, PROJET, FICHE, ("Farnell",))[0][2] == 1


def test_retour_a_impose_sans_ecart(app: FastAPI, gestion: TestClient) -> None:
    liberer(gestion)
    retour = liberer(gestion, False)
    assert retour.status_code == 200, retour.text
    assert all("erreur" not in r for r in retour.json()["propagation"].values())
    refuse = gestion.post(f"/p/{PROJET}/api/fournisseurs/Farnell/archiver")
    assert refuse.status_code in (403, 409), refuse.text


def test_commune_remet_le_fournisseur_dans_la_liste(app: FastAPI, gestion: TestClient) -> None:
    liberer(gestion)
    b1 = composant(gestion, "beta", "Farnell")
    a1 = composant(gestion, PROJET, "Farnell")
    assert gestion.post("/p/beta/api/fournisseurs/Farnell/archiver").status_code == 200
    numero = gestion.post(
        "/api/dossiers/epreuve/communes", json={"fournisseur_nom": "Farnell"}
    ).json()["numero"]
    ajouter(gestion, numero, [ligne(PROJET, a1, 1, 10.0), ligne("beta", b1, 2, 5.0)])
    assert lire(app, "beta", FICHE, ("Farnell",))[0][2] == 0


def test_suppression_dans_la_base_refusee_si_un_projet_le_detient(
    app: FastAPI, gestion: TestClient
) -> None:
    liberer(gestion)
    achats(app).post(f"/p/{PROJET}/api/fournisseurs", json={"nom": NOUVEAU})
    reponse = gestion.delete(f"/p/{ORG}/api/nettoyage/entites/fournisseur/{NOUVEAU}")
    assert reponse.status_code == 409, reponse.text
    assert lire(app, ORG, FICHE, (NOUVEAU,)) != []


def test_avertissement_des_fournisseurs_a_valider(app: FastAPI, gestion: TestClient) -> None:
    liberer(gestion)
    achats(app).post(f"/p/{PROJET}/api/fournisseurs", json={"nom": NOUVEAU})
    organisme = gestion.get("/api/organismes/meca").json()
    assert organisme["a_valider"] == 1
    carte = next(o for o in gestion.get("/api/accueil").json()["organismes"])
    assert carte["a_valider"] == 1
    membre = achats(app, "beta")
    assert all(o.get("a_valider") is None for o in membre.get("/api/accueil").json()["organismes"])
