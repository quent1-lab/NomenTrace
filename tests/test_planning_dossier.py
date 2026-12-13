"""Cadre de planning posé par le dossier (PLA-04) : périodes et jalons communs.

Grandeurs suivies : les lignes `periode` et `jalon` de chaque projet (codes, origine, dates,
case de l'instantané, archivage), le refus d'une écriture du projet sur une ligne du dossier,
et les codes attribués par la référence.
"""

import sqlite3
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import db
from backend.main import create_app
from backend.services import authentification, instantanes, propagation, reference
from tests.test_comptes import PROJET, connecter, creer_compte, navigateur
from tests.test_hierarchie import creer_dossier, creer_organisme, creer_projet, ranger, serveur
from tests.test_reference import base as base_projet
from tests.test_reference import lire

REF = "ref-epreuve"
JALONS = "SELECT id, nom, date, instantane, archive, dossier FROM jalon ORDER BY id"
DEMAIN = (date.today() + timedelta(days=1)).isoformat()
DANS_UN_MOIS = (date.today() + timedelta(days=30)).isoformat()
HIER = (date.today() - timedelta(days=1)).isoformat()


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


def poser_jalon(gestion: TestClient, nom: str, jour: str, instantane: bool = False) -> str:
    cree = gestion.post(f"/p/{REF}/api/planning/jalons", json={"nom": nom, "date": jour})
    assert cree.status_code == 201, cree.text
    identifiant = cree.json()["id"]
    if instantane:
        coche = gestion.post(f"/p/{REF}/api/planning/jalons/{identifiant}/instantane")
        assert coche.status_code == 200, coche.text
    return identifiant


def comptes(app: FastAPI) -> sqlite3.Connection:
    return db.connect(app.state.chemin_comptes)


def propager(app: FastAPI) -> dict:
    conn = comptes(app)
    try:
        return reference.propager(conn, app.state.registre, "epreuve")
    finally:
        conn.close()


def ecrire_reference(app: FastAPI, requete: str, params: tuple = ()) -> None:
    """Écriture directe dans la référence (comme une restauration ou un réglage ancien)."""
    conn = db.connect(base_projet(app, REF), creer=False)
    try:
        with db.transaction(conn):
            conn.execute(requete, params)
    finally:
        conn.close()


def a_jour(app: FastAPI) -> dict[str, bool]:
    conn = comptes(app)
    try:
        return reference.etat_des_projets(conn, app.state.registre, "epreuve")
    finally:
        conn.close()


def test_periode_et_jalon_du_dossier_recopies_dans_chaque_projet(
    app: FastAPI, gestion: TestClient
) -> None:
    periode = gestion.post(
        f"/p/{REF}/api/planning/periodes",
        json={"nom": "Semestre 5", "debut": "2026-09-01", "fin": "2027-01-31"},
    )
    assert periode.status_code == 201, periode.text
    assert periode.json()["id"] == "D-PER-01"
    jalon = poser_jalon(gestion, "Fin du projet", DANS_UN_MOIS, instantane=True)
    assert jalon == "D-JAL-001"
    for code in (PROJET, "beta"):
        assert lire(app, code, JALONS) == [
            ("D-JAL-001", "Fin du projet", DANS_UN_MOIS, 1, 0, "epreuve")
        ]
        assert lire(app, code, "SELECT id, nom, dossier FROM periode") == [
            ("D-PER-01", "Semestre 5", "epreuve")
        ]
    assert a_jour(app) == {PROJET: True, "beta": True}
    # Un projet neuf reçoit le cadre en entrant dans le dossier.
    creer_projet(gestion, "gamma")
    assert [ligne[0] for ligne in lire(app, "gamma", JALONS)] == ["D-JAL-001"]


