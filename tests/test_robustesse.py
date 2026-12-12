"""Valeurs limites trouvées par une sonde sur toutes les routes d'écriture : aucune ne doit
finir en erreur 500 ni bloquer l'export Excel."""

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from backend.services import export_excel, sauvegardes

TROP_GRAND = 2**63


def _ligne(client: TestClient) -> str:
    numero = client.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()["numero"]
    ligne = {"composant_id": "ESSAI-TR-001", "qte_commandee": 1, "pu_ht_devis": 1}
    identifiant = client.post(f"/api/commandes/{numero}/lignes", json=ligne).json()["id"]
    return f"/api/commandes/{numero}/lignes/{identifiant}"


def test_nombre_hors_de_la_base_refuse_proprement(client_essai: TestClient) -> None:
    reponse = client_essai.patch(_ligne(client_essai), json={"qte_commandee": TROP_GRAND})
    assert reponse.status_code == 422
    assert "erreur" in reponse.json()
    fournisseur = client_essai.patch("/api/fournisseurs/Mouser", json={"delai_moyen_j": TROP_GRAND})
    assert fournisseur.status_code == 422


def test_caracteres_de_controle_retires_a_la_saisie(client_essai: TestClient) -> None:
    reponse = client_essai.patch(
        "/api/composants/ESSAI-TR-001", json={"designation": "Vis\x00 M3\x01\x1f à tête"}
    )
    assert reponse.status_code == 200, reponse.text
    composant = client_essai.get("/api/composants/ESSAI-TR-001").json()["composant"]
    assert composant["designation"] == "Vis M3 à tête"


def test_export_tolere_une_base_deja_salie(
    conn_essai: sqlite3.Connection, chemin_base: Path
) -> None:
    conn_essai.execute(
        "UPDATE composant SET designation = 'Câble\x02 blindé' WHERE id = 'ESSAI-TR-001'"
    )
    conn_essai.commit()
    classeur = export_excel.build_workbook(chemin_base)
    valeurs = [c.value for ligne in classeur["composant"].iter_rows() for c in ligne]
    assert "Câble blindé" in valeurs


def test_purge_garde_une_sauvegarde_par_jour(tmp_path: Path) -> None:
    """Une après-midi de suppressions (une sauvegarde chacune) ne fait plus disparaître la
    sauvegarde de la veille : la plus récente de chaque jour reste, au-delà des 20 dernières."""
    for jour in ("20261201", "20261205", "20261210"):
        (tmp_path / f"nomentrace_{jour}_090000.db").touch()
        (tmp_path / f"nomentrace_{jour}_180000.db").touch()
    for minute in range(30):
        (tmp_path / f"nomentrace_20261212_14{minute:02d}00.db").touch()
    sauvegardes.purge_sauvegardes(tmp_path)
    restantes = {chemin.name for chemin in tmp_path.iterdir()}
    for jour in ("20261201", "20261205", "20261210"):
        assert f"nomentrace_{jour}_180000.db" in restantes
        assert f"nomentrace_{jour}_090000.db" not in restantes
    assert len([n for n in restantes if n.startswith("nomentrace_20261212")]) == 20
