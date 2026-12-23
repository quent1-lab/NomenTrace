"""Modèles Pydantic de validation des corps de requête et des réponses de l'API.

Les listes figées reprennent la section « Valeurs autorisées » de docs/MODELE.md ; les listes
paramétrables sont validées contre la table valeur_liste par les services.
"""

import re
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, RootModel, field_validator

# Listes paramétrables (table valeur_liste) : validées contre la base par le service.
ValeurListe = str
ModeAppro = ValeurListe
StatutChoix = ValeurListe
StatutAppro = ValeurListe
Criticite = ValeurListe
BasePrix = Literal["HT", "TTC"]
StatutFournisseur = Literal["Valide", "A valider"]
TypeCommande = Literal["Devis", "Commande"]
StatutCommande = Literal[
    "A demander",
    "Devis demande",
    "Devis recu",
    "Devis valide",
    "Commande",
    "Livre partiel",
    "Livre",
    "Refuse",
]
StatutLigne = Literal["A commander", "Commandee", "Recue partiel", "Recue", "Annulee"]
Sens = Literal["Entree", "Sortie"]
TypeMouvement = ValeurListe
StatutMontage = Literal["Non commence", "En cours", "Monte", "Valide"]

MOTIF_DATE = r"^\d{4}-\d{2}-\d{2}$"


def _jour_reel(texte: str) -> str:
    """Refuse un jour absent du calendrier (30 février, mois 13), que le motif laisse passer."""
    try:
        date.fromisoformat(texte)
    except ValueError as erreur:
        raise ValueError(f"la date {texte} n'existe pas") from erreur
    return texte


DatePlanning = Annotated[str, Field(pattern=MOTIF_DATE), AfterValidator(_jour_reel)]

_SCHEMA_URL = re.compile(r"^\s*([a-zA-Z][a-zA-Z0-9+.-]*):")


def _verifier_lien(valeur: str | None) -> str | None:
    """Un lien est une adresse web : un autre schéma (javascript:, data:…) est refusé."""
    if valeur:
        schema = _SCHEMA_URL.match(valeur)
        if schema and schema.group(1).lower() not in ("http", "https"):
            raise ValueError("adresse web attendue (http:// ou https://)")
    return valeur


Lien = Annotated[str | None, AfterValidator(_verifier_lien)]


# Caractères de contrôle (hors tabulation et retours à la ligne) : invisibles, souvent
# collés depuis un PDF, et refusés par Excel, ce qui bloquait tout l'export du projet.
CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
# Plus grand entier que SQLite sait stocker : au-delà, l'écriture échouait en erreur 500.
ENTIER_MAX = 2**63 - 1


def _assainir(valeur: Any) -> Any:
    if isinstance(valeur, str):
        return CONTROLE.sub("", valeur)
    if isinstance(valeur, int) and not isinstance(valeur, bool) and abs(valeur) > ENTIER_MAX:
        raise ValueError("nombre trop grand")
    if isinstance(valeur, list):
        return [_assainir(v) for v in valeur]
    return valeur


class Modele(BaseModel):
    """Base commune : champs inconnus refusés, espaces de bord et caractères de contrôle
    retirés, entiers bornés à ce que la base peut stocker."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="after")
    @classmethod
    def _valeur_saine(cls, valeur: Any) -> Any:
        return _assainir(valeur)


class SanteReponse(BaseModel):
    """État de l'application renvoyé par GET /api/sante."""

    statut: str
    version_schema: int
    nom_projet: str | None
    export_en_attente: bool = False


class BlocCreation(Modele):
    code: str = Field(pattern=r"^[A-Z]{2,4}$")
    nom: str = Field(min_length=1)
    ordre: int | None = None
    budget_cible_ht: float | None = Field(default=None, ge=0)
    responsable: str | None = None
    description: str | None = None


class BlocModif(Modele):
    nom: str | None = Field(default=None, min_length=1)
    ordre: int | None = None
    budget_cible_ht: float | None = Field(default=None, ge=0)
    responsable: str | None = None
    description: str | None = None
    archive: Literal[0, 1] | None = None


class TraitementLot(Modele):
    """Action en lot de l'écran nettoyage ; `simuler` rend le récapitulatif sans rien faire."""

    cles: list[str] = Field(min_length=1)
    action: Literal["supprimer", "archiver"]
    simuler: bool = False


