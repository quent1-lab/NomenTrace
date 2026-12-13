"""Attribut « sans objet » pour un composant (migration 046) : saisie, lecture, calculs,
filtres, obligatoire, export et import, modification en masse, reclassement."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend import db
from tests.test_attributs import _creer_attribut, _saisir
from tests.test_import import _appliquer, _decisions_par_defaut, _deposer, _lignes, _modifier

C1, C2, C3 = "ESSAI-ALI-001", "ESSAI-ALI-003", "ESSAI-ALI-006"
SANS_OBJET = {"sans_objet": True}


@pytest.fixture
def client_puissance(client_essai: TestClient) -> TestClient:
    """Puissance (W) : C1 vaut 10 W, C2 est sans objet, C3 n'a rien."""
    _creer_attribut(client_essai, "Puissance", "nombre", "W")
    assert _saisir(client_essai, C1, puissance=10).status_code == 200
    assert _saisir(client_essai, C2, puissance=SANS_OBJET).status_code == 200
    return client_essai


def _fiche(client: TestClient, identifiant: str) -> dict:
    return client.get(f"/api/composants/{identifiant}").json()


def test_saisie_lecture_et_effacement(client_puissance: TestClient) -> None:
    fiche = _fiche(client_puissance, C2)
    assert fiche["attributs"] == {}
    assert fiche["sans_objet"] == ["puissance"]
    historique = [j for j in fiche["historique"] if j["table_cible"] == "composant_attribut"]
    assert historique[0]["nouvelle_valeur"] == "sans objet"
    # Une valeur remplace le sans objet, null l'efface.
    assert _saisir(client_puissance, C2, puissance="5 W").status_code == 200
    assert _fiche(client_puissance, C2)["attributs"] == {"puissance": 5}
    assert _saisir(client_puissance, C2, puissance=SANS_OBJET).status_code == 200
    assert _saisir(client_puissance, C2, puissance=None).status_code == 200
    fiche = _fiche(client_puissance, C2)
    assert (fiche["attributs"], fiche["sans_objet"]) == ({}, [])


def test_liste_des_composants(client_puissance: TestClient) -> None:
    lignes = {c["id"]: c for c in client_puissance.get("/api/composants").json()}
    assert lignes[C2]["sans_objet"] == ["puissance"]
    assert lignes[C1]["attributs"] == {"puissance": 10}


def test_texte_sans_objet_reste_un_texte(client_essai: TestClient) -> None:
    """Un attribut texte peut valoir « sans objet » : ce n'est pas le marqueur."""
    _creer_attribut(client_essai, "Remarque", "texte")
    assert _saisir(client_essai, C1, remarque="sans objet").status_code == 200
    fiche = _fiche(client_essai, C1)
    assert (fiche["attributs"], fiche["sans_objet"]) == ({"remarque": "sans objet"}, [])


def test_repartition_et_calcul(client_puissance: TestClient) -> None:
    repartition = client_puissance.get("/api/attributs/puissance/repartition").json()
    assert repartition["sans_objet"]["nb_composants"] == 1
    total = sum(v["nb_composants"] for v in repartition["valeurs"])
    nb = (
        total
        + repartition["non_renseigne"]["nb_composants"]
        + repartition["sans_objet"]["nb_composants"]
    )
    calcul = client_puissance.get("/api/attributs/puissance/calcul").json()
    assert (calcul["nb_renseignes"], calcul["nb_sans_objet"]) == (1, 1)
    assert calcul["nb_non_renseignes"] == nb - 2


def test_filtres(client_puissance: TestClient) -> None:
    def ids(filtre: str) -> set[str]:
        lignes = client_puissance.get("/api/composants", params={"attr": filtre}).json()
        return {c["id"] for c in lignes}

    assert ids("puissance:renseigne") == {C1}
    assert ids("puissance:sans_objet") == {C2}
    vides = ids("puissance:vide")
    assert C3 in vides and C1 not in vides and C2 not in vides


