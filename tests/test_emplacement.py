"""Emplacement porté par le composant et inventaire d'un emplacement (migration 045, INT-08)."""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_achats import _commande_deux_lignes

COMPOSANT = {
    "bloc_code": "ALI",
    "fonction": "Essai",
    "designation": "Pièce d'essai",
    "mode_appro": "Achat",
    "qte_besoin": 4,
}


def _creer(client: TestClient, disponible: int = 0) -> str:
    return client.post("/api/composants", json={**COMPOSANT, "qte_disponible": disponible}).json()[
        "id"
    ]


def _composant(client: TestClient, identifiant: str) -> dict:
    return client.get(f"/api/composants/{identifiant}").json()["composant"]


def _mouvement(client: TestClient, identifiant: str, type_mouvement: str, qte: int, **autres):
    corps = {"date": "2026-12-13", "composant_id": identifiant, "qte": qte, **autres}
    return client.post("/api/mouvements", json={**corps, "type_mouvement": type_mouvement})


def _nb_mouvements(client: TestClient, identifiant: str) -> int:
    """Mouvements saisis, hors stock initial (tenu par qte_disponible)."""
    mouvements = client.get("/api/mouvements", params={"composant": identifiant}).json()
    return sum(m["type_mouvement"] != "Stock initial" for m in mouvements)


# --- Ranger -----------------------------------------------------------------------------------


def test_ranger_change_l_emplacement_sans_mouvement(client_essai: TestClient) -> None:
    a, b = _creer(client_essai, 3), _creer(client_essai, 5)

    reponse = client_essai.post(
        "/api/stock/ranger", json={"composants": [a, b], "emplacement": "  Armoire 1  "}
    )

    assert reponse.status_code == 200
    assert reponse.json()["modifies"] == [a, b]
    assert _composant(client_essai, a)["emplacement"] == "Armoire 1"
    stock = {ligne["id"]: ligne for ligne in client_essai.get("/api/stock").json()}
    assert (stock[a]["emplacement"], stock[a]["stock_actuel"]) == ("Armoire 1", 3)
    assert _nb_mouvements(client_essai, a) == 0
    rangements = client_essai.get("/api/stock/rangements").json()
    assert rangements[0]["emplacement"] == "Armoire 1"
    assert rangements[0]["composants"] == sorted([a, b])


def test_ranger_vide_retire_l_emplacement(client_essai: TestClient) -> None:
    a = _creer(client_essai, 3)
    client_essai.post("/api/stock/ranger", json={"composants": [a], "emplacement": "Bac"})

    client_essai.post("/api/stock/ranger", json={"composants": [a], "emplacement": " "})

    assert _composant(client_essai, a)["emplacement"] is None


def test_ranger_un_archive_refuse_tout(client_essai: TestClient) -> None:
    a, b = _creer(client_essai), _creer(client_essai)
    client_essai.post(f"/api/composants/{b}/archiver")

    reponse = client_essai.post(
        "/api/stock/ranger", json={"composants": [a, b], "emplacement": "Bac"}
    )

    assert reponse.status_code == 404
    assert _composant(client_essai, a)["emplacement"] is None


def test_composant_range_a_stock_nul_reste_dans_l_etat(client_essai: TestClient) -> None:
    a, b = _creer(client_essai, 0), _creer(client_essai, 0)
    client_essai.post("/api/stock/ranger", json={"composants": [a], "emplacement": "Bac"})

    identifiants = {ligne["id"] for ligne in client_essai.get("/api/stock").json()}

    assert a in identifiants
    assert b not in identifiants


# --- Mouvements -------------------------------------------------------------------------------


def test_entree_avec_emplacement_range_le_composant(client_essai: TestClient) -> None:
    a = _creer(client_essai, 2)
    client_essai.post("/api/stock/ranger", json={"composants": [a], "emplacement": "Bac A"})

    _mouvement(client_essai, a, "Inventaire", 1, sens="Entree", emplacement=" Bac B ")

    assert _composant(client_essai, a)["emplacement"] == "Bac B"


def test_sortie_ou_emplacement_vide_ne_deplace_pas(client_essai: TestClient) -> None:
    a = _creer(client_essai, 5)
    client_essai.post("/api/stock/ranger", json={"composants": [a], "emplacement": "Bac A"})

    _mouvement(client_essai, a, "Perte ou casse", 1, emplacement="Établi")
    _mouvement(client_essai, a, "Inventaire", 1, sens="Entree", emplacement="  ")

    assert _composant(client_essai, a)["emplacement"] == "Bac A"


