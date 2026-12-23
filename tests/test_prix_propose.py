"""Prix d'un lot proposé dans une commande : assez précis pour être multiplié par les lots."""

import pytest
from fastapi.testclient import TestClient

from backend.arrondi import round_output


def _preparer(client_essai: TestClient) -> str:
    bloc = client_essai.get("/api/blocs").json()[0]["code"]
    client_essai.post("/api/fournisseurs", json={"nom": "Fournisseur du lot"})
    composant = client_essai.post(
        "/api/composants",
        json={
            "bloc_code": bloc,
            "fonction": "x",
            "designation": "Vis",
            "qte_besoin": 120,
            "mode_appro": "Achat",
            "fournisseur_nom": "Fournisseur du lot",
            "pu_releve": 1,
            "base_prix_releve": "TTC",
        },
    )
    assert composant.status_code == 201, composant.text
    return composant.json()["id"]


def test_prix_propose_ne_fausse_pas_la_ligne(client_essai: TestClient) -> None:
    """1 € TTC l'unité, 120 pièces : 100 € HT, et non 99,60 € avec 0,83 repris."""
    identifiant = _preparer(client_essai)
    numero = client_essai.post(
        "/api/commandes", json={"fournisseur_nom": "Fournisseur du lot"}
    ).json()["numero"]
    liste = {c["id"]: c for c in client_essai.get("/api/composants").json()}
    candidats = {c["id"]: c for c in client_essai.get(f"/api/commandes/{numero}/candidats").json()}
    for propose in (liste[identifiant], candidats[identifiant]):
        assert 120 * propose["prix_lot_ht"] == pytest.approx(100, abs=0.005)
    ligne = client_essai.post(
        f"/api/commandes/{numero}/lignes",
        json={
            "composant_id": identifiant,
            "qte_commandee": 120,
            "pu_ht_devis": candidats[identifiant]["prix_lot_ht"],
        },
    )
    assert ligne.status_code == 201, ligne.text
    relue = client_essai.get(f"/api/commandes/{numero}/lignes").json()[0]
    # Relu puis renvoyé tel quel, le prix de la ligne garde sa précision.
    assert 120 * relue["pu_ht_devis"] == pytest.approx(100, abs=0.005)
    assert relue["montant_ligne_ht"] == pytest.approx(100, abs=0.001)


def test_les_autres_montants_restent_a_deux_decimales() -> None:
    donnees = {"prix_lot_ht": 0.83333333, "pu_ht": 0.83333333, "montant_ligne_ht": 99.99999996}
    assert round_output(donnees) == {
        "prix_lot_ht": 0.833333,
        "pu_ht": 0.83,
        "montant_ligne_ht": 100.0,
    }