def test_sans_objet_satisfait_un_attribut_obligatoire(client_puissance: TestClient) -> None:
    assert client_puissance.patch("/api/attributs/puissance", json={"obligatoire": 1}).status_code
    assert _saisir(client_puissance, C3, puissance=SANS_OBJET).status_code == 200
    controles = client_puissance.get("/api/nettoyage/composants").json()["composants"]
    ligne = next(c for c in controles if c["id"] == C2)
    assert "Puissance" not in str(ligne)


def test_export_puis_import(client_puissance: TestClient) -> None:
    """Exporté « sans objet », relu tel quel : aucun écart ; posé par une cellule, appliqué."""
    contenu = client_puissance.get("/api/blocs/ALI/modele").content
    feuille = load_workbook(io.BytesIO(contenu))["Composants"]
    entetes = [c.value for c in feuille[1]]
    colonne = entetes.index("Puissance (W)") + 1
    ids = [feuille.cell(r, entetes.index("ID") + 1).value for r in range(2, feuille.max_row + 1)]
    assert feuille.cell(ids.index(C2) + 2, colonne).value == "sans objet"

    contenu = _modifier(contenu, C3, "Puissance (W)", "Sans objet")
    depot = _deposer(client_puissance, [("ALI.xlsx", contenu)])
    modifies = {
        ligne["composant_id"]: ligne["donnees"]["differences"]
        for ligne in _lignes(depot, "MODIFIE")
    }
    assert C2 not in modifies
    assert modifies[C3] == {"attr:puissance": {"actuel": None, "propose": SANS_OBJET}}
    resultat = _appliquer(client_puissance, depot, _decisions_par_defaut(depot))
    assert resultat["refus"] == []
    assert _fiche(client_puissance, C3)["sans_objet"] == ["puissance"]


def test_modification_en_masse(client_puissance: TestClient) -> None:
    corps = {"ids": [C1, C3], "attributs": {"puissance": SANS_OBJET}, "simuler": False}
    recap = client_puissance.post("/api/composants/lot/modification", json=corps)
    assert recap.status_code == 200, recap.text
    assert recap.json()["applique"]
    ecart = next(e for e in recap.json()["detail"] if e["id"] == C1)
    assert (ecart["avant"], ecart["apres"]) == (10, "sans objet")
    assert _fiche(client_puissance, C1)["sans_objet"] == ["puissance"]


def test_reclassement_garde_le_sans_objet(client_puissance: TestClient) -> None:
    """Avant le correctif, le reclassement recopiait la ligne sans sa colonne sans_objet et
    la base la refusait."""
    reponse = client_puissance.post(f"/api/composants/{C2}/reclasser", json={"bloc_code": "TR"})
    assert reponse.status_code in (200, 201), reponse.text
    assert _fiche(client_puissance, reponse.json()["id"])["sans_objet"] == ["puissance"]


def test_migration_garde_les_valeurs_sur_un_projet_au_verrou_pose(tmp_path: Path) -> None:
    from tests.jeu_essai import charger_jeu_essai

    anciennes = tmp_path / "migrations"
    anciennes.mkdir()
    for numero, fichier in db.list_migrations():
        if numero <= 45:
            (anciennes / fichier.name).write_bytes(fichier.read_bytes())
    conn = db.connect(tmp_path / "base.db")
    db.apply_migrations(conn, anciennes)
    charger_jeu_essai(conn)
    conn.execute("INSERT INTO attribut (code, libelle, type) VALUES ('masse', 'Masse', 'nombre')")
    conn.execute(
        "INSERT INTO composant_attribut (composant_id, attribut_code, valeur_nombre)"
        " VALUES (?, 'masse', 12)",
        (C1,),
    )
    conn.execute("UPDATE reglages_imposes SET actif = 1, dossier = 'D1' WHERE id = 1")
    conn.commit()

    db.apply_migrations(conn)

    assert db.get_version_schema(conn) >= 46
    ligne = db.fetch_one(conn, "SELECT * FROM composant_attribut WHERE composant_id = ?", (C1,))
    assert (ligne["valeur_nombre"], ligne["sans_objet"]) == (12, 0)
    with pytest.raises(Exception, match="CHECK"):
        conn.execute(
            "INSERT INTO composant_attribut (composant_id, attribut_code, valeur_nombre,"
            " sans_objet) VALUES (?, 'masse', 3, 1)",
            (C2,),
        )
    conn.close()
