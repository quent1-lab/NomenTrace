"""Fournisseur proposé depuis un projet rangé : ajouté « à valider » à la liste de l'organisme.

Grandeurs suivies : le statut de la fiche dans l'organisme et dans chaque projet, le
fournisseur cité par le composant importé, et les lignes refusées par l'application.
"""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.services import authentification
from tests.test_comptes import PROJET, connecter, creer_compte, navigateur
from tests.test_fournisseurs_communs import ORG
from tests.test_hierarchie import creer_dossier, creer_organisme, creer_projet, ranger, serveur
from tests.test_import import _decisions_par_defaut, _fichier_libre
from tests.test_reference import lire

NOUVEAU = "Atelier Inconnu"
STATUT = "SELECT statut, archive FROM fournisseur WHERE nom = ?"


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
        ranger(application, PROJET, {"dossier": "epreuve", "nom_equipe": "Alpha"})
        client = serveur(application)
        creer_projet(client)
        ranger(application, "beta", {"dossier": "epreuve"})
        yield application


def _importer(client: TestClient) -> dict:
    """Dépose un composant qui cite un fournisseur absent, applique les choix par défaut."""
    fichier = _fichier_libre(
        [
            {
                "Bloc": "ALI",
                "Fonction": "Alimentation",
                "Désignation": "Bornier à ressort",
                "Mode appro": "Achat",
                "Qté besoin": 4,
                "Fournisseur": NOUVEAU,
            }
        ]
    )
    depot = client.post(
        f"/p/{PROJET}/api/imports",
        files=[("fichiers", ("equipe.xlsx", fichier))],
        data={"depose_par": "Test"},
    )
    assert depot.status_code == 201, depot.text
    numero = depot.json()["depot"]
    analyse = client.get(f"/p/{PROJET}/api/imports/{numero}").json()
    decisions = _decisions_par_defaut(analyse)
    # Comme l'écran de revue : une nouvelle entité est cochée d'office.
    for ligne in analyse["lignes"]:
        if ligne["categorie"] == "NOUVELLE_ENTITE":
            decisions[str(ligne["id"])] = {"action": "creer"}
    reponse = client.post(
        f"/p/{PROJET}/api/imports/{numero}/appliquer", json={"decisions": decisions}
    )
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _cite(app: FastAPI) -> list[tuple]:
    return lire(
        app, PROJET, "SELECT fournisseur_nom FROM composant WHERE designation = 'Bornier à ressort'"
    )


@pytest.mark.parametrize("role", ["administrateur", "achats"])
def test_import_propose_le_fournisseur_a_l_organisme(app: FastAPI, role: str) -> None:
    if role == "administrateur":
        creer_compte(app, "equipe@ecole.test", "administrateur")
    else:
        creer_compte(app, "equipe@ecole.test", "contributeur", ("ALI",), ("achats",))
    resultat = _importer(connecter(app, "equipe@ecole.test"))
    assert resultat["refus"] == []
    assert _cite(app) == [(NOUVEAU,)]
    # À valider dans l'organisme, et recopié dans chaque projet du dossier.
    for code in (ORG, PROJET, "beta"):
        assert lire(app, code, STATUT, (NOUVEAU,)) == [("A valider", 0)], code


def test_import_sans_permission_achats_refuse_la_ligne(app: FastAPI) -> None:
    creer_compte(app, "equipe@ecole.test", "contributeur", ("ALI",))
    resultat = _importer(connecter(app, "equipe@ecole.test"))
    assert len(resultat["refus"]) == 2  # le fournisseur, puis le composant qui le cite
    assert _cite(app) == []
    assert lire(app, ORG, STATUT, (NOUVEAU,)) == []


def test_saisie_propose_le_fournisseur(app: FastAPI) -> None:
    creer_compte(app, "achats@ecole.test", "contributeur", ("ALI",), ("achats",))
    achats = connecter(app, "achats@ecole.test")
    reponse = achats.post(
        f"/p/{PROJET}/api/fournisseurs", json={"nom": NOUVEAU, "site_web": "https://x.test"}
    )
    assert reponse.status_code == 201, reponse.text
    assert reponse.json()["statut"] == "A valider"
    assert lire(app, ORG, "SELECT statut, site_web FROM fournisseur WHERE nom = ?", (NOUVEAU,)) == [
        ("A valider", "https://x.test")
    ]
    assert lire(app, "beta", STATUT, (NOUVEAU,)) == [("A valider", 0)]
    # Un homonyme de la liste n'est pas proposé une seconde fois.
    double = achats.post(f"/p/{PROJET}/api/fournisseurs", json={"nom": "atelier inconnu"})
    assert double.status_code == 409, double.text


def test_saisie_sans_permission_achats_refusee(app: FastAPI) -> None:
    creer_compte(app, "equipe@ecole.test", "contributeur", ("ALI",))
    equipe = connecter(app, "equipe@ecole.test")
    reponse = equipe.post(f"/p/{PROJET}/api/fournisseurs", json={"nom": NOUVEAU})
    assert reponse.status_code == 403, reponse.text
    assert lire(app, ORG, STATUT, (NOUVEAU,)) == []
