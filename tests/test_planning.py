"""Planning (PLA-01) : avancement pondéré par la durée des feuilles, dates déduites, retard,
conflit « commence trop tôt », pièces attendues, réceptions prévues, décalage des suivantes,
liens avec les suppressions. Les droits : test_planning_droits.py."""

import json
import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.services import planning_lecture

COMPOSANT_LIBRE = "ESSAI-ALI-006"  # ni commande, ni mouvement, ni document dans le jeu d'essai


def _cree(client: TestClient, chemin: str, **corps: object) -> dict:
    reponse = client.post(f"/api/planning/{chemin}", json=corps)
    assert reponse.status_code == 201, reponse.text
    return reponse.json()


def _lot(client: TestClient) -> str:
    pole = _cree(client, "poles", nom="Mécanique")
    return _cree(client, "lots", nom="Châssis", pole_id=pole["id"])["id"]


def _tache(client: TestClient, lot: str, debut: str, fin: str, av: int = 0, **autres) -> str:
    corps = {"nom": f"Tâche {debut}", "lot_id": lot, "debut": debut, "fin": fin, "avancement": av}
    return _cree(client, "taches", **corps, **autres)["id"]


def _sous(client: TestClient, parent: str, debut: str, fin: str, av: int = 0) -> str:
    corps = {"nom": f"Sous {debut}", "parent_id": parent, "debut": debut, "fin": fin}
    return _cree(client, "taches", **corps, avancement=av)["id"]


def _planning(client: TestClient, jour: str = "2026-12-01") -> dict:
    reponse = client.get("/api/planning", params={"jour": jour})
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


def _toutes(planning: dict) -> dict[str, dict]:
    taches = {}
    for pole in planning["poles"]:
        for lot in pole["lots"]:
            for t in lot["taches"]:
                taches[t["id"]] = t
                for s in t["sous_taches"]:
                    taches[s["id"]] = s
    return taches


# --- Calculs des vues ---------------------------------------------------------------------------


def test_avancement_pondere_par_la_duree(client: TestClient) -> None:
    """Exemple du cadrage : 10 jours à 50 % et 30 jours à 0 % donnent 12,5 %."""
    lot = _lot(client)
    mere = _tache(client, lot, "2026-11-01", "2026-11-01")
    _sous(client, mere, "2026-11-01", "2026-11-10", 50)
    _sous(client, mere, "2026-11-11", "2026-12-10", 0)
    tache = _toutes(_planning(client))[mere]
    assert tache["a_sous_taches"] is True
    assert tache["avancement"] == pytest.approx(12.5)
    assert (tache["debut"], tache["fin"]) == ("2026-11-01", "2026-12-10")


def test_parent_pondere_par_les_feuilles_pas_par_l_etendue(client: TestClient) -> None:
    """Sous-tâches 1-10 (100 %) et 21-30 (0 %), plus une tâche de 30 jours à 0 % : 10/50 = 20 %.
    Une pondération par l'étendue de la tâche mère (30 jours à 50 %) donnerait 25 %."""
    lot = _lot(client)
    mere = _tache(client, lot, "2026-09-01", "2026-09-01")
    _sous(client, mere, "2026-09-01", "2026-09-10", 100)
    _sous(client, mere, "2026-09-21", "2026-09-30", 0)
    _tache(client, lot, "2026-10-01", "2026-10-30", 0)
    planning = _planning(client)
    assert planning["poles"][0]["lots"][0]["avancement"] == pytest.approx(20.0)
    assert planning["poles"][0]["avancement"] == pytest.approx(20.0)
    assert planning["avancement"]["avancement"] == pytest.approx(20.0)


def test_lot_sans_tache_avancement_nul(client: TestClient) -> None:
    _lot(client)
    lot = _planning(client)["poles"][0]["lots"][0]
    assert lot["avancement"] is None


