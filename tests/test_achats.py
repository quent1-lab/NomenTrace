"""Achats et stock : réception, mouvements, lien avec le montage des ensembles."""

from pathlib import Path

from fastapi.testclient import TestClient


def _commande_deux_lignes(client: TestClient) -> tuple[str, list[int]]:
    commande = client.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()
    numero = commande["numero"]
    lignes = []
    for composant, qte, pu in (("ESSAI-TR-001", 4, 1.13), ("ESSAI-ALI-006", 1, 30.7)):
        corps = {"composant_id": composant, "qte_commandee": qte, "pu_ht_devis": pu}
        lignes.append(client.post(f"/api/commandes/{numero}/lignes", json=corps).json()["id"])
    return numero, lignes


def _stock(client: TestClient, composant: str) -> int:
    return client.get(f"/api/composants/{composant}").json()["composant"]["stock_actuel"]


def test_passage_en_commande_engage_et_marque_les_lignes(client_essai: TestClient) -> None:
    numero, _ = _commande_deux_lignes(client_essai)
    assert client_essai.get("/api/pilotage").json()["montant_engage_ht"] == 0
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    assert client_essai.get("/api/pilotage").json()["montant_engage_ht"] == 35.22
    lignes = client_essai.get(f"/api/commandes/{numero}/lignes").json()
    assert {ligne["statut_ligne"] for ligne in lignes} == {"Commandee"}
    assert client_essai.get(f"/api/commandes/{numero}").json()["date_commande"] is not None


def test_reception_refusee_avant_commande(client_essai: TestClient) -> None:
    numero, lignes = _commande_deux_lignes(client_essai)
    corps = {"lignes": [{"id": lignes[0], "qte": 1, "qte_recue_lue": 0}]}
    reponse = client_essai.post(f"/api/commandes/{numero}/reception", json=corps)
    assert reponse.status_code == 400
    assert "statut Commande" in reponse.json()["erreur"]


def test_reception_partielle_puis_complete(client_essai: TestClient) -> None:
    numero, lignes = _commande_deux_lignes(client_essai)
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    corps = {
        "date": "2026-10-02",
        "emplacement": "Armoire A",
        "lignes": [{"id": lignes[0], "qte": 3, "qte_recue_lue": 0}],
    }
    resultat = client_essai.post(f"/api/commandes/{numero}/reception", json=corps).json()
    assert resultat["commande"]["statut"] == "Livre partiel"
    assert _stock(client_essai, "ESSAI-TR-001") == 3
    mouvements = client_essai.get("/api/mouvements?composant=ESSAI-TR-001").json()
    assert len(mouvements) == 1
    assert mouvements[0]["type_mouvement"] == "Reception achat"
    assert mouvements[0]["commande_numero"] == numero
    reste = {
        "lignes": [
            {"id": lignes[0], "qte": 1, "qte_recue_lue": 3},
            {"id": lignes[1], "qte": 1, "qte_recue_lue": 0},
        ]
    }
    resultat = client_essai.post(f"/api/commandes/{numero}/reception", json=reste).json()
    assert resultat["commande"]["statut"] == "Livre"
    assert resultat["commande"]["date_reception_reelle"] is not None
    assert _stock(client_essai, "ESSAI-TR-001") == 4
    assert (
        client_essai.get("/api/composants/ESSAI-TR-001").json()["composant"]["avancement"] == "Recu"
    )
    assert len(client_essai.get("/api/mouvements?type_mouvement=Reception achat").json()) == 3


def test_reception_excedentaire_signalee(client_essai: TestClient) -> None:
    numero, lignes = _commande_deux_lignes(client_essai)
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    corps = {"lignes": [{"id": lignes[1], "qte": 2, "qte_recue_lue": 0}]}
    resultat = client_essai.post(f"/api/commandes/{numero}/reception", json=corps).json()
    assert len(resultat["avertissements"]) == 1
    assert _stock(client_essai, "ESSAI-ALI-006") == 2