def test_le_projet_lit_le_cadre_sans_le_modifier(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    jalon = poser_jalon(gestion, "Revue de conception", DANS_UN_MOIS, instantane=True)
    projet = f"/p/{PROJET}/api/planning/jalons"
    refus = [
        admin.patch(f"{projet}/{jalon}", json={"nom": "Autre nom"}),
        admin.post(f"{projet}/{jalon}/archiver"),
        admin.post(f"{projet}/{jalon}/instantane/annuler"),
        admin.post(f"{projet}/{jalon}/instantane"),
    ]
    for reponse in refus:
        assert reponse.status_code == 409, reponse.text
        assert "paramètres communs" in reponse.json()["erreur"]
    # Le déclencheur tient même hors du service.
    conn = db.connect(base_projet(app, PROJET), creer=False)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="posé par le dossier"):
            conn.execute("UPDATE jalon SET date = '2030-01-01' WHERE id = ?", (jalon,))
    finally:
        conn.close()
    # Le projet ajoute les siens, sous ses propres codes.
    propre = admin.post(projet, json={"nom": "Châssis monté", "date": DEMAIN})
    assert propre.status_code == 201, propre.text
    assert propre.json()["id"] == "JAL-001"
    assert propre.json()["dossier"] is None
    lecture = admin.get(f"/p/{PROJET}/api/planning").json()
    origine = {j["id"]: j["du_dossier"] for j in lecture["jalons"]}
    assert origine == {jalon: True, "JAL-001": False}