def test_sous_tache_d_une_sous_tache_refusee(client: TestClient) -> None:
    lot = _lot(client)
    mere = _tache(client, lot, "2026-11-01", "2026-11-05")
    sous = _sous(client, mere, "2026-11-01", "2026-11-02")
    corps = {"nom": "Trop bas", "parent_id": sous, "debut": "2026-11-01", "fin": "2026-11-01"}
    assert client.post("/api/planning/taches", json=corps).status_code == 400


def test_avancement_d_une_tache_a_sous_taches_refuse(client: TestClient) -> None:
    lot = _lot(client)
    mere = _tache(client, lot, "2026-11-01", "2026-11-05")
    _sous(client, mere, "2026-11-01", "2026-11-02")
    reponse = client.patch(f"/api/planning/taches/{mere}", json={"avancement": 50})
    assert reponse.status_code == 400
    assert "sous-tâches" in reponse.json()["erreur"]


def test_fin_avant_debut_refusee(client: TestClient) -> None:
    lot = _lot(client)
    corps = {"nom": "x", "lot_id": lot, "debut": "2026-11-05", "fin": "2026-11-01"}
    assert client.post("/api/planning/taches", json=corps).status_code == 400


# --- Retard, conflit, enchaînement -------------------------------------------------------------


def test_conflit_mesure_en_jours_de_calendrier(client: TestClient) -> None:
    """Usinage finit le 18/12, l'assemblage commence le 14/12 : 5 jours de chevauchement."""
    lot = _lot(client)
    usinage = _tache(client, lot, "2026-11-12", "2026-12-18", 40)
    assemblage = _tache(client, lot, "2026-12-14", "2027-01-15", precedentes=[usinage])
    lendemain = _tache(client, lot, "2026-12-19", "2027-01-15", precedentes=[usinage])
    taches = _toutes(_planning(client))
    assert taches[assemblage]["conflit"] == {
        "precedente_id": usinage,
        "fin_precedente": "2026-12-18",
        "jours": 5,
    }
    assert taches[lendemain]["conflit"] is None


def test_precedente_en_retard_reportee_a_aujourd_hui(client: TestClient) -> None:
    """Fin prévue le 30/11, 80 % le 01/12 : la suivante prévue le 01/12 passe en conflit."""
    lot = _lot(client)
    plaque = _tache(client, lot, "2026-11-12", "2026-11-30", 80)
    suite = _tache(client, lot, "2026-12-01", "2026-12-10", precedentes=[plaque])
    taches = _toutes(_planning(client, "2026-12-01"))
    assert taches[plaque]["en_retard"] is True
    assert taches[plaque]["fin_effective"] == "2026-12-01"
    assert taches[suite]["conflit"]["jours"] == 1
    # La veille, la précédente n'était pas en retard : aucun conflit.
    assert _toutes(_planning(client, "2026-11-30"))[suite]["conflit"] is None


def test_plusieurs_precedentes_la_plus_tardive_compte(client: TestClient) -> None:
    lot = _lot(client)
    a = _tache(client, lot, "2026-11-01", "2026-12-18")
    b = _tache(client, lot, "2026-11-01", "2027-01-31")
    c = _tache(client, lot, "2027-01-10", "2027-02-10", precedentes=[a, b])
    conflit = _toutes(_planning(client))[c]["conflit"]
    assert conflit["precedente_id"] == b
    assert conflit["jours"] == 22


def test_taches_paralleles_sans_lien_sans_conflit(client: TestClient) -> None:
    lot = _lot(client)
    _tache(client, lot, "2026-11-01", "2026-12-18")
    autre = _tache(client, lot, "2026-11-15", "2026-12-01")
    assert _toutes(_planning(client))[autre]["conflit"] is None