def test_sortie_montage_alimente_le_montage(client_essai: TestClient) -> None:
    client_essai.post("/api/ensembles", json={"code": "NACELLE", "nom": "Nacelle"})
    client_essai.post(
        "/api/ensembles/NACELLE/affectations", json={"composant_id": "ESSAI-TR-001", "qte": 3}
    )
    entree = {
        "date": "2026-10-05",
        "composant_id": "ESSAI-TR-001",
        "type_mouvement": "Pret",
        "qte": 4,
    }
    assert client_essai.post("/api/mouvements", json=entree).json()["mouvement"]["sens"] == "Entree"
    sortie = {
        "date": "2026-10-06",
        "composant_id": "ESSAI-TR-001",
        "type_mouvement": "Sortie montage",
        "qte": 2,
        "ensemble_code": "NACELLE",
    }
    resultat = client_essai.post("/api/mouvements", json=sortie).json()
    assert resultat["avertissements"] == []
    assert _stock(client_essai, "ESSAI-TR-001") == 2
    ligne = client_essai.get("/api/ensembles/NACELLE/composants").json()[0]
    assert (ligne["qte_montee"], ligne["reste_a_monter"]) == (2, 1)
    assert client_essai.get("/api/ensembles/NACELLE").json()["nb_pieces_montees"] == 2


def test_sens_impose_par_le_type(client_essai: TestClient) -> None:
    mouvement = {
        "date": "2026-10-05",
        "composant_id": "ESSAI-TR-001",
        "type_mouvement": "Perte ou casse",
        "sens": "Entree",
        "qte": 1,
    }
    reponse = client_essai.post("/api/mouvements", json=mouvement)
    assert reponse.status_code == 400
    assert "sortie" in reponse.json()["erreur"]


def test_inventaire_exige_un_sens(client_essai: TestClient) -> None:
    mouvement = {
        "date": "2026-10-05",
        "composant_id": "ESSAI-TR-001",
        "type_mouvement": "Inventaire",
        "qte": 1,
    }
    assert client_essai.post("/api/mouvements", json=mouvement).status_code == 400


def test_stock_negatif_refuse(client_essai: TestClient) -> None:
    mouvement = {
        "date": "2026-10-05",
        "composant_id": "ESSAI-TR-002",
        "type_mouvement": "Perte ou casse",
        "qte": 1,
    }
    reponse = client_essai.post("/api/mouvements", json=mouvement)
    assert reponse.status_code == 400
    assert "Pas assez de ESSAI-TR-002 en stock" in reponse.json()["erreur"]
    assert client_essai.get("/api/stock").json() == []


def test_montage_sans_affectation_signale(client_essai: TestClient) -> None:
    client_essai.post("/api/ensembles", json={"code": "MAT", "nom": "Mât"})
    entree = {
        "date": "2026-10-05",
        "composant_id": "ESSAI-BMP-001",
        "type_mouvement": "Inventaire",
        "sens": "Entree",
        "qte": 1,
    }
    client_essai.post("/api/mouvements", json=entree)
    mouvement = {
        "date": "2026-10-05",
        "composant_id": "ESSAI-BMP-001",
        "type_mouvement": "Sortie montage",
        "qte": 1,
        "ensemble_code": "MAT",
    }
    resultat = client_essai.post("/api/mouvements", json=mouvement).json()
    assert any("n'est pas affecté" in a for a in resultat["avertissements"])


def test_lignes_indiquent_les_ensembles_en_attente(client_essai: TestClient) -> None:
    client_essai.post("/api/ensembles", json={"code": "NACELLE", "nom": "Nacelle"})
    client_essai.post(
        "/api/ensembles/NACELLE/affectations", json={"composant_id": "ESSAI-TR-001", "qte": 3}
    )
    numero, _ = _commande_deux_lignes(client_essai)
    lignes = client_essai.get(f"/api/commandes/{numero}/lignes").json()
    assert lignes[0]["ensembles"] == [{"code": "NACELLE", "qte": 3}]
    assert lignes[1]["ensembles"] == []


