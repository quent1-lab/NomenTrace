"""Remplacement des périodes des projets par celles du dossier (PLA-05)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.test_comptes import PROJET, connecter
from tests.test_hierarchie import membre_organisme
from tests.test_planning_dossier import (  # noqa: F401  (fixtures reprises)
    REF,
    app,
    code_projet,
    gestion,
    scrypt_rapide,
)
from tests.test_reference import lire

URL = "/api/dossiers/epreuve/planning/periodes-en-double"


def _periode(client: TestClient, projet: str, nom: str, debut: str, fin: str) -> str:
    corps = {"nom": nom, "debut": debut, "fin": fin}
    reponse = client.post(f"/p/{projet}/api/planning/periodes", json=corps)
    assert reponse.status_code == 201, reponse.text
    return reponse.json()["id"]


def _preparer(client: TestClient) -> dict[str, str]:
    """Dossier : Intégration du 01 au 28/02. Trois cas dans un projet, un dans l'autre."""
    _periode(client, REF, "Intégration", "2027-02-01", "2027-02-28")
    return {
        "nom": _periode(client, PROJET, "  intégration ", "2027-02-10", "2027-03-20"),
        "un_jour": _periode(client, PROJET, "Montage", "2027-02-02", "2027-02-27"),
        "deux_jours": _periode(client, PROJET, "Essais", "2027-02-01", "2027-02-26"),
        "beta": _periode(client, "beta", "Conception", "2026-09-01", "2026-12-20"),
    }


def _actives(app: FastAPI, projet: str) -> set[str]:  # noqa: F811
    return {r[0] for r in lire(app, projet, "SELECT id FROM periode WHERE archive = 0")}


def test_apercu_meme_nom_ou_dates_a_un_jour_pres(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
) -> None:
    ids = _preparer(gestion)
    avant = _actives(app, PROJET)
    projets = {p["projet"]: p for p in gestion.get(URL).json()["projets"]}
    assert {p["id"]: p["raison"] for p in projets[PROJET]["a_archiver"]} == {
        ids["nom"]: "nom",
        ids["un_jour"]: "dates",
    }
    assert [p["id"] for p in projets[PROJET]["gardees"]] == [ids["deux_jours"]]
    assert projets["beta"]["a_archiver"] == []
    assert _actives(app, PROJET) == avant  # l'aperçu n'écrit rien


def test_seules_les_periodes_acceptees_sont_archivees(
    app: FastAPI,  # noqa: F811
    gestion: TestClient,  # noqa: F811
) -> None:
    ids = _preparer(gestion)
    # « Essais » ne fait pas double emploi : la demander ne suffit pas à l'archiver.
    demande = [{"projet": PROJET, "id": ids[c]} for c in ("nom", "deux_jours")]
    resultat = gestion.post(URL, json={"periodes": demande}).json()
    assert resultat["archivees"] == [{"projet": PROJET, "id": ids["nom"]}]
    assert [p["id"] for p in resultat["ignorees"]] == [ids["deux_jours"]]
    assert _actives(app, PROJET) == {"D-PER-01", ids["un_jour"], ids["deux_jours"]}
    assert _actives(app, "beta") == {"D-PER-01", ids["beta"]}
    # Le projet peut revenir en arrière.
    url = f"/p/{PROJET}/api/planning/periodes/{ids['nom']}/desarchiver"
    assert gestion.post(url).status_code == 200


def test_periode_du_dossier_jamais_archivee(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    _preparer(gestion)
    demande = {"periodes": [{"projet": PROJET, "id": "D-PER-01"}]}
    assert gestion.post(URL, json=demande).json()["archivees"] == []
    assert "D-PER-01" in _actives(app, PROJET)


def test_reserve_a_la_gestion(app: FastAPI, gestion: TestClient) -> None:  # noqa: F811
    membre_organisme(app, "achats@ecole.test", "meca", "achats_stock")
    achats = connecter(app, "achats@ecole.test")
    assert achats.get(URL).status_code == 403
    corps = {"periodes": [{"projet": PROJET, "id": "PER-01"}]}
    assert achats.post(URL, json=corps).status_code == 403
