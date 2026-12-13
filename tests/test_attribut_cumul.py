"""Somme d'un attribut nombre par ensemble, cumulée vers les parents, par bloc et pour le
projet (migration 047, DON-05)."""

import sqlite3

import pytest

from backend import db
from backend.erreurs import ErreurMetier
from backend.services import attributs_cumul

VIS, PLAQUE, SANS, SO, CACHE = (
    "ESSAI-ALI-001",
    "ESSAI-ALI-003",
    "ESSAI-ALI-006",
    "ESSAI-ALI-010",
    "ESSAI-ALI-005",
)


@pytest.fixture
def conn_masse(conn_essai: sqlite3.Connection) -> sqlite3.Connection:
    """Arbre CHA > CHA-RG, et X > Y (archivé) > Z, Z remonté en racine ; masse en g.

    Vis 2 g, besoin 4 : 4 dans CHA et 1 dans CHA-RG (sur-affectée, 5 pour 4).
    Plaque 350 g, besoin 1 : dans CHA-RG. Sans valeur, besoin 3 : 2 dans CHA-RG.
    Sans objet, besoin 2 : 1 dans CHA. Cache 10 g, besoin 2 : 2 dans Z, sous un archivé.
    """
    c = conn_essai
    with db.transaction(c):
        c.execute(
            "INSERT INTO attribut (code, libelle, type, unite)"
            " VALUES ('masse', 'Masse', 'nombre', 'g')"
        )
        for code, parent, archive in [
            ("CHA", None, 0),
            ("CHA-RG", "CHA", 0),
            ("X", None, 0),
            ("Y", "X", 1),
            ("Z", "Y", 0),
        ]:
            c.execute(
                "INSERT INTO ensemble (code, nom, parent_code, archive) VALUES (?, ?, ?, ?)",
                (code, code, parent, archive),
            )
        for ident, besoin in [(VIS, 4), (PLAQUE, 1), (SANS, 3), (SO, 2), (CACHE, 2)]:
            c.execute("UPDATE composant SET qte_besoin = ? WHERE id = ?", (besoin, ident))
        for ident, masse in [(VIS, 2.0), (PLAQUE, 350.0), (CACHE, 10.0)]:
            c.execute(
                "INSERT INTO composant_attribut (composant_id, attribut_code, valeur_nombre)"
                " VALUES (?, 'masse', ?)",
                (ident, masse),
            )
        c.execute(
            "INSERT INTO composant_attribut (composant_id, attribut_code, sans_objet)"
            " VALUES (?, 'masse', 1)",
            (SO,),
        )
        for ensemble, ident, qte in [
            ("CHA", VIS, 4),
            ("CHA-RG", VIS, 1),
            ("CHA-RG", PLAQUE, 1),
            ("CHA-RG", SANS, 2),
            ("CHA", SO, 1),
            ("Z", CACHE, 2),
        ]:
            c.execute(
                "INSERT INTO affectation (ensemble_code, composant_id, qte) VALUES (?, ?, ?)",
                (ensemble, ident, qte),
            )
    return c


def _noeuds(conn: sqlite3.Connection) -> dict[str, dict]:
    resultat = attributs_cumul.get_par_ensemble(conn, "masse")
    return {e["code"]: e for e in resultat["ensembles"]}


def test_somme_cumulee_vers_les_parents(conn_masse: sqlite3.Connection) -> None:
    noeuds = _noeuds(conn_masse)
    # CHA-RG : 1 vis (2 g) + 1 plaque (350 g) ; 2 pièces sans valeur.
    assert noeuds["CHA-RG"]["somme"] == pytest.approx(352)
    assert noeuds["CHA-RG"]["nb_pieces_sans_valeur"] == 2
    # CHA : ses 4 vis (8 g) + CHA-RG ; le sans objet ne compte ni en somme ni en sans valeur.
    assert noeuds["CHA"]["somme"] == pytest.approx(360)
    assert noeuds["CHA"]["nb_pieces_sans_valeur"] == 2
    assert noeuds["CHA"]["nb_pieces_sans_objet"] == 1
    # Un parent archivé coupe la branche : X ne voit rien, Z remonte en racine avec sa somme.
    assert noeuds["X"]["somme"] == 0
    assert "Y" not in noeuds
    assert (noeuds["Z"]["niveau"], noeuds["Z"]["somme"]) == (1, pytest.approx(20))


def test_projet_compte_tout_le_besoin(conn_masse: sqlite3.Connection) -> None:
    projet = attributs_cumul.get_projet(conn_masse, "masse")
    # 4 × 2 + 1 × 350 + 2 × 10 : le besoin, ensembles ou non.
    assert projet["somme"] == pytest.approx(378)
    # Hors ensemble : la vis est sur-affectée (rien hors ensemble, jamais négatif), la plaque
    # et le cache sont affectés ; il ne reste que le cache... déjà dans Z : 0.
    assert projet["somme_hors_ensemble"] == pytest.approx(0)
    # Sans valeur : les composants du jeu sans masse, plus 3 pièces (2 affectées, 1 hors).
    autres = conn_masse.execute(
        "SELECT TOTAL(qte_besoin) FROM v_composant WHERE id NOT IN (?, ?, ?, ?, ?)",
        (VIS, PLAQUE, SANS, SO, CACHE),
    ).fetchone()[0]
    assert projet["nb_pieces_sans_valeur"] == pytest.approx(autres + 3)
    assert projet["nb_pieces_sans_valeur_hors_ensemble"] == pytest.approx(autres + 1)


def test_hors_ensemble(conn_masse: sqlite3.Connection) -> None:
    """La part d'un composant affecté à un ensemble archivé seulement reste hors ensemble."""
    with db.transaction(conn_masse):
        conn_masse.execute(
            "UPDATE affectation SET ensemble_code = 'Y' WHERE composant_id = ?", (CACHE,)
        )
    projet = attributs_cumul.get_projet(conn_masse, "masse")
    assert projet["somme_hors_ensemble"] == pytest.approx(20)
    assert projet["somme"] == pytest.approx(378)


def test_par_bloc(conn_masse: sqlite3.Connection) -> None:
    blocs = {b["code"]: b for b in attributs_cumul.get_par_bloc(conn_masse, "masse")["blocs"]}
    assert blocs["ALI"]["somme"] == pytest.approx(378)
    total = sum(b["somme"] for b in blocs.values())
    assert total == pytest.approx(attributs_cumul.get_projet(conn_masse, "masse")["somme"])


def test_refuse_hors_nombre(conn_masse: sqlite3.Connection) -> None:
    conn_masse.execute("INSERT INTO attribut (code, libelle, type) VALUES ('mat', 'Mat', 'texte')")
    with pytest.raises(ErreurMetier):
        attributs_cumul.get_par_ensemble(conn_masse, "mat")
