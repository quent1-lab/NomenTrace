"""Ouverture d'un instantané en lecture seule (PLA-02, étape 3).

L'instantané se consulte à l'adresse /p/<code>/j/<jalon>/api/… : les routes de lecture
habituelles, servies sur la copie du jalon ouverte en `immutable=1` et `query_only`. Toute
autre méthode que GET est refusée avant les droits, l'assistant IA y est injoignable, et un
instantané d'un schéma plus ancien est lu sur une copie de travail migrée, jamais sur l'original.
"""

import hashlib
import json
import os
import sqlite3
import stat
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import db
from backend.services import droits, instantanes, projets
from tests.test_documents import PDF, _commande_avec_ligne, _deposer
from tests.test_ensembles import _affecter, _ensemble
from tests.test_logo import _envoyer, _image
from tests.test_planning import _lot, _tache

PASSE = (date.today() - timedelta(days=30)).isoformat()


def _jalon_pris(client: TestClient, jour: str = PASSE) -> str:
    reponse = client.post("/api/planning/jalons", json={"nom": "Revue", "date": jour})
    assert reponse.status_code == 201, reponse.text
    jalon = reponse.json()["id"]
    reponse = client.post(f"/api/planning/jalons/{jalon}/instantane")
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["instantane_le"] is not None
    return jalon


def _fichier(dossier_data: Path, code: str, jalon: str) -> Path:
    return dossier_data / "projets" / code / "jalons" / f"{jalon}.db"


