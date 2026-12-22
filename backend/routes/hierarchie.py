"""Routes communes : accueil, organismes, dossiers et rangement des projets.

Elles n'ouvrent la base d'aucun projet pour vérifier les droits : le service contrôle
l'organisme ou le dossier visé (services/hierarchie.py).
"""

import sqlite3
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from backend.arrondi import round_output
from backend.deps import Compte, get_conn_comptes
from backend.models import (
    ApercuPause,
    DossierCreation,
    DossierModif,
    MembreOrganisme,
    OrganismeCreation,
    OrganismeModif,
    ProfilModif,
    ProjetCreation,
    ProjetModif,
    RemplacementPeriodes,
    ResponsableAchats,
)
from backend.services import (
    accueil,
    autonomie,
    budgets,
    hierarchie,
    planning_pauses,
    planning_periodes,
    projets,
    reference,
    registre_achats,
    retrait_projet,
    sauvegarde_nuit,
)

router = APIRouter(prefix="/api", tags=["hierarchie"])
ConnComptes = Annotated[sqlite3.Connection, Depends(get_conn_comptes)]


@router.get("/accueil")
def read_accueil(request: Request, compte: Compte, conn: ConnComptes) -> dict:
    etat = request.app.state
    resultat = round_output(accueil.get_accueil(conn, etat.registre, compte))
    resultat["alertes"] = (
        sauvegarde_nuit.alertes(etat.dossier_data, datetime.now()) if compte.admin_serveur else []
    )
    if resultat["alertes"]:
        resultat["destination"] = None  # l'accueil porte un avertissement : ne pas le sauter
    return resultat


# --- Organismes ---------------------------------------------------------------------------------


