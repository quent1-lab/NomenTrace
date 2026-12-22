"""Droits d'accès : qui peut appeler quelle route, et sur quels composants.

Chaque route de l'API figure dans la table REGLES avec la condition qu'elle exige. Une route
absente de la table est réservée à l'administrateur : une route ajoutée plus tard ne peut
pas s'ouvrir par oubli. Un test vérifie que toutes les routes y sont déclarées.

Les rôles :
- lecteur : lit tout, télécharge les exports Excel ;
- contributeur : écrit sur les composants des blocs qui lui sont attribués, fait les
  mouvements de stock et les imports (ligne par ligne, dans ses blocs). Trois permissions
  s'ajoutent au cas par cas : « achats » (commandes, réceptions, demandes de devis,
  modification des fournisseurs), « ensembles » (création et modification de
  l'arborescence), « attributs » (création et modification des attributs et de leurs
  valeurs) et « planning » (pôles, lots, tâches, périodes, jalons, membres). Un contributeur
  sans « planning » règle les dates, l'avancement et les intervenants des tâches dont il est
  responsable ou intervenant. Tout contributeur peut proposer un fournisseur, qui reste
  « à valider » ;
- administrateur : tout, dont les paramètres, les budgets, les utilisateurs, le nettoyage,
  les sauvegardes et la validation des fournisseurs.

Le rôle dans un projet est le plus fort du rôle direct (table `acces`) et du profil
d'organisme du compte, quand le projet est rangé dans un dossier de cet organisme (PROFILS) ;
l'administrateur du serveur est administrateur partout.
"""

import logging
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from backend import db
from backend.erreurs import ErreurMetier, Introuvable

journal_log = logging.getLogger(__name__)

LECTEUR = "lecteur"
CONTRIBUTEUR = "contributeur"
ADMINISTRATEUR = "administrateur"
ROLES: tuple[str, ...] = (LECTEUR, CONTRIBUTEUR, ADMINISTRATEUR)

ACHATS = "achats"
ENSEMBLES = "ensembles"
ATTRIBUTS = "attributs"
PLANNING = "planning"
PERMISSIONS: tuple[str, ...] = (ACHATS, ENSEMBLES, ATTRIBUTS, PLANNING)

GESTION = "gestion"
LECTURE_ORGANISME = "lecture"
ACHATS_STOCK = "achats_stock"
# Profil d'organisme → (rôle, tous les blocs, permissions) dans chaque projet de l'organisme.
PROFILS: dict[str, tuple[str, bool, frozenset[str]]] = {
    GESTION: (ADMINISTRATEUR, False, frozenset()),
    LECTURE_ORGANISME: (LECTEUR, False, frozenset()),
    ACHATS_STOCK: (CONTRIBUTEUR, True, frozenset({ACHATS})),
}
RESPONSABLE_ACHATS = "responsable_achats"


class AccesRefuse(ErreurMetier):
    """L'utilisateur est connecté mais n'a pas le droit de faire cela."""

    def __init__(self, message: str) -> None:
        super().__init__(message, 403)


class NonConnecte(ErreurMetier):
    def __init__(self) -> None:
        super().__init__("Connexion requise.", 401)


@dataclass(frozen=True)
class Utilisateur:
    """Utilisateur d'une requête, avec ses droits sur le projet de la requête.

    `role` vaut None si le compte n'a aucun accès à ce projet. `tous_blocs` : contributeur
    de tous les blocs (profil d'organisme « achats et stock »).
    """

    id: int | None
    identifiant: str
    nom: str
    role: str | None
    blocs: frozenset[str] = field(default_factory=frozenset)
    permissions: frozenset[str] = field(default_factory=frozenset)
    local: bool = False
    tous_blocs: bool = False
    admin_serveur: bool = False
    # Requête faite par un assistant IA (route MCP) : limitée aux routes de ses outils.
    mcp: bool = False

    @property
    def admin(self) -> bool:
        return self.role == ADMINISTRATEUR

    def ecrit(self) -> bool:
        return self.role in (CONTRIBUTEUR, ADMINISTRATEUR)

    def a_permission(self, permission: str) -> bool:
        return self.admin or (self.role == CONTRIBUTEUR and permission in self.permissions)

    def ecrit_bloc(self, bloc: str | None) -> bool:
        return self.admin or (self.role == CONTRIBUTEUR and (self.tous_blocs or bloc in self.blocs))

    def description(self) -> dict:
        """Ce que l'interface a besoin de savoir pour masquer ce qui est interdit."""
        return {
            "id": self.id,
            "identifiant": self.identifiant,
            "nom": self.nom,
            "role": self.role,
            "blocs": sorted(self.blocs),
            "permissions": sorted(self.permissions),
            "local": self.local,
            "tous_blocs": self.tous_blocs,
            "admin_serveur": self.admin_serveur,
        }


