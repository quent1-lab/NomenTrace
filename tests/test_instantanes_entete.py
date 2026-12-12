"""En-tête d'un instantané : nom d'équipe, dossier et logo du jour de la prise (PLA-02).

La page d'un instantané lit sa session sous /p/<code>/j/<jalon>/api/session. Ce que le projet
tient de la base commune (nom d'équipe, dossier, saisie du budget) a été recopié à la prise
dans `instantane_contexte` : l'en-tête doit le montrer, pas l'état actuel de la base commune.
"""

from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services import authentification
from tests.test_comptes import PROJET, navigateur
from tests.test_hierarchie import creer_dossier, creer_organisme, ranger, serveur
from tests.test_logo import _envoyer, _image

PASSE = (date.today() - timedelta(days=30)).isoformat()


@pytest.fixture(autouse=True)
def scrypt_rapide(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(authentification, "SCRYPT_N", 2**10)


@pytest.fixture
def app(conn_essai, dossier_data: Path, dossier_echange: Path) -> Iterator[FastAPI]:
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
        creer_dossier(application, "meca", {"code": "suivante", "nom": "Épreuve 2028"})
        yield application


def test_entete_du_jour_de_la_prise(app: FastAPI) -> None:
    ranger(app, PROJET, {"dossier": "epreuve", "nom_equipe": "Alpha"})
    client: TestClient = serveur(app)
    base = f"/p/{PROJET}"
    jalon = client.post(f"{base}/api/planning/jalons", json={"nom": "Revue", "date": PASSE})
    assert jalon.status_code == 201, jalon.text
    jalon_id = jalon.json()["id"]
    pris = client.post(f"{base}/api/planning/jalons/{jalon_id}/instantane")
    assert pris.status_code == 200, pris.text

    # Après la prise : l'équipe change de nom et de dossier.
    ranger(app, PROJET, {"dossier": "suivante", "nom_equipe": "Bêta"})

    instantane = client.get(f"{base}/j/{jalon_id}/api/session")
    assert instantane.status_code == 200, instantane.text
    assert instantane.json()["nom_equipe"] == "Alpha"
    assert instantane.json()["dossier"] == "epreuve"
    vivant = client.get(f"{base}/api/session").json()
    assert (vivant["nom_equipe"], vivant["dossier"]) == ("Bêta", "suivante")


def test_logo_du_jour_de_la_prise(client_essai: TestClient, code_projet: str) -> None:
    """Le logo est rangé dans la base du projet : l'instantané garde le sien."""
    client = client_essai
    avant = _image(taille=(200, 80))
    assert _envoyer(client, avant).status_code == 200
    jalon = client.post("/api/planning/jalons", json={"nom": "Revue", "date": PASSE}).json()["id"]
    assert client.post(f"/api/planning/jalons/{jalon}/instantane").status_code == 200
    assert _envoyer(client, _image(taille=(120, 120))).status_code == 200
    logo = client.get(f"/p/{code_projet}/j/{jalon}/api/parametres/logo")
    assert logo.status_code == 200, logo.text
    assert logo.content == avant
