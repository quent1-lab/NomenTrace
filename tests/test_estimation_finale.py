"""Estimation finale (DON-04) : part commandée au prix du devis, reste à commander au prix
relevé ; la marge prévue se calcule dessus et ne peut pas dépasser le reste à engager."""

import pytest
from fastapi.testclient import TestClient

COMPOSANT = {
    "bloc_code": "TR",
    "fonction": "Essai",
    "designation": "Pièce d'essai de l'estimation",
    "mode_appro": "Achat",
    "fournisseur_nom": "Mouser",
    "qte_besoin": 10,
    "pu_releve": 12.0,
    "base_prix_releve": "HT",
}


def _creer(client: TestClient, **valeurs: object) -> str:
    reponse = client.post("/api/composants", json={**COMPOSANT, **valeurs})
    assert reponse.status_code == 201, reponse.text
    return reponse.json()["id"]


def _commander(client: TestClient, identifiant: str, qte: int, pu: float | None) -> str:
    numero = client.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()["numero"]
    ligne = {"composant_id": identifiant, "qte_commandee": qte}
    if pu is not None:
        ligne["pu_ht_devis"] = pu
    assert client.post(f"/api/commandes/{numero}/lignes", json=ligne).status_code == 201
    assert client.patch(f"/api/commandes/{numero}", json={"statut": "Commande"}).status_code == 200
    return numero


def _composant(client: TestClient, identifiant: str) -> dict:
    return client.get(f"/api/composants/{identifiant}").json()["composant"]


def test_part_commandee_au_devis_et_reste_au_prix_releve(client_essai: TestClient) -> None:
    avant = client_essai.get("/api/pilotage").json()
    piece = _creer(client_essai)
    _commander(client_essai, piece, 4, 15.0)
    c = _composant(client_essai, piece)
    assert c["engage_ht"] == pytest.approx(60.0)
    assert c["reste_a_commander_ht"] == pytest.approx(72.0)
    assert c["estimation_finale_ht"] == pytest.approx(132.0)
    # Le coût de la fiche reste au prix relevé : 120.
    assert c["total_ht"] == pytest.approx(120.0)
    apres = client_essai.get("/api/pilotage").json()
    assert apres["estimation_finale_ht"] - avant["estimation_finale_ht"] == pytest.approx(132.0)
    assert apres["marge_prevue_ht"] == pytest.approx(
        apres["budget_ht"] - apres["estimation_finale_ht"]
    )


def test_ligne_engagee_sans_prix_de_devis_comptee_au_prix_releve(client_essai: TestClient) -> None:
    piece = _creer(client_essai)
    _commander(client_essai, piece, 4, None)
    c = _composant(client_essai, piece)
    assert c["engage_ht"] == pytest.approx(48.0)
    assert c["estimation_finale_ht"] == pytest.approx(120.0)
    pilotage = client_essai.get("/api/pilotage").json()
    assert pilotage["engage_sans_devis_ht"] == pytest.approx(48.0)


def test_marge_prevue_jamais_au_dessus_du_reste_a_engager(client_essai: TestClient) -> None:
    piece = _creer(client_essai)
    numero = _commander(client_essai, piece, 4, 15.0)
    client_essai.post(
        f"/api/commandes/{numero}/frais", json={"type_frais": "Livraison", "montant_ht": 9}
    )
    autre = _creer(client_essai, designation="Seconde pièce", qte_besoin=3)
    _commander(client_essai, autre, 1, None)
    p = client_essai.get("/api/pilotage").json()
    attendu = p["reste_a_engager_ht"] - p["engage_sans_devis_ht"] - p["reste_a_commander_ht"]
    assert p["marge_prevue_ht"] == pytest.approx(attendu, abs=0.01)
    assert p["marge_prevue_ht"] <= p["reste_a_engager_ht"] + 0.01


def test_surcommande_sans_reste_negatif(client_essai: TestClient) -> None:
    piece = _creer(client_essai, qte_besoin=2)
    _commander(client_essai, piece, 5, 10.0)
    c = _composant(client_essai, piece)
    assert c["reste_a_commander_ht"] == 0
    assert c["estimation_finale_ht"] == pytest.approx(50.0)


def test_sans_prix_compte_seulement_s_il_reste_a_commander(client_essai: TestClient) -> None:
    avant = client_essai.get("/api/pilotage").json()["nb_sans_prix_a_commander"]
    commande = _creer(client_essai, pu_releve=None, qte_besoin=2)
    _commander(client_essai, commande, 2, 8.0)
    _creer(client_essai, designation="Pas encore chiffrée", pu_releve=None)
    assert client_essai.get("/api/pilotage").json()["nb_sans_prix_a_commander"] == avant + 1


def test_bloc_et_frais_non_repartis(client_essai: TestClient) -> None:
    avant = client_essai.get("/api/pilotage").json()
    piece = _creer(client_essai)
    numero = _commander(client_essai, piece, 4, 15.0)
    client_essai.post(
        f"/api/commandes/{numero}/frais", json={"type_frais": "Livraison", "montant_ht": 9}
    )
    bloc = next(b for b in client_essai.get("/api/blocs").json() if b["code"] == "TR")
    assert bloc["engage_ht"] >= 60.0
    assert (
        bloc["marge_prevue_ht"]
        == pytest.approx(bloc["budget_cible_ht"] - bloc["estimation_finale_ht"])
        if bloc["budget_cible_ht"] is not None
        else bloc["marge_prevue_ht"] is None
    )
    apres = client_essai.get("/api/pilotage").json()
    assert apres["non_reparti_ht"] - avant["non_reparti_ht"] == pytest.approx(9.0)
    blocs = client_essai.get("/api/blocs").json()
    total_blocs = sum(b["estimation_finale_ht"] for b in blocs)
    assert total_blocs + apres["non_reparti_ht"] == pytest.approx(
        apres["estimation_finale_ht"], abs=0.05
    )