UTILISATEUR_LOCAL = Utilisateur(
    id=None,
    identifiant="local",
    nom="local",
    role=ADMINISTRATEUR,
    local=True,
    admin_serveur=True,
)


def combiner(direct: Utilisateur, profil: str | None, admin_serveur: bool) -> Utilisateur:
    """Rôle effectif : le plus fort du rôle direct et du profil d'organisme ; union du reste."""
    if admin_serveur:
        role, tous, permissions = ADMINISTRATEUR, False, frozenset[str]()
    elif profil is not None:
        role, tous, permissions = PROFILS[profil]
    else:
        return direct
    if direct.role is not None and ROLES.index(direct.role) > ROLES.index(role):
        role = direct.role
    return replace(
        direct,
        role=role,
        tous_blocs=direct.tous_blocs or tous,
        permissions=direct.permissions | permissions,
        admin_serveur=admin_serveur,
    )


# --- Vérifications ------------------------------------------------------------------------------


def exiger_admin(utilisateur: Utilisateur) -> None:
    if not utilisateur.admin:
        raise AccesRefuse("Action réservée à un administrateur.")


def exiger_ecriture(utilisateur: Utilisateur) -> None:
    if not utilisateur.ecrit():
        raise AccesRefuse("Votre rôle de lecteur ne permet pas de modifier les données.")


def exiger_permission(utilisateur: Utilisateur, permission: str) -> None:
    if not utilisateur.a_permission(permission):
        libelle = {
            ACHATS: "les achats",
            ENSEMBLES: "les ensembles",
            ATTRIBUTS: "les attributs",
            PLANNING: "le planning",
        }[permission]
        raise AccesRefuse(f"Vous n'avez pas la permission de modifier {libelle}.")


def exiger_bloc(utilisateur: Utilisateur, bloc: str | None) -> None:
    exiger_ecriture(utilisateur)
    if not utilisateur.ecrit_bloc(bloc):
        raise AccesRefuse(
            f"Le bloc « {bloc} » ne vous est pas attribué : ses composants ne sont modifiables"
            " que par ses contributeurs."
        )


def bloc_composant(conn: sqlite3.Connection, identifiant: str) -> str:
    ligne = db.fetch_one(conn, "SELECT bloc_code FROM composant WHERE id = ?", (identifiant,))
    if ligne is None:
        raise Introuvable(f"Composant « {identifiant} » introuvable.")
    return str(ligne["bloc_code"])


def exiger_composant(conn: sqlite3.Connection, utilisateur: Utilisateur, identifiant: str) -> None:
    if not utilisateur.admin:
        exiger_bloc(utilisateur, bloc_composant(conn, identifiant))


def _entier(identifiant: str) -> int:
    try:
        return int(identifiant)
    except ValueError:
        raise Introuvable(f"Identifiant invalide : « {identifiant} ».") from None


def exiger_affectation(
    conn: sqlite3.Connection, utilisateur: Utilisateur, identifiant: str
) -> None:
    if utilisateur.admin:
        return
    ligne = db.fetch_one(
        conn, "SELECT composant_id FROM affectation WHERE id = ?", (_entier(identifiant),)
    )
    if ligne is None:
        raise Introuvable(f"Affectation {identifiant} introuvable.")
    exiger_composant(conn, utilisateur, ligne["composant_id"])


def exiger_document(conn: sqlite3.Connection, utilisateur: Utilisateur, identifiant: str) -> None:
    """Document d'un composant : bloc du composant ; document d'une commande : achats."""
    if utilisateur.admin:
        return
    ligne = db.fetch_one(
        conn,
        "SELECT composant_id, commande_numero FROM document WHERE id = ?",
        (_entier(identifiant),),
    )
    if ligne is None:
        raise Introuvable(f"Document {identifiant} introuvable.")
    if ligne["composant_id"]:
        exiger_composant(conn, utilisateur, ligne["composant_id"])
    else:
        exiger_permission(utilisateur, ACHATS)