def _empreinte(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def _une(chemin: Path, sql: str, parametres: tuple = ()) -> str:
    conn = sqlite3.connect(f"{chemin.resolve().as_uri()}?mode=ro", uri=True)
    try:
        ligne = conn.execute(sql, parametres).fetchone()
        return str(ligne[0]) if ligne else "INCONNU"
    finally:
        conn.close()


# Routes de lecture qui n'ont pas de sens dans un instantané : données vivantes hors de la base
# du projet (sauvegardes, dépôts d'import, autres projets, comptes) ou assistant IA.
HORS_INSTANTANE = (
    "/api/mcp",
    "/api/planning/comparaison",
    "/api/sauvegardes",
    "/api/imports",
    "/api/composants/catalogue",
    "/api/utilisateurs",
)


# Paramètres de requête exigés par certaines lectures.
REQUETES: dict[str, str] = {
    "/api/ensembles/{code}/copie": "?nouveau=COPIE",
    "/api/recherche": "?q=ESSAI",
}


def _remplir(client: TestClient) -> None:
    """Une ligne de chaque sorte que les lectures citent : le jeu d'essai n'a que composants,
    blocs et fournisseurs."""
    numero = _commande_avec_ligne(client)
    reponse = _deposer(client, f"/api/commandes/{numero}/documents", [("devis.pdf", PDF)], "Devis")
    assert reponse.status_code == 201, reponse.text
    _ensemble(client, "CHASSIS")
    _affecter(client, "CHASSIS", "ESSAI-TR-001", 2)
    _tache(client, _lot(client), "2026-11-01", "2026-11-20")
    reponse = client.post("/api/attributs", json={"libelle": "Masse", "type": "nombre"})
    assert reponse.status_code == 201, reponse.text
    assert _envoyer(client, _image()).status_code in (200, 201)


def _valeur(chemin_route: str, parametre: str, base: Path) -> str:
    """Valeur réelle du jeu d'essai pour un paramètre de chemin, lue dans l'instantané."""
    if parametre == "format_document":
        return "pdf"
    if parametre == "numero":
        return _une(base, "SELECT numero FROM commande ORDER BY numero")
    if parametre == "nom":
        return _une(base, "SELECT nom FROM fournisseur ORDER BY nom")
    if parametre == "identifiant":
        if chemin_route.startswith("/api/planning"):
            return _une(base, "SELECT id FROM tache ORDER BY id")
        if chemin_route.startswith("/api/documents"):
            return _une(base, "SELECT id FROM document ORDER BY id")
        return _une(base, "SELECT id FROM composant ORDER BY id")
    if parametre == "code":
        if chemin_route.startswith("/api/blocs"):
            return _une(base, "SELECT code FROM bloc ORDER BY code")
        if chemin_route.startswith("/api/attributs"):
            return _une(base, "SELECT code FROM attribut ORDER BY code")
        return _une(base, "SELECT code FROM ensemble ORDER BY code")
    raise AssertionError(f"Paramètre non prévu par le test : {parametre} ({chemin_route})")


def _chemin_rempli(chemin_route: str, base: Path) -> str:
    morceaux = []
    for morceau in chemin_route.split("/"):
        if "{" in morceau:
            debut, _, reste = morceau.partition("{")
            parametre, _, fin = reste.partition("}")
            parametre = parametre.split(":")[0]
            morceau = debut + _valeur(chemin_route, parametre, base) + fin
        morceaux.append(morceau)
    return "/".join(morceaux)


def _routes_get_du_projet() -> list[str]:
    return sorted(
        chemin
        for (methode, chemin), regle in droits.REGLES.items()
        if methode == "GET"
        and regle.niveau != "commun"
        and not chemin.startswith(("/api/organismes", "/api/dossiers", "/api/accueil"))
        and not chemin.startswith(HORS_INSTANTANE)
    )


def test_toutes_les_lectures_servies_sans_rien_ecrire(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    _remplir(client_essai)
    jalon = _jalon_pris(client_essai)
    fichier = _fichier(dossier_data, code_projet, jalon)
    assert not os.access(fichier, os.W_OK)
    avant = _empreinte(fichier)
    voisins_avant = sorted(p.name for p in fichier.parent.iterdir())
    echecs = []
    for chemin_route in _routes_get_du_projet():
        adresse = f"/p/{code_projet}/j/{jalon}" + _chemin_rempli(chemin_route, fichier)
        adresse += REQUETES.get(chemin_route, "")
        reponse = client_essai.get(adresse)
        if reponse.status_code != 200:
            echecs.append(f"{chemin_route} → {reponse.status_code} {reponse.text[:120]}")
    assert echecs == [], "\n".join(echecs)
    assert _empreinte(fichier) == avant
    # Ni -wal, ni -shm, ni -journal : l'instantané n'a jamais été ouvert en écriture. Seul le
    # dossier de travail du jalon (modèles générés à la demande) a pu apparaître.
    apres = sorted(p.name for p in fichier.parent.iterdir())
    assert [nom for nom in apres if nom not in voisins_avant] in ([], ["cache"])
    produits = [p.relative_to(fichier.parent).as_posix() for p in fichier.parent.rglob("*")]
    assert not [nom for nom in produits if nom.endswith(("-wal", "-shm", "-journal"))]
    assert all(
        nom == "cache" or nom.startswith(f"cache/{jalon}")
        for nom in produits
        if nom != fichier.name
    )


def test_lecture_servie_depuis_l_instantane(client_essai: TestClient, code_projet: str) -> None:
    jalon = _jalon_pris(client_essai)
    identifiant = client_essai.get("/api/composants").json()[0]["id"]
    reponse = client_essai.patch(
        f"/api/composants/{identifiant}", json={"designation": "Changée après le jalon"}
    )
    assert reponse.status_code == 200, reponse.text
    fiche = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/composants/{identifiant}").json()
    assert fiche["composant"]["designation"] != "Changée après le jalon"
    vivante = client_essai.get(f"/api/composants/{identifiant}").json()
    assert vivante["composant"]["designation"] == "Changée après le jalon"


def test_date_de_reference_de_l_instantane(
    client_essai: TestClient, code_projet: str, chemin_base: Path
) -> None:
    jalon = _jalon_pris(client_essai)
    pris_le = _une(chemin_base, "SELECT instantane_le FROM jalon WHERE id = ?", (jalon,))
    planning = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/planning").json()
    assert planning["date_du_jour"] == pris_le[:10]


@pytest.mark.parametrize("methode", ["post", "patch", "put", "delete"])
def test_ecriture_refusee_avant_les_droits(
    client_essai: TestClient, code_projet: str, methode: str
) -> None:
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.request(
        methode.upper(), f"/p/{code_projet}/j/{jalon}/api/composants", json={}
    )
    assert reponse.status_code == 403
    assert "lecture seule" in reponse.json()["erreur"]


@pytest.mark.parametrize("route", ["/api/mcp", "/api/mcp/reglage", *HORS_INSTANTANE[1:]])
def test_routes_hors_instantane_injoignables(
    client_essai: TestClient, code_projet: str, route: str
) -> None:
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}{route}")
    assert reponse.status_code == 404


def test_assistant_ia_injoignable_meme_en_post(client_essai: TestClient, code_projet: str) -> None:
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.post(f"/p/{code_projet}/j/{jalon}/api/mcp", json={})
    assert reponse.status_code in (403, 404)


@pytest.mark.parametrize(
    "suffixe", ["/j/JAL-999/api/composants", "/j/JAL-1x/api/composants", "/j/jal-1/api/composants"]
)
def test_jalon_inconnu_ou_mal_forme(
    client_essai: TestClient, code_projet: str, suffixe: str
) -> None:
    reponse = client_essai.get(f"/p/{code_projet}{suffixe}")
    assert reponse.status_code == 404


def test_jalon_sans_instantane_introuvable(client_essai: TestClient, code_projet: str) -> None:
    reponse = client_essai.post("/api/planning/jalons", json={"nom": "Revue", "date": PASSE})
    jalon = reponse.json()["id"]
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/composants")
    assert reponse.status_code == 404


def _instantane_ancien(dossier_data: Path, code: str, jalon: str, chemin_base: Path) -> Path:
    """Remplace le fichier de l'instantané par une base au schéma 36, verrou des réglages posé."""
    fichier = _fichier(dossier_data, code, jalon)
    os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
    fichier.unlink()
    conn = sqlite3.connect(fichier, isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        migrations = [m for m in db.list_migrations() if m[0] <= 36]
        dossier = fichier.parent / "_migrations_36"
        dossier.mkdir()
        for _numero, source in migrations:
            (dossier / source.name).write_text(source.read_text(encoding="utf-8"), "utf-8")
        db.apply_migrations(conn, dossier)
        for source in dossier.iterdir():
            source.unlink()
        dossier.rmdir()
        conn.execute("UPDATE reglages_imposes SET actif = 1")
        conn.execute("PRAGMA journal_mode = DELETE")
    finally:
        conn.close()
    os.chmod(fichier, stat.S_IREAD)
    return fichier


def test_instantane_ancien_lu_sur_une_copie_migree(
    client_essai: TestClient, dossier_data: Path, code_projet: str, chemin_base: Path
) -> None:
    jalon = _jalon_pris(client_essai)
    fichier = _instantane_ancien(dossier_data, code_projet, jalon, chemin_base)
    avant = _empreinte(fichier)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/planning")
    assert reponse.status_code == 200, reponse.text
    pris_le = _une(chemin_base, "SELECT instantane_le FROM jalon WHERE id = ?", (jalon,))
    assert reponse.json()["date_du_jour"] == pris_le[:10]
    # L'original n'est jamais touché ; la copie de travail est au schéma du code.
    assert _empreinte(fichier) == avant
    assert _une(fichier, "SELECT MAX(numero) FROM schema_version") == "36"
    derniere = max(numero for numero, _ in db.list_migrations())
    copie = fichier.parent / "cache" / f"{jalon}_{derniere:03d}.db"
    assert copie.exists() and not os.access(copie, os.W_OK)
    assert _une(copie, "SELECT MAX(numero) FROM schema_version") == str(derniere)
    assert not list(copie.parent.glob("*.tmp"))
    # Deuxième ouverture : la copie déjà faite est reprise telle quelle.
    empreinte_copie = _empreinte(copie)
    assert client_essai.get(f"/p/{code_projet}/j/{jalon}/api/composants").status_code == 200
    assert _empreinte(copie) == empreinte_copie


def test_instantane_d_un_schema_plus_recent_refuse(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    jalon = _jalon_pris(client_essai)
    fichier = _fichier(dossier_data, code_projet, jalon)
    os.chmod(fichier, stat.S_IREAD | stat.S_IWRITE)
    conn = sqlite3.connect(fichier, isolation_level=None)
    conn.execute("INSERT INTO schema_version (numero) VALUES (998)")
    conn.close()
    os.chmod(fichier, stat.S_IREAD)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}/api/composants")
    assert reponse.status_code == 409
    assert "plus récent" in reponse.json()["erreur"]


def test_base_sous_jalons_toujours_ouverte_en_lecture(
    client_essai: TestClient, dossier_data: Path, code_projet: str
) -> None:
    """Un service qui ouvre la base de l'instantané par db.connect ne peut pas y écrire."""
    jalon = _jalon_pris(client_essai)
    fichier = _fichier(dossier_data, code_projet, jalon)
    conn = db.connect(fichier, creer=False)
    try:
        assert conn.execute("PRAGMA query_only").fetchone()[0] == 1
        assert json.loads(conn.execute("SELECT synthese FROM instantane_contexte").fetchone()[0])
    finally:
        conn.close()
    assert isinstance(
        instantanes.ouvrir(client_essai.app.state.registre.projets[code_projet], jalon),
        projets.EmplacementsInstantane,
    )


def test_emplacements_de_travail_hors_du_projet_vivant(
    client_essai: TestClient, code_projet: str
) -> None:
    jalon = _jalon_pris(client_essai)
    vivant = client_essai.app.state.registre.projets[code_projet]
    emp = instantanes.ouvrir(vivant, jalon)
    assert emp.documents == vivant.documents
    for dossier in (emp.exports, emp.modeles, emp.imports, emp.sauvegardes):
        assert vivant.echange not in dossier.parents
        assert vivant.jalons in dossier.parents


def test_page_servie_a_l_adresse_de_l_instantane(
    client_essai: TestClient, code_projet: str
) -> None:
    """La page de l'application se sert sous /p/<code>/j/<jalon>/ : ses appels y prennent le
    préfixe de l'instantané. Le reste de l'adresse, hors API, reste introuvable."""
    jalon = _jalon_pris(client_essai)
    reponse = client_essai.get(f"/p/{code_projet}/j/{jalon}/")
    assert reponse.status_code == 200
    assert "/js/app.js" in reponse.text
    sans_barre = client_essai.get(f"/p/{code_projet}/j/{jalon}", follow_redirects=False)
    assert sans_barre.status_code in (301, 302, 307, 308)
    assert sans_barre.headers["location"].endswith(f"/p/{code_projet}/j/{jalon}/")
    assert client_essai.get(f"/p/{code_projet}/j/{jalon}/js/app.js").status_code == 404
