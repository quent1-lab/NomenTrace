"""Routes de l'écran nettoyage : contrôles, actions en lot, suppressions, purge du journal."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from backend.arrondi import round_output
from backend.deps import Emplacements, get_conn, get_conn_comptes
from backend.models import PurgeJournal, TraitementLot
from backend.services import fournisseurs_proposes, nettoyage, suppressions
from backend.services.projets import EmplacementsProjet

router = APIRouter(prefix="/api/nettoyage", tags=["nettoyage"])
Conn = Annotated[sqlite3.Connection, Depends(get_conn)]
ConnComptes = Annotated[sqlite3.Connection, Depends(get_conn_comptes)]


def _emplacements(emp: EmplacementsProjet) -> suppressions.Emplacements:
    return suppressions.Emplacements(emp.base, emp.sauvegardes, emp.documents)


@router.get("/composants")
def read_controles_composants(conn: Conn) -> dict:
    return nettoyage.list_controles_composants(conn)


@router.post("/composants")
def process_composants(corps: TraitementLot, emp: Emplacements, conn: Conn) -> dict:
    return suppressions.process_composants(
        conn, _emplacements(emp), corps.cles, corps.action, corps.simuler
    )


@router.get("/commandes")
def read_controles_commandes(conn: Conn) -> dict:
    return round_output(nettoyage.list_controles_commandes(conn))


@router.post("/commandes")
def process_commandes(corps: TraitementLot, emp: Emplacements, conn: Conn) -> dict:
    return suppressions.process_commandes(
        conn, _emplacements(emp), corps.cles, corps.action, corps.simuler
    )


@router.get("/entites")
def read_entites_supprimables(conn: Conn) -> list[dict]:
    return suppressions.list_entites_supprimables(conn)


@router.delete("/entites/{type_entite}/{cle:path}")
def delete_entite(
    type_entite: str,
    cle: str,
    request: Request,
    emp: Emplacements,
    conn: Conn,
    comptes: ConnComptes,
) -> dict:
    if type_entite == "fournisseur":
        fournisseurs_proposes.exiger_non_detenu(comptes, request.app.state.registre, emp.code, cle)
    suppressions.delete_entite(conn, _emplacements(emp), type_entite, cle)
    return {"statut": "supprimé"}


@router.post("/journal/purge")
def purge_journal(_confirmation: PurgeJournal, emp: Emplacements, conn: Conn) -> dict:
    return {"lignes_supprimees": suppressions.purge_journal(conn, _emplacements(emp))}
