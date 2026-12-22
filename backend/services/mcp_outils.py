"""Outils offerts à un assistant IA par le protocole MCP : chacun est une route de l'API.

Un outil appelle sa route dans le processus, avec l'identité du compte : mêmes validations,
mêmes droits (table REGLES), même journal, même export que l'interface. Cette liste est
aussi la liste blanche des routes qu'une requête MCP peut atteindre (`ROUTES`) : aucune
suppression, rien de réservé à l'administrateur (budgets, comptes, sauvegardes,
paramètres). L'archivage, qui se défait, est permis. Les champs exclus (budgets d'un
ensemble) sont retirés du schéma et refusés.

Le schéma d'entrée de chaque outil est tiré de la description OpenAPI de sa route : il suit
les modèles Pydantic sans être recopié.
"""

import re
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI


@dataclass(frozen=True)
class Outil:
    nom: str
    description: str
    methode: str
    chemin: str
    exclus: tuple[str, ...] = ()

    @property
    def lecture(self) -> bool:
        return self.methode == "GET"


BUDGETS = ("budget_cible_ht", "budget_verrouille")

OUTILS: tuple[Outil, ...] = (
    # --- Lecture ---
    Outil(
        "get_pilotage",
        "Tableau de bord du projet : budget, engagé, coûts, avancement des"
        " achats, commandes en retard, bloquants.",
        "GET",
        "/api/pilotage",
    ),
    Outil(
        "search",
        "Recherche plein texte dans les composants, ensembles, commandes et fournisseurs.",
        "GET",
        "/api/recherche",
    ),
    Outil(
        "get_parametres",
        "Paramètres du projet : nom, préfixe des identifiants, budget, TVA"
        " par défaut, structure qui achète.",
        "GET",
        "/api/parametres",
    ),
    Outil(
        "list_listes",
        "Listes de valeurs du projet (mode d'appro, statuts, criticité, types"
        " de mouvement, types de frais) : codes à employer en écriture et leurs libellés.",
        "GET",
        "/api/listes",
    ),
    Outil(
        "list_blocs",
        "Blocs du projet (découpage de suivi, un par composant, figé dans l'identifiant).",
        "GET",
        "/api/blocs",
    ),
    Outil(
        "list_attributs",
        "Attributs des composants et leurs valeurs possibles.",
        "GET",
        "/api/attributs",
    ),
    Outil(
        "list_composants",
        "Composants du projet, filtrables (bloc, ensemble, statuts,"
        " fournisseur…), avec quantités, prix HT, avancement et attributs. Filtre d'attribut"
        " attr : « code:vide » (à remplir), « code:renseigne », « code:sans_objet »,"
        " « code:egal:valeur », « code:entre:min:max ».",
        "GET",
        "/api/composants",
    ),
    Outil(
        "get_composant",
        "Fiche complète d'un composant par son identifiant : affectations,"
        " commandes, stock, attributs, historique.",
        "GET",
        "/api/composants/{identifiant}",
    ),
    Outil(
        "get_ensembles_arbre",
        "Arborescence des ensembles (découpage physique) avec budgets et coûts cumulés.",
        "GET",
        "/api/ensembles/arbre",
    ),
    Outil("list_ensembles", "Ensembles du projet, à plat.", "GET", "/api/ensembles"),
    Outil("get_ensemble", "Détail d'un ensemble par son code.", "GET", "/api/ensembles/{code}"),
    Outil(
        "list_composants_ensemble",
        "Composants affectés à un ensemble, avec la quantité affectée, montée et restant à"
        " monter, et le stock.",
        "GET",
        "/api/ensembles/{code}/composants",
    ),
    Outil("list_fournisseurs", "Fournisseurs du projet.", "GET", "/api/fournisseurs"),
    Outil(
        "get_fournisseur",
        "Détail d'un fournisseur par son nom.",
        "GET",
        "/api/fournisseurs/{nom:path}",
    ),
    Outil(
        "list_commandes",
        "Commandes et devis du projet, avec statut et montants.",
        "GET",
        "/api/commandes",
    ),
    Outil(
        "get_commande", "Détail d'une commande par son numéro.", "GET", "/api/commandes/{numero}"
    ),
    Outil(
        "list_lignes_commande",
        "Lignes d'une commande (lots commandés et reçus, prix d'un lot).",
        "GET",
        "/api/commandes/{numero}/lignes",
    ),
    Outil(
        "list_frais_commande",
        "Frais d'une commande (port, etc.).",
        "GET",
        "/api/commandes/{numero}/frais",
    ),
    Outil(
        "list_stock",
        "Stock par composant avec son emplacement (composants en stock, et ceux à stock nul qui"
        " ont un emplacement).",
        "GET",
        "/api/stock",
    ),
    Outil("list_mouvements", "Mouvements de stock.", "GET", "/api/mouvements"),
    Outil(
        "list_rangements",
        "Changements d'emplacement des composants (sans mouvement de stock), lus au journal et"
        " regroupés par saisie ; filtre facultatif `composant`.",
        "GET",
        "/api/stock/rangements",
    ),
    Outil(
        "get_journal",
        "Journal des modifications (qui a changé quoi, quand), le plus récent d'abord. Volumineux :"
        " filtrer par `cle_cible` (identifiant d'un composant, code d'un ensemble, numéro de"
        " commande) ou `table_cible`, et borner par `limite` (500 par défaut).",
        "GET",
        "/api/journal",
    ),
    Outil(
        "list_documents_composant",
        "Documents d'un composant, et ceux des commandes où il figure.",
        "GET",
        "/api/composants/{identifiant}/documents",
    ),
    Outil(
        "list_documents_commande",
        "Documents d'une commande (devis, bon de commande, facture…).",
        "GET",
        "/api/commandes/{numero}/documents",
    ),
    Outil(
        "get_document",
        "Contenu d'un document par son identifiant (5 Mo au plus) : rendu comme fichier.",
        "GET",
        "/api/documents/{identifiant}/contenu",
    ),
    # --- Écriture ---
    Outil(
        "create_composant",
        "Crée un composant dans un bloc ; son identifiant est généré.",
        "POST",
        "/api/composants",
    ),
    Outil(
        "update_composant",
        "Modifie les champs fournis d'un composant. Passer `modifie_le`"
        " lu juste avant pour refuser d'écraser une modification concurrente."
        " Le statut d'appro se calcule (devis, commandes, réceptions, stock) : ne le"
        " saisir que pour une valeur manuelle (hors périmètre, abandonné…), « Non lance »"
        " pour revenir au calcul.",
        "PATCH",
        "/api/composants/{identifiant}",
    ),
    Outil(
        "archive_composant",
        "Archive un composant : il sort des listes et des calculs, son historique reste.",
        "POST",
        "/api/composants/{identifiant}/archiver",
    ),
    Outil(
        "unarchive_composant",
        "Désarchive un composant (refusé s'il a été reclassé ou si son bloc est archivé).",
        "POST",
        "/api/composants/{identifiant}/desarchiver",
    ),
    Outil(
        "create_document_composant",
        "Joint un document à un composant, fichier encodé en base64 (5 Mo au plus).",
        "POST",
        "/api/composants/{identifiant}/documents/contenu",
    ),
    Outil(
        "set_attributs_composant",
        "Enregistre des valeurs d'attributs d'un composant : {code: valeur}, null efface,"
        ' {"sans_objet": true} quand l\'attribut ne concerne pas ce composant. Un nombre peut'
        " porter son unité (« 0,35 kg » dans un attribut en g).",
        "PUT",
        "/api/composants/{identifiant}/attributs",
    ),
    Outil(
        "create_ensemble",
        "Crée un ensemble (budgets exclus : ils se règlent dans l'interface).",
        "POST",
        "/api/ensembles",
        BUDGETS,
    ),
    Outil(
        "update_ensemble",
        "Modifie un ensemble (budgets exclus).",
        "PATCH",
        "/api/ensembles/{code}",
        BUDGETS,
    ),
    Outil(
        "archive_ensemble",
        "Archive un ensemble sans affectation ni sous-ensemble.",
        "POST",
        "/api/ensembles/{code}/archiver",
    ),
    Outil(
        "unarchive_ensemble",
        "Désarchive un ensemble (refusé si son parent est archivé).",
        "POST",
        "/api/ensembles/{code}/desarchiver",
    ),
    Outil(
        "create_affectation",
        "Affecte un composant à un ensemble avec une quantité.",
        "POST",
        "/api/ensembles/{code}/affectations",
    ),
    Outil(
        "create_montage",
        "Monte des pièces d'un composant affecté dans un ensemble : elles sortent du stock"
        " (refusé au-delà du stock ou du reste à monter) ; le statut de montage suit.",
        "POST",
        "/api/ensembles/{code}/montage",
    ),
    Outil(
        "create_demontage",
        "Annule le montage de pièces d'un composant dans un ensemble : elles reviennent au"
        " stock ; le statut de montage suit.",
        "POST",
        "/api/ensembles/{code}/demontage",
    ),
    Outil(
        "update_affectation",
        "Modifie la quantité d'une affectation.",
        "PATCH",
        "/api/affectations/{identifiant}",
    ),
    Outil("create_fournisseur", "Propose un fournisseur.", "POST", "/api/fournisseurs"),
    Outil("update_fournisseur", "Modifie un fournisseur.", "PATCH", "/api/fournisseurs/{nom:path}"),
    Outil("create_commande", "Crée une commande ou un devis.", "POST", "/api/commandes"),
    Outil(
        "update_commande",
        "Modifie une commande (statut, dates, montants…).",
        "PATCH",
        "/api/commandes/{numero}",
    ),
    Outil(
        "archive_commande",
        "Archive une commande : elle sort des listes et des montants engagés.",
        "POST",
        "/api/commandes/{numero}/archiver",
    ),
    Outil(
        "unarchive_commande",
        "Désarchive une commande (pas une commande issue d'une commande commune).",
        "POST",
        "/api/commandes/{numero}/desarchiver",
    ),
    Outil(
        "create_document_commande",
        "Joint un document à une commande, fichier encodé en base64 (5 Mo au plus).",
        "POST",
        "/api/commandes/{numero}/documents/contenu",
    ),
    Outil(
        "create_ligne_commande",
        "Ajoute un composant à une commande (quantité en lots).",
        "POST",
        "/api/commandes/{numero}/lignes",
    ),
    Outil(
        "update_ligne_commande",
        "Modifie une ligne de commande.",
        "PATCH",
        "/api/commandes/{numero}/lignes/{identifiant}",
    ),
    Outil(
        "create_frais", "Ajoute des frais à une commande.", "POST", "/api/commandes/{numero}/frais"
    ),
    Outil("update_frais", "Modifie des frais de commande.", "PATCH", "/api/frais/{identifiant}"),
    Outil(
        "create_retour_ligne",
        "Retour de pièces reçues d'une ligne (renvoi au fournisseur ou réception saisie par"
        " erreur) : le reçu baisse et les pièces sortent du stock. qte_recue_lue obligatoire.",
        "POST",
        "/api/commandes/{numero}/lignes/{identifiant}/retour",
    ),
    Outil(
        "create_reception",
        "Enregistre une réception (lots reçus par ligne) ; met le stock à jour.",
        "POST",
        "/api/commandes/{numero}/reception",
    ),
    Outil(
        "create_mouvement",
        "Enregistre un mouvement de stock (entrée, sortie, inventaire). Une entrée qui porte un"
        " `emplacement` y range le composant ; une sortie ne le déplace pas. Réception et retour"
        " fournisseur passent par la commande.",
        "POST",
        "/api/mouvements",
    ),
    Outil(
        "ranger_composants",
        "Range des composants dans un emplacement, sans mouvement de stock (tracé au journal) ;"
        " `emplacement` vide le retire. Tout ou rien.",
        "POST",
        "/api/stock/ranger",
    ),
    Outil(
        "inventorier_stock",
        "Inventaire : pour chaque composant, `qte_comptee` et `stock_lu` (stock actuel lu juste"
        " avant, par list_stock). Chaque écart devient un mouvement « Inventaire » ; refusé en"
        " entier (409) si un stock a changé depuis la lecture.",
        "POST",
        "/api/stock/inventaire",
    ),
    Outil(
        "create_demande_devis",
        "Crée une demande de devis auprès d'un fournisseur.",
        "POST",
        "/api/demandes-devis",
    ),
    # --- Planning ---
    Outil(
        "get_planning",
        "Planning du projet en arbre (pôles, lots, tâches, sous-tâches) avec dates,"
        " avancement pondéré par la durée, retard, tâche qui commence trop tôt, pièces"
        " attendues, réceptions prévues, périodes, jalons et membres ; `jour` (AAAA-MM-JJ)"
        " recalcule à une autre date.",
        "GET",
        "/api/planning",
    ),
    Outil(
        "get_tache",
        "Tâche du planning : dates affichées (pauses du dossier comprises, `debut_saisi` et"
        " `fin_saisie` sans elles), avancement, responsable, intervenants,"
        " tâches précédentes, pièces attendues.",
        "GET",
        "/api/planning/taches/{identifiant}",
    ),
    Outil(
        "create_tache",
        "Crée une tâche dans un lot (lot_id) ou une sous-tâche (parent_id) ; responsable et"
        " intervenants sont des membres (MEM-…).",
        "POST",
        "/api/planning/taches",
    ),
    Outil(
        "update_tache",
        "Modifie une tâche : dates, avancement (0 à 100), responsable, intervenants, tâches"
        " précédentes (« commence après »), pièces attendues. Dates et avancement d'une tâche"
        " à sous-tâches sont calculés : modifier ses sous-tâches.",
        "PATCH",
        "/api/planning/taches/{identifiant}",
    ),
    Outil(
        "archive_tache",
        "Archive une tâche : elle sort du planning et des calculs.",
        "POST",
        "/api/planning/taches/{identifiant}/archiver",
    ),
    Outil(
        "unarchive_tache",
        "Désarchive une tâche.",
        "POST",
        "/api/planning/taches/{identifiant}/desarchiver",
    ),
    Outil(
        "get_decalage_suivantes",
        "Aperçu du décalage des tâches qui suivent une tâche, en chaîne, pour qu'aucune ne"
        " commence avant la fin de ses précédentes ; n'écrit rien.",
        "GET",
        "/api/planning/taches/{identifiant}/decalage",
    ),
    Outil(
        "apply_decalage_suivantes",
        "Applique ce décalage des tâches suivantes, tout ou rien.",
        "POST",
        "/api/planning/taches/{identifiant}/decalage",
    ),
    Outil(
        "create_element_planning",
        "Crée un membre, un pôle, un lot, une période ou un jalon du planning (`chemin` :"
        " membres, poles, lots, periodes, jalons).",
        "POST",
        "/api/planning/{chemin}",
    ),
    Outil(
        "update_element_planning",
        "Modifie un membre, un pôle, un lot, une période ou un jalon du planning.",
        "PATCH",
        "/api/planning/{chemin}/{identifiant}",
    ),
    Outil(
        "archive_element_planning",
        "Archive un membre, un pôle, un lot, une période ou un jalon (un pôle ou un lot vide"
        " seulement).",
        "POST",
        "/api/planning/{chemin}/{identifiant}/archiver",
    ),
    Outil(
        "unarchive_element_planning",
        "Désarchive un membre, un pôle, un lot, une période ou un jalon.",
        "POST",
        "/api/planning/{chemin}/{identifiant}/desarchiver",
    ),
)