def test_tache_decalee_deux_fois_garde_sa_duree(client: TestClient) -> None:
    """L'essai, prévu avant le montage qu'il attend aussi, est décalé une première fois par
    l'usinage puis une seconde par le montage : il garde ses 3 jours."""
    lot = _lot(client)
    usinage = _tache(client, lot, "2027-02-01", "2027-02-10")
    essai = _tache(client, lot, "2027-02-07", "2027-02-09", precedentes=[usinage])
    montage = _tache(client, lot, "2027-02-08", "2027-02-12", precedentes=[usinage])
    url = f"/api/planning/taches/{essai}"
    assert client.patch(url, json={"precedentes": [usinage, montage]}).status_code == 200
    apercu = client.get(
        f"/api/planning/taches/{usinage}/decalage", params={"jour": "2027-02-01"}
    ).json()
    dates = {t["id"]: (t["debut"], t["fin"], t["jours"]) for t in apercu}
    assert dates[montage] == ("2027-02-11", "2027-02-15", 3)
    assert dates[essai] == ("2027-02-16", "2027-02-18", 9)


def test_suivante_d_une_tache_decalee_et_en_retard(client: TestClient) -> None:
    """Le 10, une tâche non finie décalée au 2 finit au mieux aujourd'hui : la suivante repart
    le 11, sans conflit restant."""
    lot = _lot(client)
    a = _tache(client, lot, "2027-02-01", "2027-02-01", 100)
    b = _tache(client, lot, "2027-02-01", "2027-02-01", precedentes=[a])
    c = _tache(client, lot, "2027-02-03", "2027-02-04", precedentes=[b])
    url = f"/api/planning/taches/{a}/decalage"
    apercu = client.get(url, params={"jour": "2027-02-10"}).json()
    dates = {t["id"]: (t["debut"], t["fin"]) for t in apercu}
    assert dates == {b: ("2027-02-02", "2027-02-02"), c: ("2027-02-11", "2027-02-12")}


def test_cycle_refuse(client: TestClient) -> None:
    lot = _lot(client)
    a = _tache(client, lot, "2026-11-01", "2026-11-05")
    b = _tache(client, lot, "2026-11-06", "2026-11-10", precedentes=[a])
    reponse = client.patch(f"/api/planning/taches/{a}", json={"precedentes": [b]})
    assert reponse.status_code == 400
    assert "en rond" in reponse.json()["erreur"]


def test_dependance_entre_tache_et_sa_sous_tache_refusee(client: TestClient) -> None:
    lot = _lot(client)
    mere = _tache(client, lot, "2026-11-01", "2026-11-05")
    sous = _sous(client, mere, "2026-11-01", "2026-11-02")
    reponse = client.patch(f"/api/planning/taches/{sous}", json={"precedentes": [mere]})
    assert reponse.status_code == 409


def test_decaler_les_suivantes_en_chaine(client: TestClient) -> None:
    lot = _lot(client)
    a = _tache(client, lot, "2026-11-12", "2026-12-18")
    b = _tache(client, lot, "2026-12-14", "2026-12-31", precedentes=[a])
    c = _tache(client, lot, "2027-01-01", "2027-01-10", precedentes=[b])
    apercu = client.get(f"/api/planning/taches/{a}/decalage", params={"jour": "2026-12-01"})
    assert [(d["id"], d["debut"], d["fin"]) for d in apercu.json()] == [
        (b, "2026-12-19", "2027-01-05"),
        (c, "2027-01-06", "2027-01-15"),
    ]
    assert client.get(f"/api/planning/taches/{b}").json()["debut"] == "2026-12-14"
    client.post(f"/api/planning/taches/{a}/decalage", params={"jour": "2026-12-01"})
    taches = _toutes(_planning(client))
    assert taches[b]["debut"] == "2026-12-19" and taches[c]["debut"] == "2027-01-06"
    assert taches[b]["conflit"] is None and taches[c]["conflit"] is None


# --- Pièces et réceptions ------------------------------------------------------------------------


def test_pieces_attendues_a_sept_jours(client_essai: TestClient) -> None:
    lot = _lot(client_essai)
    pieces = {"composants": [COMPOSANT_LIBRE]}
    proche = _tache(client_essai, lot, "2026-12-08", "2026-12-20", pieces=pieces)
    loin = _tache(client_essai, lot, "2026-12-09", "2026-12-20", pieces=pieces)
    taches = _toutes(_planning(client_essai, "2026-12-01"))
    assert taches[proche]["attend_pieces"] is True
    assert taches[proche]["pieces_manquantes"] == [COMPOSANT_LIBRE]
    assert taches[loin]["attend_pieces"] is False


