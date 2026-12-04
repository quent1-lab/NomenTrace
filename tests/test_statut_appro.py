"""Statut d'appro calculé depuis les devis, les commandes, les réceptions et le stock.

Les valeurs système de la liste (Non lancé, Devis demandé, Devis reçu, À commander, Commandé,
Reçu partiel, Reçu, Couvert par le stock) se calculent ; toute autre valeur est un choix
manuel qui prime. Un composant hors achat prend son mode d'appro.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.services import import_analyse, import_lecture
from backend.services.composants import STATUTS_APPRO_CALCULES as AUTOMATIQUES
from tests.test_calculs import _composant, _vue


def _ligne(
    conn: sqlite3.Connection,
    numero: str,
    type_commande: str,
    statut: str,
    identifiant: str,
    qte: int = 2,
    recue: int = 0,
    statut_ligne: str = "Commandee",
    archive: int = 0,
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO commande (numero, type, statut, archive) VALUES (?, ?, ?, ?)",
        (numero, type_commande, statut, archive),
    )
    conn.execute(
        "INSERT INTO ligne_commande (commande_numero, composant_id, qte_commandee, qte_recue,"
        " pu_ht_devis, statut_ligne) VALUES (?, ?, ?, ?, 10, ?)",
        (numero, identifiant, qte, recue, statut_ligne),
    )


def _statut(conn: sqlite3.Connection, identifiant: str = "T-TST-001") -> str:
    return _vue(conn, identifiant)["statut_appro"]


def test_sans_devis_ni_commande_non_lance(conn_vide: sqlite3.Connection) -> None:
    _composant(conn_vide, qte_besoin=2)
    assert _statut(conn_vide) == "Non lance"


@pytest.mark.parametrize(
    ("type_commande", "statut", "attendu"),
    [
        ("Devis", "A demander", "Non lance"),
        ("Devis", "Devis demande", "Devis demande"),
        ("Devis", "Devis recu", "Devis recu"),
        ("Devis", "Devis valide", "A commander"),
        ("Devis", "Refuse", "Non lance"),
        ("Commande", "Devis recu", "Devis recu"),
        ("Commande", "Commande", "Commande"),
        ("Commande", "Livre partiel", "Commande"),
    ],
)
def test_etape_du_devis_ou_de_la_commande(
    conn_vide: sqlite3.Connection, type_commande: str, statut: str, attendu: str
) -> None:
    identifiant = _composant(conn_vide, qte_besoin=2)
    _ligne(conn_vide, "CMD-001", type_commande, statut, identifiant)
    assert _statut(conn_vide) == attendu


def test_l_etape_la_plus_avancee_l_emporte(conn_vide: sqlite3.Connection) -> None:
    identifiant = _composant(conn_vide, qte_besoin=2)
    _ligne(conn_vide, "CMD-001", "Devis", "Devis demande", identifiant)
    _ligne(conn_vide, "CMD-002", "Devis", "Devis valide", identifiant)
    _ligne(conn_vide, "CMD-003", "Devis", "Devis recu", identifiant)
    assert _statut(conn_vide) == "A commander"


def test_ligne_annulee_ou_commande_archivee_ignoree(conn_vide: sqlite3.Connection) -> None:
    identifiant = _composant(conn_vide, qte_besoin=2)
    _ligne(conn_vide, "CMD-001", "Devis", "Devis recu", identifiant, statut_ligne="Annulee")
    _ligne(conn_vide, "CMD-002", "Devis", "Devis valide", identifiant, archive=1)
    assert _statut(conn_vide) == "Non lance"


def test_reception_partielle_puis_totale(conn_vide: sqlite3.Connection) -> None:
    identifiant = _composant(conn_vide, qte_besoin=2)
    _ligne(conn_vide, "CMD-001", "Commande", "Livre partiel", identifiant, qte=2, recue=1)
    assert _statut(conn_vide) == "Recu partiel"
    conn_vide.execute("UPDATE ligne_commande SET qte_recue = 2")
    assert _statut(conn_vide) == "Recu"


def test_recu_alors_que_le_statut_saisi_est_non_lance(conn_vide: sqlite3.Connection) -> None:
    """Le cas relevé sur le site : composant reçu, statut resté à « Non lancé »."""
    identifiant = _composant(conn_vide, qte_besoin=3, statut_appro="Non lance")
    _ligne(conn_vide, "CMD-001", "Commande", "Livre", identifiant, qte=3, recue=3)
    vue = _vue(conn_vide, identifiant)
    assert vue["statut_appro"] == "Recu"
    assert vue["statut_appro_saisi"] == "Non lance"


def test_statut_automatique_saisi_a_la_main_est_recalcule(conn_vide: sqlite3.Connection) -> None:
    _composant(conn_vide, qte_besoin=2, statut_appro="Commande")
    assert _statut(conn_vide) == "Non lance"


def test_besoin_couvert_par_le_stock(conn_vide: sqlite3.Connection) -> None:
    _composant(conn_vide, qte_besoin=2, qte_disponible=2)
    assert _statut(conn_vide) == "Couvert stock"


def test_hors_achat_prend_le_mode_d_appro(conn_vide: sqlite3.Connection) -> None:
    conn_vide.execute(
        "INSERT INTO valeur_liste (liste, code, libelle) VALUES ('mode_appro', 'Fourni', 'Fourni')"
    )
    _composant(conn_vide, mode_appro="Fourni", qte_besoin=2)
    assert _statut(conn_vide) == "Fourni"


def test_choix_manuel_prime(conn_vide: sqlite3.Connection) -> None:
    identifiant = _composant(conn_vide, qte_besoin=2, statut_appro="Hors perimetre")
    _ligne(conn_vide, "CMD-001", "Commande", "Livre", identifiant, qte=2, recue=2)
    assert _statut(conn_vide) == "Hors perimetre"


def test_valeurs_automatiques_sont_systeme(conn_vide: sqlite3.Connection) -> None:
    lignes = db.fetch_all(
        conn_vide, "SELECT code, systeme, actif FROM valeur_liste WHERE liste = 'statut_appro'"
    )
    systeme = {ligne["code"] for ligne in lignes if ligne["systeme"]}
    assert systeme == AUTOMATIQUES
    assert all(ligne["actif"] for ligne in lignes if ligne["code"] in AUTOMATIQUES)


def test_filtre_sur_le_statut_calcule(client_essai: TestClient) -> None:
    """Le jeu d'essai saisit « Non lancé » partout : le filtre doit lire le statut calculé."""
    composants = client_essai.get("/api/composants").json()
    calcules = {c["statut_appro"] for c in composants} - {"Non lance"}
    assert calcules
    for statut in calcules:
        filtres = client_essai.get("/api/composants", params={"statut_appro": statut}).json()
        attendus = {c["id"] for c in composants if c["statut_appro"] == statut}
        assert {c["id"] for c in filtres} == attendus


def test_statut_calcule_saisi_enregistre_comme_automatique(client_essai: TestClient) -> None:
    reponse = client_essai.patch("/api/composants/ESSAI-TR-001", json={"statut_appro": "Recu"})
    assert reponse.status_code == 200
    assert reponse.json()["statut_appro_saisi"] == "Non lance"
    reponse = client_essai.patch(
        "/api/composants/ESSAI-TR-001", json={"statut_appro": "Hors perimetre"}
    )
    assert reponse.json()["statut_appro"] == "Hors perimetre"


def test_import_d_un_export_ne_cree_ni_valeur_ni_changement(conn_essai: sqlite3.Connection) -> None:
    conn_essai.execute(
        "INSERT INTO valeur_liste (liste, code, libelle) VALUES ('mode_appro', 'Fourni', 'Fourni')"
    )
    ctx = import_lecture.load_contexte(conn_essai, None)
    for texte in ("Fourni", "Reçu", "Couvert par le stock"):
        assert import_lecture._reference("statut_appro", texte, ctx) == ("Non lance", None, None)
    assert import_analyse.identiques("statut_appro", "Non lance", "Recu")
    assert not import_analyse.identiques("statut_appro", "Non lance", "Hors perimetre")