class PurgeJournal(Modele):
    confirmer: Literal[True]


TypeAttribut = Literal["texte", "nombre", "liste", "booleen"]


class AttributCreation(Modele):
    libelle: str = Field(min_length=1, max_length=60)
    type: TypeAttribut
    unite: str | None = Field(default=None, max_length=20)


class AttributModif(Modele):
    libelle: str | None = Field(default=None, min_length=1, max_length=60)
    unite: str | None = Field(default=None, max_length=20)
    ordre: int | None = None
    actif: Literal[0, 1] | None = None
    obligatoire: Literal[0, 1] | None = None


class AttributValeurCreation(Modele):
    libelle: str = Field(min_length=1, max_length=60)


class AttributValeurModif(Modele):
    libelle: str | None = Field(default=None, min_length=1, max_length=60)
    ordre: int | None = None
    actif: Literal[0, 1] | None = None


class Visas(Modele):
    """Composants à viser par la personne connectée."""

    composants: list[str] = Field(min_length=1)


class SansObjet(Modele):
    """Attribut sans objet pour ce composant : {"sans_objet": true} à la place d'une valeur."""

    sans_objet: Literal[True]


# Valeur d'une caractéristique : nombre, texte, booléen, sans objet ; null efface.
type ValeurAttribut = str | float | bool | SansObjet | None


class ValeursAttributs(Modele):
    """Caractéristiques d'un composant : {code: valeur} ; null efface la valeur."""

    valeurs: dict[str, ValeurAttribut]


class Reclassement(Modele):
    bloc_code: str = Field(pattern=r"^[A-Z]{2,4}$")


class EnsembleCreation(Modele):
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$", max_length=20)
    nom: str = Field(min_length=1)
    ordre: int = 0
    description: str | None = None
    responsable: str | None = None
    statut_montage: StatutMontage = "Non commence"
    parent_code: str | None = None
    budget_cible_ht: float | None = Field(default=None, ge=0)
    budget_verrouille: bool = False


class EnsembleModif(Modele):
    nom: str | None = Field(default=None, min_length=1)
    ordre: int | None = None
    description: str | None = None
    responsable: str | None = None
    statut_montage: StatutMontage | None = None
    parent_code: str | None = None
    budget_cible_ht: float | None = Field(default=None, ge=0)
    budget_verrouille: bool | None = None


class DemandesDevis(Modele):
    """Composants pour lesquels préparer une demande de devis (une par fournisseur)."""

    composants: list[str] = Field(min_length=1)


class EnsembleDuplication(Modele):
    """Copie d'un ensemble ; parent_code absent = même parent que l'ensemble copié."""

    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$", max_length=20)
    nom: str = Field(min_length=1)
    parent_code: str | None = None
    avec_affectations: bool = True
    avec_sous_ensembles: bool = False
    # Nouveau code de chaque sous-ensemble copié ; un code absent reçoit le code proposé.
    codes: dict[str, str] = Field(default_factory=dict)


class Montage(Modele):
    """Pièces montées dans un ensemble, ou dont le montage est annulé."""

    composant_id: str = Field(min_length=1)
    qte: int = Field(gt=0)


class AffectationCreation(Modele):
    composant_id: str = Field(min_length=1)
    qte: int = Field(gt=0)
    commentaire: str | None = None


class AffectationModif(Modele):
    qte: int | None = Field(default=None, gt=0)
    commentaire: str | None = None


class FournisseurCreation(Modele):
    nom: str = Field(min_length=1)
    type: str | None = None
    base_prix_defaut: BasePrix | None = None
    pays: str | None = None
    site_web: Lien = None
    numero_compte: str | None = None
    categorie: str | None = None
    contact: str | None = None
    delai_moyen_j: int | None = Field(default=None, ge=0)
    commentaire: str | None = None
    statut: StatutFournisseur = "Valide"


class FournisseurModif(Modele):
    nom: str | None = Field(default=None, min_length=1)
    type: str | None = None
    base_prix_defaut: BasePrix | None = None
    pays: str | None = None
    site_web: Lien = None
    numero_compte: str | None = None
    categorie: str | None = None
    contact: str | None = None
    delai_moyen_j: int | None = Field(default=None, ge=0)
    commentaire: str | None = None
    statut: StatutFournisseur | None = None


