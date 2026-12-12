"""Routes des fournisseurs."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.arrondi import round_output
from backend.deps import Connecte, Emplacements, get_conn, get_conn_comptes
from backend.models import ApplicationListeFournisseurs, FournisseurCreation, FournisseurModif
from backend.services import fournisseurs, fournisseurs_liste, fournisseurs_proposes

router = APIRouter(prefix="/api/fournisseurs", tags=["fournisseurs"])
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
ConnComptes = Annotated[sqlite3.Connection, Depends(get_conn_comptes)]


@router.get("")
def read_fournisseurs(
    request: Request, emp: Emplacements, conn: Conn, comptes: ConnComptes, base: bool = False
) -> list[dict]:
    if base and not emp.lecture_seule:
        # Organisme libre : noms de la base absents de la liste du projet.
        noms = fournisseurs_proposes.noms_de_la_base(
            conn, comptes, request.app.state.registre, emp.code
        )
        return [{"nom": nom} for nom in noms]
    return fournisseurs.list_fournisseurs(conn)


@router.post("", status_code=201)
def create_fournisseur(
    corps: FournisseurCreation,
    request: Request,
    emp: Emplacements,
    conn: Conn,
    comptes: ConnComptes,
    utilisateur: Connecte,
) -> dict:
    return fournisseurs_proposes.create_depuis_projet(
        conn, comptes, request.app.state.registre, emp.code, utilisateur, corps.model_dump()
    )


@router.post("/comparaison")
async def compare_liste(fichier: Annotated[UploadFile, File()], conn: Conn) -> dict:
    contenu = await fichier.read()
    # Lecture du classeur hors de la boucle d'événements, pour ne pas figer le serveur.
    lus = await run_in_threadpool(fournisseurs_liste.read_liste, contenu)
    return await run_in_threadpool(fournisseurs_liste.compare_liste, conn, lus)


@router.post("/comparaison/appliquer")
def apply_liste(corps: ApplicationListeFournisseurs, conn: Conn) -> dict:
    return fournisseurs_liste.apply_liste(
        conn,
        [c.model_dump() for c in corps.creations],
        [
            {"nom": c.nom, "champs": c.champs.model_dump(exclude_unset=True)}
            for c in corps.completions
        ],
    )


@router.get("/{nom:path}")
def read_fiche(nom: str, conn: Conn) -> dict:
    return round_output(fournisseurs.get_fiche(conn, nom))


@router.post("/{nom:path}/archiver")
def archive_fournisseur(nom: str, conn: Conn) -> dict:
    fournisseurs.archive_fournisseur(conn, nom)
    return {"statut": "archivé"}


@router.post("/{nom:path}/desarchiver")
def unarchive_fournisseur(nom: str, conn: Conn) -> dict:
    fournisseurs.unarchive_fournisseur(conn, nom)
    return {"statut": "désarchivé"}


@router.patch("/{nom:path}")
def update_fournisseur(
    nom: str,
    corps: FournisseurModif,
    request: Request,
    emp: Emplacements,
    conn: Conn,
    comptes: ConnComptes,
    utilisateur: Connecte,
) -> dict:
    return fournisseurs_proposes.patch_depuis_projet(
        conn,
        comptes,
        request.app.state.registre,
        emp.code,
        utilisateur,
        nom,
        corps.model_dump(exclude_unset=True),
    )
