"""Le reçu d'une ligne ne bouge que par une réception ou un retour, tous deux avec leur
mouvement de stock : une commande ou une ligne qui a reçu des pièces ne s'annule pas, ne se
refuse pas et ne s'archive pas, sinon le reçu disparaissait des calculs."""

from fastapi.testclient import TestClient

COMPOSANT = "ESSAI-TR-001"


def _recue(client: TestClient, qte: int = 3, recue: int = 2) -> tuple[str, dict]:
    """Commande passée de `qte` pièces dont `recue` sont reçues ; renvoie numéro et ligne."""
    numero = client.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()["numero"]
    ligne = client.post(
        f"/api/commandes/{numero}/lignes",
        json={"composant_id": COMPOSANT, "qte_commandee": qte, "pu_ht_devis": 2},
    ).json()
    assert client.patch(f"/api/commandes/{numero}", json={"statut": "Commande"}).status_code == 200
    reception = {"lignes": [{"id": ligne["id"], "qte": recue, "qte_recue_lue": 0}]}
    assert client.post(f"/api/commandes/{numero}/reception", json=reception).status_code == 200
    return numero, client.get(f"/api/commandes/{numero}/lignes").json()[0]


def _stock(client: TestClient) -> float:
    return client.get(f"/api/composants/{COMPOSANT}").json()["composant"]["stock_actuel"]


def test_ligne_recue_ne_s_annule_pas(client_essai: TestClient) -> None:
    numero, ligne = _recue(client_essai)
    url = f"/api/commandes/{numero}/lignes/{ligne['id']}"
    assert client_essai.patch(url, json={"statut_ligne": "Annulee"}).status_code in (400, 409)
    assert client_essai.patch(url, json={"qte_commandee": 1}).status_code in (400, 409)
    # Ramener la commande au reçu reste possible : c'est l'annulation du reste.
    assert client_essai.patch(url, json={"qte_commandee": 2}).status_code == 200


def test_recu_ne_se_saisit_pas_a_la_main(client_essai: TestClient) -> None:
    numero, ligne = _recue(client_essai)
    url = f"/api/commandes/{numero}/lignes/{ligne['id']}"
    assert client_essai.patch(url, json={"qte_recue": 0}).status_code == 422
    assert client_essai.patch(url, json={"statut_ligne": "Recue"}).status_code in (400, 409, 422)


def test_commande_recue_ne_se_refuse_ni_ne_s_archive(client_essai: TestClient) -> None:
    numero, _ = _recue(client_essai)
    refus = client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Refuse"})
    assert refus.status_code in (400, 409)
    assert client_essai.post(f"/api/commandes/{numero}/archiver").status_code in (400, 409)


def test_reception_rejouee_refusee(client_essai: TestClient) -> None:
    numero, ligne = _recue(client_essai, qte=5, recue=1)
    sans_lecture = {"lignes": [{"id": ligne["id"], "qte": 1}]}
    assert (
        client_essai.post(f"/api/commandes/{numero}/reception", json=sans_lecture).status_code
        == 422
    )
    rejouee = {"lignes": [{"id": ligne["id"], "qte": 1, "qte_recue_lue": 0}]}
    assert client_essai.post(f"/api/commandes/{numero}/reception", json=rejouee).status_code == 409


def test_retour_fournisseur(client_essai: TestClient) -> None:
    numero, ligne = _recue(client_essai, qte=2, recue=2)
    assert client_essai.get(f"/api/commandes/{numero}").json()["statut"] == "Livre"
    stock = _stock(client_essai)
    retour = {"qte": 1, "qte_recue_lue": 2, "motif": "pièce défectueuse"}
    url = f"/api/commandes/{numero}/lignes/{ligne['id']}/retour"
    reponse = client_essai.post(url, json=retour)
    assert reponse.status_code == 200, reponse.text
    apres = client_essai.get(f"/api/commandes/{numero}/lignes").json()[0]
    assert apres["qte_recue"] == 1
    assert apres["statut_ligne"] == "Recue partiel"
    assert client_essai.get(f"/api/commandes/{numero}").json()["statut"] == "Livre partiel"
    assert _stock(client_essai) == stock - 1
    mouvements = client_essai.get("/api/mouvements").json()
    assert any(
        m["type_mouvement"] == "Retour fournisseur" and m["sens"] == "Sortie" for m in mouvements
    )
    # Plus que le reçu, ou une lecture périmée : refusé.
    assert client_essai.post(url, json={"qte": 2, "qte_recue_lue": 1}).status_code in (400, 409)
    assert client_essai.post(url, json={"qte": 1, "qte_recue_lue": 2}).status_code == 409