class ChampsFournisseur(Modele):
    """Champs complétés sur un fournisseur existant depuis une liste (le nom ne change pas)."""

    type: str | None = None
    pays: str | None = None
    site_web: Lien = None
    numero_compte: str | None = None
    categorie: str | None = None
    contact: str | None = None
    delai_moyen_j: int | None = Field(default=None, ge=0)
    commentaire: str | None = None
    statut: StatutFournisseur | None = None


class CompletionFournisseur(Modele):
    nom: str = Field(min_length=1)
    champs: ChampsFournisseur


class ApplicationListeFournisseurs(Modele):
    creations: list[FournisseurCreation] = []
    completions: list[CompletionFournisseur] = []


class RepriseCatalogue(Modele):
    """Composant d'un autre projet du dossier repris à la création (phase 17)."""

    projet: str = Field(min_length=1, max_length=40)
    id: str = Field(min_length=1, max_length=60)


class ComposantCreation(Modele):
    bloc_code: str = Field(min_length=1)
    fonction: str = Field(min_length=1)
    designation: str = Field(min_length=1)
    mode_appro: ModeAppro
    qte_besoin: int = Field(ge=0)
    ref_fabricant: str | None = None
    fabricant: str | None = None
    fournisseur_nom: str | None = None
    lien_produit: Lien = None
    qte_rechange: int = Field(default=0, ge=0)
    qte_disponible: int = Field(default=0, ge=0)
    # Taille du lot vendu par le fournisseur ; le prix relevé est celui du lot.
    qte_par_lot: int = Field(default=1, ge=1)
    pu_releve: float | None = Field(default=None, ge=0)
    base_prix_releve: BasePrix = "HT"
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    statut_choix: StatutChoix | None = None
    statut_appro: StatutAppro = "Non lance"
    criticite: Criticite | None = None
    origine_exigence: str | None = None
    note_technique: str | None = None
    # Caractéristiques saisies dès la création : {code: valeur}, comme ValeursAttributs.
    attributs: dict[str, ValeurAttribut] = {}
    reprise: RepriseCatalogue | None = None


class ComposantModif(Modele):
    fonction: str | None = Field(default=None, min_length=1)
    designation: str | None = Field(default=None, min_length=1)
    mode_appro: ModeAppro | None = None
    qte_besoin: int | None = Field(default=None, ge=0)
    ref_fabricant: str | None = None
    fabricant: str | None = None
    fournisseur_nom: str | None = None
    lien_produit: Lien = None
    qte_rechange: int | None = Field(default=None, ge=0)
    qte_disponible: int | None = Field(default=None, ge=0)
    qte_par_lot: int | None = Field(default=None, ge=1)
    pu_releve: float | None = Field(default=None, ge=0)
    base_prix_releve: BasePrix | None = None
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    statut_choix: StatutChoix | None = None
    statut_appro: StatutAppro | None = None
    criticite: Criticite | None = None
    origine_exigence: str | None = None
    note_technique: str | None = None
    # Caractéristiques modifiées en même temps que les champs : {code: valeur}, null efface.
    attributs: dict[str, ValeurAttribut] | None = None
    # Date de modification lue avant l'édition : si elle a changé depuis, la modification
    # est refusée plutôt que d'écraser celle d'un autre.
    modifie_le: str | None = None


class ChampsLot(Modele):
    """Champs modifiables en masse : listes, fournisseur, TVA, base du prix. Null efface un
    champ facultatif ; un champ absent ne change pas. Quantités, prix et bloc restent propres
    à chaque composant."""

    mode_appro: ModeAppro | None = None
    statut_appro: StatutAppro | None = None
    statut_choix: StatutChoix | None = None
    criticite: Criticite | None = None
    fournisseur_nom: str | None = None
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    base_prix_releve: BasePrix | None = None


class ModificationLot(Modele):
    ids: list[str] = Field(min_length=1, max_length=5000)
    modifications: ChampsLot = Field(default_factory=ChampsLot)
    attributs: dict[str, ValeurAttribut] = Field(default_factory=dict)
    simuler: bool = True


class AffectationLot(Modele):
    ids: list[str] = Field(min_length=1, max_length=5000)
    ensemble_code: str = Field(min_length=1)
    # Vide : le besoin de chaque composant.
    qte: int | None = Field(default=None, gt=0)
    simuler: bool = True


