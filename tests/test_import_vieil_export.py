"""Un vieil export redéposé ne défait pas d'office ce qui a changé dans Nomentrace depuis."""

import io
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.services.import_colonnes import NOM_FEUILLE_META
from tests.test_import import _deposer, _lignes


def _export(client: TestClient) -> tuple:
    reponse = client.get(
        "/api/composants/export", params={"colonnes": "id,fonction,designation", "tri": "id"}
    )
    assert reponse.status_code == 200, reponse.text
    return load_workbook(io.BytesIO(reponse.content))


def _ligne(feuille, identifiant: str) -> int:
    return next(r for r in range(2, feuille.max_row + 1) if feuille.cell(r, 1).value == identifiant)


def test_vieil_export_ne_coche_pas_un_champ_modifie_depuis(client_essai: TestClient) -> None:
    classeur = _export(client_essai)
    meta = {r[0]: r[1] for r in classeur[NOM_FEUILLE_META].iter_rows(values_only=True)}
    # L'export date d'avant la modification faite ensuite dans Nomentrace.
    avant = (datetime.now() - timedelta(seconds=5)).isoformat(timespec="seconds")
    assert meta["type"] == "export" and meta["genere_le"]
    for rang in range(1, classeur[NOM_FEUILLE_META].max_row + 1):
        if classeur[NOM_FEUILLE_META].cell(rang, 1).value == "genere_le":
            classeur[NOM_FEUILLE_META].cell(rang, 2).value = avant
    feuille = classeur["Composants"]
    identifiant = feuille.cell(2, 1).value
    ancienne = feuille.cell(2, 3).value
    reponse = client_essai.patch(
        f"/api/composants/{identifiant}", json={"designation": "Renommée dans Nomentrace"}
    )
    assert reponse.status_code == 200, reponse.text
    # Dans le fichier, l'équipe corrige la fonction ; la désignation y reste l'ancienne.
    feuille.cell(_ligne(feuille, identifiant), 2).value = "Fonction corrigée"
    flux = io.BytesIO()
    classeur.save(flux)

    depot = _deposer(client_essai, [("export.xlsx", flux.getvalue())])
    (modifie,) = [m for m in _lignes(depot, "MODIFIE") if m["composant_id"] == identifiant]
    differences = modifie["donnees"]["differences"]
    assert differences["designation"]["propose"] == ancienne
    assert differences["designation"].get("modifie_le")
    assert "modifie_le" not in differences["fonction"]
    avertissements = modifie["donnees"]["avertissements"]
    assert any("depuis la création de ce fichier" in a for a in avertissements)


def test_export_sans_date_reste_comme_avant(client_essai: TestClient) -> None:
    """Un classeur sans feuille d'identification (fait à la main) : aucune marque."""
    classeur = _export(client_essai)
    del classeur[NOM_FEUILLE_META]
    feuille = classeur["Composants"]
    identifiant = feuille.cell(2, 1).value
    client_essai.patch(f"/api/composants/{identifiant}", json={"designation": "Autre nom"})
    flux = io.BytesIO()
    classeur.save(flux)
    depot = _deposer(client_essai, [("main.xlsx", flux.getvalue())])
    (modifie,) = [m for m in _lignes(depot, "MODIFIE") if m["composant_id"] == identifiant]
    assert "modifie_le" not in modifie["donnees"]["differences"]["designation"]


def test_ligne_de_total_de_l_export_ignoree(client_essai: TestClient) -> None:
    """Le total en bas de l'export n'est pas pris pour un composant inconnu."""
    classeur = _export(client_essai)
    flux = io.BytesIO()
    classeur.save(flux)
    depot = _deposer(client_essai, [("export.xlsx", flux.getvalue())])
    assert _lignes(depot, "INCONNU") == [] and _lignes(depot, "INVALIDE") == []
