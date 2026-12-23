"""Commandes communes à un dossier (phase 16a).

Le projet du jeu d'essai (« essai », équipe Alpha) et un projet « beta » sont rangés dans le
dossier « epreuve » de l'organisme « meca ». Les grandeurs suivies : la part de chaque projet
(frais, estimé, réel) écrite dans sa copie, au bit près pour le réel ; la version de la copie ;
le refus de toute écriture locale sur une copie, voie par voie.

Exemple de référence (réponse de l'utilisateur, 2026-10-21) : A 300 € de lignes, B 100 €,
livraison 20 €, réel 410 € → A 410 × 310/420 = 302,62 €, B 107,38 €.
"""

import io
import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import config, db
from backend.main import create_app
from backend.services import authentification, communes, communes_sync, suivi_achats
from tests.test_comptes import PROJET, connecter, creer_compte, navigateur
from tests.test_fournisseurs_communs import composant
from tests.test_hierarchie import (
    _comptes,
    creer_dossier,
    creer_organisme,
    creer_projet,
    membre_organisme,
    ranger,
    serveur,
)
from tests.test_reference import base, lire
from tests.test_suivi_achats import COMMANDE, _modele

URL = "/api/dossiers/epreuve/communes"
ORG = "org-meca"


@pytest.fixture(autouse=True)
def scrypt_rapide(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(authentification, "SCRYPT_N", 2**10)


@pytest.fixture
def code_projet() -> str:
    return PROJET


@pytest.fixture
def app(
    conn_essai: sqlite3.Connection, dossier_data: Path, dossier_echange: Path
) -> Iterator[FastAPI]:
    conn_essai.close()
    application = create_app(
        dossier_data,
        dossier_echange=dossier_echange,
        mode_local=False,
        chemin_comptes=dossier_data / "comptes.db",
        code_projet=PROJET,
    )
    with navigateur(application):
        creer_organisme(application, "meca", "Mécatronique")
        creer_dossier(application, "meca", {"code": "epreuve", "nom": "Épreuve 2027"})
        yield application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Deux projets rangés et un administrateur du serveur connecté."""
    ranger(app, PROJET, {"dossier": "epreuve", "nom_equipe": "Alpha"})
    serveur_ = serveur(app)
    creer_projet(serveur_)
    return serveur_


def nouvelle(client: TestClient, **valeurs: object) -> str:
    reponse = client.post(URL, json={"fournisseur_nom": "Farnell", **valeurs})
    assert reponse.status_code == 201, reponse.text
    return reponse.json()["numero"]


def ajouter(client: TestClient, numero: str, lignes: list[dict]) -> dict:
    reponse = client.post(f"{URL}/{numero}/lignes", json={"lignes": lignes})
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


def ligne(projet: str, composant_id: str, qte: int, pu: float | None) -> dict:
    return {"projet": projet, "composant_id": composant_id, "qte_commandee": qte, "pu_ht_devis": pu}


@pytest.fixture
def exemple(client: TestClient) -> str:
    """L'exemple de référence : A (essai) 2 × 95 + 10 × 11, B (beta) 4 × 25, livraison 20."""
    numero = nouvelle(client)
    a1, a2 = composant(client, PROJET, "Farnell"), composant(client, PROJET, "Farnell")
    b1 = composant(client, "beta", "Farnell")
    ajouter(
        client,
        numero,
        [ligne(PROJET, a1, 2, 95.0), ligne(PROJET, a2, 10, 11.0), ligne("beta", b1, 4, 25.0)],
    )
    frais = client.post(f"{URL}/{numero}/frais", json={"type_frais": "Livraison", "montant_ht": 20})
    assert frais.status_code == 201, frais.text
    return numero


def copie(app: FastAPI, projet: str, numero: str) -> dict:
    conn = db.connect(base(app, projet), creer=False)
    try:
        trouvee = db.fetch_one(conn, "SELECT * FROM v_commande WHERE commune = ?", (numero,))
        if trouvee is None:
            trouvee = db.fetch_one(conn, "SELECT * FROM commande WHERE commune = ?", (numero,))
        return trouvee
    finally:
        conn.close()


def emplacements(app: FastAPI) -> communes_sync.Emplacements:
    conn = _comptes(app)
    try:
        dossier = conn.execute("SELECT * FROM dossier WHERE code = 'epreuve'").fetchone()
        return communes.emplacements(conn, app.state.registre, dict(dossier))
    finally:
        conn.close()


# --- 1. Répartition (calcul pur) ----------------------------------------------------------------


def _l(qte: int, pu: float | None, statut: str = "Commandee") -> dict:
    return {"qte_commandee": qte, "pu_ht_devis": pu, "qte_recue": 0, "statut_ligne": statut}


def test_repartition_exemple_de_reference() -> None:
    lignes = {"a": [_l(2, 95.0), _l(10, 11.0)], "b": [_l(4, 25.0)]}
    frais = [{"type_frais": "Livraison", "montant_ht": 20.0, "commentaire": None}]
    parts = communes_sync.repartir(lignes, frais, 410.0)
    assert parts["a"]["estime_ht"] == pytest.approx(310.0)
    assert parts["b"]["estime_ht"] == pytest.approx(110.0)
    assert parts["a"]["frais"][0]["montant_ht"] == pytest.approx(10.0)
    assert round(parts["a"]["reel_ht"], 2) == 302.62
    assert round(parts["b"]["reel_ht"], 2) == 107.38
    assert communes_sync.repartir(lignes, frais, None)["a"]["reel_ht"] is None


def test_somme_des_parts_egale_au_reel_a_trois_projets() -> None:
    lignes = {"a": [_l(3, 1 / 3)], "b": [_l(7, 0.7)], "c": [_l(1, 10.01), _l(5, None)]}
    frais = [{"type_frais": "Livraison", "montant_ht": 9.99, "commentaire": None}]
    parts = communes_sync.repartir(lignes, frais, 1000 / 7)
    assert abs(sum(p["reel_ht"] for p in parts.values()) - 1000 / 7) < 1e-9
    assert parts["c"]["sans_prix"] == 1
    assert parts["c"]["lignes_ht"] == pytest.approx(10.01)


def test_estime_nul_parts_egales_et_projet_absent_sans_frais() -> None:
    lignes = {"a": [_l(1, None)], "b": [_l(1, None)], "c": [_l(1, 5.0, "Annulee")]}
    frais: list[dict] = []
    parts = communes_sync.repartir(lignes, frais, 90.0)
    assert parts["a"]["reel_ht"] == pytest.approx(45.0)
    assert parts["b"]["reel_ht"] == pytest.approx(45.0)
    assert parts["c"]["reel_ht"] == 0.0
    avec_frais = communes_sync.repartir(lignes, [{"montant_ht": 20.0, "type_frais": "x"}], None)
    assert avec_frais["c"]["frais"] == []
    assert avec_frais["a"]["frais"][0]["montant_ht"] == pytest.approx(10.0)


# --- 2. De bout en bout : les copies portent les parts ------------------------------------------


def test_exemple_de_bout_en_bout(app: FastAPI, client: TestClient, exemple: str) -> None:
    assert exemple == "CC-001"
    reponse = client.patch(
        f"{URL}/{exemple}", json={"statut": "Commande", "montant_commande_ht": 410}
    )
    assert reponse.status_code == 200, reponse.text
    a, b = copie(app, PROJET, exemple), copie(app, "beta", exemple)
    assert a["numero"].startswith("CMD-") and a["statut"] == "Commande" and a["engagee"] == 1
    assert a["montant_frais_ht"] == pytest.approx(10.0)
    assert a["total_ht"] == pytest.approx(310.0)
    assert b["total_ht"] == pytest.approx(110.0)
    assert a["montant_commande_ht"] + b["montant_commande_ht"] == pytest.approx(410.0, abs=1e-9)
    assert round(a["montant_commande_ht"], 2) == 302.62
    assert a["version_commune"] == b["version_commune"]
    statuts = lire(
        app,
        "beta",
        "SELECT statut_ligne FROM ligne_commande WHERE commande_numero = ?",
        (b["numero"],),
    )
    assert statuts == [("Commandee",)]
    lecture = client.get(f"{URL}/{exemple}").json()
    assert lecture["statut_affiche"] == "Commande"
    parts = {p["projet"]: p["part"]["reel_ht"] for p in lecture["projets"]}
    assert parts == {PROJET: 302.62, "beta": 107.38}
    liste = client.get(URL).json()
    assert liste["acheteur"] is True
    assert liste["communes"][0]["estime_ht"] == pytest.approx(420.0)


def test_candidats_et_lignes_portent_le_lien_produit(client: TestClient) -> None:
    lien = "https://exemple.test/produit"
    numero = nouvelle(client)
    identifiant = composant(client, PROJET, "Farnell")
    fiche = f"/p/{PROJET}/api/composants/{identifiant}"
    assert client.patch(fiche, json={"lien_produit": lien}).status_code == 200
    projets = client.get(f"{URL}/{numero}/candidats").json()
    candidats = {k["id"]: k for p in projets if p["projet"] == PROJET for k in p["composants"]}
    assert candidats[identifiant]["lien_produit"] == lien
    ajouter(client, numero, [ligne(PROJET, identifiant, 1, 5.0)])
    commune = client.get(f"{URL}/{numero}").json()
    lignes = next(p for p in commune["projets"] if p["projet"] == PROJET)["lignes"]
    assert [x["lien_produit"] for x in lignes] == [lien]


def test_suivi_du_service_achats_suit_le_reglage_du_dossier(client: TestClient) -> None:
    """Les pages communes n'ont pas de session de projet : l'option vient des communes."""
    numero = nouvelle(client)
    for valeur in ("1", "0"):
        reglage = {"suivi_service_achats": valeur}
        assert client.patch("/p/ref-epreuve/api/parametres", json=reglage).status_code == 200
        assert client.get(URL).json()["suivi_actif"] is (valeur == "1")
        assert client.get(f"{URL}/{numero}").json()["suivi_actif"] is (valeur == "1")


def test_ligne_refusee_n_ecrit_dans_aucun_projet(app: FastAPI, client: TestClient) -> None:
    """Un composant inconnu du second projet : rien n'est ajouté au premier."""
    numero = nouvelle(client)
    bon = composant(client, PROJET, "Farnell")
    lignes = [ligne(PROJET, bon, 1, 5.0), ligne("beta", "BET-XXX-999", 1, 5.0)]
    assert client.post(f"{URL}/{numero}/lignes", json={"lignes": lignes}).status_code == 404
    assert client.get(f"{URL}/{numero}").json()["projets"] == []
    assert copie(app, PROJET, numero) is None


def test_commune_creee_avec_ses_lignes(client: TestClient) -> None:
    """Les besoins se lisent avant de créer ; la commune naît avec ses lignes, ou pas du tout."""
    a, b = composant(client, PROJET, "Farnell"), composant(client, "beta", "Farnell")
    projets = {p["projet"]: p["composants"] for p in client.get(f"{URL}/candidats").json()}
    assert a in {c["id"] for c in projets[PROJET]} and b in {c["id"] for c in projets["beta"]}
    corps = {"fournisseur_nom": "Farnell", "lignes": [ligne(PROJET, a, 2, 5.0)]}
    refusee = {**corps, "lignes": [*corps["lignes"], ligne("beta", "BET-XXX-999", 1, 1.0)]}
    assert client.post(URL, json=refusee).status_code == 404
    assert client.get(URL).json()["communes"] == []
    corps["lignes"].append(ligne("beta", b, 3, 1.0))
    reponse = client.post(URL, json=corps)
    assert reponse.status_code == 201, reponse.text
    commune = reponse.json()
    assert {p["projet"]: len(p["lignes"]) for p in commune["projets"]} == {PROJET: 1, "beta": 1}
    assert commune["estime_ht"] == pytest.approx(13.0)


def test_statut_livre_ne_se_pose_pas_a_la_main(client: TestClient, exemple: str) -> None:
    reponse = client.patch(f"{URL}/{exemple}", json={"statut": "Livre"})
    assert reponse.status_code == 400
    assert "réceptions" in reponse.json()["erreur"]


def test_ligne_annulee_fait_sortir_un_projet_des_frais(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    b = copie(app, "beta", exemple)
    (identifiant,) = lire(
        app, "beta", "SELECT id FROM ligne_commande WHERE commande_numero = ?", (b["numero"],)
    )[0]
    reponse = client.patch(
        f"{URL}/{exemple}/lignes/beta/{identifiant}", json={"statut_ligne": "Annulee"}
    )
    assert reponse.status_code == 200, reponse.text
    assert copie(app, PROJET, exemple)["montant_frais_ht"] == pytest.approx(20.0)
    assert copie(app, "beta", exemple)["montant_frais_ht"] == 0


def test_archiver_la_commune_archive_les_copies(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    assert client.delete(f"{URL}/{exemple}").status_code == 200
    assert copie(app, PROJET, exemple)["archive"] == 1
    assert client.get(URL).json()["communes"] == []


# --- 3. Verrou de la copie, voie par voie (point 4) ---------------------------------------------


VOIES = [
    "UPDATE commande SET statut = 'Refuse' WHERE numero = :n",
    "UPDATE commande SET archive = 1 WHERE numero = :n",
    "UPDATE commande SET montant_commande_ht = 1 WHERE numero = :n",
    "DELETE FROM commande WHERE numero = :n",
    "INSERT INTO ligne_commande (commande_numero, composant_id, qte_commandee)"
    " SELECT :n, id, 1 FROM composant LIMIT 1",
    "UPDATE ligne_commande SET qte_commandee = 99 WHERE commande_numero = :n",
    "UPDATE ligne_commande SET qte_recue = 1 WHERE commande_numero = :n",
    "DELETE FROM ligne_commande WHERE commande_numero = :n",
    "INSERT INTO frais_commande (commande_numero, type_frais, montant_ht)"
    " VALUES (:n, 'Livraison', 1)",
    "UPDATE frais_commande SET montant_ht = 0 WHERE commande_numero = :n",
    "DELETE FROM frais_commande WHERE commande_numero = :n",
    "INSERT INTO document (commande_numero, type_document, nom_origine, chemin, taille, empreinte)"
    " VALUES (:n, 'Devis', 'a.pdf', 'a.pdf', 1, 'x')",
    "INSERT INTO mouvement_stock (date, composant_id, sens, type_mouvement, qte, commande_numero)"
    " SELECT '2026-10-23', id, 'Entree', 'Reception achat', 1, :n FROM composant LIMIT 1",
]


@pytest.mark.parametrize("requete", VOIES)
def test_copie_verrouillee_en_base(
    app: FastAPI, client: TestClient, exemple: str, requete: str
) -> None:
    numero_local = copie(app, PROJET, exemple)["numero"]
    conn = db.connect(base(app, PROJET), creer=False)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="commande commune"):
            conn.execute(requete, {"n": numero_local})
    finally:
        conn.close()


def test_copie_verrouillee_par_l_api_du_projet(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    numero_local = copie(app, PROJET, exemple)["numero"]
    url = f"/p/{PROJET}/api/commandes/{numero_local}"
    assert client.get(url).status_code == 200
    assert client.patch(url, json={"commentaire": "x"}).status_code == 409
    assert client.post(f"{url}/archiver").status_code == 409
    a1 = composant(client, PROJET, "Farnell")
    corps = {"composant_id": a1, "qte_commandee": 1}
    assert client.post(f"{url}/lignes", json=corps).status_code == 409


def test_renommage_du_fournisseur_passe_par_les_copies(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    reponse = client.patch(f"/p/{ORG}/api/fournisseurs/Farnell", json={"nom": "Farnell France"})
    assert reponse.status_code == 200, reponse.text
    assert copie(app, PROJET, exemple)["fournisseur_nom"] == "Farnell France"
    modif = client.patch(f"{URL}/{exemple}", json={"montant_commande_ht": 410})
    assert modif.status_code == 200, modif.text
    assert modif.json()["fournisseur_nom"] == "Farnell France"
    assert modif.json()["synchronisation"]["ecrites"] == ["beta", PROJET]


# --- 4. Version : synchronisations entrelacées, écriture interrompue (point 1) -----------------


def test_synchronisations_entrelacees(
    app: FastAPI, client: TestClient, exemple: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S1 lit l'état ; une écriture (ligne de 50 € dans beta) et sa synchronisation S2 passent
    pendant ce temps ; S1 ne doit rien écrire de périmé. Part de B = recalcul complet."""
    emp = emplacements(app)
    b2 = composant(client, "beta", "Farnell")
    lire_vrai = communes_sync.lignes_du_projet
    deja: list[bool] = []

    def lire_puis_ecrire(chemin: Path, numero_local: str) -> list[dict]:
        lignes = lire_vrai(chemin, numero_local)
        if not deja:
            deja.append(True)
            monkeypatch.setattr(communes_sync, "lignes_du_projet", lire_vrai)
            ajouter(client, exemple, [ligne("beta", b2, 2, 25.0)])
        return lignes

    client.patch(f"{URL}/{exemple}", json={"montant_commande_ht": 410})
    monkeypatch.setattr(communes_sync, "lignes_du_projet", lire_puis_ecrire)
    rapport = communes_sync.synchroniser(emp, exemple)
    assert rapport["perimee"] is True and rapport["ecrites"] == []
    # Recalcul complet : A 310, B 160 (100 + 50 + 10), réel 410.
    b = copie(app, "beta", exemple)
    assert b["total_ht"] == pytest.approx(160.0)
    assert b["montant_commande_ht"] == pytest.approx(410 * 160 / 470)


def test_ecriture_interrompue_rattrapee_a_l_ouverture(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    """Version augmentée et ligne écrite dans beta, puis coupure avant la synchronisation."""
    emp = emplacements(app)
    b2 = composant(client, "beta", "Farnell")
    numero_local = copie(app, "beta", exemple)["numero"]
    ref = db.connect(emp.reference, creer=False)
    try:
        communes_sync.augmenter_version(ref, exemple)
    finally:
        ref.close()
    conn = db.connect(base(app, "beta"), creer=False)
    try:
        with communes_sync.ouverte(conn):
            db.insert_row(
                conn,
                "ligne_commande",
                {
                    "commande_numero": numero_local,
                    "composant_id": b2,
                    "qte_commandee": 2,
                    "pu_ht_devis": 25.0,
                },
            )
    finally:
        conn.close()
    assert communes_sync.en_retard(emp) == [exemple]
    assert copie(app, "beta", exemple)["montant_frais_ht"] == pytest.approx(10.0)
    lecture = client.get(f"{URL}/{exemple}")
    assert lecture.status_code == 200
    assert communes_sync.en_retard(emp) == []
    assert copie(app, "beta", exemple)["total_ht"] == pytest.approx(160.0)


# --- 5. Participant hors ligne, référence restaurée (point 5) -----------------------------------


def test_participant_hors_ligne_rien_n_est_ecrit(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    avant = copie(app, PROJET, exemple)
    beta = app.state.registre.projets.pop("beta")
    try:
        reponse = client.patch(f"{URL}/{exemple}", json={"montant_commande_ht": 410})
        assert reponse.status_code == 200, reponse.text
        assert reponse.json()["synchronisation"]["manquants"] == ["beta"]
        assert reponse.json()["manquants"] == ["beta"]
        apres = copie(app, PROJET, exemple)
        assert apres["montant_commande_ht"] == avant["montant_commande_ht"]
        assert apres["version_commune"] == avant["version_commune"]
    finally:
        app.state.registre.projets["beta"] = beta
    client.get(f"{URL}/{exemple}")
    assert round(copie(app, PROJET, exemple)["montant_commande_ht"], 2) == 302.62


def test_reference_restauree_numero_non_reattribue(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    emp = emplacements(app)
    ref = db.connect(emp.reference, creer=False)
    try:
        with db.transaction(ref):
            ref.execute("DELETE FROM frais_commune")
            ref.execute("DELETE FROM commune_projet")
            ref.execute("DELETE FROM commune")
    finally:
        ref.close()
    assert nouvelle(client) == "CC-002"


# --- 6. Droits ----------------------------------------------------------------------------------


def test_droits(app: FastAPI, client: TestClient, exemple: str) -> None:
    membre_organisme(app, "lecture@ecole.test", "meca", "lecture")
    lecture = connecter(app, "lecture@ecole.test")
    assert lecture.get(f"{URL}/{exemple}").status_code == 200
    assert lecture.get(URL).json()["acheteur"] is False
    assert lecture.post(URL, json={"fournisseur_nom": "Farnell"}).status_code == 403
    assert lecture.patch(f"{URL}/{exemple}", json={"commentaire": "x"}).status_code == 403

    membre_organisme(app, "achats@ecole.test", "meca", "achats_stock")
    achats = connecter(app, "achats@ecole.test")
    assert achats.patch(f"{URL}/{exemple}", json={"commentaire": "x"}).status_code == 200

    # Membre d'un projet avec la permission achats : lit sa copie, pas la commune.
    identifiant = creer_compte(app, "equipe@ecole.test", "contributeur", permissions=("achats",))
    equipe = connecter(app, "equipe@ecole.test")
    assert equipe.get(URL).status_code == 403
    numero_local = copie(app, PROJET, exemple)["numero"]
    assert equipe.get(f"/p/{PROJET}/api/commandes/{numero_local}").status_code == 200

    # Devenu responsable achats du dossier, il gère les communes.
    conn = _comptes(app)
    try:
        from backend.services import hierarchie
        from tests.test_hierarchie import SERVEUR

        hierarchie.add_responsable(conn, SERVEUR, "epreuve", identifiant)
    finally:
        conn.close()
    assert equipe.patch(f"{URL}/{exemple}", json={"commentaire": "y"}).status_code == 200


def test_fournisseur_hors_liste_refuse(client: TestClient) -> None:
    reponse = client.post(URL, json={"fournisseur_nom": "Inconnu"})
    assert reponse.status_code == 400


# --- 7. Projet qui quitte le dossier (point 7) --------------------------------------------------


def test_sortie_refusee_tant_qu_il_a_des_lignes(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    from backend.erreurs import Conflit

    with pytest.raises(Conflit, match="CC-001"):
        ranger(app, "beta", {"dossier": None})
    b = copie(app, "beta", exemple)
    (identifiant,) = lire(
        app, "beta", "SELECT id FROM ligne_commande WHERE commande_numero = ?", (b["numero"],)
    )[0]
    client.patch(f"{URL}/{exemple}/lignes/beta/{identifiant}", json={"statut_ligne": "Annulee"})
    ranger(app, "beta", {"dossier": None})


# --- 8. Numéro de la copie : jamais une commande ordinaire, copie orpheline reprise -------------


def test_numero_pris_par_une_commande_ordinaire_refuse(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    """Inscription qui pointe vers une commande ordinaire (référence restaurée, par exemple) :
    les lignes de la commune n'y entrent pas."""
    ordinaire = client.post(f"/p/{PROJET}/api/commandes", json={"fournisseur_nom": "Farnell"})
    assert ordinaire.status_code == 201, ordinaire.text
    numero_ordinaire = ordinaire.json()["numero"]
    emp = emplacements(app)
    ref = db.connect(emp.reference, creer=False)
    try:
        with db.transaction(ref):
            ref.execute(
                "UPDATE commune_projet SET numero_local = ? WHERE projet = ?",
                (numero_ordinaire, PROJET),
            )
    finally:
        ref.close()
    a3 = composant(client, PROJET, "Farnell")
    reponse = client.post(f"{URL}/{exemple}/lignes", json={"lignes": [ligne(PROJET, a3, 1, 5.0)]})
    assert reponse.status_code == 409
    assert lire(
        app,
        PROJET,
        "SELECT COUNT(*) FROM ligne_commande WHERE commande_numero = ?",
        (numero_ordinaire,),
    ) == [(0,)]


def test_copie_orpheline_reprise(app: FastAPI, client: TestClient) -> None:
    """Copie créée dans le projet, inscription dans la référence interrompue : la ligne
    suivante reprend cette copie, sans en créer une seconde."""
    numero = nouvelle(client)
    emp = emplacements(app)
    ref = db.connect(emp.reference, creer=False)
    try:
        commune = communes_sync.lire_commune(ref, numero)
    finally:
        ref.close()
    orpheline = communes_sync.creer_copie(base(app, "beta"), None, commune)
    b1 = composant(client, "beta", "Farnell")
    ajouter(client, numero, [ligne("beta", b1, 3, 2.0)])
    copies = lire(app, "beta", "SELECT numero FROM commande WHERE commune = ?", (numero,))
    assert copies == [(orpheline,)]
    assert client.get(f"{URL}/{numero}").json()["projets"][0]["numero_local"] == orpheline


# --- 9. Réception, des deux côtés (16b, points 2 et 3) ------------------------------------------


def _lignes_copie(app: FastAPI, projet: str, numero: str) -> list[tuple]:
    numero_local = copie(app, projet, numero)["numero"]
    return lire(
        app,
        projet,
        "SELECT id, qte_commandee, qte_recue FROM ligne_commande WHERE commande_numero = ?"
        " ORDER BY id",
        (numero_local,),
    )


def _mouvements(app: FastAPI, projet: str, numero: str) -> list[tuple]:
    numero_local = copie(app, projet, numero)["numero"]
    return lire(
        app,
        projet,
        "SELECT composant_id, qte, par_qui FROM mouvement_stock WHERE commande_numero = ?",
        (numero_local,),
    )


@pytest.fixture
def passee(client: TestClient, exemple: str) -> str:
    reponse = client.patch(f"{URL}/{exemple}", json={"statut": "Commande"})
    assert reponse.status_code == 200, reponse.text
    return exemple


def test_pas_de_double_reception(app: FastAPI, client: TestClient, passee: str) -> None:
    """B reçoit 4/4 depuis son projet ; la commune, ouverte avant, tente 4 avec l'état ancien."""
    ((ident, qte, lue),) = _lignes_copie(app, "beta", passee)
    numero_local = copie(app, "beta", passee)["numero"]
    corps = {"lignes": [{"id": ident, "qte": qte, "qte_recue_lue": lue}]}
    projet = client.post(f"/p/beta/api/commandes/{numero_local}/reception", json=corps)
    assert projet.status_code == 200, projet.text
    depuis_commune = client.post(
        f"{URL}/{passee}/reception",
        json={"lignes": [{"projet": "beta", "id": ident, "qte": qte, "qte_recue_lue": lue}]},
    )
    assert depuis_commune.status_code == 409
    assert "entre-temps" in depuis_commune.json()["erreur"]
    assert _lignes_copie(app, "beta", passee) == [(ident, 4, 4)]
    assert len(_mouvements(app, "beta", passee)) == 1


def test_reception_ligne_annulee_entre_temps_rien_ecrit(
    app: FastAPI, client: TestClient, passee: str
) -> None:
    """La ligne de B est annulée pendant la saisie : le stock de A ne bouge pas non plus."""
    ((ident_b, qte_b, _),) = _lignes_copie(app, "beta", passee)
    lignes = [
        {"projet": PROJET, "id": i, "qte": q, "qte_recue_lue": r}
        for i, q, r in _lignes_copie(app, PROJET, passee)
    ]
    lignes.append({"projet": "beta", "id": ident_b, "qte": qte_b, "qte_recue_lue": 0})
    annulation = client.patch(
        f"{URL}/{passee}/lignes/beta/{ident_b}", json={"statut_ligne": "Annulee"}
    )
    assert annulation.status_code == 200, annulation.text
    reponse = client.post(f"{URL}/{passee}/reception", json={"lignes": lignes})
    assert reponse.status_code == 400
    assert "annulée" in reponse.json()["erreur"]
    assert _mouvements(app, PROJET, passee) == []


def test_reception_du_projet_exige_la_quantite_lue(
    app: FastAPI, client: TestClient, passee: str
) -> None:
    ((ident, qte, _),) = _lignes_copie(app, "beta", passee)
    numero_local = copie(app, "beta", passee)["numero"]
    corps = {"lignes": [{"id": ident, "qte": qte}]}
    reponse = client.post(f"/p/beta/api/commandes/{numero_local}/reception", json=corps)
    assert reponse.status_code == 422
    assert _mouvements(app, "beta", passee) == []


def test_statuts_apres_receptions(app: FastAPI, client: TestClient, passee: str) -> None:
    """Réception complète de B depuis la commune : B Livré, la commune Livré partiel ; puis A
    reçu depuis son projet : la commune Livré, avec sa date de réception."""
    lignes_b = _lignes_copie(app, "beta", passee)
    corps = {
        "date": "2026-10-20",
        "lignes": [
            {"projet": "beta", "id": i, "qte": q, "qte_recue_lue": r} for i, q, r in lignes_b
        ],
    }
    reponse = client.post(f"{URL}/{passee}/reception", json=corps)
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["statut_affiche"] == "Livre partiel"
    assert copie(app, "beta", passee)["statut"] == "Livre"
    assert copie(app, PROJET, passee)["statut"] == "Commande"
    ((composant_b,),) = lire(
        app, "beta", "SELECT composant_id FROM ligne_commande WHERE id = ?", (lignes_b[0][0],)
    )
    assert _mouvements(app, "beta", passee) == [(composant_b, 4, "serveur")]
    # Une resynchronisation ne défait pas le statut déduit de la copie (point 3).
    communes_sync.synchroniser(emplacements(app), passee)
    assert copie(app, "beta", passee)["statut"] == "Livre"

    numero_a = copie(app, PROJET, passee)["numero"]
    lignes_a = _lignes_copie(app, PROJET, passee)
    corps_a = {
        "date": "2026-10-22",
        "lignes": [{"id": i, "qte": q, "qte_recue_lue": r} for i, q, r in lignes_a],
    }
    projet = client.post(f"/p/{PROJET}/api/commandes/{numero_a}/reception", json=corps_a)
    assert projet.status_code == 200, projet.text
    lecture = client.get(f"{URL}/{passee}").json()
    assert lecture["statut_affiche"] == "Livre"
    assert lecture["date_reception_reelle"] == "2026-10-22"
    assert client.get(URL).json()["communes"][0]["statut_affiche"] == "Livre"


def test_commune_recue_reste_engagee(app: FastAPI, client: TestClient, passee: str) -> None:
    """B a reçu une pièce : la commune ne se refuse plus, ne s'archive plus, et la ligne de B
    ne s'annule pas ni ne descend sous son reçu (le reçu disparaissait des calculs)."""
    ((ident, _, lue),) = _lignes_copie(app, "beta", passee)
    corps = {"lignes": [{"projet": "beta", "id": ident, "qte": 1, "qte_recue_lue": lue}]}
    assert client.post(f"{URL}/{passee}/reception", json=corps).status_code == 200
    assert client.patch(f"{URL}/{passee}", json={"statut": "Refuse"}).status_code == 400
    assert client.delete(f"{URL}/{passee}").status_code == 400
    ligne = f"{URL}/{passee}/lignes/beta/{ident}"
    assert client.patch(ligne, json={"statut_ligne": "Annulee"}).status_code == 400
    assert client.patch(ligne, json={"qte_commandee": 1}).status_code == 200
    assert _lignes_copie(app, "beta", passee) == [(ident, 1, 1)]
    assert copie(app, "beta", passee)["statut"] == "Livre"


def test_reception_avant_la_commande_refusee(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    ((ident, qte, lue),) = _lignes_copie(app, "beta", exemple)
    corps = {"lignes": [{"projet": "beta", "id": ident, "qte": qte, "qte_recue_lue": lue}]}
    assert client.post(f"{URL}/{exemple}/reception", json=corps).status_code == 400
    assert _mouvements(app, "beta", exemple) == []


def test_reception_reservee_aux_acheteurs(app: FastAPI, client: TestClient, passee: str) -> None:
    membre_organisme(app, "lecture@ecole.test", "meca", "lecture")
    lecture = connecter(app, "lecture@ecole.test")
    ((ident, qte, lue),) = _lignes_copie(app, "beta", passee)
    corps = {"lignes": [{"projet": "beta", "id": ident, "qte": qte, "qte_recue_lue": lue}]}
    assert lecture.post(f"{URL}/{passee}/reception", json=corps).status_code == 403


# --- 10. Suivi du service achats (16b, point 6 et montant réel) --------------------------------


def _suivi(client: TestClient, url: str, contenu: bytes, retenues: dict | None = None):
    fichier = {"fichier": ("suivi.xlsx", contenu)}
    if retenues is None:
        return client.post(f"{url}/analyse", files=fichier)
    return client.post(f"{url}/appliquer", files=fichier, data={"retenues": json.dumps(retenues)})


def _montants(contenu: bytes, montants: dict[str, float]) -> bytes:
    """Remplit la colonne « montant commande » des lignes dont la référence commence ainsi."""
    classeur, modele = suivi_achats.ouvrir(contenu)
    for rang in modele.lignes():
        reference = modele.reference(rang) or ""
        for debut, montant in montants.items():
            if reference.startswith(debut):
                modele.cellule(rang, "montant_commande").value = montant
    flux = io.BytesIO()
    classeur.save(flux)
    return flux.getvalue()


@pytest.fixture
def transmise(client: TestClient, exemple: str) -> bytes:
    """L'exemple transmis au suivi, et le classeur complété de ses lignes."""
    corps = {"date_transmission_suivi": "2026-10-06", "date_reception_devis": "2026-10-05"}
    assert client.patch(f"{URL}/{exemple}", json=corps).status_code == 200
    analyse = _suivi(client, f"{URL}/suivi", _modele()).json()
    assert analyse["nb_lignes_a_ajouter"] == 4  # trois articles, un frais
    reponse = _suivi(client, f"{URL}/suivi", _modele(), {})
    assert reponse.status_code == 200, reponse.text
    return reponse.content


def test_suivi_lignes_de_la_commune(app: FastAPI, client: TestClient, transmise: bytes) -> None:
    _, modele = suivi_achats.ouvrir(transmise)
    refs = sorted(r for r in (modele.reference(i) for i in modele.lignes()) if r)
    assert refs[0].startswith("CC-001 · beta · BET-")
    assert sum(1 for r in refs if r.startswith(f"CC-001 · {PROJET} · ")) == 2
    assert refs[-1] == "CC-001 · frais 1"
    # Le suivi d'un projet ignore ces lignes et n'ajoute pas sa copie.
    projet = _suivi(client, f"/p/{PROJET}/api/suivi-achats", transmise).json()
    numero_local = copie(app, PROJET, "CC-001")["numero"]
    assert numero_local not in projet["commandes_a_ajouter"]
    assert not any("CC-001" in str(i) for i in projet["lignes_inconnues"])


def test_suivi_montant_pour_toute_la_commande(
    app: FastAPI, client: TestClient, transmise: bytes
) -> None:
    rempli = _montants(transmise, {"CC-001 · beta": 410.0})
    analyse = _suivi(client, f"{URL}/suivi", rempli).json()
    ((proposition,),) = [analyse["propositions"]]
    champs = {c["champ"]: c["apres"] for c in proposition["changements"]}
    assert champs["montant_commande_ht"] == 410.0
    assert "mode_reel" not in champs  # déjà au total
    _suivi(client, f"{URL}/suivi", rempli, {"CC-001": ["montant_commande_ht"]})
    assert round(copie(app, PROJET, "CC-001")["montant_commande_ht"], 2) == 302.62
    assert round(copie(app, "beta", "CC-001")["montant_commande_ht"], 2) == 107.38


def test_suivi_montant_par_ligne(app: FastAPI, client: TestClient, transmise: bytes) -> None:
    """A : 2 lignes lues 185 et 108 ; B : 95. Frais saisis 20, en plus, à parts égales.
    Parts : A 293 + 10 = 303, B 95 + 10 = 105 ; réel de la commune 408."""
    _, modele = suivi_achats.ouvrir(transmise)
    refs_a = sorted(r for r in (modele.reference(i) for i in modele.lignes()) if r and PROJET in r)
    rempli = _montants(transmise, {refs_a[0]: 185.0, refs_a[1]: 108.0, "CC-001 · beta": 95.0})
    analyse = _suivi(client, f"{URL}/suivi", rempli).json()
    champs = {c["champ"]: c["apres"] for c in analyse["propositions"][0]["changements"]}
    assert champs["montant_commande_ht"] == pytest.approx(408.0)
    assert champs["mode_reel"] == "lignes"
    _suivi(client, f"{URL}/suivi", rempli, {"CC-001": ["montant_commande_ht"]})
    assert copie(app, PROJET, "CC-001")["montant_commande_ht"] == pytest.approx(303.0)
    assert copie(app, "beta", "CC-001")["montant_commande_ht"] == pytest.approx(105.0)
    lecture = client.get(f"{URL}/CC-001").json()
    assert lecture["mode_reel"] == "lignes"
    # Un montant saisi à la main redevient un total, réparti au prorata.
    client.patch(f"{URL}/CC-001", json={"montant_commande_ht": 410})
    assert round(copie(app, PROJET, "CC-001")["montant_commande_ht"], 2) == 302.62


# --- 11. Documents et demande de devis (16b) ----------------------------------------------------

PDF = b"%PDF-1.4\n% devis commun de test\n"


def _deposer(client: TestClient, numero: str, nom: str = "devis.pdf", contenu: bytes = PDF):
    return client.post(
        f"{URL}/{numero}/documents",
        files=[("fichiers", (nom, contenu))],
        data={"type_document": "Devis"},
    )


def test_document_joint_a_chaque_copie(app: FastAPI, client: TestClient, exemple: str) -> None:
    reponse = _deposer(client, exemple)
    assert reponse.status_code == 201, reponse.text
    ((document,),) = [reponse.json()["documents"]]
    assert sorted(c["projet"] for c in document["copies"]) == ["beta", PROJET]
    # Visible dans le projet, depuis la copie et depuis la fiche du composant.
    numero_b = copie(app, "beta", exemple)["numero"]
    assert len(client.get(f"/p/beta/api/commandes/{numero_b}/documents").json()) == 1
    ((composant_b,),) = lire(
        app,
        "beta",
        "SELECT composant_id FROM ligne_commande WHERE commande_numero = ?",
        (numero_b,),
    )
    assert len(client.get(f"/p/beta/api/composants/{composant_b}/documents").json()) == 1
    # Le fichier se lit depuis la commune ; le projet ne peut pas le retirer.
    copie_b = next(c for c in document["copies"] if c["projet"] == "beta")
    lu = client.get(f"{URL}/{exemple}/documents/beta/{copie_b['id']}/fichier")
    assert lu.status_code == 200 and lu.content == PDF
    assert client.delete(f"/p/beta/api/documents/{copie_b['id']}").status_code == 409
    # Un second dépôt du même fichier ne le double pas.
    assert len(_deposer(client, exemple).json()["documents"]) == 1
    # Retiré depuis la commune : archivé dans les deux copies.
    retrait = client.delete(f"{URL}/{exemple}/documents/{document['empreinte']}")
    assert retrait.status_code == 200 and retrait.json()["documents"] == []
    assert client.get(f"/p/beta/api/commandes/{numero_b}/documents").json() == []


def test_projet_qui_rejoint_recoit_les_documents(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    _deposer(client, exemple)
    creer_projet(client, "gamma")
    g1 = composant(client, "gamma", "Farnell")
    ajouter(client, exemple, [ligne("gamma", g1, 1, 5.0)])
    numero_g = copie(app, "gamma", exemple)["numero"]
    documents_g = client.get(f"/p/gamma/api/commandes/{numero_g}/documents").json()
    assert [d["nom_origine"] for d in documents_g] == ["devis.pdf"]


def test_demande_de_devis_de_la_commune(client: TestClient, exemple: str) -> None:
    pdf = client.get(f"{URL}/{exemple}/demande-devis.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "CC-001" in pdf.headers["content-disposition"]
    excel = client.get(f"{URL}/{exemple}/demande-devis.xlsx")
    assert excel.status_code == 200


def test_articles_regroupes_pour_le_fournisseur() -> None:
    from backend.services import demande_document

    article = {
        "ref_fabricant": "6203",
        "designation": "Roulement",
        "fabricant": "X",
        "lien_produit": None,
    }
    lignes = [
        {**article, "qte": 10},
        {**article, "qte": 8},
        {**article, "designation": "Axe", "qte": 1},
    ]
    regroupees = demande_document.regrouper(lignes)
    assert [(r["designation"], r["qte"]) for r in regroupees] == [("Roulement", 18), ("Axe", 1)]


def test_lots_de_tailles_differentes_non_additionnes() -> None:
    """ACH-08 : 3 lots de 100 et 230 pièces du même article restent deux lignes."""
    from backend.services import demande_document

    vis = {"ref_fabricant": "M3x8", "designation": "Vis", "fabricant": "X", "lien_produit": None}
    lignes = [
        {**vis, "qte": 3, "qte_par_lot": 100},
        {**vis, "qte": 230, "qte_par_lot": 1},
        {**vis, "qte": 2, "qte_par_lot": 100},
    ]
    regroupees = demande_document.regrouper(lignes)
    assert [(r["qte_par_lot"], r["qte"]) for r in regroupees] == [(100, 5), (1, 230)]


def test_commune_lots_de_tailles_differentes(app: FastAPI, client: TestClient) -> None:
    """ACH-08 : le même article en lots de 100 chez A et à l'unité chez B donne deux lignes
    au fournisseur ; chaque copie fige la taille du lot de son composant."""
    numero = nouvelle(client)
    a1, b1 = composant(client, PROJET, "Farnell"), composant(client, "beta", "Farnell")
    corps = {"qte_par_lot": 100}
    assert client.patch(f"/p/{PROJET}/api/composants/{a1}", json=corps).status_code == 200
    ajouter(client, numero, [ligne(PROJET, a1, 3, 12.0), ligne("beta", b1, 230, 0.15)])
    lignes_a = client.get(
        f"/p/{PROJET}/api/commandes/{copie(app, PROJET, numero)['numero']}/lignes"
    )
    assert lignes_a.json()[0]["qte_par_lot"] == 100
    # La page de la commune lit la taille du lot et le prix estimé d'un lot.
    client.patch(f"/p/{PROJET}/api/composants/{a1}", json={"pu_releve": 12.0})
    vue = client.get(f"{URL}/{numero}").json()
    ligne_a = next(p for p in vue["projets"] if p["projet"] == PROJET)["lignes"][0]
    assert (ligne_a["qte_par_lot"], ligne_a["pu_ht_estime"]) == (100, 12.0)
    excel = client.get(f"{URL}/{numero}/demande-devis.xlsx")
    feuille = openpyxl.load_workbook(io.BytesIO(excel.content)).active
    quantites = [
        next(v for v in rangee if isinstance(v, int))
        for rangee in feuille.iter_rows(values_only=True)
        if "Pièce Farnell" in rangee
    ]
    assert sorted(quantites) == [3, 230]


def test_session_dit_si_le_dossier_est_visible(app: FastAPI, client: TestClient) -> None:
    creer_compte(app, "membre@ecole.test", "contributeur", permissions=("achats",))
    membre = connecter(app, "membre@ecole.test")
    assert membre.get(f"/p/{PROJET}/api/session").json()["voit_dossier"] is False
    assert client.get(f"/p/{PROJET}/api/session").json()["voit_dossier"] is True


# --- 12. Date du devis posée d'elle-même --------------------------------------------------------


def test_commune_datee_au_devis(app: FastAPI, client: TestClient, exemple: str) -> None:
    from datetime import date

    aujourd_hui = date.today().isoformat()
    assert client.get(f"{URL}/{exemple}").json()["date_reception_devis"] is None
    _deposer(client, exemple)  # un Devis
    assert client.get(f"{URL}/{exemple}").json()["date_reception_devis"] == aujourd_hui
    assert copie(app, "beta", exemple)["date_reception_devis"] == aujourd_hui
    autre = nouvelle(client, statut="Devis demande")
    client.patch(f"{URL}/{autre}", json={"statut": "Devis recu"})
    assert client.get(f"{URL}/{autre}").json()["date_reception_devis"] == aujourd_hui


def test_reception_commune_emplacement_par_ligne(
    app: FastAPI, client: TestClient, passee: str
) -> None:
    """Chaque ligne dit où ranger ses pièces ; le récapitulatif nomme le projet."""
    ((ident, qte, lue),) = _lignes_copie(app, "beta", passee)
    corps = {
        "emplacement": "Armoire A",
        "lignes": [
            {
                "projet": "beta",
                "id": ident,
                "qte": qte,
                "qte_recue_lue": lue,
                "emplacement": "Bac 7",
            }
        ],
    }
    reponse = client.post(f"{URL}/{passee}/reception", json=corps)
    assert reponse.status_code == 200, reponse.text
    ((entree,),) = [reponse.json()["entrees"]]
    assert (entree["projet"], entree["pieces"], entree["emplacement"]) == ("beta", 4, "Bac 7")
    assert lire(
        app, "beta", "SELECT emplacement FROM mouvement_stock WHERE commande_numero IS NOT NULL"
    ) == [("Bac 7",)]
    # La lecture de la commune propose ce dernier emplacement pour la réception suivante.
    lignes_beta = next(
        p for p in client.get(f"{URL}/{passee}").json()["projets"] if p["projet"] == "beta"
    )
    assert lignes_beta["lignes"][0]["emplacement_connu"] == "Bac 7"


# --- Listes libres dans le dossier (ACH-11) ------------------------------------------------------


def test_type_de_frais_absent_d_un_projet_refuse_avant_ecriture(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    assert (
        client.patch("/api/dossiers/epreuve", json={"libres": {"listes": True}}).status_code == 200
    )
    # Nouveau type au dossier : les projets, libres, ne le reçoivent pas.
    cree = client.post("/p/ref-epreuve/api/listes/type_frais", json={"libelle": "Emballage"})
    assert cree.status_code == 201, cree.text
    code = cree.json()["code"]
    avant = (copie(app, PROJET, exemple), copie(app, "beta", exemple))
    reponse = client.post(f"{URL}/{exemple}/frais", json={"type_frais": code, "montant_ht": 5})
    assert reponse.status_code == 409, reponse.text
    assert "type de frais" in reponse.json()["erreur"]
    assert (copie(app, PROJET, exemple), copie(app, "beta", exemple)) == avant


# --- Type d'une commune passée --------------------------------------------------------------


@pytest.mark.parametrize("type_initial", ["Commande", "Devis"])
def test_commune_commandee_commande_ses_composants(
    app: FastAPI, client: TestClient, type_initial: str
) -> None:
    """Passer une commune à « Commandé » commande les pièces de chaque projet, devis compris."""
    numero = nouvelle(client, type=type_initial, statut="Devis recu")
    pieces = {p: composant(client, p, "Farnell") for p in (PROJET, "beta")}
    ajouter(client, numero, [ligne(p, c, 500, 1.0) for p, c in pieces.items()])
    reponse = client.patch(f"{URL}/{numero}", json={"statut": "Commande"})
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["type"] == "Commande"
    _verifier_commandees(app, pieces)


def _verifier_commandees(app: FastAPI, pieces: dict[str, str]) -> None:
    for projet, piece in pieces.items():
        lu = lire(
            app,
            projet,
            "SELECT v.statut_appro, v.qte_commandee, l.statut_ligne FROM v_composant v"
            " JOIN ligne_commande l ON l.composant_id = v.id WHERE v.id = ?",
            (piece,),
        )
        assert lu == [("Commande", 500, "Commandee")], projet


def test_commune_creee_commandee_est_une_commande(app: FastAPI, client: TestClient) -> None:
    numero = nouvelle(client, type="Devis", statut="Commande")
    commune = client.get(f"{URL}/{numero}").json()
    assert commune["type"] == "Commande" and commune["date_commande"]
    pieces = {PROJET: composant(client, PROJET, "Farnell")}
    ajouter(client, numero, [ligne(PROJET, pieces[PROJET], 500, 1.0)])
    _verifier_commandees(app, pieces)


def test_migration_049_rattrape_les_communes_passees(app: FastAPI, client: TestClient) -> None:
    """Commune restée « Devis » au statut Commandé : la migration corrige l'en-tête et sa
    version, la reprise du démarrage accorde les copies et leurs lignes."""
    numero = nouvelle(client, type="Devis", statut="Devis recu")
    pieces = {p: composant(client, p, "Farnell") for p in (PROJET, "beta")}
    ajouter(client, numero, [ligne(p, c, 500, 1.0) for p, c in pieces.items()])
    emp = emplacements(app)
    ref = db.connect(emp.reference, creer=False)
    try:
        ref.execute("UPDATE commune SET statut = 'Commande' WHERE numero = ?", (numero,))
        ref.commit()
        communes_sync.synchroniser(emp, numero)
        assert copie(app, "beta", numero)["type"] == "Devis"
        migration = next(config.DOSSIER_MIGRATIONS.glob("049_*.sql"))
        ref.executescript(migration.read_text(encoding="utf-8"))
        ref.commit()
    finally:
        ref.close()
    assert communes_sync.en_retard(emp) == [numero]
    comptes = _comptes(app)
    try:
        communes.reprendre(comptes, app.state.registre)
    finally:
        comptes.close()
    assert communes_sync.en_retard(emp) == []
    _verifier_commandees(app, pieces)


def test_suivi_statut_retenu_sans_le_type(
    app: FastAPI, client: TestClient, transmise: bytes
) -> None:
    """Classeur qui dit « commandé », type décoché dans la revue : la commune est engagée."""
    assert client.patch(f"{URL}/CC-001", json={"type": "Devis"}).status_code == 200
    classeur, modele = suivi_achats.ouvrir(transmise)
    for rang in modele.lignes():
        if modele.reference(rang):
            for colonne in modele.colonnes.values():
                modele.feuille.cell(rang, colonne).fill = COMMANDE
    flux = io.BytesIO()
    classeur.save(flux)
    reponse = _suivi(client, f"{URL}/suivi", flux.getvalue(), {"CC-001": ["statut"]})
    assert reponse.status_code == 200, reponse.text
    assert client.get(f"{URL}/CC-001").json()["type"] == "Commande"
    assert copie(app, "beta", "CC-001")["engagee"] == 1


# --- Relecture de la v1.29 -----------------------------------------------------------------------


def test_fournisseur_absent_d_un_projet_refuse_avant_ecriture(
    app: FastAPI, client: TestClient
) -> None:
    """Le second projet n'a pas ce fournisseur : ni en-tête, ni copie dans le premier."""
    a, b = composant(client, PROJET, "Farnell"), composant(client, "beta", None)
    conn = db.connect(base(app, "beta"), creer=False)
    try:
        with db.transaction(conn):
            conn.execute("UPDATE reglages_imposes SET propagation = 1")
            conn.execute("UPDATE composant SET fournisseur_nom = NULL")
            conn.execute("DELETE FROM fournisseur WHERE nom = 'Farnell'")
            conn.execute("UPDATE reglages_imposes SET propagation = 0")
    finally:
        conn.close()
    lignes = [ligne(PROJET, a, 1, 5.0), ligne("beta", b, 1, 5.0)]
    reponse = client.post(URL, json={"fournisseur_nom": "Farnell", "lignes": lignes})
    assert reponse.status_code == 409, reponse.text
    assert client.get(URL).json()["communes"] == []
    assert lire(app, PROJET, "SELECT COUNT(*) FROM commande WHERE commune IS NOT NULL") == [(0,)]


def test_statut_refuse_visible_malgre_un_projet_hors_ligne(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    assert client.patch(f"{URL}/{exemple}", json={"statut": "Devis recu"}).status_code == 200
    beta = app.state.registre.projets.pop("beta")
    try:
        assert client.patch(f"{URL}/{exemple}", json={"statut": "Refuse"}).status_code == 200
        (commune,) = client.get(URL).json()["communes"]
        assert commune["statut_affiche"] == "Refuse"
    finally:
        app.state.registre.projets["beta"] = beta


def test_prix_propose_precis_pour_un_gros_lot(app: FastAPI, client: TestClient) -> None:
    """1 € TTC à 20 % : 1 200 lots au prix proposé font 1 000 € HT, pas 996 €."""
    identifiant = composant(client, PROJET, "Farnell")
    corps = {"pu_releve": 1, "base_prix_releve": "TTC", "qte_besoin": 1200}
    reponse = client.patch(f"/p/{PROJET}/api/composants/{identifiant}", json=corps)
    assert reponse.status_code == 200, reponse.text
    projets = {p["projet"]: p["composants"] for p in client.get(f"{URL}/candidats").json()}
    (candidat,) = [c for c in projets[PROJET] if c["id"] == identifiant]
    assert round(1200 * candidat["prix_lot_ht"], 2) == 1000.0


def test_commune_lisible_malgre_une_base_illisible(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    """Base abîmée pendant que le serveur tourne : son projet compte comme hors ligne."""
    abimee = app.state.registre.projets["beta"].base
    for journal in abimee.parent.glob(f"{abimee.name}-*"):
        journal.unlink()
    abimee.write_bytes(b"illisible" * 2000)
    lue = client.get(f"{URL}/{exemple}")
    assert lue.status_code == 200, lue.text
    assert lue.json()["manquants"] == ["beta"]
    assert client.get(f"{URL}/candidats").status_code == 200
    modifiee = client.patch(f"{URL}/{exemple}", json={"montant_commande_ht": 410})
    assert modifiee.status_code == 200, modifiee.text
    assert modifiee.json()["synchronisation"]["manquants"] == ["beta"]


def test_commande_passee_non_annulable_avec_un_projet_hors_ligne(
    app: FastAPI, client: TestClient, passee: str
) -> None:
    """Un projet non lu a peut-être reçu des pièces : ni refus, ni archivage, ni « Livré »."""
    lue = client.get(f"{URL}/{passee}").json()
    (alpha,) = [p for p in lue["projets"] if p["projet"] == PROJET]
    recues = [
        {"projet": PROJET, "id": x["id"], "qte_recue_lue": 0, "qte": x["qte_commandee"]}
        for x in alpha["lignes"]
    ]
    reponse = client.post(f"{URL}/{passee}/reception", json={"lignes": recues})
    assert reponse.status_code in (200, 201), reponse.text
    beta = app.state.registre.projets.pop("beta")
    try:
        assert client.get(f"{URL}/{passee}").json()["statut_affiche"] == "Livre partiel"
        assert client.patch(f"{URL}/{passee}", json={"statut": "Refuse"}).status_code == 503
        assert client.delete(f"{URL}/{passee}").status_code == 503
    finally:
        app.state.registre.projets["beta"] = beta


def test_nouveau_fournisseur_verifie_dans_chaque_projet(
    app: FastAPI, client: TestClient, exemple: str
) -> None:
    """Fournisseur absent d'un participant : ni l'en-tête ni aucune copie ne change."""
    autre = next(f for f in client.get(f"{URL}/fournisseurs").json() if f != "Farnell")
    conn = db.connect(base(app, "beta"), creer=False)
    try:
        with db.transaction(conn):
            conn.execute("UPDATE reglages_imposes SET propagation = 1")
            conn.execute("DELETE FROM fournisseur WHERE nom = ?", (autre,))
            conn.execute("UPDATE reglages_imposes SET propagation = 0")
    finally:
        conn.close()
    reponse = client.patch(f"{URL}/{exemple}", json={"fournisseur_nom": autre})
    assert reponse.status_code == 409, reponse.text
    assert client.get(f"{URL}/{exemple}").json()["fournisseur_nom"] == "Farnell"
    assert copie(app, PROJET, exemple)["fournisseur_nom"] == "Farnell"


def test_fournisseur_libre_ecrit_autrement_refuse_avant_ecriture(
    app: FastAPI, client: TestClient
) -> None:
    a = composant(client, PROJET, "Farnell")
    conn = db.connect(base(app, PROJET), creer=False)
    try:
        with db.transaction(conn):
            conn.execute("UPDATE reglages_imposes SET propagation = 1, fournisseurs_libres = 1")
            conn.execute("UPDATE fournisseur SET nom = 'FARNELL' WHERE nom = 'Farnell'")
            conn.execute("UPDATE reglages_imposes SET propagation = 0")
    finally:
        conn.close()
    corps = {"fournisseur_nom": "Farnell", "lignes": [ligne(PROJET, a, 1, 5.0)]}
    reponse = client.post(URL, json=corps)
    assert reponse.status_code == 409 and "FARNELL" in reponse.json()["erreur"], reponse.text
    assert client.get(URL).json()["communes"] == []
