"""Export Excel de la comparaison de deux états du projet (fin de PLA-02).

Trois feuilles (Synthèse, Composants, Tâches), une ligne par champ changé, tout exporté ;
aucune cellule n'est une formule ; route en lecture, absente sous l'adresse d'un instantané.
"""

import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tests.test_api import NOUVEAU_COMPOSANT
from tests.test_instantanes_comparaison import _jalon_pris

ADRESSE = "/api/planning/comparaison/export"


def _classeur(client: TestClient, **parametres: str):
    reponse = client.get(ADRESSE, params=parametres)
    assert reponse.status_code == 200, reponse.text
    assert reponse.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "nomentrace_comparaison_" in reponse.headers["content-disposition"]
    return load_workbook(io.BytesIO(reponse.content))


def _lignes(feuille) -> list[tuple]:
    return [tuple(r) for r in feuille.iter_rows(min_row=2, values_only=True)]


def test_trois_feuilles_et_une_ligne_par_champ_change(client_essai: TestClient) -> None:
    jalon = _jalon_pris(client_essai)
    nouveau = client_essai.post("/api/composants", json=NOUVEAU_COMPOSANT).json()["id"]
    assert client_essai.post("/api/composants/ESSAI-ALI-006/archiver").status_code == 200
    avant = client_essai.get("/api/composants/ESSAI-TR-001").json()["composant"]
    reponse = client_essai.patch(
        "/api/composants/ESSAI-TR-001",
        json={"qte_besoin": avant["qte_besoin"] + 4, "fournisseur_nom": "Digikey"},
    )
    assert reponse.status_code == 200, reponse.text

    classeur = _classeur(client_essai, avant=jalon)
    assert classeur.sheetnames == ["Synthèse", "Composants", "Tâches"]
    composants = _lignes(classeur["Composants"])
    tr = [ligne for ligne in composants if ligne[0] == "ESSAI-TR-001"]
    assert sorted((ligne[3], ligne[4], ligne[5]) for ligne in tr) == sorted(
        [
            ("Besoin", avant["qte_besoin"], avant["qte_besoin"] + 4),
            ("Fournisseur", avant["fournisseur_nom"], "Digikey"),
        ]
    )
    assert all(ligne[2] == "Modifié" for ligne in tr)
    assert [ligne[2] for ligne in composants if ligne[0] == nouveau] == ["Nouveau"]
    assert [ligne[2] for ligne in composants if ligne[0] == "ESSAI-ALI-006"] == ["Retiré (archivé)"]
    assert len(composants) == 4

    synthese = classeur["Synthèse"]
    entetes = {synthese.cell(r, 1).value: r for r in range(1, synthese.max_row + 1)}
    assert synthese.cell(entetes["Avant"], 2).value.startswith("Revue, instantané du ")
    assert synthese.cell(entetes["Maintenant"], 2).value.startswith("Aujourd'hui, ")
    rang = entetes["Composants"]
    nb_avant, nb_apres, ecart = (synthese.cell(rang, c).value for c in (2, 3, 4))
    assert nb_apres - nb_avant == ecart == 0  # un nouveau, un archivé


def test_aucune_formule_et_designation_en_texte(client_essai: TestClient) -> None:
    jalon = _jalon_pris(client_essai)
    piege = {**NOUVEAU_COMPOSANT, "designation": '=HYPERLINK("x")'}
    reponse = client_essai.post("/api/composants", json=piege)
    assert reponse.status_code == 201, reponse.text
    classeur = _classeur(client_essai, avant=jalon)
    for feuille in classeur.worksheets:
        for rangee in feuille.iter_rows():
            for cellule in rangee:
                assert cellule.data_type != "f", (feuille.title, cellule.coordinate)


def test_deux_instantanes_et_erreurs(client_essai: TestClient) -> None:
    premier = _jalon_pris(client_essai)
    second = _jalon_pris(client_essai, "Fin d'année")
    classeur = _classeur(client_essai, avant=premier, apres=second)
    entetes = [c.value for c in classeur["Synthèse"]["A"]]
    assert "Après" in entetes and "Maintenant" not in entetes
    assert client_essai.get(ADRESSE, params={"avant": "JAL-999"}).status_code == 404
    assert client_essai.get(ADRESSE, params={"avant": "../x"}).status_code == 404


def test_absente_sous_l_adresse_d_un_instantane(client_essai: TestClient, code_projet: str) -> None:
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}{ADRESSE}", params={"avant": jalon})
    assert reponse.status_code == 404
