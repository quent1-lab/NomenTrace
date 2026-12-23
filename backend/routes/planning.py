"""Routes du planning : lecture calculée, structure, tâches, décalage des suivantes."""

import sqlite3
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response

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
    planning_dossier,
    planning_lecture,
    planning_taches,
    reference,
)

router = APIRouter(prefix="/api/planning", tags=["planning"])
TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
ConnComptes = Annotated[sqlite3.Connection, Depends(get_conn_comptes)]

# Chemin de l'API → table ; et champs obligatoires à la création.
TableChemin = Literal["membres", "poles", "lots", "periodes", "jalons", "pauses"]
TABLES: dict[str, str] = {
    "membres": "membre",
    "poles": "pole",
    "lots": "lot_planning",
    "periodes": "periode",
    "jalons": "jalon",
    "pauses": "pause",
}
OBLIGATOIRES: dict[str, tuple[str, ...]] = {
    "membre": ("nom",),
    "pole": ("nom",),
    "lot_planning": ("nom", "pole_id"),
    "periode": ("nom", "debut", "fin"),
    "jalon": ("nom", "date"),
    "pause": ("nom", "debut", "fin"),
}


def _dossier_de_reference(projet: str) -> str | None:
    """Code du dossier quand la requête porte sur sa référence (paramètres communs)."""
    if projet.startswith(reference.PREFIXE_REFERENCE):
        return projet[len(reference.PREFIXE_REFERENCE) :]
    return None


def _exiger_cadre(chemin: str, projet: str) -> None:
    """Dans la référence d'un dossier, seuls les périodes, jalons et pauses se règlent."""
    if _dossier_de_reference(projet) and chemin not in ("periodes", "jalons", "pauses"):
        raise ErreurMetier("Le dossier ne pose que des périodes, des jalons et des pauses.", 403)


def _exiger_pause_du_dossier(
    chemin: str, identifiant: str, projet: str, conn: sqlite3.Connection
) -> None:
    """Une pause ne se règle ni ne se remet en service que dans la référence d'un dossier : un
    projet sorti du dossier peut seulement archiver celles qu'il a gardées."""
    if chemin != "pauses" or _dossier_de_reference(projet):
        return
    ligne = planning.lire(conn, "pause", identifiant, actif=False)
    planning.exiger_du_projet(conn, "pause", ligne)
    raise ErreurMetier("Une pause se règle dans le planning du dossier.", 403)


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
    if not utilisateur.local and not emp.lecture_seule and not _dossier_de_reference(projet):
        liste = [
            {"id": u["id"], "nom": u["nom"]}
            for u in comptes.list_utilisateurs(comptes_conn, projet)
            if u["actif"]
        ]
        planning.sync_membres(conn, liste)
    resultat = planning_lecture.get_planning(conn, jour)
    planning_dossier.marquer(conn, resultat)
    resultat["moi"] = planning.membre_du_compte(conn, utilisateur.id)
    return round_output(resultat)


@router.get("/archives")
def read_archives(conn: Conn, projet: Projet) -> dict:
    """Éléments archivés, pour les désarchiver depuis l'écran ; les pauses, au dossier seul."""
    archives = planning.list_archives(conn)
    return archives if _dossier_de_reference(projet) else {**archives, "pauses": []}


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
    identifiant: str, conn: Conn, comptes_conn: ConnComptes, emp: Emplacements, projet: Projet
) -> dict:
    """Demande l'instantané d'un jalon : pris tout de suite si sa date est arrivée. Dans la
    référence d'un dossier, coche seulement la case : chaque projet le prendra à sa date."""
    if _dossier_de_reference(projet):
        return planning_dossier.demander(conn, identifiant)
    return instantanes.demander(conn, emp, comptes_conn, identifiant)


@router.post("/jalons/{identifiant}/instantane/annuler")
def cancel_instantane(identifiant: str, conn: Conn, projet: Projet) -> dict:
    if _dossier_de_reference(projet):
        return planning_dossier.annuler(conn, identifiant)
    return instantanes.annuler(conn, identifiant)


@router.post("/jalons/{identifiant}/instantane/refaire")
def redo_instantane(
    identifiant: str, conn: Conn, comptes_conn: ConnComptes, emp: Emplacements, projet: Projet
) -> dict:
    """Remplace l'instantané pris d'un jalon par une prise de l'état actuel."""
    if _dossier_de_reference(projet):
        raise ErreurMetier("Les paramètres communs ne prennent pas d'instantané.", 403)
    return instantanes.refaire(conn, emp, comptes_conn, identifiant)


@router.post("/{chemin}", status_code=201)
def create_element(
    chemin: TableChemin,
    corps: ElementPlanning,
    conn: Conn,
    comptes_conn: ConnComptes,
    projet: Projet,
) -> dict:
    _exiger_cadre(chemin, projet)
    table = TABLES[chemin]
    valeurs = _valeurs(table, corps)
    manquants = [c for c in OBLIGATOIRES[table] if valeurs.get(c) is None]
    if manquants:
        raise ErreurMetier(f"Champ(s) obligatoire(s) : {', '.join(manquants)}.")
    dossier = _dossier_de_reference(projet)
    if dossier:
        return planning_dossier.create(conn, comptes_conn, dossier, table, valeurs)
    if table == "pause":
        raise ErreurMetier("Une pause se pose dans le planning du dossier.", 403)
    return planning.create(conn, table, valeurs)


@router.patch("/{chemin}/{identifiant}")
def update_element(
    chemin: TableChemin,
    identifiant: str,
    corps: ElementPlanning,
    conn: Conn,
    comptes_conn: ConnComptes,
    emp: Emplacements,
    projet: Projet,
    request: Request,
) -> dict:
    _exiger_cadre(chemin, projet)
    _exiger_pause_du_dossier(chemin, identifiant, projet, conn)
    table = TABLES[chemin]
    valeurs = _valeurs(table, corps)
    dossier = _dossier_de_reference(projet)
    if dossier:
        planning_dossier.verifier_patch(
            conn, comptes_conn, request.app.state.registre, dossier, table, identifiant, valeurs
        )
        return planning.patch(conn, table, identifiant, valeurs)
    resultat = planning.patch(conn, table, identifiant, valeurs)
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
    chemin: TableChemin, identifiant: str, conn: Conn, utilisateur: Connecte, projet: Projet
) -> dict:
    _exiger_cadre(chemin, projet)
    _exiger_admin_si_instantane(chemin, identifiant, conn, utilisateur)
    planning.archiver(conn, TABLES[chemin], identifiant)
    return {"statut": "archivé"}


@router.post("/{chemin}/{identifiant}/desarchiver")
def unarchive_element(
    chemin: TableChemin, identifiant: str, conn: Conn, utilisateur: Connecte, projet: Projet
) -> dict:
    _exiger_cadre(chemin, projet)
    _exiger_pause_du_dossier(chemin, identifiant, projet, conn)
    _exiger_admin_si_instantane(chemin, identifiant, conn, utilisateur)
    planning.desarchiver(conn, TABLES[chemin], identifiant)
    return {"statut": "désarchivé"}
