"""Dépendances FastAPI partagées par les routes : connexions, utilisateur, droits."""

import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from typing import Annotated

from fastapi import Depends, Request

from backend import db
from backend.erreurs import ErreurMetier, Introuvable
from backend.services import authentification, comptes, droits, instantanes, mcp_outils
from backend.services.droits import Utilisateur
from backend.services.export_excel import PlanificateurExport
from backend.services.mcp import CLE_PORTEE
from backend.services.projets import EmplacementsProjet

COOKIE_SESSION = "nomentrace_session"


def get_projet(request: Request) -> str:
    """Code du projet de la requête, posé par l'aiguillage d'après l'adresse /p/<code>/."""
    return request.state.projet


Projet = Annotated[str, Depends(get_projet)]

# Routes servies sous la référence d'un dossier : ses seuls réglages communs.
ROUTES_REFERENCE: tuple[str, ...] = (
    "/api/session",
    "/api/sante",
    "/api/blocs",
    "/api/listes",
    "/api/attributs",
    "/api/parametres",
    "/api/envoi",
    "/api/journal",
    "/api/historique",
)
# Planning sous la référence d'un dossier (PLA-04) : sa lecture, ses périodes, jalons et
# pauses, rien d'autre (ni tâches, ni pôles, ni comparaison) ; les routes refusent le reste.
ROUTES_PLANNING_REFERENCE: tuple[str, ...] = (
    "/api/planning/periodes",
    "/api/planning/jalons",
    "/api/planning/pauses",
    "/api/planning/archives",
)
# Sous la référence d'un organisme : la liste des fournisseurs, et les listes en lecture
# (l'écran les charge au démarrage).
ROUTES_ORGANISME: tuple[str, ...] = (
    "/api/session",
    "/api/sante",
    "/api/fournisseurs",
    "/api/nettoyage/entites/fournisseur/",
    "/api/journal",
    "/api/historique",
)


# Routes sans objet dans l'instantané d'un jalon : elles liraient des données vivantes hors de
# la base du projet (sauvegardes, dépôts d'import, catalogue des autres projets, comptes) ou
# ouvriraient l'assistant IA, réservé à l'état vivant. La comparaison ouvre elle-même ses deux
# états depuis le projet vivant.
ROUTES_HORS_INSTANTANE: tuple[str, ...] = (
    "/api/planning/comparaison",
    "/api/mcp",
    "/api/sauvegardes",
    "/api/imports",
    "/api/composants/catalogue",
    "/api/utilisateurs",
)


def _route_de_reference(request: Request, code: str) -> bool:
    chemin = request.scope["path"]
    if code.startswith("org-"):
        lecture_listes = request.method == "GET" and chemin.startswith("/api/listes")
        return chemin.startswith(ROUTES_ORGANISME) or lecture_listes
    if chemin == "/api/planning" or chemin.startswith(ROUTES_PLANNING_REFERENCE):
        return True
    return chemin.startswith(ROUTES_REFERENCE)


def get_emplacements(request: Request) -> EmplacementsProjet:
    """Base et dossiers du projet de la requête ; 503 s'il est hors ligne."""
    code = get_projet(request)
    registre = request.app.state.registre
    emp = registre.projets.get(code)
    if code in registre.references and not _route_de_reference(request, code):
        raise Introuvable("Une référence ne sert que ses réglages communs.")
    if emp is None:
        raise ErreurMetier(
            f"Le projet « {code} » est hors ligne : sa base n'a pas pu être préparée au"
            " démarrage. Voir le journal du serveur.",
            503,
        )
    jalon = getattr(request.state, "instantane", None)
    if jalon is not None:
        # Adresse /p/<code>/j/<jalon>/ : la base de l'instantané, ouverte en lecture seule.
        if code in registre.references or request.scope["path"].startswith(ROUTES_HORS_INSTANTANE):
            raise Introuvable("Cette page n'existe pas dans un instantané.")
        return instantanes.ouvrir(emp, jalon)
    return emp


Emplacements = Annotated[EmplacementsProjet, Depends(get_emplacements)]


def get_export(request: Request, emp: Emplacements) -> PlanificateurExport:
    """Planificateur de l'export Excel du projet de la requête."""
    return request.app.state.exports[emp.code]


Export = Annotated[PlanificateurExport, Depends(get_export)]


def get_conn_comptes(request: Request) -> Iterator[sqlite3.Connection]:
    """Connexion à la base des comptes pour la durée de la requête."""
    conn = db.connect(request.app.state.chemin_comptes)
    try:
        yield conn
    finally:
        conn.close()


