"""Routes du planning : lecture calculée, structure, tâches, décalage des suivantes."""

import sqlite3
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response

from backend import db
from backend.arrondi import round_output
from backend.deps import Connecte, Emplacements, Projet, get_conn, get_conn_comptes
from backend.erreurs import ErreurMetier
from backend.models import ElementPlanning, TacheCreation, TacheModif
from backend.services import (
    comptes,
    droits,
    instantanes,
    instantanes_comparaison,
    instantanes_export,
    planning,
    planning_lecture,
    planning_taches,
)

router = APIRouter(prefix="/api/planning", tags=["planning"])
TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
ConnComptes = Annotated[sqlite3.Connection, Depends(get_conn_comptes)]

# Chemin de l'API → table ; et champs obligatoires à la création.
TableChemin = Literal["membres", "poles", "lots", "periodes", "jalons"]
TABLES: dict[str, str] = {
    "membres": "membre",
    "poles": "pole",
    "lots": "lot_planning",
    "periodes": "periode",
    "jalons": "jalon",
}
OBLIGATOIRES: dict[str, tuple[str, ...]] = {
    "membre": ("nom",),
    "pole": ("nom",),
    "lot_planning": ("nom", "pole_id"),
    "periode": ("nom", "debut", "fin"),
    "jalon": ("nom", "date"),
}


def _valeurs(table: str, corps: ElementPlanning) -> dict:
    valeurs = corps.model_dump(exclude_unset=True)
    hors = sorted(set(valeurs) - planning.COLONNES[table])
    if hors:
        raise ErreurMetier(
            f"Champ(s) sans objet pour {planning.LIBELLES[table]} : {', '.join(hors)}."
        )
    return valeurs


@router.get("")
def read_planning(
    conn: Conn,
    comptes_conn: ConnComptes,
    projet: Projet,
    emp: Emplacements,
    utilisateur: Connecte,
    jour: date | None = None,
) -> dict:
    """Planning calculé au jour donné (date de référence par défaut) ; les membres suivent les
    comptes, sauf dans un instantané, qui garde ceux du jour de la prise."""
    if not utilisateur.local and not emp.lecture_seule:
        liste = [
            {"id": u["id"], "nom": u["nom"]}
            for u in comptes.list_utilisateurs(comptes_conn, projet)
            if u["actif"]
        ]
        planning.sync_membres(conn, liste)
    resultat = planning_lecture.get_planning(conn, jour)
    resultat["moi"] = planning.membre_du_compte(conn, utilisateur.id)
    return round_output(resultat)


@router.get("/archives")
def read_archives(conn: Conn) -> dict:
    """Éléments archivés, pour les désarchiver depuis l'écran."""
    return planning.list_archives(conn)


@router.post("/taches", status_code=201)
def create_tache(corps: TacheCreation, conn: Conn) -> dict:
    return planning_taches.create_tache(conn, corps.model_dump(exclude_unset=True))


@router.get("/taches/{identifiant}")
def read_tache(identifiant: str, conn: Conn) -> dict:
    return planning_taches.get_tache(conn, identifiant)


@router.patch("/taches/{identifiant}")
def update_tache(identifiant: str, corps: TacheModif, conn: Conn, utilisateur: Connecte) -> dict:
    """Permission planning : tout. Sinon, sur ses propres tâches : dates, avancement,
    intervenants."""
    modifications = corps.model_dump(exclude_unset=True)
    if not utilisateur.a_permission(droits.PLANNING):
        droits.exiger_ecriture(utilisateur)
        if not set(modifications) <= planning_taches.CHAMPS_DU_RESPONSABLE:
            raise droits.AccesRefuse(
                "Sans la permission planning, seuls les dates, l'avancement et les"
                " intervenants de vos tâches se modifient."
            )
        membre = planning.membre_du_compte(conn, utilisateur.id)
        if not planning_taches.est_concerne(conn, identifiant, membre):
            raise droits.AccesRefuse(
                "Cette tâche n'est pas la vôtre : vous n'en êtes ni responsable, ni intervenant."
            )
    return planning_taches.patch_tache(conn, identifiant, modifications)


@router.post("/taches/{identifiant}/archiver")
def archive_tache(identifiant: str, conn: Conn) -> dict:
    planning.archiver(conn, "tache", identifiant)
    return {"statut": "archivé"}


@router.post("/taches/{identifiant}/desarchiver")
def unarchive_tache(identifiant: str, conn: Conn) -> dict:
    planning.desarchiver(conn, "tache", identifiant)
    return {"statut": "désarchivé"}