CHAMPS_BUDGET: frozenset[str] = frozenset({"budget_cible_ht", "budget_verrouille"})


def exiger_budget(utilisateur: Utilisateur, champs: set[str] | frozenset[str]) -> None:
    """Budgets d'ensemble : l'arbitrage reste à l'administrateur."""
    if champs & CHAMPS_BUDGET and not utilisateur.admin:
        raise AccesRefuse("Les budgets d'ensemble sont réservés à un administrateur.")


def exiger_statut_fournisseur(
    conn: sqlite3.Connection, utilisateur: Utilisateur, nom: str, statut: str | None
) -> None:
    """Valider un fournisseur, ou lui retirer sa validation, revient à l'administrateur."""
    if utilisateur.admin or statut is None:
        return
    actuel = db.fetch_one(conn, "SELECT statut FROM fournisseur WHERE nom = ?", (nom,))
    if actuel is not None and actuel["statut"] != statut:
        raise AccesRefuse("La validation d'un fournisseur est réservée à un administrateur.")


# --- Table des routes ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Regle:
    """Condition d'accès d'une route.

    niveau : 'public' (sans connexion), 'session' (connecté, même sans accès au projet),
    'commun' (connecté, hors de tout projet : la route contrôle l'organisme ou le dossier
    visé),
    'lecture', 'ecriture' (contributeur ou administrateur, contrôle fin dans la route),
    'permission', 'composant', 'affectation', 'document' (contrôle sur le paramètre de
    chemin `parametre`) ou 'admin'.
    """

    niveau: str
    permission: str | None = None
    parametre: str | None = None


PUBLIC = Regle("public")
SESSION = Regle("session")
COMMUN = Regle("commun")
LECTURE = Regle("lecture")
ECRITURE = Regle("ecriture")
ADMIN = Regle("admin")
ACHAT = Regle("permission", ACHATS)
ENSEMBLE = Regle("permission", ENSEMBLES)
ATTRIBUT = Regle("permission", ATTRIBUTS)
PLAN = Regle("permission", PLANNING)
COMPOSANT = Regle("composant", parametre="identifiant")