PAR_NOM: dict[str, Outil] = {outil.nom: outil for outil in OUTILS}
# Liste blanche des routes atteignables par une requête MCP, la route MCP comprise.
ROUTES: frozenset[tuple[str, str]] = frozenset(
    {(outil.methode, outil.chemin) for outil in OUTILS} | {("POST", "/api/mcp")}
)

_CONVERTISSEUR = re.compile(r"\{(\w+):\w+\}")
_REFERENCE = "#/components/schemas/"


def chemin_openapi(chemin: str) -> str:
    """`/api/fournisseurs/{nom:path}` → `/api/fournisseurs/{nom}`, clé de la description."""
    return _CONVERTISSEUR.sub(r"{\1}", chemin)


def _references(valeur: Any) -> Any:
    """Réécrit les références OpenAPI en références JSON Schema locales (`$defs`)."""
    if isinstance(valeur, dict):
        return {
            cle: (v.replace(_REFERENCE, "#/$defs/") if cle == "$ref" else _references(v))
            for cle, v in valeur.items()
        }
    if isinstance(valeur, list):
        return [_references(v) for v in valeur]
    return valeur


@dataclass(frozen=True)
class Schema:
    """Schéma d'entrée d'un outil et répartition de ses arguments."""

    entree: dict
    # (argument, paramètre du chemin) : un paramètre homonyme d'un champ du corps (le nom
    # d'un fournisseur qu'on renomme) devient l'argument « <nom>_actuel ».
    chemin: tuple[tuple[str, str], ...]
    requete: tuple[str, ...]
    corps: tuple[str, ...]


