"""Aperçu d'une pause du dossier avant de la poser, de la déplacer ou de la retirer (PLA-05).

Chaque projet du dossier est lu sur une copie en mémoire de sa base, où la pause est appliquée :
rien n'est écrit dans les projets. Le résultat donne les tâches qui bougent, celles déjà terminées
qui gardent leurs dates, la fin du planning avant et après, et les jalons que des tâches passaient
et ne passent plus.
"""

import sqlite3
from pathlib import Path
from typing import Any

from backend import db
from backend.erreurs import ErreurMetier, Introuvable
from backend.services import calendrier, communes, hierarchie, planning, reference
from backend.services.droits import Utilisateur
from backend.services.projets import Registre

ID_APERCU = "PAU-apercu"
SQL_TACHES = """
SELECT f.id, t.nom, m.nom AS mere, l.pole_id, f.debut, f.fin, f.avancement
FROM v_tache_feuille f JOIN tache t ON t.id = f.id
JOIN lot_planning l ON l.id = f.lot_id AND l.archive = 0
JOIN pole p ON p.id = l.pole_id AND p.archive = 0
LEFT JOIN tache m ON m.id = f.parent_id
"""


def _appliquer(copie: sqlite3.Connection, dossier: str, pause: dict[str, Any]) -> None:
    """Pose, déplace ou retire la pause dans la copie, verrou levé (la copie est jetée)."""
    copie.execute("UPDATE reglages_imposes SET propagation = 1")
    if pause.get("id"):
        copie.execute("UPDATE pause SET archive = 1 WHERE id = ?", (pause["id"],))
    if not pause.get("retirer"):
        copie.execute(
            "INSERT INTO pause (id, nom, debut, fin, dossier) VALUES (?, 'aperçu', ?, ?, ?)",
            (ID_APERCU, pause["debut"], pause["fin"], dossier),
        )


def _jalons_depasses(
    jalons: list[dict], avant: dict[str, dict], apres: dict[str, dict]
) -> list[dict]:
    resultat = []
    for j in jalons:
        taches = [
            t["nom"]
            for i, t in apres.items()
            if t["avancement"] < 100
            and avant[i]["fin"] <= j["date"] < t["fin"]
            and j["pole_id"] in (None, t["pole_id"])
        ]
        if taches:
            resultat.append({"nom": j["nom"], "date": j["date"], "taches": taches})
    return resultat


def _effet(base: Path, dossier: str, pause: dict[str, Any]) -> dict:
    source = db.connect(base, creer=False)
    copie = sqlite3.connect(":memory:")
    copie.row_factory = sqlite3.Row
    try:
        source.backup(copie)
        avant = {t["id"]: t for t in db.fetch_all(copie, SQL_TACHES)}
        dates = calendrier.feuilles(copie)
        _appliquer(copie, dossier, pause)
        figees = calendrier.figer_terminees(copie, dates)
        apres = {t["id"]: t for t in db.fetch_all(copie, SQL_TACHES)}
        jalons = db.fetch_all(
            copie, "SELECT nom, date, pole_id FROM jalon WHERE archive = 0 ORDER BY date"
        )
    finally:
        copie.close()
        source.close()
    bougent = [
        {
            "id": i,
            "nom": t["nom"],
            "mere": t["mere"],
            "avant": {"debut": avant[i]["debut"], "fin": avant[i]["fin"]},
            "apres": {"debut": t["debut"], "fin": t["fin"]},
        }
        for i, t in apres.items()
        if (t["debut"], t["fin"]) != (avant[i]["debut"], avant[i]["fin"])
    ]
    bougent.sort(key=lambda t: (t["avant"]["debut"], t["id"]))
    return {
        "nb_taches": len(apres),
        "taches": bougent,
        "terminees_gardees": sum(1 for i in figees if i in apres),
        "fin_avant": max((t["fin"] for t in avant.values()), default=None),
        "fin_apres": max((t["fin"] for t in apres.values()), default=None),
        "jalons_depasses": _jalons_depasses(jalons, avant, apres),
    }


def _verifier(registre: Registre, dossier: str, pause: dict[str, Any]) -> None:
    if not pause.get("retirer"):
        if not (pause.get("debut") and pause.get("fin")):
            raise ErreurMetier("Indiquer le premier et le dernier jour de la pause.")
        planning.verifier_dates(pause["debut"], pause["fin"])
    elif not pause.get("id"):
        raise ErreurMetier("Indiquer la pause à retirer.")
    if not pause.get("id"):
        return
    ref = registre.projets.get(reference.code_reference(dossier))
    if ref is None:
        raise ErreurMetier("La référence du dossier est hors ligne : réessayer plus tard.", 503)
    conn = db.connect(ref.base, creer=False)
    try:
        if db.fetch_one(conn, "SELECT 1 FROM pause WHERE id = ?", (pause["id"],)) is None:
            raise Introuvable(f"Pause « {pause['id']} » introuvable.")
    finally:
        conn.close()


def apercu(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    code: str,
    pause: dict[str, Any],
) -> dict:
    """Effet de la pause sur chaque projet du dossier ; n'écrit rien."""
    dossier = hierarchie.get_dossier(conn, code)
    hierarchie.exiger_gestion(conn, compte, dossier["organisme"])
    _verifier(registre, code, pause)
    codes = reference.projets_du_dossier(conn, code)
    noms = communes.noms_des_projets(conn, codes)
    projets, hors_ligne = [], []
    for p in codes:
        emp = registre.projets.get(p)
        if emp is None or not communes.lisible(emp.base):
            hors_ligne.append(noms[p])
        else:
            projets.append({"projet": p, "nom": noms[p], **_effet(emp.base, code, pause)})
    return {"projets": projets, "hors_ligne": hors_ligne}