# --- Ajout à une commande des composants arrivés après la demande (ACH-06) -----------------------


def _devis_mouser(client: TestClient, composants: list[str], statut: str = "Devis demande") -> str:
    numero = client.post(
        "/api/commandes", json={"fournisseur_nom": "Mouser", "type": "Devis", "statut": statut}
    ).json()["numero"]
    for composant in composants:
        ligne = {"composant_id": composant, "qte_commandee": 1}
        assert client.post(f"/api/commandes/{numero}/lignes", json=ligne).status_code == 201
    return numero


def test_candidats_portent_le_lien_produit(client_essai: TestClient) -> None:
    """Les listes à cocher affichent le lien produit à côté de l'identifiant."""
    lien = "https://exemple.test/produit"
    corps = {"lien_produit": lien}
    assert client_essai.patch("/api/composants/ESSAI-TR-001", json=corps).status_code == 200
    numero = _devis_mouser(client_essai, ["ESSAI-AGI-003"])
    commande = client_essai.get(f"/api/commandes/{numero}/candidats").json()
    assert {c["id"]: c for c in commande}["ESSAI-TR-001"]["lien_produit"] == lien
    devis = client_essai.get("/api/demandes-devis").json()
    lignes = {c["id"]: c for g in devis["fournisseurs"] for c in g["lignes"]}
    assert lignes["ESSAI-TR-001"]["lien_produit"] == lien


def test_candidats_du_fournisseur_absents_de_la_commande(client_essai: TestClient) -> None:
    numero = _devis_mouser(client_essai, ["ESSAI-AGI-003"])
    autre = _devis_mouser(client_essai, ["ESSAI-TR-001"])
    reponse = client_essai.get(f"/api/commandes/{numero}/candidats")
    assert reponse.status_code == 200, reponse.text
    candidats = {c["id"]: c for c in reponse.json()}
    # Mouser seulement, sans le composant déjà dans la commande.
    assert set(candidats) == {"ESSAI-ALI-006", "ESSAI-TR-001"}
    assert candidats["ESSAI-ALI-006"]["reste_a_commander"] == 1
    assert candidats["ESSAI-ALI-006"]["demandes_ouvertes"] == []
    # Déjà demandé dans un autre devis en cours : signalé (l'écran le décoche).
    assert candidats["ESSAI-TR-001"]["demandes_ouvertes"] == [autre]


def test_ajout_de_plusieurs_lignes_tout_ou_rien(client_essai: TestClient) -> None:
    numero = _devis_mouser(client_essai, ["ESSAI-AGI-003"])
    lignes = [
        {"composant_id": "ESSAI-ALI-006", "qte_commandee": 1, "pu_ht_devis": 80.0},
        {"composant_id": "ESSAI-INCONNU", "qte_commandee": 2},
    ]
    reponse = client_essai.post(f"/api/commandes/{numero}/lignes/lot", json={"lignes": lignes})
    assert reponse.status_code == 404
    assert len(client_essai.get(f"/api/commandes/{numero}/lignes").json()) == 1
    lignes[1]["composant_id"] = "ESSAI-TR-001"
    reponse = client_essai.post(f"/api/commandes/{numero}/lignes/lot", json={"lignes": lignes})
    assert reponse.status_code == 201, reponse.text
    ajoutees = client_essai.get(f"/api/commandes/{numero}/lignes").json()
    assert [(x["composant_id"], x["qte_commandee"]) for x in ajoutees] == [
        ("ESSAI-AGI-003", 1),
        ("ESSAI-ALI-006", 1),
        ("ESSAI-TR-001", 2),
    ]
    assert client_essai.get(f"/api/commandes/{numero}/candidats").json() == []