@router.post("/organismes", status_code=201)
def create_organisme(
    corps: OrganismeCreation, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    etat = request.app.state
    organisme, emp = hierarchie.create_organisme(
        conn, compte, corps.code, corps.nom, (etat.dossier_data, etat.dossier_echange)
    )
    etat.registre.references.add(emp.code)
    projets.mettre_en_ligne(etat.registre, etat.exports, emp)
    return organisme


@router.get("/organismes/{code}")
def read_organisme(code: str, request: Request, compte: Compte, conn: ConnComptes) -> dict:
    vue = accueil.get_vue_organisme(conn, request.app.state.registre, compte, code)
    return round_output(vue)


@router.patch("/organismes/{code}")
def update_organisme(
    code: str, corps: OrganismeModif, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    modifs = corps.model_dump(exclude_unset=True)
    libre = modifs.pop("fournisseurs_libres", None)
    registre = request.app.state.registre
    organisme = hierarchie.patch_organisme(conn, compte, code, modifs)
    if libre is None:
        return organisme
    propagation_ = autonomie.regler_fournisseurs(conn, registre, compte, code, libre)
    return {**hierarchie.get_organisme(conn, code), "propagation": propagation_}


@router.post("/organismes/{code}/dossiers", status_code=201)
def create_dossier(
    code: str, corps: DossierCreation, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    etat = request.app.state
    dossier, emp = hierarchie.create_dossier(
        conn, compte, code, corps.model_dump(), (etat.dossier_data, etat.dossier_echange)
    )
    etat.registre.references.add(emp.code)
    projets.mettre_en_ligne(etat.registre, etat.exports, emp)
    return dossier


@router.post("/organismes/{code}/membres", status_code=201)
def create_membre(code: str, corps: MembreOrganisme, compte: Compte, conn: ConnComptes) -> dict:
    return hierarchie.invite_membre(conn, compte, code, corps.model_dump())


@router.patch("/organismes/{code}/membres/{identifiant}")
def update_membre(
    code: str, identifiant: int, corps: ProfilModif, compte: Compte, conn: ConnComptes
) -> dict:
    hierarchie.set_profil(conn, compte, code, identifiant, corps.profil)
    return {"statut": "modifié"}


@router.delete("/organismes/{code}/membres/{identifiant}")
def delete_membre(code: str, identifiant: int, compte: Compte, conn: ConnComptes) -> dict:
    hierarchie.retirer_membre(conn, compte, code, identifiant)
    return {"statut": "retiré"}


# --- Dossiers et projets ------------------------------------------------------------------------


@router.get("/dossiers/{code}")
def read_dossier(code: str, request: Request, compte: Compte, conn: ConnComptes) -> dict:
    return round_output(accueil.get_vue_dossier(conn, request.app.state.registre, compte, code))


@router.get("/dossiers/{code}/commandes")
def read_registre_achats(code: str, request: Request, compte: Compte, conn: ConnComptes) -> dict:
    registre = request.app.state.registre
    return round_output(registre_achats.get_registre(conn, registre, compte, code))


@router.post("/dossiers/{code}/planning/pauses/apercu")
def preview_pause(
    code: str, corps: ApercuPause, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    """Effet d'une pause sur le planning de chaque projet du dossier ; n'écrit rien."""
    registre = request.app.state.registre
    return planning_pauses.apercu(conn, registre, compte, code, corps.model_dump())


@router.get("/dossiers/{code}/planning/periodes-en-double")
def read_periodes_en_double(code: str, request: Request, compte: Compte, conn: ConnComptes) -> dict:
    """Aperçu : périodes des projets qui font double emploi avec celles du dossier."""
    return planning_periodes.apercu(conn, request.app.state.registre, compte, code)


@router.post("/dossiers/{code}/planning/periodes-en-double")
def archive_periodes_en_double(
    code: str, corps: RemplacementPeriodes, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    acceptees = [p.model_dump() for p in corps.periodes]
    registre = request.app.state.registre
    return planning_periodes.appliquer(conn, registre, compte, code, acceptees)


@router.patch("/dossiers/{code}")
def update_dossier(
    code: str, corps: DossierModif, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    registre = request.app.state.registre
    modifs = budgets.convertir(
        corps.model_dump(exclude_unset=True), budgets.taux_du_dossier(registre, code)
    )
    libres = modifs.pop("libres", None)
    bascule = autonomie.regler(conn, registre, compte, code, libres) if libres else frozenset()
    dossier = hierarchie.patch_dossier(conn, compte, code, modifs)
    return {**dossier, "propagation": reference.propager(conn, registre, code, bascule=bascule)}


@router.post("/dossiers/{code}/projets", status_code=201)
def create_projet(
    code: str, corps: ProjetCreation, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    etat = request.app.state
    emp, invitation = hierarchie.create_projet(
        conn, compte, code, corps.model_dump(), (etat.dossier_data, etat.dossier_echange)
    )
    projets.mettre_en_ligne(etat.registre, etat.exports, emp)
    reference.apres_creation(conn, etat.registre, emp.code, code)
    return {"code": emp.code, "invitation": invitation}


@router.post("/dossiers/{code}/responsables", status_code=201)
def create_responsable(
    code: str, corps: ResponsableAchats, compte: Compte, conn: ConnComptes
) -> dict:
    hierarchie.add_responsable(conn, compte, code, corps.utilisateur_id)
    return {"statut": "ajouté"}


@router.delete("/dossiers/{code}/responsables/{identifiant}")
def delete_responsable(code: str, identifiant: int, compte: Compte, conn: ConnComptes) -> dict:
    hierarchie.retirer_responsable(conn, compte, code, identifiant)
    return {"statut": "retiré"}


@router.patch("/projets/{code}")
def update_projet(
    code: str, corps: ProjetModif, request: Request, compte: Compte, conn: ConnComptes
) -> dict:
    registre = request.app.state.registre
    taux = budgets.taux_pour_projet(conn, registre, code)
    modifs = budgets.convertir(corps.model_dump(exclude_unset=True), taux)
    return hierarchie.patch_projet(conn, compte, code, modifs, registre)


@router.delete("/projets/{code}")
def delete_projet(
    code: str,
    request: Request,
    compte: Compte,
    conn: ConnComptes,
    confirmation: str | None = None,
) -> dict:
    etat = request.app.state
    return retrait_projet.delete_projet(
        conn, compte, code, etat.registre, etat.exports, confirmation
    )


@router.delete("/dossiers/{code}")
def delete_dossier(
    code: str, request: Request, compte: Compte, conn: ConnComptes, confirmation: str = ""
) -> dict:
    return retrait_projet.delete_dossier(conn, compte, code, request.app.state, confirmation)


@router.delete("/organismes/{code}")
def delete_organisme(
    code: str, request: Request, compte: Compte, conn: ConnComptes, confirmation: str = ""
) -> dict:
    return retrait_projet.delete_organisme(conn, compte, code, request.app.state, confirmation)
