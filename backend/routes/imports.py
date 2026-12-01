"""Routes des modèles à remplir et de l'import des fichiers de l'équipe."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from backend.deps import Auteur, Connecte, Emplacements, get_conn, get_conn_comptes
from backend.models import ApplicationImport
from backend.services import (
    fournisseurs_proposes,
    guide_import,
    import_analyse,
    import_application,
    import_depots,
    modeles,
)

router = APIRouter(prefix="/api", tags=["import"])
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
ConnComptes = Annotated[sqlite3.Connection, Depends(get_conn_comptes)]
TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _telecharger(chemin: object) -> FileResponse:
    return FileResponse(chemin, media_type=TYPE_XLSX, filename=chemin.name)  # type: ignore[attr-defined]


@router.get("/blocs/{code}/modele")
def read_modele_bloc(code: str, emp: Emplacements, conn: Conn) -> FileResponse:
    return _telecharger(modeles.generate_modele_bloc(conn, emp.modeles, code))


@router.get("/ensembles/{code}/modele")
def read_modele_ensemble(code: str, emp: Emplacements, conn: Conn) -> FileResponse:
    return _telecharger(modeles.generate_modele_ensemble(conn, emp.modeles, code))


@router.get("/modeles/vierge")
def read_modele_vierge(emp: Emplacements, conn: Conn) -> FileResponse:
    return _telecharger(modeles.generate_modele_vierge(conn, emp.modeles))


@router.get("/modeles/consigne-ia")
def read_consigne_ia(conn: Conn) -> dict:
    return {"consigne": guide_import.build_prompt(conn)}


@router.get("/imports")
def read_depots(conn: Conn) -> list[dict]:
    return import_depots.list_depots(conn)


@router.post("/imports", status_code=201)
async def create_depot(
    emp: Emplacements,
    conn: Conn,
    fichiers: Annotated[list[UploadFile], File()],
    auteur: Auteur,
    depose_par: Annotated[str | None, Form()] = None,
) -> dict:
    contenus = [(f.filename or "fichier.xlsx", await f.read()) for f in fichiers]
    # La lecture des classeurs est longue : hors de la boucle, pour ne pas figer le serveur.
    depot = await run_in_threadpool(
        import_analyse.analyse_depot,
        conn,
        emp.imports,
        contenus,
        auteur or (depose_par or "").strip() or None,
    )
    return {"depot": depot}


@router.get("/imports/{depot}")
def read_depot(depot: int, conn: Conn) -> dict:
    return import_depots.get_depot(conn, depot)


@router.post("/imports/{depot}/appliquer")
def apply_depot(
    depot: int,
    corps: ApplicationImport,
    request: Request,
    emp: Emplacements,
    conn: Conn,
    comptes: ConnComptes,
    utilisateur: Connecte,
) -> dict:
    proposes = fournisseurs_proposes.proposer_depuis_depot(
        conn, comptes, request.app.state.registre, emp.code, depot, corps.decisions, utilisateur
    )
    return import_application.apply_depot(
        conn,
        emp.base,
        emp.sauvegardes,
        depot,
        corps.decisions,
        utilisateur,
        proposes,
    )


@router.post("/imports/{depot}/abandonner")
def abandon_depot(depot: int, conn: Conn, utilisateur: Connecte) -> dict:
    import_depots.abandon_depot(conn, depot, utilisateur)
    return {"statut": "abandonné"}
