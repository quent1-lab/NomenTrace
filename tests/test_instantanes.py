"""Instantané d'un jalon (PLA-02, étape 2) : copie de la base du projet prise le jour venu, ou
tout de suite pour un jalon à date passée, jamais modifiée ensuite.

La copie est en journal_mode=DELETE (aucun fichier -wal à côté), en lecture seule sur le
disque, sa date de référence fixée au jour de la prise, et elle porte ce que le projet lit
dans la base commune (équipe, dossier, organisme, saisie du budget). Les chiffres affichés
le jour de la prise sont gardés en JSON sur le jalon de la base vivante.
"""

import json
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db
from backend.services import instantanes, projets
from tests.conftest import client_local

PASSE = (date.today() - timedelta(days=30)).isoformat()
FUTUR = (date.today() + timedelta(days=30)).isoformat()


def _jalon(client: TestClient, jour: str, nom: str = "Revue") -> str:
    reponse = client.post("/api/planning/jalons", json={"nom": nom, "date": jour})
    assert reponse.status_code == 201, reponse.text
    return reponse.json()["id"]


def _demander(client: TestClient, jalon: str) -> dict:
    reponse = client.post(f"/api/planning/jalons/{jalon}/instantane")
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _fichier(dossier_data: Path, code: str, jalon: str) -> Path:
    return dossier_data / "projets" / code / "jalons" / f"{jalon}.db"


def _ligne(chemin_base: Path, jalon: str) -> dict:
    conn = db.connect(chemin_base)
    try:
        return db.fetch_one(conn, "SELECT * FROM jalon WHERE id = ?", (jalon,))
    finally:
        conn.close()


