"""Protection des instantanés de jalon (PLA-02, étape 4).

Un instantané garde les fiches des documents, pas les fichiers : un document supprimé du projet
après la prise reste lisible depuis l'instantané, et vider la corbeille l'épargne. Les
instantanés entrent dans les archives et en reviennent à la restauration ; au démarrage, et
après la restauration d'une sauvegarde, fichiers et lignes de jalon sont rapprochés.
"""

import os
import sqlite3
import stat
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db
from backend.services import restauration, sauvegardes
from tests.conftest import client_local
from tests.test_corbeille import PDF, _commande, _deposer, _supprimer_commande

PASSE = (date.today() - timedelta(days=30)).isoformat()


def _jalon_pris(client: TestClient) -> str:
    reponse = client.post("/api/planning/jalons", json={"nom": "Revue", "date": PASSE})
    assert reponse.status_code == 201, reponse.text
    jalon = reponse.json()["id"]
    reponse = client.post(f"/api/planning/jalons/{jalon}/instantane")
    assert reponse.status_code == 200, reponse.text
    return jalon


def _jalons(dossier_data: Path, code: str) -> Path:
    return dossier_data / "projets" / code / "jalons"


def _ligne(chemin_base: Path, jalon: str) -> dict | None:
    conn = db.connect(chemin_base, creer=False)
    try:
        return db.fetch_one(conn, "SELECT * FROM jalon WHERE id = ?", (jalon,))
    finally:
        conn.close()


def _executer(chemin_base: Path, sql: str, parametres: tuple = ()) -> None:
    conn = db.connect(chemin_base, creer=False)
    try:
        with conn:
            conn.execute(sql, parametres)
    finally:
        conn.close()


def _redemarrer(dossier_data: Path, dossier_echange: Path) -> None:
    from backend.main import create_app

    application = create_app(dossier_data, dossier_echange=dossier_echange, mode_local=True)
    with client_local(application):
        pass


def _document_dans_l_instantane(client: TestClient) -> tuple[str, int, str]:
    """Commande avec un devis, instantané pris, puis commande supprimée du projet vivant."""
    numero = _commande(client)
    _deposer(client, f"/api/commandes/{numero}/documents", "devis.pdf", PDF)
    document = client.get(f"/api/commandes/{numero}/documents").json()[0]["id"]
    jalon = _jalon_pris(client)
    _supprimer_commande(client, numero)
    return jalon, document, numero


# --- Documents -------------------------------------------------------------------------------


def test_document_supprime_reste_lisible_depuis_l_instantane(
    client_essai: TestClient, code_projet: str
) -> None:
    jalon, document, _ = _document_dans_l_instantane(client_essai)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/documents/{document}/fichier")
    assert reponse.status_code == 200, reponse.text
    assert reponse.content == PDF


def test_vider_la_corbeille_epargne_les_documents_des_instantanes(
    client_essai: TestClient, code_projet: str
) -> None:
    jalon, document, _ = _document_dans_l_instantane(client_essai)
    vidage = client_essai.post("/api/sauvegardes/corbeille/vider")
    assert vidage.status_code == 200, vidage.text
    assert vidage.json()["effaces"] == 0
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/documents/{document}/fichier")
    assert reponse.status_code == 200, reponse.text
    assert reponse.content == PDF


def test_vider_la_corbeille_efface_ce_qu_aucun_instantane_ne_cite(
    client_essai: TestClient,
) -> None:
    """Témoin : sans instantané, le fichier d'une commande supprimée part au vidage."""
    numero = _commande(client_essai)
    _deposer(client_essai, f"/api/commandes/{numero}/documents", "devis.pdf", PDF)
    _supprimer_commande(client_essai, numero)
    assert client_essai.post("/api/sauvegardes/corbeille/vider").json()["effaces"] == 1


# --- Archives et restauration ----------------------------------------------------------------