REGLES: dict[tuple[str, str], Regle] = {
    # Session, invitation, santé
    ("GET", "/api/sante"): PUBLIC,
    ("POST", "/api/session"): PUBLIC,
    ("DELETE", "/api/session"): PUBLIC,
    ("GET", "/api/session"): SESSION,
    ("POST", "/api/invitation/verifier"): PUBLIC,
    ("POST", "/api/invitation"): PUBLIC,
    # Hiérarchie : accueil, organismes, dossiers, projets (contrôle fin dans le service)
    ("GET", "/api/accueil"): COMMUN,
    ("POST", "/api/organismes"): COMMUN,
    ("GET", "/api/organismes/{code}"): COMMUN,
    ("PATCH", "/api/organismes/{code}"): COMMUN,
    ("DELETE", "/api/organismes/{code}"): COMMUN,
    ("POST", "/api/organismes/{code}/dossiers"): COMMUN,
    ("POST", "/api/organismes/{code}/membres"): COMMUN,
    ("PATCH", "/api/organismes/{code}/membres/{identifiant}"): COMMUN,
    ("DELETE", "/api/organismes/{code}/membres/{identifiant}"): COMMUN,
    ("GET", "/api/dossiers/{code}"): COMMUN,
    ("PATCH", "/api/dossiers/{code}"): COMMUN,
    ("DELETE", "/api/dossiers/{code}"): COMMUN,
    ("POST", "/api/dossiers/{code}/projets"): COMMUN,
    ("POST", "/api/dossiers/{code}/responsables"): COMMUN,
    ("DELETE", "/api/dossiers/{code}/responsables/{identifiant}"): COMMUN,
    # Commandes communes d'un dossier (contrôle fin dans services/communes.py)
    ("GET", "/api/dossiers/{code}/commandes"): COMMUN,
    ("GET", "/api/dossiers/{code}/planning/periodes-en-double"): COMMUN,
    ("POST", "/api/dossiers/{code}/planning/periodes-en-double"): COMMUN,
    ("POST", "/api/dossiers/{code}/planning/pauses/apercu"): COMMUN,
    ("GET", "/api/dossiers/{code}/communes"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes"): COMMUN,
    ("GET", "/api/dossiers/{code}/communes/fournisseurs"): COMMUN,
    ("GET", "/api/dossiers/{code}/communes/candidats"): COMMUN,
    ("GET", "/api/dossiers/{code}/communes/{numero}"): COMMUN,
    ("PATCH", "/api/dossiers/{code}/communes/{numero}"): COMMUN,
    ("DELETE", "/api/dossiers/{code}/communes/{numero}"): COMMUN,
    ("GET", "/api/dossiers/{code}/communes/{numero}/candidats"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes/{numero}/lignes"): COMMUN,
    ("PATCH", "/api/dossiers/{code}/communes/{numero}/lignes/{projet}/{identifiant}"): COMMUN,
    ("DELETE", "/api/dossiers/{code}/communes/{numero}/lignes/{projet}/{identifiant}"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes/{numero}/frais"): COMMUN,
    ("PATCH", "/api/dossiers/{code}/communes/{numero}/frais/{identifiant}"): COMMUN,
    ("DELETE", "/api/dossiers/{code}/communes/{numero}/frais/{identifiant}"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes/{numero}/reception"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes/suivi/analyse"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes/suivi/appliquer"): COMMUN,
    ("GET", "/api/dossiers/{code}/communes/{numero}/demande-devis.{format_document}"): COMMUN,
    ("POST", "/api/dossiers/{code}/communes/{numero}/documents"): COMMUN,
    ("DELETE", "/api/dossiers/{code}/communes/{numero}/documents/{empreinte}"): COMMUN,
    (
        "GET",
        "/api/dossiers/{code}/communes/{numero}/documents/{projet}/{identifiant}/fichier",
    ): COMMUN,
    ("PATCH", "/api/projets/{code}"): COMMUN,
    ("DELETE", "/api/projets/{code}"): COMMUN,
    # Utilisateurs
    ("GET", "/api/utilisateurs"): ADMIN,
    ("DELETE", "/api/utilisateurs/{identifiant}"): ADMIN,
    ("POST", "/api/utilisateurs"): ADMIN,
    ("PATCH", "/api/utilisateurs/{identifiant}"): ADMIN,
    ("POST", "/api/utilisateurs/{identifiant}/invitation"): ADMIN,
    # Pilotage, paramètres, journal, export
    ("GET", "/api/mcp/reglage"): LECTURE,
    ("PATCH", "/api/mcp/reglage"): ADMIN,
    ("POST", "/api/mcp/jetons"): LECTURE,
    ("DELETE", "/api/mcp/jetons/{identifiant}"): LECTURE,
    # Authentifiée par son jeton (routes/mcp.py), pas par la session.
    ("POST", "/api/mcp"): PUBLIC,
    ("GET", "/api/pilotage"): LECTURE,
    ("GET", "/api/tableau-bord"): LECTURE,
    ("GET", "/api/parametres"): LECTURE,
    ("GET", "/api/envoi"): LECTURE,
    ("PATCH", "/api/parametres"): ADMIN,
    ("GET", "/api/parametres/logo"): LECTURE,
    ("GET", "/api/parametres/logo/infos"): LECTURE,
    ("POST", "/api/parametres/logo"): ADMIN,
    ("DELETE", "/api/parametres/logo"): ADMIN,
    ("GET", "/api/journal"): LECTURE,
    ("GET", "/api/historique"): LECTURE,
    ("GET", "/api/historique/tables"): LECTURE,
    ("GET", "/api/historique/export"): LECTURE,
    ("POST", "/api/export"): ECRITURE,
    ("GET", "/api/export/classeur"): LECTURE,
    ("GET", "/api/recherche"): LECTURE,
    # Attributs et listes
    ("GET", "/api/attributs"): LECTURE,
    ("POST", "/api/attributs"): ATTRIBUT,
    ("POST", "/api/attributs/exemples"): ATTRIBUT,
    ("PATCH", "/api/attributs/{code}"): ATTRIBUT,
    ("POST", "/api/attributs/{code}/valeurs"): ATTRIBUT,
    ("PATCH", "/api/attributs/{code}/valeurs/{valeur:path}"): ATTRIBUT,
    ("GET", "/api/attributs/{code}/repartition"): LECTURE,
    ("GET", "/api/attributs/{code}/calcul"): LECTURE,
    ("GET", "/api/attributs/{code}/ensembles"): LECTURE,
    ("GET", "/api/attributs/{code}/blocs"): LECTURE,
    ("GET", "/api/listes"): LECTURE,
    ("POST", "/api/listes/{liste}"): ADMIN,
    ("PATCH", "/api/listes/{liste}/{code:path}"): ADMIN,
    ("DELETE", "/api/listes/{liste}/{code:path}"): ADMIN,
    # Planning : structure avec la permission planning ; une tâche se modifie aussi par son
    # responsable ou ses intervenants (dates, avancement, intervenants : contrôle dans la route).
    ("GET", "/api/planning"): LECTURE,
    ("GET", "/api/planning/archives"): LECTURE,
    ("GET", "/api/planning/comparaison"): LECTURE,
    ("GET", "/api/planning/comparaison/export"): LECTURE,
    ("POST", "/api/planning/{chemin}"): PLAN,
    ("PATCH", "/api/planning/{chemin}/{identifiant}"): PLAN,
    ("POST", "/api/planning/{chemin}/{identifiant}/archiver"): PLAN,
    ("POST", "/api/planning/{chemin}/{identifiant}/desarchiver"): PLAN,
    # Instantané d'un jalon (PLA-02) : demandé ou annulé par l'administrateur du projet.
    ("POST", "/api/planning/jalons/{identifiant}/instantane"): ADMIN,
    ("POST", "/api/planning/jalons/{identifiant}/instantane/annuler"): ADMIN,
    ("POST", "/api/planning/jalons/{identifiant}/instantane/refaire"): ADMIN,
    ("POST", "/api/planning/taches"): PLAN,
    ("GET", "/api/planning/taches/{identifiant}"): LECTURE,
    ("PATCH", "/api/planning/taches/{identifiant}"): ECRITURE,
    ("POST", "/api/planning/taches/{identifiant}/archiver"): PLAN,
    ("POST", "/api/planning/taches/{identifiant}/desarchiver"): PLAN,
    ("GET", "/api/planning/taches/{identifiant}/decalage"): LECTURE,
    ("POST", "/api/planning/taches/{identifiant}/decalage"): PLAN,
    # Blocs
    ("GET", "/api/blocs"): LECTURE,
    ("POST", "/api/blocs"): ADMIN,
    ("GET", "/api/blocs/{code}/prochain-id"): LECTURE,
    ("PATCH", "/api/blocs/{code}"): ADMIN,
    ("GET", "/api/blocs/{code}/modele"): LECTURE,
    # Ensembles et affectations (budgets : contrôle dans la route, réservés à l'administrateur)
    ("GET", "/api/ensembles"): LECTURE,
    ("GET", "/api/ensembles/arbre"): LECTURE,
    ("GET", "/api/ensembles/repartition"): LECTURE,
    ("GET", "/api/ensembles/incoherences"): LECTURE,
    ("GET", "/api/ensembles/{code}"): LECTURE,
    ("POST", "/api/ensembles"): ENSEMBLE,
    ("PATCH", "/api/ensembles/{code}"): ENSEMBLE,
    ("POST", "/api/ensembles/{code}/archiver"): ENSEMBLE,
    ("POST", "/api/ensembles/{code}/desarchiver"): ENSEMBLE,
    ("GET", "/api/ensembles/{code}/copie"): LECTURE,
    ("POST", "/api/ensembles/{code}/copie"): ENSEMBLE,
    ("GET", "/api/ensembles/{code}/composants"): LECTURE,
    ("GET", "/api/ensembles/{code}/modele"): LECTURE,
    ("POST", "/api/ensembles/{code}/affectations"): ECRITURE,
    # Montage : des mouvements de stock, comme POST /api/mouvements
    ("POST", "/api/ensembles/{code}/montage"): ECRITURE,
    ("POST", "/api/ensembles/{code}/demontage"): ECRITURE,
    ("PATCH", "/api/affectations/{identifiant}"): Regle("affectation", parametre="identifiant"),
    ("DELETE", "/api/affectations/{identifiant}"): Regle("affectation", parametre="identifiant"),
    # Fournisseurs : tout contributeur en propose (« à valider »), la permission achats les
    # modifie, l'administrateur les valide et les archive (contrôle du statut dans la route).
    ("GET", "/api/fournisseurs"): LECTURE,
    ("POST", "/api/fournisseurs"): ECRITURE,
    ("POST", "/api/fournisseurs/comparaison"): ADMIN,
    ("POST", "/api/fournisseurs/comparaison/appliquer"): ADMIN,
    ("GET", "/api/fournisseurs/{nom:path}"): LECTURE,
    ("POST", "/api/fournisseurs/{nom:path}/archiver"): ADMIN,
    ("POST", "/api/fournisseurs/{nom:path}/desarchiver"): ADMIN,
    ("PATCH", "/api/fournisseurs/{nom:path}"): ACHAT,
    # Composants
    ("GET", "/api/composants"): LECTURE,
    ("GET", "/api/composants/export"): LECTURE,
    ("GET", "/api/composants/catalogue"): ECRITURE,
    ("GET", "/api/composants/catalogue/reprise"): ECRITURE,
    ("GET", "/api/composants/createurs"): LECTURE,
    # En masse : écriture, puis droit par bloc vérifié composant par composant (composants_lot)
    ("POST", "/api/composants/lot/modification"): ECRITURE,
    ("POST", "/api/composants/lot/affectation"): ECRITURE,
    ("GET", "/api/composants/{identifiant}"): LECTURE,
    ("POST", "/api/composants"): ECRITURE,
    ("PATCH", "/api/composants/{identifiant}"): COMPOSANT,
    ("POST", "/api/composants/{identifiant}/archiver"): COMPOSANT,
    ("POST", "/api/composants/{identifiant}/desarchiver"): COMPOSANT,
    ("POST", "/api/composants/{identifiant}/reclasser"): ADMIN,
    ("PUT", "/api/composants/{identifiant}/attributs"): COMPOSANT,
    # Visas : posés par l'administrateur et la permission achats, vus de tous
    ("GET", "/api/visas/compte"): LECTURE,
    ("POST", "/api/visas"): ACHAT,
    # Achats et stock
    ("GET", "/api/commandes"): LECTURE,
    ("GET", "/api/demandes-devis"): LECTURE,
    ("POST", "/api/demandes-devis"): ACHAT,
    ("POST", "/api/commandes"): ACHAT,
    ("GET", "/api/commandes/{numero}"): LECTURE,
    ("PATCH", "/api/commandes/{numero}"): ACHAT,
    ("POST", "/api/commandes/{numero}/archiver"): ACHAT,
    ("POST", "/api/commandes/{numero}/desarchiver"): ACHAT,
    ("GET", "/api/commandes/{numero}/demande-devis.{format_document}"): LECTURE,
    ("POST", "/api/suivi-achats/analyse"): ACHAT,
    ("POST", "/api/suivi-achats/appliquer"): ACHAT,
    ("GET", "/api/commandes/{numero}/frais"): LECTURE,
    ("POST", "/api/commandes/{numero}/frais"): ACHAT,
    ("PATCH", "/api/frais/{identifiant}"): ACHAT,
    ("DELETE", "/api/frais/{identifiant}"): ACHAT,
    ("GET", "/api/commandes/{numero}/lignes"): LECTURE,
    ("POST", "/api/commandes/{numero}/lignes"): ACHAT,
    ("POST", "/api/commandes/{numero}/lignes/lot"): ACHAT,
    ("GET", "/api/commandes/{numero}/candidats"): LECTURE,
    ("PATCH", "/api/commandes/{numero}/lignes/{identifiant}"): ACHAT,
    ("DELETE", "/api/commandes/{numero}/lignes/{identifiant}"): ACHAT,
    ("POST", "/api/commandes/{numero}/reception"): ACHAT,
    ("POST", "/api/commandes/{numero}/lignes/{identifiant}/retour"): ACHAT,
    ("GET", "/api/stock"): LECTURE,
    ("GET", "/api/mouvements"): LECTURE,
    ("POST", "/api/mouvements"): ECRITURE,
    # Emplacements et comptage : comme les mouvements de stock
    ("POST", "/api/stock/ranger"): ECRITURE,
    ("GET", "/api/stock/rangements"): LECTURE,
    ("POST", "/api/stock/inventaire"): ECRITURE,
    # Documents
    ("GET", "/api/commandes/{numero}/documents"): LECTURE,
    ("POST", "/api/commandes/{numero}/documents"): ACHAT,
    ("GET", "/api/composants/{identifiant}/documents"): LECTURE,
    ("POST", "/api/composants/{identifiant}/documents"): COMPOSANT,
    ("GET", "/api/documents/{identifiant}/fichier"): LECTURE,
    ("GET", "/api/documents/{identifiant}/contenu"): LECTURE,
    ("POST", "/api/commandes/{numero}/documents/contenu"): ACHAT,
    ("POST", "/api/composants/{identifiant}/documents/contenu"): COMPOSANT,
    ("PATCH", "/api/documents/{identifiant}"): Regle("document", parametre="identifiant"),
    ("DELETE", "/api/documents/{identifiant}"): Regle("document", parametre="identifiant"),
    # Imports (application : contrôle ligne par ligne)
    ("GET", "/api/imports"): LECTURE,
    ("POST", "/api/imports"): ECRITURE,
    ("GET", "/api/imports/{depot}"): LECTURE,
    ("GET", "/api/modeles/vierge"): LECTURE,
    ("GET", "/api/modeles/consigne-ia"): LECTURE,
    ("POST", "/api/imports/{depot}/appliquer"): ECRITURE,
    ("POST", "/api/imports/{depot}/abandonner"): ECRITURE,
    # Nettoyage
    ("GET", "/api/nettoyage/composants"): LECTURE,
    ("POST", "/api/nettoyage/composants"): ADMIN,
    ("GET", "/api/nettoyage/commandes"): LECTURE,
    ("POST", "/api/nettoyage/commandes"): ADMIN,
    ("GET", "/api/nettoyage/entites"): LECTURE,
    ("DELETE", "/api/nettoyage/entites/{type_entite}/{cle:path}"): ADMIN,
    ("POST", "/api/nettoyage/journal/purge"): ADMIN,
    # Sauvegardes : l'archive contient toute la base
    ("GET", "/api/sauvegardes"): ADMIN,
    ("GET", "/api/sauvegardes/archive"): ADMIN,
    ("GET", "/api/sauvegardes/corbeille"): ADMIN,
    ("POST", "/api/sauvegardes/corbeille/vider"): ADMIN,
    ("POST", "/api/sauvegardes"): ADMIN,
    ("POST", "/api/sauvegardes/{nom}/restaurer"): ADMIN,
}


def get_regle(methode: str, chemin: str) -> Regle:
    """Règle d'une route ; refus par défaut (administrateur) pour une route non déclarée."""
    regle = REGLES.get(("GET" if methode == "HEAD" else methode, chemin))
    if regle is None:
        journal_log.warning(
            "Route sans règle d'accès, réservée à l'administrateur : %s %s", methode, chemin
        )
        return ADMIN
    return regle


def verifier(
    regle: Regle,
    utilisateur: Utilisateur | None,
    conn: sqlite3.Connection,
    parametres: Mapping[str, str],
) -> None:
    """Lève NonConnecte ou AccesRefuse si l'utilisateur ne satisfait pas la règle."""
    if regle.niveau == "public":
        return
    if utilisateur is None:
        raise NonConnecte()
    if regle.niveau in ("session", "commun"):
        return
    if utilisateur.role is None:
        raise AccesRefuse("Votre compte n'a pas accès à ce projet.")
    if regle.niveau == "lecture":
        return
    if regle.niveau == "admin":
        exiger_admin(utilisateur)
        return
    exiger_ecriture(utilisateur)
    match regle.niveau:
        case "ecriture":
            return
        case "permission":
            exiger_permission(utilisateur, str(regle.permission))
        case "composant":
            exiger_composant(conn, utilisateur, parametres[str(regle.parametre)])
        case "affectation":
            exiger_affectation(conn, utilisateur, parametres[str(regle.parametre)])
        case "document":
            exiger_document(conn, utilisateur, parametres[str(regle.parametre)])
        case _:
            raise AccesRefuse("Règle d'accès inconnue.")
