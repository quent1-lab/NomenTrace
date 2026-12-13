"""Unités des attributs nombre : conversion à la saisie, refus d'une unité étrangère."""

import pytest
from fastapi.testclient import TestClient

from backend.erreurs import ErreurMetier
from backend.services import unites
from tests.test_attributs import _creer_attribut, _saisir

C1 = "ESSAI-ALI-001"


@pytest.mark.parametrize(
    ("unite", "saisie", "attendu"),
    [
        ("g", "350", 350.0),
        ("g", "350 g", 350.0),
        ("g", "0,35 kg", 350.0),
        ("g", "0,085kg", 85.0),
        ("g", "1,2 t", 1_200_000.0),
        ("kg", "350 g", 0.35),
        ("W", "1,5 kW", 1500.0),
        ("V", "24 V", 24.0),
        ("mA", "2 A", 2000.0),
        ("V", "3,3 v", 3.3),
        (None, "24 V", 24.0),
        ("pièces", "12 pièces", 12.0),
    ],
)
def test_lecture_avec_unite(unite: str | None, saisie: str, attendu: float) -> None:
    assert unites.lire(saisie, unite) == pytest.approx(attendu)


@pytest.mark.parametrize(("unite", "saisie"), [("g", "25 W"), ("W", "3 kg"), ("V", "12 mm")])
def test_unite_etrangere_refusee(unite: str, saisie: str) -> None:
    with pytest.raises(ErreurMetier, match="unité"):
        unites.lire(saisie, unite)


def test_saisie_en_kg_rangee_en_grammes(client_essai: TestClient) -> None:
    """Avant : « 2 kg » dans un attribut en g était rangé 2, l'unité tapée ignorée."""
    _creer_attribut(client_essai, "Masse", "nombre", "g")
    assert _saisir(client_essai, C1, masse="2 kg").status_code == 200
    fiche = client_essai.get(f"/api/composants/{C1}").json()
    assert fiche["attributs"]["masse"] == pytest.approx(2000)
    refus = _saisir(client_essai, C1, masse="25 W")
    assert refus.status_code == 400
    assert "unité" in refus.json()["erreur"]


def test_changer_d_unite_convertit_les_valeurs(client_essai: TestClient) -> None:
    """Avant : passer la Masse de g à kg laissait 350, lu 350 kg."""
    _creer_attribut(client_essai, "Masse", "nombre", "g")
    assert _saisir(client_essai, C1, masse=350).status_code == 200
    reponse = client_essai.patch("/api/attributs/masse", json={"unite": "kg"})
    assert reponse.status_code == 200, reponse.text
    fiche = client_essai.get(f"/api/composants/{C1}").json()
    assert fiche["attributs"]["masse"] == pytest.approx(0.35)
    conversion = next(j for j in fiche["historique"] if j["table_cible"] == "composant_attribut")
    assert (conversion["ancienne_valeur"], conversion["nouvelle_valeur"]) == ("350.0", "0.35")


def test_changer_d_unite_hors_famille(client_essai: TestClient) -> None:
    _creer_attribut(client_essai, "Masse", "nombre", "g")
    _creer_attribut(client_essai, "Longueur", "nombre", "pas")
    assert _saisir(client_essai, C1, masse=350, longueur=3).status_code == 200
    refus = client_essai.patch("/api/attributs/masse", json={"unite": "W"})
    assert refus.status_code == 400 and "ne se convertit pas" in refus.json()["erreur"]
    # Deux unités inconnues : un simple libellé, la valeur reste.
    assert client_essai.patch("/api/attributs/longueur", json={"unite": "pouce"}).status_code == 200
    assert client_essai.get(f"/api/composants/{C1}").json()["attributs"]["longueur"] == 3


def test_facteur() -> None:
    assert unites.facteur("g", "kg") == pytest.approx(1e-3)
    assert unites.facteur("kW", "W") == pytest.approx(1e3)
    assert unites.facteur("g", "W") is None
    assert unites.facteur("pas", "pouce") is None
