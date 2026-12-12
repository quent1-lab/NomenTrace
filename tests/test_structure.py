"""Structure qui achète (ex-établissement) : coordonnées de la demande de devis, et suivi du
service achats en option (migration 040)."""

import io
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend import config, db
from backend.services import demande_document, parametres, projets


def test_coordonnees_sur_la_demande_de_devis(client_essai: TestClient) -> None:
    modifs = {
        "etablissement_nom": "Atelier Fictif",
        "siret": "12345678900011",
        "numero_tva": "FR12345678900",
        "mentions_facture": "Rappeler le numéro de commande.",
    }
    assert client_essai.patch("/api/parametres", json=modifs).status_code == 200
    numero = client_essai.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()[
        "numero"
    ]
    ligne = {"composant_id": "ESSAI-TR-001", "qte_commandee": 1}
    client_essai.post(f"/api/commandes/{numero}/lignes", json=ligne)
    reponse = client_essai.get(f"/api/commandes/{numero}/demande-devis.xlsx")
    assert reponse.status_code == 200
    feuille = load_workbook(io.BytesIO(reponse.content)).active
    entete = {r[0]: r[1] for r in feuille.iter_rows(values_only=True) if r[0] and r[1]}
    assert entete["Structure"] == "Atelier Fictif"
    assert entete["SIRET"] == "12345678900011"
    assert entete["N° de TVA intracommunautaire"] == "FR12345678900"
    assert entete["Mentions pour la facture"] == "Rappeler le numéro de commande."
    assert demande_document.PHRASE  # en-tête suivi de la phrase d'usage


def test_suivi_actif_sur_une_base_existante(conn_essai: sqlite3.Connection) -> None:
    """Une base antérieure (clé absente) garde le suivi : rien n'est retiré à qui s'en sert."""
    assert parametres.suivi_actif(conn_essai)


def test_projet_neuf_sans_suivi(tmp_path: Path) -> None:
    emp = projets.emplacements(tmp_path / "data", tmp_path / "echange", config.CODE_PROJET)
    emp.base.parent.mkdir(parents=True)
    projets.creer_base(emp)
    conn = db.connect(emp.base, creer=False)
    try:
        assert not parametres.suivi_actif(conn)
    finally:
        conn.close()


def test_suivi_refuse_quand_desactive(client_essai: TestClient) -> None:
    session = client_essai.get("/api/session").json()
    assert session["suivi_service_achats"] is True
    client_essai.patch("/api/parametres", json={"suivi_service_achats": "0"})
    assert client_essai.get("/api/session").json()["suivi_service_achats"] is False
    fichier = {"fichier": ("suivi.xlsx", b"PK", "application/octet-stream")}
    reponse = client_essai.post("/api/suivi-achats/analyse", files=fichier)
    assert reponse.status_code == 400
    assert "Paramètres" in reponse.json()["erreur"]