class CommandeCreation(Modele):
    type: TypeCommande = "Commande"
    statut: StatutCommande = "A demander"
    fournisseur_nom: str | None = None
    demande_par: str | None = None
    date_demande: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_reception_devis: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_commande: str | None = Field(default=None, pattern=MOTIF_DATE)
    livraison_annoncee: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_reception_reelle: str | None = Field(default=None, pattern=MOTIF_DATE)
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    reference_externe: str | None = None
    lien_document: Lien = None
    commentaire: str | None = None


class CommandeModif(Modele):
    type: TypeCommande | None = None
    statut: StatutCommande | None = None
    fournisseur_nom: str | None = None
    demande_par: str | None = None
    date_demande: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_reception_devis: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_commande: str | None = Field(default=None, pattern=MOTIF_DATE)
    livraison_annoncee: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_reception_reelle: str | None = Field(default=None, pattern=MOTIF_DATE)
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    reference_externe: str | None = None
    lien_document: Lien = None
    commentaire: str | None = None
    # Suivi tenu par le service achats (services/suivi_achats.py), option du projet.
    date_transmission_suivi: str | None = Field(default=None, pattern=MOTIF_DATE)
    montant_commande_ht: float | None = Field(default=None, ge=0)
    date_reception_annoncee: str | None = Field(default=None, pattern=MOTIF_DATE)
    commentaire_suivi: str | None = None


class RetenuesSuivi(RootModel[dict[str, list[str]]]):
    """Changements du suivi retenus par l'utilisateur : {numéro de commande: [champs]}."""


class AssociationsSuivi(RootModel[list[str]]):
    """Commandes dont les lignes saisies à la main sont associées : [numéro de commande]."""


class FraisCreation(Modele):
    type_frais: str = Field(min_length=1)
    montant_ht: float = Field(ge=0)
    commentaire: str | None = None


class FraisModif(Modele):
    type_frais: str | None = Field(default=None, min_length=1)
    montant_ht: float | None = Field(default=None, ge=0)
    commentaire: str | None = None


class LigneCreation(Modele):
    composant_id: str = Field(min_length=1)
    qte_commandee: int = Field(gt=0)
    pu_ht_devis: float | None = Field(default=None, ge=0)
    statut_ligne: StatutLigne = "A commander"
    commentaire: str | None = None


class LignesCreation(Modele):
    """Plusieurs lignes ajoutées d'un coup à une commande, toutes ou aucune."""

    lignes: list[LigneCreation] = Field(min_length=1, max_length=200)


class LigneModif(Modele):
    """Le reçu ne se saisit pas ici : il bouge par une réception ou un retour."""

    qte_commandee: int | None = Field(default=None, ge=0)
    pu_ht_devis: float | None = Field(default=None, ge=0)
    date_reception: str | None = Field(default=None, pattern=MOTIF_DATE)
    statut_ligne: StatutLigne | None = None
    commentaire: str | None = None


class LigneCommune(Modele):
    projet: str = Field(min_length=1)
    composant_id: str = Field(min_length=1)
    qte_commandee: int = Field(gt=0)
    pu_ht_devis: float | None = Field(default=None, ge=0)
    commentaire: str | None = None


class CommuneCreation(Modele):
    type: TypeCommande = "Commande"
    statut: StatutCommande = "A demander"
    fournisseur_nom: str = Field(min_length=1)
    demande_par: str | None = None
    date_demande: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_reception_devis: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_commande: str | None = Field(default=None, pattern=MOTIF_DATE)
    livraison_annoncee: str | None = Field(default=None, pattern=MOTIF_DATE)
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    reference_externe: str | None = None
    lien_document: Lien = None
    commentaire: str | None = None
    # Lignes prêtes à la création : contrôlées avant d'écrire quoi que ce soit.
    lignes: list[LigneCommune] = []


class CommuneModif(Modele):
    type: TypeCommande | None = None
    statut: StatutCommande | None = None
    fournisseur_nom: str | None = Field(default=None, min_length=1)
    demande_par: str | None = None
    date_demande: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_reception_devis: str | None = Field(default=None, pattern=MOTIF_DATE)
    date_commande: str | None = Field(default=None, pattern=MOTIF_DATE)
    livraison_annoncee: str | None = Field(default=None, pattern=MOTIF_DATE)
    taux_tva: float | None = Field(default=None, ge=0, lt=1)
    reference_externe: str | None = None
    lien_document: Lien = None
    commentaire: str | None = None
    # Montant réel (suivi du service achats ou saisi) : réparti entre les projets.
    date_transmission_suivi: str | None = Field(default=None, pattern=MOTIF_DATE)
    montant_commande_ht: float | None = Field(default=None, ge=0)
    date_reception_annoncee: str | None = Field(default=None, pattern=MOTIF_DATE)
    commentaire_suivi: str | None = None