def test_ajout_a_une_commande_passee_ligne_commandee(client_essai: TestClient) -> None:
    numero = _devis_mouser(client_essai, ["ESSAI-AGI-003"])
    client_essai.patch(f"/api/commandes/{numero}", json={"type": "Commande", "statut": "Commande"})
    lignes = [{"composant_id": "ESSAI-ALI-006", "qte_commandee": 1}]
    assert (
        client_essai.post(f"/api/commandes/{numero}/lignes/lot", json={"lignes": lignes})
    ).status_code == 201
    ajoutee = client_essai.get(f"/api/commandes/{numero}/lignes").json()[-1]
    assert ajoutee["statut_ligne"] == "Commandee"


# --- Un statut de commande passée fait le type Commande (2026-10-28) -----------------------------


def test_statut_commande_sur_un_devis_engage(client_essai: TestClient) -> None:
    """Le 28/10 : un devis passé au statut « Commandé » restait de type Devis, donc non engagé,
    et ses composants étaient reproposés dans les demandes de devis."""
    numero = _devis_mouser(client_essai, ["ESSAI-ALI-006"])
    client_essai.patch(f"/api/commandes/{numero}/lignes/1", json={"pu_ht_devis": 30.7})
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    commande = client_essai.get(f"/api/commandes/{numero}").json()
    assert (commande["type"], commande["statut"]) == ("Commande", "Commande")
    assert abs(client_essai.get("/api/pilotage").json()["montant_engage_ht"] - 30.7) < 0.01
    candidats = client_essai.get("/api/demandes-devis").json()
    proposes = {c["id"] for g in candidats["fournisseurs"] for c in g["lignes"]}
    assert "ESSAI-ALI-006" not in proposes


def test_migration_rattrape_les_devis_au_statut_commande(tmp_path: Path) -> None:
    from backend import db
    from tests.jeu_essai import charger_jeu_essai

    anciennes = tmp_path / "migrations"
    anciennes.mkdir()
    for numero, fichier in db.list_migrations():
        if numero <= 26:
            (anciennes / fichier.name).write_bytes(fichier.read_bytes())
    conn = db.connect(tmp_path / "base.db")
    db.apply_migrations(conn, anciennes)
    charger_jeu_essai(conn)
    for numero, statut in (
        ("CMD-901", "Commande"),
        ("CMD-902", "Livre"),
        ("CMD-903", "Devis recu"),
    ):
        conn.execute(
            "INSERT INTO commande (numero, fournisseur_nom, type, statut) VALUES (?, 'Mouser',"
            " 'Devis', ?)",
            (numero, statut),
        )
        conn.execute(
            "INSERT INTO ligne_commande (commande_numero, composant_id, qte_commandee,"
            " pu_ht_devis) VALUES (?, 'ESSAI-ALI-006', 1, 30.7)",
            (numero,),
        )
    conn.commit()

    db.apply_migrations(conn)

    types = dict(conn.execute("SELECT numero, type FROM commande WHERE numero LIKE 'CMD-9%'"))
    assert types == {"CMD-901": "Commande", "CMD-902": "Commande", "CMD-903": "Devis"}
    lignes = dict(
        conn.execute(
            "SELECT commande_numero, statut_ligne FROM ligne_commande WHERE"
            " commande_numero LIKE 'CMD-9%'"
        )
    )
    assert lignes == {"CMD-901": "Commandee", "CMD-902": "Commandee", "CMD-903": "A commander"}
    traces = conn.execute(
        "SELECT cle_cible FROM journal WHERE table_cible = 'commande' AND champ = 'type'"
    ).fetchall()
    assert sorted(t[0] for t in traces) == ["CMD-901", "CMD-902"]
    conn.close()


