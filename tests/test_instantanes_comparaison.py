"""Comparaison de deux états du projet (PLA-02, étape 5).

Un instantané contre l'état actuel, ou deux instantanés : synthèse chiffrée lue dans les vues de
chaque base (règles d'aujourd'hui, l'instantané ancien étant lu sur sa copie migrée), puis
composants et tâches ajoutés, retirés ou modifiés, champ par champ.
"""

from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db
from tests.test_api import NOUVEAU_COMPOSANT
from tests.test_planning import _lot, _tache

PASSE = (date.today() - timedelta(days=30)).isoformat()
ADRESSE = "/api/planning/comparaison"


def _jalon_pris(client: TestClient, nom: str = "Revue") -> str:
    reponse = client.post("/api/planning/jalons", json={"nom": nom, "date": PASSE})
    assert reponse.status_code == 201, reponse.text
    jalon = reponse.json()["id"]
    assert client.post(f"/api/planning/jalons/{jalon}/instantane").status_code == 200
    return jalon


def _comparer(client: TestClient, **parametres: str) -> dict:
    reponse = client.get(ADRESSE, params=parametres)
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _vue(chemin_base: Path, sql: str) -> dict:
    conn = db.connect(chemin_base, creer=False)
    try:
        return db.fetch_one(conn, sql) or {}
    finally:
        conn.close()


def _par_id(lignes: list[dict]) -> dict[str, dict]:
    return {ligne["id"]: ligne for ligne in lignes}


def _changements(ligne: dict) -> dict[str, tuple]:
    return {c["champ"]: (c["avant"], c["apres"]) for c in ligne["changements"]}


def _ligne_synthese(resultat: dict, cle: str) -> dict:
    return next(ligne for ligne in resultat["synthese"] if ligne["cle"] == cle)


def test_composants_nouveaux_retires_modifies(client_essai: TestClient) -> None:
    jalon = _jalon_pris(client_essai)
    nouveau = client_essai.post("/api/composants", json=NOUVEAU_COMPOSANT).json()["id"]
    assert client_essai.post("/api/composants/ESSAI-ALI-006/archiver").status_code == 200
    avant = client_essai.get("/api/composants/ESSAI-TR-001").json()["composant"]
    reponse = client_essai.patch(
        "/api/composants/ESSAI-TR-001",
        json={"qte_besoin": avant["qte_besoin"] + 4, "fournisseur_nom": "Digikey"},
    )
    assert reponse.status_code == 200, reponse.text

    resultat = _comparer(client_essai, avant=jalon)
    composants = _par_id(resultat["composants"])
    assert composants[nouveau]["nature"] == "nouveau"
    assert composants[nouveau]["qte_besoin"] == 1
    assert composants["ESSAI-ALI-006"]["nature"] == "retire"
    assert composants["ESSAI-ALI-006"]["motif"] == "archive"
    modifie = composants["ESSAI-TR-001"]
    assert modifie["nature"] == "modifie"
    assert _changements(modifie) == {
        "qte_besoin": (avant["qte_besoin"], avant["qte_besoin"] + 4),
        "fournisseur_nom": (avant["fournisseur_nom"], "Digikey"),
    }
    # Rien d'autre n'a bougé : seules ces trois lignes apparaissent.
    assert set(composants) == {nouveau, "ESSAI-ALI-006", "ESSAI-TR-001"}


def test_ecart_de_prix_sous_le_centime_ignore(client_essai: TestClient) -> None:
    jalon = _jalon_pris(client_essai)
    fiche = client_essai.get("/api/composants/ESSAI-TR-001").json()["composant"]
    reponse = client_essai.patch(
        "/api/composants/ESSAI-TR-001", json={"pu_releve": fiche["pu_releve"] + 0.004}
    )
    assert reponse.status_code == 200, reponse.text
    assert _comparer(client_essai, avant=jalon)["composants"] == []


def test_synthese_lue_dans_les_vues_de_chaque_etat(
    client_essai: TestClient, chemin_base: Path
) -> None:
    pilotage_avant = _vue(chemin_base, "SELECT * FROM v_pilotage")
    jalon = _jalon_pris(client_essai)
    client_essai.post("/api/composants", json={**NOUVEAU_COMPOSANT, "pu_releve": 12.345})
    pilotage_apres = _vue(chemin_base, "SELECT * FROM v_pilotage")

    resultat = _comparer(client_essai, avant=jalon)
    assert resultat["avant"]["jalon_id"] == jalon
    assert resultat["apres"]["jalon_id"] is None
    nombre = _ligne_synthese(resultat, "nb_composants")
    assert nombre["avant"] == pilotage_avant["nb_composants"]
    assert nombre["apres"] == pilotage_avant["nb_composants"] + 1
    assert nombre["ecart"] == 1
    cout = _ligne_synthese(resultat, "cout_ht")
    assert cout["avant"] == round(pilotage_avant["cout_ht"], 2)
    assert cout["apres"] == round(pilotage_apres["cout_ht"], 2)
    # Écart en pleine précision, arrondi une seule fois à la réponse.
    assert cout["ecart"] == round(pilotage_apres["cout_ht"] - pilotage_avant["cout_ht"], 2)
    cles = [ligne["cle"] for ligne in resultat["synthese"]]
    assert cles == [
        "nb_composants",
        "cout_ht",
        "montant_engage_ht",
        "recu_ht",
        "estimation_finale_ht",
        "avancement_appro_pct",
        "avancement_planning_pct",
    ]