class LignesCommune(Modele):
    lignes: list[LigneCommune] = Field(min_length=1)


class LigneCommuneModif(Modele):
    qte_commandee: int | None = Field(default=None, gt=0)
    pu_ht_devis: float | None = Field(default=None, ge=0)
    statut_ligne: Literal["A commander", "Commandee", "Annulee"] | None = None
    commentaire: str | None = None


class MouvementCreation(Modele):
    date: str = Field(pattern=MOTIF_DATE)
    composant_id: str = Field(min_length=1)
    sens: Sens | None = None
    type_mouvement: TypeMouvement
    qte: int = Field(gt=0)
    emplacement: str | None = None
    par_qui: str | None = None
    commande_numero: str | None = None
    ensemble_code: str | None = None
    commentaire: str | None = None


class Rangement(Modele):
    """Composants rangés dans un emplacement, sans mouvement de stock ; vide le retire."""

    composants: list[str] = Field(min_length=1, max_length=2000)
    emplacement: str | None = Field(default=None, max_length=120)


class CompteInventaire(Modele):
    composant_id: str = Field(min_length=1)
    qte_comptee: int = Field(ge=0)
    # Stock lu au début du comptage : un écart refuse l'inventaire (409).
    stock_lu: int = Field(ge=0)


class InventaireStock(Modele):
    date: str = Field(pattern=MOTIF_DATE)
    par_qui: str | None = None
    comptes: list[CompteInventaire] = Field(min_length=1, max_length=2000)


class ValeurListeCreation(Modele):
    libelle: str = Field(min_length=1, max_length=60)
    sens: Sens | None = None


class ValeurListeModif(Modele):
    libelle: str | None = Field(default=None, min_length=1, max_length=60)
    ordre: int | None = None
    actif: int | None = Field(default=None, ge=0, le=1)
    sens: Sens | None = None


TypeDocument = Literal[
    "Devis",
    "Bon de commande",
    "Facture",
    "Bon de livraison",
    "Fiche technique",
    "Plan",
    "Photo",
    "Autre",
]


class DocumentModif(Modele):
    type_document: TypeDocument | None = None
    commentaire: str | None = None


class DocumentContenu(Modele):
    """Document joint par son contenu encodé en base64 (assistant IA), 5 Mo au plus."""

    nom: Annotated[
        str, Field(min_length=1, max_length=200, description="Nom du fichier, extension comprise")
    ]
    type_document: TypeDocument
    contenu_base64: Annotated[str, Field(min_length=1, description="Fichier encodé en base64")]
    commentaire: str | None = None


class ApplicationImport(Modele):
    """Décisions par ligne d'import : champs retenus, action choisie, cible d'une fusion."""

    decisions: dict[str, dict[str, Any]]


class ReceptionLigne(Modele):
    id: int
    qte: int = Field(ge=0)
    # Quantité déjà reçue lue à l'ouverture de la saisie : un écart refuse la réception (409).
    # Obligatoire : une réception rejouée (client qui réessaie) serait sinon comptée deux fois.
    qte_recue_lue: int = Field(ge=0)
    # Où sont rangées les pièces de cette ligne ; à défaut, l'emplacement de la livraison.
    emplacement: str | None = None


class ReceptionLigneCommune(ReceptionLigne):
    projet: str = Field(min_length=1)
    qte_recue_lue: int = Field(ge=0)


class ReceptionCommune(Modele):
    date: str | None = Field(default=None, pattern=MOTIF_DATE)
    emplacement: str | None = None
    par_qui: str | None = None
    lignes: list[ReceptionLigneCommune] = Field(min_length=1)


class ApercuPause(Modele):
    """Pause à poser (dates seules), à déplacer (`id` et dates) ou à retirer (`id`, `retirer`)."""

    id: str | None = None
    debut: DatePlanning | None = None
    fin: DatePlanning | None = None
    retirer: bool = False


