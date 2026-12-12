"""« Refaire l'instantané » d'un jalon (fin de PLA-02).

L'instantané est remplacé par une nouvelle prise de l'état actuel ; l'ancien fichier part dans
`jalons/anciennes/`, jamais effacé. Administrateur seulement, refusé sur un jalon archivé ou
sans instantané pris, date du jalon inchangée, journalisé.
"""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db

PASSE = (date.today() - timedelta(days=30)).isoformat()
FUTUR = (date.today() + timedelta(days=30)).isoformat()


def _jalon(client: TestClient, jour: str = PASSE) -> str:
    reponse = client.post("/api/planning/jalons", json={"nom": "Revue", "date": jour})
    assert reponse.status_code == 201, reponse.text
    return reponse.json()["id"]


def _prendre(client: TestClient, jour: str = PASSE) -> str:
    jalon = _jalon(client, jour)
    reponse = client.post(f"/api/planning/jalons/{jalon}/instantane")
    assert reponse.status_code == 200, reponse.text
    return jalon


def _refaire(client: TestClient, jalon: str):
    return client.post(f"/api/planning/jalons/{jalon}/instantane/refaire")


def _dossier(dossier_data: Path, code: str) -> Path:
    return dossier_data / "projets" / code / "jalons"


def _nb_composants(fichier: Path) -> int:
    conn = sqlite3.connect(f"file:{fichier.as_posix()}?mode=ro", uri=True)
    try:
        return conn.execute("SELECT COUNT(*) FROM composant WHERE archive = 0").fetchone()[0]
    finally:
        conn.close()


def _creer_composant(client: TestClient) -> None:
    reponse = client.post(
        "/api/composants",
        json={
            "bloc_code": "ALI",
            "fonction": "Essai",
            "designation": "Ajouté après la prise",
            "mode_appro": "Achat",
            "qte_besoin": 1,
        },
    )
    assert reponse.status_code == 201, reponse.text


def test_refaire_prend_l_etat_actuel_et_garde_l_ancien(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    jalon = _prendre(client_essai)
    dossier = _dossier(dossier_data, code_projet)
    avant = _nb_composants(dossier / f"{jalon}.db")
    premiere = client_essai.get("/api/planning").json()["jalons"][0]["instantane_le"]
    _creer_composant(client_essai)

    reponse = _refaire(client_essai, jalon)
    assert reponse.status_code == 200, reponse.text
    resultat = reponse.json()

    # Le nouvel instantané voit le composant ajouté, l'ancien est gardé tel quel.
    assert _nb_composants(dossier / f"{jalon}.db") == avant + 1
    anciennes = list((dossier / "anciennes").glob(f"{jalon}_*.db"))
    assert len(anciennes) == 1
    assert _nb_composants(anciennes[0]) == avant
    assert resultat["instantane_premier_le"] == premiere
    assert resultat["date"] == PASSE
    assert resultat["instantane_synthese"] is not None
    assert f'"nb_composants": {avant + 1}' in resultat["instantane_synthese"]
    conn = db.connect(chemin_base)
    try:
        journal = db.fetch_all(
            conn,
            "SELECT * FROM journal WHERE table_cible = 'jalon' AND champ = 'instantane_le'"
            " AND cle_cible = ? ORDER BY id",
            (jalon,),
        )
    finally:
        conn.close()
    assert len(journal) == 2
    assert journal[-1]["ancienne_valeur"] == premiere


def test_refaire_deux_fois_garde_chaque_ancien_et_la_premiere_prise(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    jalon = _prendre(client_essai)
    premiere = client_essai.get("/api/planning").json()["jalons"][0]["instantane_le"]
    assert _refaire(client_essai, jalon).status_code == 200
    seconde = _refaire(client_essai, jalon)
    assert seconde.status_code == 200, seconde.text
    assert seconde.json()["instantane_premier_le"] == premiere
    anciennes = list((_dossier(dossier_data, code_projet) / "anciennes").glob(f"{jalon}_*.db"))
    assert len(anciennes) == 2


def test_refaire_efface_la_copie_de_travail_du_jalon(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    jalon = _prendre(client_essai)
    cache = _dossier(dossier_data, code_projet) / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    perimee = cache / f"{jalon}_999.db"
    perimee.write_bytes(b"")
    autre = cache / "JAL-999_999.db"
    autre.write_bytes(b"")
    assert _refaire(client_essai, jalon).status_code == 200
    assert not perimee.exists()
    assert autre.exists()


def test_refaire_refuse_sans_instantane_pris(client_essai: TestClient) -> None:
    sans = _jalon(client_essai, FUTUR)
    assert _refaire(client_essai, sans).status_code == 409
    prevu = _jalon(client_essai, FUTUR)
    assert client_essai.post(f"/api/planning/jalons/{prevu}/instantane").status_code == 200
    assert _refaire(client_essai, prevu).status_code == 409


def test_refaire_refuse_sur_un_jalon_archive(client_essai: TestClient) -> None:
    jalon = _prendre(client_essai)
    assert client_essai.post(f"/api/planning/jalons/{jalon}/archiver").status_code == 200
    reponse = _refaire(client_essai, jalon)
    assert reponse.status_code == 409
    assert "archivé" in reponse.json()["erreur"]


def test_refaire_inconnu(client_essai: TestClient) -> None:
    assert _refaire(client_essai, "JAL-999").status_code == 404