def test_pieces_par_un_ensemble_et_ses_sous_ensembles(client_essai: TestClient) -> None:
    client_essai.post("/api/ensembles", json={"code": "ROBOT", "nom": "Robot"})
    corps = {"code": "BRAS", "nom": "Bras", "parent_code": "ROBOT"}
    client_essai.post("/api/ensembles", json=corps)
    corps = {"composant_id": COMPOSANT_LIBRE, "qte": 1}
    client_essai.post("/api/ensembles/BRAS/affectations", json=corps)
    lot = _lot(client_essai)
    tache = _tache(client_essai, lot, "2026-12-01", "2026-12-20", pieces={"ensembles": ["ROBOT"]})
    assert _toutes(_planning(client_essai))[tache]["pieces_manquantes"] == [COMPOSANT_LIBRE]


def test_reception_prevue_apres_le_debut(client_essai: TestClient) -> None:
    numero = client_essai.post(
        "/api/commandes", json={"fournisseur_nom": "Mouser", "livraison_annoncee": "2026-12-10"}
    ).json()["numero"]
    corps = {"composant_id": COMPOSANT_LIBRE, "qte_commandee": 2, "pu_ht_devis": 3.0}
    client_essai.post(f"/api/commandes/{numero}/lignes", json=corps)
    reponse = client_essai.patch(f"/api/commandes/{numero}", json={"statut": "Commande"})
    assert reponse.status_code == 200, reponse.text
    lot = _lot(client_essai)
    pieces = {"composants": [COMPOSANT_LIBRE]}
    tache = _tache(client_essai, lot, "2026-12-05", "2026-12-20", pieces=pieces)
    receptions = _planning(client_essai)["receptions"]
    reception = next(r for r in receptions if r["numero"] == numero)
    assert reception["taches"] == [tache]
    assert reception["etat"] == "apres_debut"
    assert next(r for r in _planning(client_essai, "2026-12-11")["receptions"])["etat"] == (
        "retard"
    )


# --- Liens avec les suppressions -----------------------------------------------------------------


def test_composant_supprime_retire_son_lien_au_journal(client_essai: TestClient) -> None:
    lot = _lot(client_essai)
    tache = _tache(
        client_essai, lot, "2026-12-01", "2026-12-20", pieces={"composants": [COMPOSANT_LIBRE]}
    )
    corps = {"cles": [COMPOSANT_LIBRE], "action": "supprimer", "simuler": False}
    assert client_essai.post("/api/nettoyage/composants", json=corps).json()["supprimes"] == [
        COMPOSANT_LIBRE
    ]
    assert client_essai.get(f"/api/planning/taches/{tache}").json()["pieces"]["composants"] == []
    journal = client_essai.get(
        "/api/journal", params={"table_cible": "composant", "cle_cible": COMPOSANT_LIBRE}
    ).json()
    resume = json.loads(next(j for j in journal if j["champ"] == "suppression")["ancienne_valeur"])
    assert resume["taches_planning"] == [tache]


def test_ensemble_cite_par_une_tache_non_supprimable(client_essai: TestClient) -> None:
    client_essai.post("/api/ensembles", json={"code": "LIBRE", "nom": "Libre"})
    lot = _lot(client_essai)
    _tache(client_essai, lot, "2026-12-01", "2026-12-20", pieces={"ensembles": ["LIBRE"]})
    reponse = client_essai.delete("/api/nettoyage/entites/ensemble/LIBRE")
    assert reponse.status_code == 409
    assert "tâche du planning" in reponse.json()["erreur"]


def test_bloc_cite_par_un_pole_non_supprimable(client_essai: TestClient) -> None:
    client_essai.post("/api/blocs", json={"code": "VIDE", "nom": "Bloc vide"})
    _cree(client_essai, "poles", nom="Pôle du bloc", code_bloc="VIDE")
    reponse = client_essai.delete("/api/nettoyage/entites/bloc/VIDE")
    assert reponse.status_code == 409
    assert "pôle" in reponse.json()["erreur"]