class PeriodeAcceptee(Modele):
    projet: str = Field(min_length=1)
    id: str = Field(min_length=1)


class RemplacementPeriodes(Modele):
    """Périodes de projets à archiver, telles qu'acceptées dans l'aperçu."""

    periodes: list[PeriodeAcceptee] = Field(min_length=1)


class RetourLigne(Modele):
    """Pièces reçues rendues au fournisseur, ou réception saisie par erreur, en lots."""

    qte: int = Field(gt=0)
    qte_recue_lue: int = Field(ge=0)
    date: str | None = Field(default=None, pattern=MOTIF_DATE)
    motif: str | None = None


class Reception(Modele):
    date: str | None = Field(default=None, pattern=MOTIF_DATE)
    emplacement: str | None = None
    par_qui: str | None = None
    lignes: list[ReceptionLigne] = Field(min_length=1)


# Champs de base qu'un projet peut rendre obligatoires (services/obligatoires.py).
ChampObligatoire = Literal[
    "lien_produit", "fournisseur_nom", "ref_fabricant", "fabricant", "pu_releve"
]


class ParametresModif(Modele):
    nom_projet: str | None = Field(default=None, min_length=1)
    prefixe_id: str | None = Field(default=None, pattern=r"^[A-Z0-9]{1,10}$")
    budget_ht: float | None = Field(default=None, ge=0)
    # Saisi en TTC (organisme qui saisit en TTC) : converti en HT au taux par défaut.
    budget_ttc: float | None = Field(default=None, ge=0)
    taux_tva_defaut: float | None = Field(default=None, ge=0, lt=1)
    champs_obligatoires: list[ChampObligatoire] | None = None
    champs_obligatoires_portee: Literal["achat", "tous"] | None = None
    # Coordonnées de la structure qui achète, reprises dans les demandes de devis.
    etablissement_nom: str | None = Field(default=None, max_length=120)
    adresse_livraison: str | None = Field(default=None, max_length=500)
    adresse_facturation: str | None = Field(default=None, max_length=500)
    contact_achats_nom: str | None = Field(default=None, max_length=120)
    contact_achats_mail: str | None = Field(default=None, max_length=120)
    contact_achats_tel: str | None = Field(default=None, max_length=40)
    siret: str | None = Field(default=None, max_length=20)
    numero_tva: str | None = Field(default=None, max_length=20)
    mentions_facture: str | None = Field(default=None, max_length=500)
    # Suivi tenu par un service achats (classeur en aller-retour) : '1' activé, '0' non.
    suivi_service_achats: Literal["0", "1"] | None = None
    # Taille maximale d'un document joint, en Mo, sous le plafond d'envoi du serveur.
    taille_max_document_mo: int | None = Field(default=None, ge=1)


# --- Comptes ------------------------------------------------------------------------------------


class ModeleSecret(BaseModel):
    """Corps portant un mot de passe ou un jeton : rien n'est retouché, pas même les espaces."""

    model_config = ConfigDict(extra="forbid")


class Connexion(ModeleSecret):
    identifiant: str = Field(min_length=1, max_length=254)
    mot_de_passe: str = Field(min_length=1, max_length=1024)


class InvitationVerification(ModeleSecret):
    jeton: str = Field(min_length=1, max_length=128)


class InvitationAcceptation(ModeleSecret):
    jeton: str = Field(min_length=1, max_length=128)
    mot_de_passe: str = Field(min_length=1, max_length=1024)


Role = Literal["lecteur", "contributeur", "administrateur"]
Permission = Literal["achats", "ensembles", "attributs", "planning"]


class UtilisateurCreation(Modele):
    identifiant: str = Field(min_length=3, max_length=254)
    nom: str = Field(min_length=1, max_length=60)
    role: Role
    blocs: list[str] = []
    permissions: list[Permission] = []


class UtilisateurModif(Modele):
    nom: str | None = Field(default=None, min_length=1, max_length=60)
    role: Role | None = None
    blocs: list[str] | None = None
    permissions: list[Permission] | None = None
    actif: bool | None = None


# --- Hiérarchie ---------------------------------------------------------------------------------

CODE_ADRESSE = r"^[a-z0-9][a-z0-9-]{0,39}$"
Profil = Literal["gestion", "lecture", "achats_stock"]


class OrganismeCreation(Modele):
    code: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,35}$")
    nom: str = Field(min_length=1, max_length=80)


