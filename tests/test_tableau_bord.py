"""Tableau de bord : état du projet et liste « À traiter » sans ligne à zéro (INT-07)."""

from fastapi.testclient import TestClient

from backend.services.tableau_bord import get_phase


def test_etat_selon_l_avancement() -> None:
    assert get_phase({"nb_composants": 0}) == "demarrage"
    assert get_phase({"nb_composants": 3, "nb_commandes_engagees": 0}) == "chiffrage"
    ouvert = {"nb_composants": 3, "nb_commandes_engagees": 1, "nb_achats_ouverts": 2}
    assert get_phase(ouvert) == "achats"
    assert get_phase({**ouvert, "nb_achats_ouverts": 0}) == "montage"


def test_projet_vide_en_demarrage(client: TestClient) -> None:
    tableau = client.get("/api/tableau-bord").json()
    assert tableau["phase"] == "demarrage"
    assert tableau["a_traiter"]["points"] == []
    assert tableau["demarrage"]["composants"] == 0


def test_jeu_d_essai_en_chiffrage_puis_achats(client_essai: TestClient) -> None:
    tableau = client_essai.get("/api/tableau-bord").json()
    assert tableau["phase"] == "chiffrage"
    assert all(p["nombre"] > 0 for p in tableau["a_traiter"]["points"])
    numero = client_essai.post("/api/commandes", json={"fournisseur_nom": "Mouser"}).json()[
        "numero"
    ]
    ligne = {"composant_id": "ESSAI-TR-001", "qte_commandee": 1, "pu_ht_devis": 10}
    client_essai.post(f"/api/commandes/{numero}/lignes", json=ligne)
    client_essai.patch(
        f"/api/commandes/{numero}",
        json={
            "statut": "Commande",
            "date_commande": "2026-01-05",
            "livraison_annoncee": "2026-01-10",
        },
    )
    tableau = client_essai.get("/api/tableau-bord", params={}).json()
    assert tableau["phase"] == "achats"
    cles = [p["cle"] for p in tableau["a_traiter"]["points"]]
    assert cles[0] == "retard"
    retard = tableau["a_traiter"]["points"][0]
    assert retard["details"][0]["lien"] == f"/achats/{numero}"
    assert retard["details"][0]["valeur"].endswith(" j")
    assert "a_commander" in cles
    assert tableau["depenses"][-1]["cumul"] == 10.0


def test_filtre_a_commander(client_essai: TestClient) -> None:
    tous = client_essai.get("/api/composants").json()
    a_commander = client_essai.get("/api/composants", params={"a_commander": 1}).json()
    assert 0 < len(a_commander) < len(tous)
    assert all(c["avancement"] == "A commander" for c in a_commander)


def test_libelle_au_singulier_pour_un_seul_element() -> None:
    """« 1 commandes en retard » se lisait sur l'accueil : un seul élément, libellé au singulier."""
    from backend.services import tableau_bord_a_traiter as a_traiter

    un = a_traiter._point("retard", "alerte", "commandes en retard", "/achats", [], 1)
    deux = a_traiter._point("retard", "alerte", "commandes en retard", "/achats", [], 2)
    assert un["libelle"] == "commande en retard"
    assert deux["libelle"] == "commandes en retard"
    for pluriel in a_traiter.SINGULIERS:
        assert a_traiter._point("x", "info", pluriel, "/", [], 1)["libelle"] != pluriel