def test_passage_manuel_a_livree_refuse_tant_que_des_lignes_restent(
    client_essai: TestClient,
) -> None:
    # Avant ACH-09, le statut passait à « Livrée » sans qu'aucune pièce n'entre en stock.
    numero, lignes = _commande_deux_lignes(client_essai)
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    reponse = client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Livre"})
    assert reponse.status_code == 400
    assert "réception" in reponse.json()["erreur"]
    assert client_essai.get(f"/api/commandes/{numero}").json()["statut"] == "Commande"
    assert _stock(client_essai, "ESSAI-TR-001") == 0
    # Toutes les lignes reçues : le statut suit seul ; une ligne annulée ne compte pas.
    client_essai.patch(
        f"/api/commandes/{numero}/lignes/{lignes[1]}", json={"statut_ligne": "Annulee"}
    )
    corps = {"lignes": [{"id": lignes[0], "qte": 4, "qte_recue_lue": 0}]}
    client_essai.post(f"/api/commandes/{numero}/reception", json=corps)
    assert client_essai.get(f"/api/commandes/{numero}").json()["statut"] == "Livre"


def test_reception_emplacement_par_ligne_et_recapitulatif(client_essai: TestClient) -> None:
    numero, lignes = _commande_deux_lignes(client_essai)
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    corps = {
        "emplacement": "Armoire A",
        "lignes": [
            {"id": lignes[0], "qte": 4, "qte_recue_lue": 0, "emplacement": "Tiroir 2"},
            {"id": lignes[1], "qte": 1, "qte_recue_lue": 0},
        ],
    }
    resultat = client_essai.post(f"/api/commandes/{numero}/reception", json=corps).json()
    entrees = {e["composant_id"]: e for e in resultat["entrees"]}
    assert entrees["ESSAI-TR-001"]["pieces"] == 4
    assert entrees["ESSAI-TR-001"]["emplacement"] == "Tiroir 2"
    assert entrees["ESSAI-TR-001"]["stock_actuel"] == _stock(client_essai, "ESSAI-TR-001") == 4
    # Sans emplacement propre, la ligne prend celui de la livraison.
    assert entrees["ESSAI-ALI-006"]["emplacement"] == "Armoire A"
    assert entrees["ESSAI-ALI-006"]["designation"]
    stock = {s["id"]: s for s in client_essai.get("/api/stock").json()}
    assert stock["ESSAI-TR-001"]["emplacement"] == "Tiroir 2"
    # Le dernier emplacement connu accompagne les lignes : la réception suivante le propose.
    ligne = client_essai.get(f"/api/commandes/{numero}/lignes").json()[0]
    assert ligne["emplacement_connu"] == "Tiroir 2"


def test_commande_a_receptionner(client_essai: TestClient) -> None:
    numero, lignes = _commande_deux_lignes(client_essai)
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})

    def commande() -> dict:
        return next(c for c in client_essai.get("/api/commandes").json() if c["numero"] == numero)

    # Commandée, rien d'annoncé : en attente normale, pas à réceptionner.
    assert commande()["a_receptionner"] == 0 and commande()["nb_lignes_a_recevoir"] == 2
    # Arrivée annoncée par le suivi de l'établissement (aujourd'hui) : à réceptionner.
    jour = client_essai.get(f"/api/commandes/{numero}").json()["date_commande"]
    client_essai.patch(f"/api/commandes/{numero}", json={"date_reception_annoncee": jour})
    assert commande()["a_receptionner"] == 1
    corps = {
        "lignes": [
            {"id": lignes[0], "qte": 4, "qte_recue_lue": 0},
            {"id": lignes[1], "qte": 1, "qte_recue_lue": 0},
        ]
    }
    client_essai.post(f"/api/commandes/{numero}/reception", json=corps)
    assert commande()["a_receptionner"] == 0 and commande()["nb_lignes_a_recevoir"] == 0
    # Une ligne ajoutée à une commande déjà livrée attend sa réception.
    ajout = {"composant_id": "ESSAI-TR-001", "qte_commandee": 1, "pu_ht_devis": 1.13}
    client_essai.post(f"/api/commandes/{numero}/lignes", json=ajout)
    assert commande()["statut"] == "Livre" and commande()["a_receptionner"] == 1
    assert client_essai.get(f"/api/commandes/{numero}").json()["a_receptionner"] == 1