def test_archive_du_projet_contient_les_instantanes(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    jalon = _jalon_pris(client_essai)
    (_jalons(dossier_data, code_projet) / "cache").mkdir(exist_ok=True)
    (_jalons(dossier_data, code_projet) / "cache" / f"{jalon}_001.db").write_bytes(b"x")
    reponse = client_essai.get("/api/sauvegardes/archive")
    assert reponse.status_code == 200
    archive = Path(dossier_data) / "archive.zip"
    archive.write_bytes(reponse.content)
    with zipfile.ZipFile(archive) as contenu:
        noms = contenu.namelist()
    assert f"jalons/{jalon}.db" in noms
    # La copie de travail se régénère : elle ne voyage pas.
    assert not [nom for nom in noms if "cache" in nom]


def test_archive_du_serveur_restaure_les_instantanes(
    client_essai: TestClient,
    dossier_data: Path,
    dossier_echange: Path,
    code_projet: str,
    chemin_base: Path,
    tmp_path: Path,
) -> None:
    jalon = _jalon_pris(client_essai)
    fichier = _jalons(dossier_data, code_projet) / f"{jalon}.db"
    contenu_avant = fichier.read_bytes()
    temporaire = sauvegardes.build_archive_serveur(
        dossier_data / "comptes.db",
        [(code_projet, chemin_base, dossier_echange / "projets" / code_projet / "documents")],
    )
    with zipfile.ZipFile(temporaire) as archive:
        assert f"projets/{code_projet}/jalons/{jalon}.db" in archive.namelist()
    client_essai.close()
    os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
    fichier.unlink()
    cible = restauration.Cible(
        dossier_data / "comptes.db", dossier_data, dossier_echange, tmp_path / "absente.db"
    )
    restauration.restore_archive(temporaire, cible, code_projet)
    temporaire.unlink()
    assert fichier.read_bytes() == contenu_avant
    assert not os.access(fichier, os.W_OK)


# --- Rapprochement des fichiers et des lignes ------------------------------------------------


def test_restauration_d_une_sauvegarde_rattache_l_instantane(
    client_essai: TestClient, chemin_base: Path
) -> None:
    """Sauvegarde prise avant la prise : une fois restaurée, le jalon retrouve son instantané."""
    reponse = client_essai.post("/api/planning/jalons", json={"nom": "Revue", "date": PASSE})
    jalon = reponse.json()["id"]
    sauvegarde = client_essai.post("/api/sauvegardes").json()["nom"]
    pris = client_essai.post(f"/api/planning/jalons/{jalon}/instantane").json()
    reponse = client_essai.post(f"/api/sauvegardes/{sauvegarde}/restaurer")
    assert reponse.status_code == 200, reponse.text
    ligne = _ligne(chemin_base, jalon)
    assert ligne is not None
    assert ligne["instantane_le"] == pris["instantane_le"]
    assert ligne["instantane_schema"] == pris["instantane_schema"]
    assert ligne["instantane_synthese"] == pris["instantane_synthese"]


def test_demarrage_rattache_un_instantane_sans_prise_enregistree(
    client_essai: TestClient, dossier_data: Path, dossier_echange: Path, chemin_base: Path
) -> None:
    jalon = _jalon_pris(client_essai)
    pris_le = _ligne(chemin_base, jalon)["instantane_le"]
    client_essai.close()
    _executer(
        chemin_base,
        "UPDATE jalon SET instantane = 0, instantane_le = NULL, instantane_schema = NULL,"
        " instantane_synthese = NULL WHERE id = ?",
        (jalon,),
    )
    _redemarrer(dossier_data, dossier_echange)
    ligne = _ligne(chemin_base, jalon)
    assert ligne["instantane_le"] == pris_le
    assert ligne["instantane"] == 1


def test_demarrage_met_de_cote_un_instantane_d_un_autre_jalon(
    client_essai: TestClient,
    dossier_data: Path,
    dossier_echange: Path,
    chemin_base: Path,
    code_projet: str,
) -> None:
    """Le jalon de même identifiant n'est plus celui de l'instantané : rien n'est rattaché, le
    fichier part dans jalons/anciennes/ sans être effacé."""
    jalon = _jalon_pris(client_essai)
    client_essai.close()
    _executer(
        chemin_base,
        "UPDATE jalon SET date = '2020-01-01', instantane = 0, instantane_le = NULL,"
        " instantane_schema = NULL, instantane_synthese = NULL WHERE id = ?",
        (jalon,),
    )
    _redemarrer(dossier_data, dossier_echange)
    dossier = _jalons(dossier_data, code_projet)
    assert not (dossier / f"{jalon}.db").exists()
    assert len(list((dossier / "anciennes").glob(f"{jalon}_*.db"))) == 1
    assert _ligne(chemin_base, jalon)["instantane_le"] is None


def test_demarrage_efface_les_copies_de_travail_perimees(
    client_essai: TestClient, dossier_data: Path, dossier_echange: Path, code_projet: str
) -> None:
    jalon = _jalon_pris(client_essai)
    client_essai.close()
    cache = _jalons(dossier_data, code_projet) / "cache"
    cache.mkdir(exist_ok=True)
    perimee = cache / f"{jalon}_001.db"
    perimee.write_bytes(b"ancienne copie")
    os.chmod(perimee, stat.S_IREAD)
    reste = cache / f".{jalon}_001.db.tmp"
    reste.write_bytes(b"interrompue")
    _redemarrer(dossier_data, dossier_echange)
    assert not perimee.exists()
    assert not reste.exists()
    assert (_jalons(dossier_data, code_projet) / f"{jalon}.db").is_file()


def test_demarrage_garde_une_ligne_dont_le_fichier_manque(
    client_essai: TestClient,
    dossier_data: Path,
    dossier_echange: Path,
    chemin_base: Path,
    code_projet: str,
) -> None:
    """Un instantané perdu ne se reprend pas : la prise reste enregistrée, la date figée."""
    jalon = _jalon_pris(client_essai)
    pris_le = _ligne(chemin_base, jalon)["instantane_le"]
    client_essai.close()
    fichier = _jalons(dossier_data, code_projet) / f"{jalon}.db"
    os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
    fichier.unlink()
    _redemarrer(dossier_data, dossier_echange)
    assert _ligne(chemin_base, jalon)["instantane_le"] == pris_le


def test_rapprochement_sans_dossier_de_jalons(
    conn_essai: sqlite3.Connection, dossier_data: Path, dossier_echange: Path
) -> None:
    conn_essai.close()
    _redemarrer(dossier_data, dossier_echange)


def test_restauration_d_avant_un_refaire_remet_l_ancien_instantane(
    client_essai: TestClient, dossier_data: Path, chemin_base: Path, code_projet: str
) -> None:
    """Sauvegarde prise entre la prise et « Refaire » : une fois restaurée, le jalon retrouve
    son premier fichier, rangé dans jalons/anciennes/ par le « refaire », et le fichier refait
    y part à son tour (jamais effacé)."""
    jalon = _jalon_pris(client_essai)
    premiere = _ligne(chemin_base, jalon)["instantane_le"]
    sauvegarde = client_essai.post("/api/sauvegardes").json()["nom"]
    time.sleep(1.1)  # l'heure de prise est à la seconde : deux prises distinctes
    reponse = client_essai.post(f"/api/planning/jalons/{jalon}/instantane/refaire")
    assert reponse.status_code == 200, reponse.text
    refaite = reponse.json()["instantane_le"]
    assert refaite != premiere

    reponse = client_essai.post(f"/api/sauvegardes/{sauvegarde}/restaurer")
    assert reponse.status_code == 200, reponse.text

    dossier = _jalons(dossier_data, code_projet)
    fichier = dossier / f"{jalon}.db"
    assert _ligne(chemin_base, jalon)["instantane_le"] == premiere
    assert fichier.is_file()
    lecture = db.connect_lecture(fichier)
    try:
        assert lecture.execute("SELECT pris_le FROM instantane_contexte").fetchone()[0] == premiere
    finally:
        lecture.close()
    rangees = list((dossier / "anciennes").glob(f"{jalon}_*.db"))
    assert len(rangees) == 1
    lecture = db.connect_lecture(rangees[0])
    try:
        assert lecture.execute("SELECT pris_le FROM instantane_contexte").fetchone()[0] == refaite
    finally:
        lecture.close()
    assert client_essai.get(f"/p/{code_projet}/j/{jalon}/api/session").status_code == 200