def _schema(outil: Outil, description: dict, composants: dict) -> Schema:
    operation = description["paths"][chemin_openapi(outil.chemin)][outil.methode.lower()]
    proprietes: dict[str, Any] = {}
    requis: list[str] = []
    chemin: list[str] = []
    requete: list[str] = []
    for parametre in operation.get("parameters", []):
        nom = parametre["name"]
        proprietes[nom] = parametre.get("schema", {})
        if parametre["in"] == "path":
            chemin.append(nom)
        else:
            requete.append(nom)
        if parametre.get("required"):
            requis.append(nom)
    corps: list[str] = []
    alias: dict[str, str] = {}
    contenu = operation.get("requestBody", {}).get("content", {}).get("application/json")
    if contenu:
        modele = contenu["schema"]
        if "$ref" in modele:
            modele = composants[modele["$ref"].removeprefix(_REFERENCE)]
        for nom, schema in modele.get("properties", {}).items():
            if nom in outil.exclus:
                continue
            if nom in chemin:
                actuel = f"{nom}_actuel"
                proprietes[actuel] = {**proprietes.pop(nom), "description": f"{nom} actuel"}
                requis = [actuel if r == nom else r for r in requis]
                alias[nom] = actuel
            elif nom in proprietes:
                raise ValueError(f"Outil {outil.nom} : champ {nom} en double.")
            proprietes[nom] = schema
            corps.append(nom)
        requis += [nom for nom in modele.get("required", []) if nom not in outil.exclus]
    entree: dict[str, Any] = {
        "type": "object",
        "properties": proprietes,
        "required": requis,
        "additionalProperties": False,
    }
    citees = _citees(proprietes)
    if citees:
        entree["$defs"] = _fermeture(citees, composants)
    arguments_chemin = tuple((alias.get(nom, nom), nom) for nom in chemin)
    return Schema(_references(entree), arguments_chemin, tuple(requete), tuple(corps))


def _citees(valeur: Any) -> set[str]:
    """Noms des définitions OpenAPI citées par une valeur de schéma."""
    if isinstance(valeur, dict):
        noms = {valeur["$ref"].removeprefix(_REFERENCE)} if "$ref" in valeur else set()
        return noms.union(*(_citees(v) for v in valeur.values()))
    if isinstance(valeur, list):
        return set().union(*(_citees(v) for v in valeur))
    return set()


def _fermeture(noms: set[str], composants: dict) -> dict:
    """Définitions citées, et celles qu'elles citent à leur tour."""
    a_voir, vues = list(noms), {}
    while a_voir:
        nom = a_voir.pop()
        if nom not in vues:
            vues[nom] = composants[nom]
            a_voir += _citees(composants[nom])
    return vues


def schemas(app: FastAPI) -> dict[str, Schema]:
    """Schémas de tous les outils, calculés une fois par application."""
    deja = getattr(app.state, "mcp_schemas", None)
    if deja is not None:
        return deja
    description = app.openapi()
    composants = description.get("components", {}).get("schemas", {})
    resultat = {outil.nom: _schema(outil, description, composants) for outil in OUTILS}
    app.state.mcp_schemas = resultat
    return resultat