def test_doublon_de_nom_signale_sans_fusion(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    admin.post(
        f"/p/{PROJET}/api/planning/periodes",
        json={"nom": "semestre 5 ", "debut": "2026-09-02", "fin": "2027-01-31"},
    )
    gestion.post(
        f"/p/{REF}/api/planning/periodes",
        json={"nom": "Semestre 5", "debut": "2026-09-01", "fin": "2027-01-31"},
    )
    periodes = admin.get(f"/p/{PROJET}/api/planning").json()["periodes"]
    doublons = {p["id"]: p["doublon_dossier"] for p in periodes}
    assert doublons == {"PER-01": True, "D-PER-01": False}


def test_modification_et_archivage_du_dossier_propages(app: FastAPI, gestion: TestClient) -> None:
    jalon = poser_jalon(gestion, "Revue", DANS_UN_MOIS)
    modif = gestion.patch(f"/p/{REF}/api/planning/jalons/{jalon}", json={"nom": "Revue finale"})
    assert modif.status_code == 200, modif.text
    assert lire(app, "beta", "SELECT nom FROM jalon WHERE id = ?", (jalon,)) == [("Revue finale",)]
    archive = gestion.post(f"/p/{REF}/api/planning/jalons/{jalon}/archiver")
    assert archive.status_code == 200, archive.text
    assert lire(app, "beta", "SELECT archive FROM jalon WHERE id = ?", (jalon,)) == [(1,)]
    # Archivé par le dossier : il ne se désarchive pas depuis le projet, qui ne le liste pas.
    assert gestion.get("/p/beta/api/planning/archives").json()["jalons"] == []
    # Retirée de la référence (restauration ancienne) : archivée dans le projet, pas supprimée.
    ecrire_reference(app, "DELETE FROM periode")
    gestion.post(
        f"/p/{REF}/api/planning/periodes",
        json={"nom": "S6", "debut": "2027-02-01", "fin": "2027-06-30"},
    )
    ecrire_reference(app, "DELETE FROM jalon")
    propager(app)
    assert lire(app, "beta", "SELECT id, archive FROM jalon") == [(jalon, 1)]


def test_date_figee_une_fois_l_instantane_pris(app: FastAPI, gestion: TestClient) -> None:
    jalon = poser_jalon(gestion, "Mi-parcours", DEMAIN, instantane=True)
    emp = app.state.registre.projets[PROJET]
    conn = comptes(app)
    try:
        pris = instantanes.prendre_dus(emp, conn, date.today() + timedelta(days=1))
    finally:
        conn.close()
    assert pris == [jalon]
    assert (emp.jalons / f"{jalon}.db").exists()
    assert emp.jalons / f"{jalon}.db" in instantanes.fichiers(emp.jalons)
    refus = gestion.patch(f"/p/{REF}/api/planning/jalons/{jalon}", json={"date": DANS_UN_MOIS})
    assert refus.status_code == 409, refus.text
    assert PROJET in refus.json()["erreur"]
    # Même écrite de force dans la référence, la date ne bouge pas dans ce projet.
    ecrire_reference(app, "UPDATE jalon SET date = ? WHERE id = ?", (DANS_UN_MOIS, jalon))
    propager(app)
    assert lire(app, PROJET, "SELECT date FROM jalon WHERE id = ?", (jalon,)) == [(DEMAIN,)]
    assert lire(app, "beta", "SELECT date FROM jalon WHERE id = ?", (jalon,)) == [(DANS_UN_MOIS,)]


def test_instantane_du_dossier_seulement_pour_une_date_a_venir(
    app: FastAPI, gestion: TestClient
) -> None:
    jalon = poser_jalon(gestion, "Revue passée", HIER)
    refus = gestion.post(f"/p/{REF}/api/planning/jalons/{jalon}/instantane")
    assert refus.status_code == 400, refus.text
    assert lire(app, REF, "SELECT instantane FROM jalon") == [(0,)]


def test_projet_entre_apres_la_date_recoit_le_jalon_sans_prise(
    app: FastAPI, gestion: TestClient
) -> None:
    jalon = poser_jalon(gestion, "Revue", DANS_UN_MOIS, instantane=True)
    ecrire_reference(app, "UPDATE jalon SET date = ? WHERE id = ?", (HIER, jalon))
    creer_projet(gestion, "gamma")
    assert lire(app, "gamma", "SELECT date, instantane FROM jalon") == [(HIER, 0)]


def test_un_code_n_est_jamais_redonne(app: FastAPI, gestion: TestClient) -> None:
    premier = poser_jalon(gestion, "Revue", DANS_UN_MOIS)
    ecrire_reference(app, "DELETE FROM jalon")
    second = poser_jalon(gestion, "Autre revue", DANS_UN_MOIS)
    assert (premier, second) == ("D-JAL-001", "D-JAL-002")


def test_sortie_du_dossier_puis_code_en_collision(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    jalon = poser_jalon(gestion, "Revue", DANS_UN_MOIS)
    propagation.lever_verrou(base_projet(app, "beta"))
    # Sorti : le projet garde la ligne et la modifie.
    conn = db.connect(base_projet(app, "beta"), creer=False)
    try:
        with db.transaction(conn):
            conn.execute("UPDATE jalon SET nom = 'Revue à nous' WHERE id = ?", (jalon,))
            conn.execute("UPDATE jalon SET dossier = 'autre' WHERE id = ?", (jalon,))
    finally:
        conn.close()
    # Rerangé dans un dossier qui pose le même code : refus, rien n'est réécrit.
    resultats = propager(app)
    assert "erreur" in resultats["beta"]
    assert jalon in resultats["beta"]["erreur"]
    assert lire(app, "beta", "SELECT nom FROM jalon") == [("Revue à nous",)]


def test_reference_ne_pose_que_periodes_et_jalons(app: FastAPI, gestion: TestClient) -> None:
    poles = gestion.post(f"/p/{REF}/api/planning/poles", json={"nom": "Méca"})
    assert poles.status_code in (403, 404), poles.text
    taches = gestion.post(f"/p/{REF}/api/planning/taches", json={"nom": "x"})
    assert taches.status_code in (403, 404), taches.text
    comparaison = gestion.get(f"/p/{REF}/api/planning/comparaison?avant=D-JAL-001")
    assert comparaison.status_code in (403, 404), comparaison.text
    jalon = poser_jalon(gestion, "Revue", DANS_UN_MOIS)
    refaire = gestion.post(f"/p/{REF}/api/planning/jalons/{jalon}/instantane/refaire")
    assert refaire.status_code == 403, refaire.text
    lecture = gestion.get(f"/p/{REF}/api/planning")
    assert lecture.status_code == 200, lecture.text
    assert [j["id"] for j in lecture.json()["jalons"]] == [jalon]


def test_assistant_ia_ne_modifie_pas_le_cadre(
    app: FastAPI, gestion: TestClient, admin: TestClient
) -> None:
    from tests.test_mcp import assistant, jeton, outil, ouvrir

    jalon = poser_jalon(gestion, "Revue", DANS_UN_MOIS)
    ouvrir(admin, "admin")
    client = assistant(app, jeton(admin))
    modif = outil(
        client,
        "update_element_planning",
        {"chemin": "jalons", "identifiant": jalon, "nom": "Renommé par l'assistant"},
    )
    assert modif["isError"] is True, modif
    archive = outil(client, "archive_element_planning", {"chemin": "jalons", "identifiant": jalon})
    assert archive["isError"] is True, archive
    assert lire(app, PROJET, "SELECT nom, archive FROM jalon") == [("Revue", 0)]
