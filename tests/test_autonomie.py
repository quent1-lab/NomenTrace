"""Autonomie réglable des projets d'un dossier (ACH-11), familles du dossier.

Grandeurs suivies : les lignes d'une famille dans chaque projet et dans la référence, le
refus ou l'acceptation d'une écriture locale, et l'état « à jour » des projets.
"""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import db
from backend.main import create_app
from backend.services import authentification, reference
from tests.test_comptes import PROJET, connecter, creer_compte, navigateur
from tests.test_hierarchie import creer_dossier, creer_organisme, creer_projet, ranger, serveur
from tests.test_reference import base as base_projet
from tests.test_reference import lire

REF = "ref-epreuve"
BLOCS = "SELECT code, nom, archive FROM bloc ORDER BY code"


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
        application.state.client_gestion = client
        yield application


@pytest.fixture
def gestion(app: FastAPI) -> TestClient:
    """Administrateur du serveur, qui a la gestion de l'organisme."""
    return app.state.client_gestion


@pytest.fixture
def admin(app: FastAPI) -> TestClient:
    creer_compte(app, "admin@ecole.test", "administrateur")
    return connecter(app, "admin@ecole.test")


def regler(client: TestClient, **libres: bool) -> object:
    return client.patch("/api/dossiers/epreuve", json={"libres": libres})


def a_jour(app: FastAPI) -> dict[str, bool]:
    conn = db.connect(app.state.chemin_comptes)
    try:
        return reference.etat_des_projets(conn, app.state.registre, "epreuve")
    finally:
        conn.close()


def test_bloc_local_dans_un_dossier_aux_blocs_libres(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    # Imposé : le projet ne crée pas de bloc (comportement d'avant).
    refuse = admin.post(f"/p/{PROJET}/api/blocs", json={"code": "LOC", "nom": "Local"})
    assert refuse.status_code in (403, 409), refuse.text
    reponse = regler(gestion, blocs=True)
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["libres"]["blocs"] is True
    cree = admin.post(f"/p/{PROJET}/api/blocs", json={"code": "LOC", "nom": "Local"})
    assert cree.status_code == 201, cree.text
    renomme = admin.patch(f"/p/{PROJET}/api/blocs/ALI", json={"nom": "Alimentation locale"})
    assert renomme.status_code == 200, renomme.text
    # La même clé change dans la référence : le projet libre garde la sienne.
    modif = gestion.patch(f"/p/{REF}/api/blocs/ALI", json={"nom": "Alimentation du dossier"})
    assert modif.status_code == 200, modif.text
    blocs = dict((c, n) for c, n, _ in lire(app, PROJET, BLOCS))
    assert blocs["LOC"] == "Local"
    assert blocs["ALI"] == "Alimentation locale"
    assert dict((c, n) for c, n, _ in lire(app, "beta", BLOCS))["ALI"] != "Alimentation locale"
    assert a_jour(app) == {PROJET: True, "beta": True}
    # Les autres familles restent imposées.
    attribut = admin.post(f"/p/{PROJET}/api/attributs", json={"libelle": "Masse", "type": "nombre"})
    assert attribut.status_code in (403, 409), attribut.text


def test_retour_a_impose_refuse_si_un_projet_differe(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    regler(gestion, blocs=True)
    admin.post(f"/p/{PROJET}/api/blocs", json={"code": "LOC", "nom": "Local"})
    avant = lire(app, PROJET, BLOCS)
    reponse = regler(gestion, blocs=False)
    assert reponse.status_code == 409, reponse.text
    assert PROJET in reponse.json()["erreur"]
    assert lire(app, PROJET, BLOCS) == avant
    assert gestion.get("/api/dossiers/epreuve").json()["libres"]["blocs"] is True


def test_retour_a_impose_accepte_sans_ecart(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    assert regler(gestion, blocs=True).status_code == 200
    reponse = regler(gestion, blocs=False)
    assert reponse.status_code == 200, reponse.text
    assert all("erreur" not in r for r in reponse.json()["propagation"].values())
    refuse = admin.post(f"/p/{PROJET}/api/blocs", json={"code": "LOC", "nom": "Local"})
    assert refuse.status_code in (403, 409), refuse.text


def test_projet_neuf_recoit_les_lignes_d_une_famille_libre(
    app: FastAPI, gestion: TestClient
) -> None:
    regler(gestion, blocs=True, etablissement=True)
    creer_projet(gestion, "gamma")
    assert [c for c, _, _ in lire(app, "gamma", BLOCS)] == [c for c, _, _ in lire(app, REF, BLOCS)]
    drapeaux = "SELECT blocs_libres, listes_libres, etablissement_libres FROM reglages_imposes"
    assert lire(app, "gamma", drapeaux) == [(1, 0, 1)]


def test_base_commune_restauree_ne_reimpose_pas(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    regler(gestion, blocs=True)
    admin.post(f"/p/{PROJET}/api/blocs", json={"code": "LOC", "nom": "Local"})
    avant = lire(app, PROJET, BLOCS)
    # Base commune revenue à un état antérieur : le dossier se croit imposé.
    conn = db.connect(app.state.chemin_comptes)
    try:
        with db.transaction(conn):
            conn.execute("UPDATE dossier SET blocs_libres = 0 WHERE code = 'epreuve'")
        resultats = reference.propager(conn, app.state.registre, "epreuve")
    finally:
        conn.close()
    assert "erreur" in resultats[PROJET]
    assert lire(app, PROJET, BLOCS) == avant


def test_etablissement_libre(app: FastAPI, gestion: TestClient, admin: TestClient) -> None:
    corps = {"adresse_livraison": "Atelier B, porte 3"}
    assert admin.patch(f"/p/{PROJET}/api/parametres", json=corps).status_code in (403, 409)
    regler(gestion, etablissement=True)
    reponse = admin.patch(f"/p/{PROJET}/api/parametres", json=corps)
    assert reponse.status_code == 200, reponse.text
    central = gestion.patch(
        f"/p/{REF}/api/parametres", json={"adresse_livraison": "Magasin central"}
    )
    assert central.status_code == 200, central.text
    adresse = "SELECT valeur FROM parametre WHERE cle = 'adresse_livraison'"
    assert lire(app, PROJET, adresse) == [("Atelier B, porte 3",)]
    # Libre pour tout le dossier : aucun projet ne reçoit la nouvelle adresse.
    assert lire(app, "beta", adresse) == []
    assert lire(app, REF, adresse) == [("Magasin central",)]


def test_import_cree_une_valeur_dans_une_liste_libre(app: FastAPI, gestion: TestClient) -> None:
    from backend.services import import_application

    regler(gestion, listes=True)
    conn = db.connect(base_projet(app, PROJET), creer=False)
    try:
        entite = {"type": "liste", "liste": "criticite", "code": "Haute", "libelle": "Haute"}
        with db.transaction(conn):
            assert import_application._creer_entite(conn, entite, None) is True
    finally:
        conn.close()
    assert lire(app, PROJET, "SELECT code FROM valeur_liste WHERE code = 'Haute'") == [("Haute",)]