@router.get("/taches/{identifiant}/decalage")
def read_decalage(identifiant: str, conn: Conn, jour: date | None = None) -> list[dict]:
    """Aperçu : nouvelles dates des tâches suivantes, en chaîne, sans rien écrire."""
    return planning_lecture.decalage_suivantes(conn, identifiant, jour or db.jour_reference(conn))


@router.post("/taches/{identifiant}/decalage")
def apply_decalage(identifiant: str, conn: Conn, jour: date | None = None) -> list[dict]:
    """Applique le décalage des suivantes, tout ou rien."""
    return planning_taches.decaler_suivantes(conn, identifiant, jour or db.jour_reference(conn))


@router.get("/comparaison")
def read_comparaison(emp: Emplacements, avant: str, apres: str | None = None) -> dict:
    """Différences entre l'instantané `avant` et l'instantané `apres`, ou l'état actuel."""
    return round_output(instantanes_comparaison.compare(emp, avant, apres))


# Déclarée avant /{chemin}/{identifiant}, sinon « comparaison/export » y serait lu.
@router.get("/comparaison/export")
def export_comparaison(emp: Emplacements, avant: str, apres: str | None = None) -> Response:
    """Classeur Excel de la comparaison : synthèse, composants et tâches, tout compris."""
    contenu = instantanes_export.build_export(emp, avant, apres)
    return Response(
        contenu,
        media_type=TYPE_XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="{instantanes_export.nom_fichier(avant)}"'
        },
    )


@router.post("/jalons/{identifiant}/instantane")
def request_instantane(
    identifiant: str, conn: Conn, comptes_conn: ConnComptes, emp: Emplacements
) -> dict:
    """Demande l'instantané d'un jalon : pris tout de suite si sa date est arrivée."""
    return instantanes.demander(conn, emp, comptes_conn, identifiant)


@router.post("/jalons/{identifiant}/instantane/annuler")
def cancel_instantane(identifiant: str, conn: Conn) -> dict:
    return instantanes.annuler(conn, identifiant)


@router.post("/jalons/{identifiant}/instantane/refaire")
def redo_instantane(
    identifiant: str, conn: Conn, comptes_conn: ConnComptes, emp: Emplacements
) -> dict:
    """Remplace l'instantané pris d'un jalon par une prise de l'état actuel."""
    return instantanes.refaire(conn, emp, comptes_conn, identifiant)


@router.post("/{chemin}", status_code=201)
def create_element(chemin: TableChemin, corps: ElementPlanning, conn: Conn) -> dict:
    table = TABLES[chemin]
    valeurs = _valeurs(table, corps)
    manquants = [c for c in OBLIGATOIRES[table] if valeurs.get(c) is None]
    if manquants:
        raise ErreurMetier(f"Champ(s) obligatoire(s) : {', '.join(manquants)}.")
    return planning.create(conn, table, valeurs)


@router.patch("/{chemin}/{identifiant}")
def update_element(
    chemin: TableChemin,
    identifiant: str,
    corps: ElementPlanning,
    conn: Conn,
    comptes_conn: ConnComptes,
    emp: Emplacements,
) -> dict:
    table = TABLES[chemin]
    resultat = planning.patch(conn, table, identifiant, _valeurs(table, corps))
    if table == "jalon" and resultat["instantane"] and resultat["instantane_le"] is None:
        # Date avancée au jour ou avant : l'instantané prévu est pris maintenant.
        instantanes.prendre_dus(emp, comptes_conn, conn=conn)
        resultat = planning.lire(conn, table, identifiant, actif=False)
    return resultat


def _exiger_admin_si_instantane(
    chemin: str, identifiant: str, conn: sqlite3.Connection, utilisateur: droits.Utilisateur
) -> None:
    """Un jalon dont l'instantané est pris ne s'archive ni ne se désarchive que par un
    administrateur ; les autres éléments restent à la permission planning."""
    if chemin == "jalons":
        jalon = planning.lire(conn, "jalon", identifiant, actif=False)
        if jalon["instantane_le"] is not None:
            droits.exiger_admin(utilisateur)


@router.post("/{chemin}/{identifiant}/archiver")
def archive_element(
    chemin: TableChemin, identifiant: str, conn: Conn, utilisateur: Connecte
) -> dict:
    _exiger_admin_si_instantane(chemin, identifiant, conn, utilisateur)
    planning.archiver(conn, TABLES[chemin], identifiant)
    return {"statut": "archivé"}


@router.post("/{chemin}/{identifiant}/desarchiver")
def unarchive_element(
    chemin: TableChemin, identifiant: str, conn: Conn, utilisateur: Connecte
) -> dict:
    _exiger_admin_si_instantane(chemin, identifiant, conn, utilisateur)
    planning.desarchiver(conn, TABLES[chemin], identifiant)
    return {"statut": "désarchivé"}
