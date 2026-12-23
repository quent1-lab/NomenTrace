"""Registre des achats d'un dossier : aucune commande oubliée, aucune comptée deux fois."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.services import hierarchie
from tests.test_communes import (  # noqa: F401  (fixtures reprises)
    URL,
    app,
    client,
    code_projet,
    exemple,
    ligne,
    nouvelle,
    passee,
    scrypt_rapide,
)
from tests.test_comptes import PROJET, connecter, creer_compte
from tests.test_fournisseurs_communs import composant
from tests.test_hierarchie import SERVEUR, _comptes, membre_organisme
from tests.test_reference import lire

REGISTRE = "/api/dossiers/epreuve/commandes"


def _registre(client: TestClient) -> dict:  # noqa: F811
    reponse = client.get(REGISTRE)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _propre(client: TestClient, projet: str, pu: float) -> str:  # noqa: F811
    """Commande propre à un projet, passée, de deux pièces."""
    api = f"/p/{projet}/api"
    piece = composant(client, projet, "Farnell")
    corps = {"fournisseur_nom": "Farnell", "type": "Commande", "statut": "Commande"}
    creee = client.post(f"{api}/commandes", json=corps)
    assert creee.status_code == 201, creee.text
    numero = creee.json()["numero"]
    corps = {"composant_id": piece, "qte_commandee": 2, "pu_ht_devis": pu}
    ajoutee = client.post(f"{api}/commandes/{numero}/lignes", json=corps)
    assert ajoutee.status_code == 201, ajoutee.text
    return numero


def _engage(app: FastAPI, projet: str) -> float:  # noqa: F811
    return lire(app, projet, "SELECT montant_engage_ht FROM v_pilotage")[0][0] or 0.0


def test_engage_du_registre_egal_a_la_somme_des_projets(
    app: FastAPI,  # noqa: F811
    client: TestClient,  # noqa: F811
    passee: str,  # noqa: F811
) -> None:
    client.patch(f"{URL}/{passee}", json={"montant_commande_ht": 410})
    _propre(client, PROJET, 30.0)
    _propre(client, "beta", 12.5)
    registre = _registre(client)
    attendu = _engage(app, PROJET) + _engage(app, "beta")
    assert attendu == pytest.approx(410 + 60 + 25)
    assert registre["totaux"]["engage_ht"] == pytest.approx(attendu, abs=0.01)
    assert registre["complet"] is True


def test_commune_sur_une_seule_ligne_avec_ses_parts(
    app: FastAPI,  # noqa: F811
    client: TestClient,  # noqa: F811
    passee: str,  # noqa: F811
) -> None:
    client.patch(f"{URL}/{passee}", json={"montant_commande_ht": 410})
    registre = _registre(client)
    (commune,) = [c for c in registre["commandes"] if c["commune"]]
    assert commune["numero"] == passee and commune["nature_montant"] == "Reel"
    assert {p["projet"]: p["montant_ht"] for p in commune["projets"]} == {
        PROJET: 302.62,
        "beta": 107.38,
    }
    assert (commune["qte_commandee"], commune["qte_recue"]) == (16, 0)
    propres = lire(app, PROJET, "SELECT COUNT(*) FROM v_commande WHERE commune IS NULL")[0][0]
    assert registre["totaux"]["nb"] == propres + 1


def test_alertes_de_la_commune_viennent_de_ses_projets(
    client: TestClient,  # noqa: F811
    passee: str,  # noqa: F811
) -> None:
    client.patch(
        f"{URL}/{passee}",
        json={"livraison_annoncee": "2020-01-02", "date_reception_annoncee": "2020-01-03"},
    )
    (commune,) = [c for c in _registre(client)["commandes"] if c["commune"]]
    assert commune["en_retard"] == 1 and commune["a_receptionner"] == 1
    assert commune["nb_lignes_a_recevoir"] == 3


def test_commune_sans_ligne_et_refusee_hors_engage(client: TestClient) -> None:  # noqa: F811
    avant = _registre(client)["totaux"]
    numero = nouvelle(client, statut="Refuse")
    apres = _registre(client)
    (vide,) = [c for c in apres["commandes"] if c["numero"] == numero]
    assert vide["projets"] == [] and vide["montant_ht"] == 0
    assert apres["totaux"]["engage_ht"] == avant["engage_ht"]


def test_projet_hors_ligne_signale(
    app: FastAPI,  # noqa: F811
    client: TestClient,  # noqa: F811
    passee: str,  # noqa: F811
) -> None:
    del app.state.registre.projets["beta"]
    registre = _registre(client)
    assert registre["complet"] is False and len(registre["hors_ligne"]) == 1
    (commune,) = [c for c in registre["commandes"] if c["commune"]]
    assert commune["manquants"] == registre["hors_ligne"]
    assert commune["montant_ht"] == pytest.approx(420.0)  # estimé total, projet absent compris


def test_commune_passee_avec_un_projet_hors_ligne_compte_dans_l_engage(
    app: FastAPI,  # noqa: F811
    client: TestClient,  # noqa: F811
    exemple: str,  # noqa: F811
) -> None:
    """Le statut déduit, resté à celui du devis, ne cache pas la commande passée."""
    del app.state.registre.projets["beta"]
    client.patch(f"{URL}/{exemple}", json={"statut": "Commande"})
    registre = _registre(client)
    (commune,) = [c for c in registre["commandes"] if c["commune"]]
    assert commune["statut"] == "Commande" and commune["engagee"]
    assert registre["totaux"]["engage_ht"] == pytest.approx(420.0)
    assert client.get(URL).json()["communes"][0]["statut_affiche"] == "Commande"


def test_acces(app: FastAPI, client: TestClient, passee: str) -> None:  # noqa: F811
    """Profils d'organisme : tout ; responsable achats : communes et ses projets ; membre : rien."""
    for profil in ("lecture", "achats_stock"):
        membre_organisme(app, f"{profil}@ecole.test", "meca", profil)
        registre = _registre(connecter(app, f"{profil}@ecole.test"))
        assert registre["fermes"] == [] and registre["acheteur"] is (profil == "achats_stock")
    identifiant = creer_compte(app, "equipe@ecole.test", "contributeur", permissions=("achats",))
    equipe = connecter(app, "equipe@ecole.test")
    assert equipe.get(REGISTRE).status_code == 403
    conn = _comptes(app)
    try:
        hierarchie.add_responsable(conn, SERVEUR, "epreuve", identifiant)
    finally:
        conn.close()
    # Une commande propre à beta : invisible au responsable, qui n'a accès qu'à l'autre projet.
    _propre(client, "beta", 12.5)
    _propre(client, PROJET, 30.0)
    registre = _registre(equipe)
    assert len(registre["fermes"]) == 1 and registre["complet"] is False
    vus = {p["projet"] for c in registre["commandes"] if not c["commune"] for p in c["projets"]}
    assert vus == {PROJET}
    assert any(c["commune"] for c in registre["commandes"])