# --- Archivage, identifiants, journal ------------------------------------------------------------


def test_identifiants_stables_et_archivage(client: TestClient) -> None:
    pole = _cree(client, "poles", nom="A")
    assert pole["id"] == "POL-001"
    assert _cree(client, "poles", nom="B")["id"] == "POL-002"
    lot = _cree(client, "lots", nom="L", pole_id=pole["id"])["id"]
    assert client.post(f"/api/planning/poles/{pole['id']}/archiver").status_code == 409
    assert client.post(f"/api/planning/lots/{lot}/archiver").status_code == 200
    assert client.post(f"/api/planning/poles/{pole['id']}/archiver").status_code == 200
    assert [p["nom"] for p in _planning(client)["poles"]] == ["B"]
    assert client.post(f"/api/planning/lots/{lot}/desarchiver").status_code == 409


def test_champ_sans_objet_refuse(client: TestClient) -> None:
    reponse = client.post("/api/planning/poles", json={"nom": "A", "date": "2026-12-01"})
    assert reponse.status_code == 400


def test_modification_journalisee(client: TestClient) -> None:
    lot = _lot(client)
    tache = _tache(client, lot, "2026-11-01", "2026-11-05")
    client.patch(f"/api/planning/taches/{tache}", json={"avancement": 30})
    journal = client.get("/api/journal", params={"table_cible": "tache", "cle_cible": tache}).json()
    assert {(j["champ"], j["ancienne_valeur"], j["nouvelle_valeur"]) for j in journal} >= {
        ("avancement", "0", "30")
    }


def test_calcul_date_du_jour_en_parametre(conn_vide: sqlite3.Connection) -> None:
    """Aucune vue ne lit la date du jour : le même planning, deux jours, deux retards."""
    conn_vide.executescript(
        "INSERT INTO pole (id, nom) VALUES ('POL-001', 'P');"
        "INSERT INTO lot_planning (id, pole_id, nom) VALUES ('LOT-001', 'POL-001', 'L');"
        "INSERT INTO tache (id, lot_id, nom, debut, fin, avancement)"
        " VALUES ('TAC-0001', 'LOT-001', 'T', '2026-11-01', '2026-11-30', 50);"
    )
    avant = planning_lecture.get_planning(conn_vide, date(2026, 11, 30))
    apres = planning_lecture.get_planning(conn_vide, date(2026, 12, 1))
    assert avant["poles"][0]["lots"][0]["taches"][0]["en_retard"] is False
    assert apres["poles"][0]["lots"][0]["taches"][0]["en_retard"] is True


def test_archives_listees_et_desarchivees(client: TestClient) -> None:
    """Les éléments archivés se lisent (avec leur parent) pour être désarchivés à l'écran."""
    lot = _lot(client)
    tache = _tache(client, lot, "2026-12-01", "2026-12-05")
    periode = _cree(client, "periodes", nom="Semestre", debut="2026-09-01", fin="2027-01-31")
    jalon = _cree(client, "jalons", nom="Revue", date="2027-03-01")
    for chemin, identifiant in (
        ("taches", tache),
        ("periodes", periode["id"]),
        ("jalons", jalon["id"]),
    ):
        assert client.post(f"/api/planning/{chemin}/{identifiant}/archiver").status_code == 200

    reponse = client.get("/api/planning/archives")
    assert reponse.status_code == 200, reponse.text
    archives = reponse.json()
    assert [(t["id"], t["parent"]) for t in archives["taches"]] == [(tache, "Châssis")]
    assert [p["id"] for p in archives["periodes"]] == [periode["id"]]
    assert [j["id"] for j in archives["jalons"]] == [jalon["id"]]
    assert archives["poles"] == [] and archives["lots"] == [] and archives["membres"] == []

    assert client.post(f"/api/planning/taches/{tache}/desarchiver").status_code == 200
    assert client.get("/api/planning/archives").json()["taches"] == []
    assert tache in _toutes(_planning(client))
