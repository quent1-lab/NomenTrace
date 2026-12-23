"""Alerte de la sauvegarde nocturne : traces laissées par le script, lues par l'accueil."""

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import FastAPI

from backend import config
from backend.services import sauvegarde_nuit
from tests.test_comptes import connecter, creer_compte, scrypt_rapide  # noqa: F401
from tests.test_hierarchie import app, serveur  # noqa: F401

MAINTENANT = datetime(2026, 12, 22, 9, 0)
SCRIPT = config.RACINE / "deploiement" / "sauvegarde_distante.sh"


def trace(data: Path, **fichiers: str) -> None:
    dossier = data / sauvegarde_nuit.DOSSIER
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, texte in fichiers.items():
        (dossier / nom).write_text(texte + "\n", encoding="utf-8")


def test_sans_trace_aucune_alerte(tmp_path: Path) -> None:
    """Poste local, ou serveur sans sauvegarde nocturne : rien à dire."""
    assert sauvegarde_nuit.alertes(tmp_path, MAINTENANT) == []


def test_reussite_recente_aucune_alerte(tmp_path: Path) -> None:
    trace(tmp_path, reussite="2026-12-22T02:31:00", echec="2026-12-20T02:31:00 envoi")
    assert sauvegarde_nuit.alertes(tmp_path, MAINTENANT) == []


def test_echec_plus_recent_que_la_reussite(tmp_path: Path) -> None:
    trace(tmp_path, reussite="2026-12-21T02:31:00", echec="2026-12-22T02:35:00 envoi")
    (alerte,) = sauvegarde_nuit.alertes(tmp_path, MAINTENANT)
    assert "échoué le 22/12/2026" in alerte and "envoi" in alerte
    assert "21/12/2026" in alerte


def test_echec_sans_aucune_reussite(tmp_path: Path) -> None:
    trace(tmp_path, echec="2026-12-22T02:35:00 archive")
    (alerte,) = sauvegarde_nuit.alertes(tmp_path, MAINTENANT)
    assert "aucune" in alerte.lower()


def test_sauvegarde_qui_ne_part_plus(tmp_path: Path) -> None:
    """Minuterie arrêtée : pas d'échec noté, mais plus de réussite depuis deux jours."""
    trace(tmp_path, reussite="2026-12-20T08:59:00")
    (alerte,) = sauvegarde_nuit.alertes(tmp_path, MAINTENANT)
    assert "20/12/2026" in alerte


@pytest.mark.parametrize(
    ("expiration", "mot"), [("2027-01-10", "expire le"), ("2026-12-21", "a expiré le")]
)
def test_adresse_qui_expire(tmp_path: Path, expiration: str, mot: str) -> None:
    trace(tmp_path, reussite="2026-12-22T02:31:00", expiration=expiration)
    (alerte,) = sauvegarde_nuit.alertes(tmp_path, MAINTENANT)
    assert mot in alerte


def test_adresse_lointaine_ou_trace_illisible(tmp_path: Path) -> None:
    trace(tmp_path, reussite="2026-12-22T02:31:00", expiration="2027-06-01")
    assert sauvegarde_nuit.alertes(tmp_path, MAINTENANT) == []
    trace(tmp_path, reussite="n'importe quoi", expiration="bientôt")
    (alerte,) = sauvegarde_nuit.alertes(tmp_path, MAINTENANT)
    assert "illisible" in alerte


def test_expiration_mal_formee_ne_masque_pas_un_echec(tmp_path: Path) -> None:
    trace(tmp_path, echec="2026-12-22T02:35:00 envoi", expiration="bientôt")
    alertes = sauvegarde_nuit.alertes(tmp_path, MAINTENANT)
    assert len(alertes) == 2
    assert "échoué le 22/12/2026" in alertes[0] and "illisible" in alertes[1]


def test_accueil_reserve_les_alertes_a_l_administrateur_du_serveur(
    app: FastAPI,  # noqa: F811
    dossier_data: Path,
) -> None:
    trace(dossier_data, echec="2026-12-22T02:35:00 envoi")
    assert len(serveur(app).get("/api/accueil").json()["alertes"]) == 1
    creer_compte(app, "membre@ecole.test", "administrateur")
    assert connecter(app, "membre@ecole.test").get("/api/accueil").json()["alertes"] == []


@pytest.mark.skipif(os.name == "nt", reason="script du serveur Linux")
@pytest.mark.parametrize("menage_reussi", [True, False])
@pytest.mark.parametrize("envoi_reussi", [True, False])
def test_script_laisse_sa_trace(tmp_path: Path, envoi_reussi: bool, menage_reussi: bool) -> None:
    """Le vrai script, avec de faux python, age, curl et rm ; un ménage raté ne change rien."""
    bash = shutil.which("bash")
    assert bash
    (tmp_path / "deploiement").mkdir()
    shutil.copy(SCRIPT, tmp_path / "deploiement" / SCRIPT.name)
    outils = tmp_path / "outils"
    faux = {
        tmp_path / ".venv" / "bin" / "python": 'touch "$4"',
        outils / "age": 'while [ $# -gt 0 ]; do [ "$1" = --output ] && touch "$2"; shift; done',
        outils / "curl": "exit 0" if envoi_reussi else "exit 22",
    }
    if not menage_reussi:
        faux[outils / "rm"] = '[ "$1" != -rf ]'
    for chemin, corps in faux.items():
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(f"#!/bin/sh\n{corps}\n", encoding="utf-8")
        chemin.chmod(0o755)
    cles = tmp_path / "cles.txt"
    cles.write_text("age1essai\n", encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    env = {
        "PATH": f"{outils}:{os.environ['PATH']}",
        "NOMENTRACE_DATA": str(data),
        "NOMENTRACE_SAUVEGARDE_URL": "https://exemple.test/o/",
        "NOMENTRACE_SAUVEGARDE_CLES": str(cles),
        "NOMENTRACE_SAUVEGARDE_EXPIRE": "2099-01-01",
    }
    commande = [bash, str(tmp_path / "deploiement" / SCRIPT.name)]
    resultat = subprocess.run(commande, env=env, capture_output=True, text=True, check=False)
    assert (resultat.returncode == 0) is envoi_reussi, resultat.stderr
    alertes = sauvegarde_nuit.alertes(data, datetime.now())
    assert (alertes == []) is envoi_reussi
    if not envoi_reussi:
        assert "envoi" in alertes[0]
