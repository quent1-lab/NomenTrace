"""Prix d'achat réel (DON-04) : la fiche montre le dernier prix d'une ligne engagée à côté du
prix relevé, avec l'écart à la pièce, et le relevé qu'il donnerait dans la base de saisie du
composant. Rien n'est reporté sur la fiche sans une modification confirmée (PATCH ordinaire)."""

import pytest
from fastapi.testclient import TestClient

COMPOSANT = {
    "bloc_code": "TR",
    "fonction": "Essai",
    "designation": "Pièce d'essai du prix d'achat",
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


def _commande(
    client: TestClient, identifiant: str, pu: float | None, statut: str = "Commande"
) -> str:
    numero = client.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()["numero"]
    ligne: dict = {"composant_id": identifiant, "qte_commandee": 2}
    if pu is not None:
        ligne["pu_ht_devis"] = pu
    assert client.post(f"/api/commandes/{numero}/lignes", json=ligne).status_code == 201
    reponse = client.patch(f"/api/commandes/{numero}", json={"statut": statut})
    assert reponse.status_code == 200, reponse.text
    return numero


def _dernier(client: TestClient, identifiant: str) -> dict | None:
    reponse = client.get(f"/api/composants/{identifiant}")
    assert reponse.status_code == 200, reponse.text
    return reponse.json()["dernier_achat"]


def test_sans_ligne_engagee_rien(client_essai: TestClient) -> None:
    piece = _creer(client_essai)
    _commande(client_essai, piece, 15.0, statut="Devis recu")
    assert _dernier(client_essai, piece) is None


def test_ecart_a_la_piece_et_releve_propose_en_ht(client_essai: TestClient) -> None:
    piece = _creer(client_essai)
    numero = _commande(client_essai, piece, 15.0)
    dernier = _dernier(client_essai, piece)
    assert dernier["commande_numero"] == numero
    assert dernier["pu_piece_ht"] == pytest.approx(15.0)
    assert dernier["ecart_piece_ht"] == pytest.approx(3.0)
    assert dernier["releve_propose"] == pytest.approx(15.0)


def test_lot_et_base_ttc(client_essai: TestClient) -> None:
    """Lot de 10 relevé 100 TTC à 20 % : 8,33 HT la pièce. Devis 90 HT le lot : 9 la pièce,
    écart 0,67 ; relevé proposé dans la base du composant : 9 x 10 x 1,2 = 108 TTC."""
    piece = _creer(
        client_essai, qte_par_lot=10, pu_releve=100.0, base_prix_releve="TTC", taux_tva=0.2
    )
    _commande(client_essai, piece, 90.0)
    dernier = _dernier(client_essai, piece)
    assert dernier["pu_piece_ht"] == pytest.approx(9.0)
    assert dernier["ecart_piece_ht"] == pytest.approx(0.67, abs=0.01)
    assert dernier["releve_propose"] == pytest.approx(108.0)


def test_la_ligne_la_plus_recente_compte_sans_prix_ignoree(client_essai: TestClient) -> None:
    piece = _creer(client_essai)
    _commande(client_essai, piece, 15.0)
    recente = _commande(client_essai, piece, 11.0)
    _commande(client_essai, piece, None)  # engagée mais sans prix de devis : ignorée
    dernier = _dernier(client_essai, piece)
    assert dernier["commande_numero"] == recente
    assert dernier["ecart_piece_ht"] == pytest.approx(-1.0)


def test_report_sur_confirmation_seulement(client_essai: TestClient) -> None:
    piece = _creer(client_essai)
    _commande(client_essai, piece, 15.0)
    fiche = client_essai.get(f"/api/composants/{piece}").json()
    assert fiche["composant"]["pu_releve"] == pytest.approx(12.0)
    reponse = client_essai.patch(
        f"/api/composants/{piece}",
        json={
            "pu_releve": fiche["dernier_achat"]["releve_propose"],
            "modifie_le": fiche["composant"]["modifie_le"],
        },
    )
    assert reponse.status_code == 200, reponse.text
    assert _dernier(client_essai, piece)["ecart_piece_ht"] == pytest.approx(0.0)