def get_utilisateur(request: Request) -> Utilisateur | None:
    """Utilisateur de la requête : implicite en mode local, sinon lu depuis la session.

    Les droits sont relus dans la base à chaque requête : un rôle retiré ou un compte
    désactivé prend effet immédiatement, sans attendre la fin de la session.

    Une requête émise par la route MCP porte le compte de son jeton dans sa portée ASGI
    (jamais dans un en-tête) : l'utilisateur est marqué `mcp`, signé « (IA) » au journal.
    """
    appel_mcp = request.scope.get(CLE_PORTEE)
    if request.app.state.mode_local:
        if appel_mcp is not None:
            return replace(droits.UTILISATEUR_LOCAL, nom="local (IA)", mcp=True)
        return droits.UTILISATEUR_LOCAL
    if appel_mcp is not None:
        conn = db.connect(request.app.state.chemin_comptes)
        try:
            utilisateur = comptes.get_utilisateur(
                conn, appel_mcp["utilisateur_id"], get_projet(request)
            )
        finally:
            conn.close()
        return replace(utilisateur, nom=f"{utilisateur.nom} (IA)", mcp=True)
    jeton = request.cookies.get(COOKIE_SESSION)
    if not jeton:
        return None
    conn = db.connect(request.app.state.chemin_comptes)
    try:
        utilisateur_id = authentification.get_session(conn, jeton)
        if utilisateur_id is None:
            return None
        return comptes.get_utilisateur(conn, utilisateur_id, get_projet(request))
    finally:
        conn.close()


UtilisateurRequete = Annotated[Utilisateur | None, Depends(get_utilisateur)]


def get_conn(emp: Emplacements, utilisateur: UtilisateurRequete) -> Iterator[sqlite3.Connection]:
    """Connexion à la base du projet ; ses écritures sont journalisées au nom de l'utilisateur.

    La base doit exister : une requête n'en crée jamais une vide.
    """
    conn = db.connect(emp.base, utilisateur.nom if utilisateur else None, creer=False)
    try:
        yield conn
    finally:
        conn.close()


def verifier_acces(
    request: Request,
    utilisateur: UtilisateurRequete,
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
) -> None:
    """Applique la règle de la route demandée (table REGLES de services/droits.py)."""
    route = request.scope.get("route")
    chemin = getattr(route, "path", "")
    regle = droits.get_regle(request.method, chemin)
    droits.verifier(regle, utilisateur, conn, request.path_params)
    if (
        utilisateur is not None
        and utilisateur.mcp
        and (request.method, chemin) not in (mcp_outils.ROUTES)
    ):
        raise droits.AccesRefuse("Cette action n'est pas ouverte à un assistant IA.")


def exiger_mode_connecte(request: Request) -> None:
    """Routes des comptes : sans objet en mode local, où aucun compte n'existe."""
    if request.app.state.mode_local:
        raise ErreurMetier("Mode local : aucun compte à gérer, la connexion est désactivée.", 409)


def get_connecte(utilisateur: UtilisateurRequete) -> Utilisateur:
    """Utilisateur d'une route qui exige une connexion (déjà vérifiée par verifier_acces)."""
    if utilisateur is None:
        raise droits.NonConnecte()
    return utilisateur


Connecte = Annotated[Utilisateur, Depends(get_connecte)]


def get_auteur(utilisateur: UtilisateurRequete) -> str | None:
    """Nom de l'utilisateur connecté, qui signe une action ; None en mode local (sans compte).

    Sert de valeur par défaut aux champs « déposé par », « demandée par », « par qui » : en
    mode connecté, on sait qui agit, il n'y a plus à le saisir.
    """
    if utilisateur is None or utilisateur.local:
        return None
    return utilisateur.nom


Auteur = Annotated[str | None, Depends(get_auteur)]


# --- Routes communes : hors de tout projet ------------------------------------------------------


def get_compte(request: Request) -> Utilisateur | None:
    """Compte de la requête, sans rôle de projet ; implicite en mode local.

    Les routes communes (accueil, organismes, dossiers, connexion) n'ouvrent aucune base de
    projet : elles répondent même si le projet de l'instance est hors ligne.
    """
    if request.app.state.mode_local:
        return droits.UTILISATEUR_LOCAL
    jeton = request.cookies.get(COOKIE_SESSION)
    if not jeton:
        return None
    conn = db.connect(request.app.state.chemin_comptes)
    try:
        utilisateur_id = authentification.get_session(conn, jeton)
        return comptes.get_compte(conn, utilisateur_id) if utilisateur_id is not None else None
    finally:
        conn.close()


CompteRequete = Annotated[Utilisateur | None, Depends(get_compte)]


def verifier_acces_commun(request: Request, compte: CompteRequete) -> None:
    """Règle d'une route commune (table REGLES) ; le contrôle fin est fait par le service."""
    route = request.scope.get("route")
    regle = droits.get_regle(request.method, getattr(route, "path", ""))
    droits.verifier(regle, compte, None, request.path_params)


def get_compte_connecte(compte: CompteRequete) -> Utilisateur:
    if compte is None:
        raise droits.NonConnecte()
    return compte


Compte = Annotated[Utilisateur, Depends(get_compte_connecte)]