def _lire(chemin: Path, sql: str) -> list[sqlite3.Row]:
    conn = sqlite3.connect(f"file:{chemin.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_jalon_passe_pris_tout_de_suite(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    jalon = _jalon(client_essai, PASSE)
    resultat = _demander(client_essai, jalon)
    fichier = _fichier(dossier_data, code_projet, jalon)
    assert fichier.is_file()
    assert resultat["instantane"] == 1 and resultat["instantane_le"] is not None
    ligne = _ligne(chemin_base, jalon)
    assert ligne["instantane_le"][:10] == date.today().isoformat()
    derniere = max(numero for numero, _ in db.list_migrations())
    assert ligne["instantane_schema"] == derniere
    # Copie autonome : journal classique, aucun -wal, date de référence = jour de la prise.
    assert _lire(fichier, "PRAGMA journal_mode")[0][0] == "delete"
    assert not Path(f"{fichier}-wal").exists()
    assert _lire(fichier, "SELECT jour FROM date_reference")[0][0] == date.today().isoformat()
    contexte = _lire(fichier, "SELECT * FROM instantane_contexte")[0]
    assert contexte["jalon_id"] == jalon and contexte["pris_le"] == ligne["instantane_le"]


def test_synthese_egale_aux_chiffres_du_jour(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    avant = client_essai.get("/api/pilotage").json()
    jalon = _jalon(client_essai, PASSE)
    _demander(client_essai, jalon)
    synthese = json.loads(_ligne(chemin_base, jalon)["instantane_synthese"])
    assert synthese["pilotage"]["nb_composants"] == avant["nb_composants"] > 0
    # Pleine précision dans la synthèse, arrondi seulement à la réponse de l'API.
    assert abs(synthese["pilotage"]["cout_ht"] - avant["cout_ht"]) < 0.01
    assert avant["cout_ht"] > 0
    assert set(synthese["planning"]) == {"debut", "fin", "duree", "avancement"}
    copie = _lire(
        _fichier(dossier_data, code_projet, jalon), "SELECT synthese FROM instantane_contexte"
    )
    assert json.loads(copie[0][0]) == synthese


def test_instantane_immuable(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    jalon = _jalon(client_essai, PASSE)
    _demander(client_essai, jalon)
    fichier = _fichier(dossier_data, code_projet, jalon)
    actifs = len(_lire(fichier, "SELECT id FROM composant WHERE archive = 0"))
    assert not os.access(fichier, os.W_OK)
    # Le projet continue : un composant archivé ne change rien à la copie.
    composant = _lire(fichier, "SELECT id FROM composant WHERE archive = 0 LIMIT 1")[0][0]
    assert client_essai.post(f"/api/composants/{composant}/archiver").status_code == 200
    assert len(_lire(fichier, "SELECT id FROM composant WHERE archive = 0")) == actifs
    # Une deuxième demande ne reprend pas la copie.
    assert client_essai.post(f"/api/planning/jalons/{jalon}/instantane").status_code == 409


def test_date_figee_apres_la_prise(client_essai: TestClient) -> None:
    jalon = _jalon(client_essai, PASSE)
    _demander(client_essai, jalon)
    reponse = client_essai.patch(f"/api/planning/jalons/{jalon}", json={"date": FUTUR})
    assert reponse.status_code == 409
    assert "instantané" in reponse.json()["erreur"]
    # Le nom reste modifiable.
    assert (
        client_essai.patch(f"/api/planning/jalons/{jalon}", json={"nom": "Bilan"}).status_code
        == 200
    )
    annule = client_essai.post(f"/api/planning/jalons/{jalon}/instantane/annuler")
    assert annule.status_code == 409


def test_jalon_futur_prevu_puis_pris_le_jour_venu(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    jalon = _jalon(client_essai, FUTUR)
    resultat = _demander(client_essai, jalon)
    fichier = _fichier(dossier_data, code_projet, jalon)
    assert resultat["instantane"] == 1 and resultat["instantane_le"] is None
    assert not fichier.exists()
    # Prévu : la date se modifie encore, et la demande s'annule.
    autre = (date.today() + timedelta(days=40)).isoformat()
    assert (
        client_essai.patch(f"/api/planning/jalons/{jalon}", json={"date": autre}).status_code == 200
    )
    emp = projets.emplacements(dossier_data, dossier_data.parent / "echange", code_projet)
    conn_comptes = db.connect(dossier_data / "comptes.db")
    try:
        assert instantanes.prendre_dus(emp, conn_comptes, date.today()) == []
        assert instantanes.prendre_dus(emp, conn_comptes, date.fromisoformat(autre)) == [jalon]
    finally:
        conn_comptes.close()
    assert fichier.is_file()
    assert _ligne(chemin_base, jalon)["instantane_le"] is not None


def test_prevu_annule(client_essai: TestClient, chemin_base: Path) -> None:
    jalon = _jalon(client_essai, FUTUR)
    _demander(client_essai, jalon)
    reponse = client_essai.post(f"/api/planning/jalons/{jalon}/instantane/annuler")
    assert reponse.status_code == 200, reponse.text
    assert _ligne(chemin_base, jalon)["instantane"] == 0


def test_date_avancee_au_passe_prend_l_instantane(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    jalon = _jalon(client_essai, FUTUR)
    _demander(client_essai, jalon)
    assert (
        client_essai.patch(f"/api/planning/jalons/{jalon}", json={"date": PASSE}).status_code == 200
    )
    assert _fichier(dossier_data, code_projet, jalon).is_file()


def test_pris_au_demarrage(
    conn_essai: sqlite3.Connection, dossier_data: Path, dossier_echange: Path, code_projet: str
) -> None:
    """Un instantané prévu pour aujourd'hui est pris dès le démarrage du serveur."""
    conn_essai.execute(
        "INSERT INTO jalon (id, nom, date, instantane) VALUES ('JAL-001', 'Revue', ?, 1)",
        (date.today().isoformat(),),
    )
    conn_essai.commit()
    conn_essai.close()
    from backend.main import create_app

    application = create_app(dossier_data, dossier_echange=dossier_echange, mode_local=True)
    with client_local(application):
        assert _fichier(dossier_data, code_projet, "JAL-001").is_file()


def test_pris_a_la_premiere_requete_du_jour(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    """Le contrôle du jour est refait quand la date change, à la première requête."""
    conn = db.connect(chemin_base)
    conn.execute(
        "INSERT INTO jalon (id, nom, date, instantane) VALUES ('JAL-009', 'Revue', ?, 1)",
        (date.today().isoformat(),),
    )
    conn.commit()
    conn.close()
    fichier = _fichier(dossier_data, code_projet, "JAL-009")
    assert not fichier.exists()  # déjà contrôlé aujourd'hui, au démarrage
    client_essai.app.state.instantanes_controles.clear()  # comme un changement de jour
    assert client_essai.get("/api/pilotage").status_code == 200
    assert fichier.is_file()


def test_contexte_de_la_base_commune_recopie(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    conn = db.connect(dossier_data / "comptes.db")
    conn.execute("UPDATE projet SET nom_equipe = 'Équipe fictive' WHERE code = ?", (code_projet,))
    conn.commit()
    conn.close()
    jalon = _jalon(client_essai, PASSE)
    _demander(client_essai, jalon)
    contexte = _lire(
        _fichier(dossier_data, code_projet, jalon), "SELECT * FROM instantane_contexte"
    )
    assert contexte[0]["nom_equipe"] == "Équipe fictive"
    assert contexte[0]["saisie_budget"] == "HT"