def test_reception_ligne_range_livraison_seulement_si_vide(client_essai: TestClient) -> None:
    numero, lignes = _commande_deux_lignes(client_essai)
    client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    client_essai.post(
        "/api/stock/ranger", json={"composants": ["ESSAI-TR-001"], "emplacement": "Bac A"}
    )

    corps = {
        "date": "2026-12-13",
        "emplacement": "Quai",
        "lignes": [
            {"id": lignes[0], "qte": 1, "qte_recue_lue": 0},
            {"id": lignes[1], "qte": 1, "qte_recue_lue": 0},
        ],
    }
    assert client_essai.post(f"/api/commandes/{numero}/reception", json=corps).status_code == 200

    # La livraison ne déplace pas un composant déjà rangé, mais range celui qui ne l'était pas.
    assert _composant(client_essai, "ESSAI-TR-001")["emplacement"] == "Bac A"
    assert _composant(client_essai, "ESSAI-ALI-006")["emplacement"] == "Quai"
    proposes = client_essai.get(f"/api/commandes/{numero}/lignes").json()
    assert {ligne["emplacement_connu"] for ligne in proposes} == {"Bac A", "Quai"}

    corps = {"lignes": [{"id": lignes[0], "qte": 1, "qte_recue_lue": 1, "emplacement": "Bac C"}]}
    client_essai.post(f"/api/commandes/{numero}/reception", json=corps)
    assert _composant(client_essai, "ESSAI-TR-001")["emplacement"] == "Bac C"


# --- Inventaire -------------------------------------------------------------------------------


def _inventaire(client: TestClient, *comptes: tuple[str, int, int]):
    corps = {
        "date": "2026-12-13",
        "comptes": [
            {"composant_id": c, "qte_comptee": compte, "stock_lu": lu} for c, compte, lu in comptes
        ],
    }
    return client.post("/api/stock/inventaire", json=corps)


def test_inventaire_ecrit_les_ecarts_seulement(client_essai: TestClient) -> None:
    a, b, c = _creer(client_essai, 10), _creer(client_essai, 4), _creer(client_essai, 0)

    reponse = _inventaire(client_essai, (a, 7, 10), (b, 4, 4), (c, 2, 0))

    assert reponse.status_code == 201
    crees = {m["composant_id"]: (m["sens"], m["qte"]) for m in reponse.json()["mouvements"]}
    assert crees == {a: ("Sortie", 3), c: ("Entree", 2)}
    assert [_composant(client_essai, i)["stock_actuel"] for i in (a, b, c)] == [7, 4, 2]
    assert _nb_mouvements(client_essai, b) == 0


def test_inventaire_refuse_si_le_stock_a_bouge(client_essai: TestClient) -> None:
    a, b = _creer(client_essai, 10), _creer(client_essai, 4)
    # Un autre poste sort 2 pièces pendant le comptage.
    _mouvement(client_essai, a, "Perte ou casse", 2)

    reponse = _inventaire(client_essai, (b, 3, 4), (a, 10, 10))

    assert reponse.status_code == 409
    # Tout ou rien : l'écart de b n'est pas écrit non plus.
    assert _composant(client_essai, b)["stock_actuel"] == 4
    assert _composant(client_essai, a)["stock_actuel"] == 8


def test_inventaire_refuse_un_composant_compte_deux_fois(client_essai: TestClient) -> None:
    a = _creer(client_essai, 3)

    reponse = _inventaire(client_essai, (a, 2, 3), (a, 1, 3))

    assert reponse.status_code == 400
    assert _composant(client_essai, a)["stock_actuel"] == 3


# --- Migration --------------------------------------------------------------------------------


def test_migration_reprend_le_dernier_emplacement_des_mouvements(tmp_path: Path) -> None:
    from backend import db
    from tests.jeu_essai import charger_jeu_essai

    anciennes = tmp_path / "migrations"
    anciennes.mkdir()
    for numero, fichier in db.list_migrations():
        if numero <= 44:
            (anciennes / fichier.name).write_bytes(fichier.read_bytes())
    conn = db.connect(tmp_path / "base.db")
    db.apply_migrations(conn, anciennes)
    charger_jeu_essai(conn)
    conn.execute("DELETE FROM mouvement_stock")
    # TR-001 : le plus récent par date, puis par id ; un emplacement vide ne compte pas.
    for date, emplacement in (
        ("2026-12-01", "Ancien"),
        ("2026-12-05", " Bac A "),
        ("2026-12-05", "Bac B"),
        ("2026-12-06", ""),
        ("2026-12-02", "Avant"),
    ):
        conn.execute(
            "INSERT INTO mouvement_stock (date, composant_id, sens, type_mouvement, qte,"
            " emplacement) VALUES (?, 'ESSAI-TR-001', 'Entree', 'Inventaire', 1, ?)",
            (date, emplacement),
        )
    conn.commit()

    db.apply_migrations(conn)

    emplacements = dict(conn.execute("SELECT id, emplacement FROM composant"))
    assert emplacements["ESSAI-TR-001"] == "Bac B"
    assert emplacements["ESSAI-ALI-006"] is None


def test_retour_fournisseur_refuse_hors_de_sa_commande(client_essai: TestClient) -> None:
    """Il se pose par le bouton « Retour » d'une ligne de commande, qui baisse aussi le reçu."""
    a = _creer(client_essai, 3)

    reponse = _mouvement(client_essai, a, "Retour fournisseur", 1)

    assert reponse.status_code == 400
    assert "commande" in reponse.json()["erreur"]
    assert _composant(client_essai, a)["stock_actuel"] == 3