def test_avancement_sans_valeur_donne_un_ecart_vide(client_essai: TestClient) -> None:
    """Planning vide : avancement NULL des deux côtés, l'écart reste vide, pas 0."""
    jalon = _jalon_pris(client_essai)
    ligne = _ligne_synthese(_comparer(client_essai, avant=jalon), "avancement_planning_pct")
    assert ligne == {"cle": "avancement_planning_pct", "avant": None, "apres": None, "ecart": None}


def test_taches_dont_les_dates_ou_l_avancement_changent(client_essai: TestClient) -> None:
    lot = _lot(client_essai)
    tache = _tache(client_essai, lot, "2026-11-01", "2026-11-20")
    stable = _tache(client_essai, lot, "2026-11-02", "2026-11-10")
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.patch(
        f"/api/planning/taches/{tache}", json={"fin": "2026-11-27", "avancement": 50}
    )
    assert reponse.status_code == 200, reponse.text
    ajoutee = _tache(client_essai, lot, "2026-12-01", "2026-12-05")

    taches = _par_id(_comparer(client_essai, avant=jalon)["taches"])
    assert set(taches) == {tache, ajoutee}
    assert stable not in taches
    assert taches[ajoutee]["nature"] == "nouveau"
    assert _changements(taches[tache]) == {
        "fin": ("2026-11-20", "2026-11-27"),
        "avancement": (0, 50),
    }


def test_deux_instantanes(client_essai: TestClient) -> None:
    premier = _jalon_pris(client_essai, "Premier")
    nouveau = client_essai.post("/api/composants", json=NOUVEAU_COMPOSANT).json()["id"]
    second = _jalon_pris(client_essai, "Second")
    client_essai.post("/api/composants", json=NOUVEAU_COMPOSANT)

    resultat = _comparer(client_essai, avant=premier, apres=second)
    assert resultat["apres"]["jalon_id"] == second
    assert [c["id"] for c in resultat["composants"]] == [nouveau]


def test_composant_supprime_retire(client_essai: TestClient, chemin_base: Path) -> None:
    nouveau = client_essai.post("/api/composants", json=NOUVEAU_COMPOSANT).json()["id"]
    jalon = _jalon_pris(client_essai)
    corps = {"cles": [nouveau], "action": "supprimer", "simuler": False}
    assert client_essai.post("/api/nettoyage/composants", json=corps).json()["supprimes"] == [
        nouveau
    ]
    retire = _par_id(_comparer(client_essai, avant=jalon)["composants"])[nouveau]
    assert retire["nature"] == "retire"
    assert retire["motif"] == "supprime"


def test_instantane_ancien_lu_sur_sa_copie_migree(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    """Un instantané d'un schéma plus ancien se compare comme les autres (copie migrée)."""
    from tests.test_instantanes_lecture import _instantane_ancien

    jalon = _jalon_pris(client_essai)
    _instantane_ancien(dossier_data, code_projet, jalon, chemin_base)
    resultat = _comparer(client_essai, avant=jalon)
    assert _ligne_synthese(resultat, "estimation_finale_ht")["avant"] is not None


def test_jalon_sans_instantane_introuvable(client_essai: TestClient) -> None:
    reponse = client_essai.post("/api/planning/jalons", json={"nom": "Plus tard", "date": PASSE})
    jalon = reponse.json()["id"]
    assert client_essai.get(ADRESSE, params={"avant": jalon}).status_code == 404
    assert client_essai.get(ADRESSE, params={"avant": "../x"}).status_code == 404
    assert client_essai.get(ADRESSE).status_code == 422


def test_injoignable_depuis_un_instantane(client_essai: TestClient, code_projet: str) -> None:
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}{ADRESSE}", params={"avant": jalon})
    assert reponse.status_code == 404


def test_lecture_seule_sur_les_deux_bases(client_essai: TestClient, chemin_base: Path) -> None:
    jalon = _jalon_pris(client_essai)
    journal_avant = _vue(chemin_base, "SELECT COUNT(*) AS n FROM journal")["n"]
    _comparer(client_essai, avant=jalon)
    assert _vue(chemin_base, "SELECT COUNT(*) AS n FROM journal")["n"] == journal_avant