def test_accueil_et_organisme_donnent_les_memes_totaux(
    app: FastAPI,  # noqa: F811
    client: TestClient,  # noqa: F811
    passee: str,  # noqa: F811
) -> None:
    _propre(client, PROJET, 30.0)
    registre = _registre(client)
    attendu = {**registre["totaux"], "complet": True, "alertes": []}
    (organisme,) = client.get("/api/accueil").json()["organismes"]
    assert organisme["dossiers"][0]["achats"] == attendu
    assert client.get("/api/organismes/meca").json()["dossiers"][0]["achats"] == attendu
    # Un membre d'un seul projet n'a pas le suivi du dossier.
    creer_compte(app, "membre@ecole.test", "lecteur")
    (organisme,) = connecter(app, "membre@ecole.test").get("/api/accueil").json()["organismes"]
    assert organisme["dossiers"][0]["achats"] is None
    assert "enveloppe_ht" not in organisme["dossiers"][0]
    # Référence hors ligne : la page tient, sans totaux.
    del app.state.registre.projets["ref-epreuve"]
    (organisme,) = client.get("/api/accueil").json()["organismes"]
    assert organisme["dossiers"][0]["achats"] is None


def test_accueil_nomme_les_commandes_en_alerte_et_leurs_equipes(
    app: FastAPI,  # noqa: F811
    client: TestClient,  # noqa: F811
    passee: str,  # noqa: F811
) -> None:
    """Une ligne par commande, la plus ancienne d'abord ; un compte sans accès au projet d'une
    commande propre ne la voit pas."""
    propre = _propre(client, "beta", 12.5)
    client.patch(f"/p/beta/api/commandes/{propre}", json={"livraison_annoncee": "2020-01-01"})
    client.patch(f"{URL}/{passee}", json={"livraison_annoncee": "2020-01-02"})
    client.patch("/api/dossiers/epreuve", json={"budget_ht": 5000})
    (organisme,) = client.get("/api/accueil").json()["organismes"]
    dossier = organisme["dossiers"][0]
    assert dossier["enveloppe_ht"] == 5000
    alertes = dossier["achats"]["alertes"]
    assert [(a["numero"], a["commune"], a["livraison_annoncee"]) for a in alertes] == [
        (propre, False, "2020-01-01"),
        (passee, True, "2020-01-02"),
    ]
    assert [p["projet"] for p in alertes[0]["projets"]] == ["beta"]
    assert {p["projet"] for p in alertes[1]["projets"]} == {PROJET, "beta"}
    assert all(a["en_retard"] and not a["a_receptionner"] for a in alertes)
    identifiant = creer_compte(app, "equipe@ecole.test", "contributeur", permissions=("achats",))
    conn = _comptes(app)
    try:
        hierarchie.add_responsable(conn, SERVEUR, "epreuve", identifiant)
    finally:
        conn.close()
    (organisme,) = connecter(app, "equipe@ecole.test").get("/api/accueil").json()["organismes"]
    assert [a["numero"] for a in organisme["dossiers"][0]["achats"]["alertes"]] == [passee]