class McpReglage(Modele):
    acces: Literal["ferme", "admin", "membres"]


class JetonApiCreation(Modele):
    nom: str = Field(min_length=1, max_length=60)
    duree_jours: int = Field(default=90, ge=1, le=365)


class OrganismeModif(Modele):
    nom: str | None = Field(default=None, min_length=1, max_length=80)
    # Unité de saisie des budgets de l'organisme ; ils restent stockés en HT.
    saisie_budget: Literal["HT", "TTC"] | None = None
    # Fournisseurs (ACH-11b) : liste tenue par chaque projet (True) ou imposée (False).
    fournisseurs_libres: bool | None = None


class DossierCreation(Modele):
    code: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,29}$")
    nom: str = Field(min_length=1, max_length=80)
    nom_projet: str | None = Field(default=None, max_length=80)


class DossierModif(Modele):
    nom: str | None = Field(default=None, min_length=1, max_length=80)
    nom_projet: str | None = Field(default=None, max_length=80)
    # Enveloppe du dossier, HT (ou TTC, converti) ; None l'efface.
    budget_ht: float | None = Field(default=None, ge=0)
    budget_ttc: float | None = Field(default=None, ge=0)
    partage_composants: bool | None = None
    # Autonomie des projets (ACH-11) : famille → libre (True) ou imposée (False).
    libres: dict[Literal["blocs", "listes", "attributs", "etablissement"], bool] | None = None


class ProjetCreation(Modele):
    code: str = Field(pattern=CODE_ADRESSE)
    nom_equipe: str = Field(min_length=1, max_length=80)
    prefixe_id: str = Field(pattern=r"^[A-Z0-9]{1,10}$")
    # Pris seulement si le dossier ne donne pas de nom à ses projets.
    nom_projet: str | None = Field(default=None, max_length=80)
    admin_identifiant: str | None = Field(default=None, min_length=3, max_length=254)
    admin_nom: str | None = Field(default=None, min_length=1, max_length=60)
    # Projet du même dossier dont on reprend les réglages propres (listes locales, ensembles).
    modele: str | None = Field(default=None, pattern=CODE_ADRESSE)


class ProjetModif(Modele):
    dossier: str | None = Field(default=None, pattern=CODE_ADRESSE)
    nom_equipe: str | None = Field(default=None, max_length=80)
    budget_ht: float | None = Field(default=None, ge=0)
    budget_ttc: float | None = Field(default=None, ge=0)


class MembreOrganisme(Modele):
    identifiant: str = Field(min_length=3, max_length=254)
    nom: str = Field(min_length=1, max_length=60)
    profil: Profil


class ProfilModif(Modele):
    profil: Profil


class ResponsableAchats(Modele):
    utilisateur_id: int


# --- Planning -------------------------------------------------------------------------------


class ElementPlanning(Modele):
    """Membre, pôle, lot, période ou jalon : chaque table prend ses champs (service)."""

    nom: str | None = Field(default=None, min_length=1, max_length=200)
    code_bloc: str | None = None
    pole_id: str | None = None
    ordre: int | None = None
    debut: DatePlanning | None = None
    fin: DatePlanning | None = None
    date: DatePlanning | None = None


class PiecesTache(Modele):
    composants: list[str] = []
    ensembles: list[str] = []


class TacheCreation(Modele):
    nom: str = Field(min_length=1, max_length=200)
    lot_id: str | None = None
    parent_id: str | None = None
    debut: DatePlanning
    fin: DatePlanning
    avancement: int = Field(default=0, ge=0, le=100)
    responsable_id: str | None = None
    ordre: int = 0
    intervenants: list[str] | None = None
    precedentes: list[str] | None = None
    pieces: PiecesTache | None = None


class TacheModif(Modele):
    nom: str | None = Field(default=None, min_length=1, max_length=200)
    lot_id: str | None = None
    debut: DatePlanning | None = None
    fin: DatePlanning | None = None
    # Dates affichées à l'ouverture de la fiche : si elles ont changé depuis, 409.
    debut_lu: DatePlanning | None = None
    fin_lue: DatePlanning | None = None
    avancement: int | None = Field(default=None, ge=0, le=100)
    responsable_id: str | None = None
    ordre: int | None = None
    intervenants: list[str] | None = None
    precedentes: list[str] | None = None
    pieces: PiecesTache | None = None
