"""Analyse d'un dépôt de fichiers : chaque ligne devient une proposition classée.

Rien n'est modifié dans les données : seules les tables import_lot et import_ligne sont
écrites. L'application des propositions retenues est faite par import_application.
"""

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from backend import db
from backend.services import attributs, composants, import_doublons, import_lecture
from backend.services.documents import nom_sur
from backend.services.import_colonnes import CHAMPS_COMPOSANT, COLONNES

TOLERANCE_MONTANT = 0.005  # au centime près
TOLERANCE_TAUX = 1e-6
ENTETES: dict[str, str] = {c.champ: c.entete for c in COLONNES} | {
    "qte_ensemble": "Qté dans cet ensemble",
    "ensemble_code": "Ensemble",
}
TYPES_ENTITE: dict[str, str] = {
    "fournisseur": "fournisseur",
    "valeur_liste": "valeur de liste",
    "ensemble": "ensemble",
}
# Champs obligatoires d'un composant existant : une cellule vidée n'est pas une modification.
NON_VIDABLES: tuple[str, ...] = (
    "fonction",
    "designation",
    "mode_appro",
    "qte_besoin",
    "statut_appro",
    "base_prix_releve",
    "taux_tva",
)


@dataclass
class EtatDepot:
    """Ce que l'analyse partage entre les fichiers d'un même dépôt."""

    existants: list[import_doublons.Empreinte]
    par_id: dict[str, dict]
    affectations: dict[tuple[str, str], dict]
    a_creer: list[import_doublons.Empreinte] = field(default_factory=list)
    prochains: dict[str, tuple[str, int]] = field(default_factory=dict)
    entites: dict[tuple, dict] = field(default_factory=dict)  # graphie retenue par entité
    entites_proposees: set[tuple] = field(default_factory=set)


@dataclass
class Fichier:
    """Le fichier en cours d'analyse et son contexte de conversion."""

    lot_id: int
    nom: str
    colonnes: set[str]
    ctx: import_lecture.Contexte
    ensemble: str | None
    entetes: dict[str, str] = field(default_factory=dict)  # champ -> en-tête du fichier
    genere_le: str | None = None  # date de l'export ou du modèle, d'après sa feuille cachée

    @property
    def champs_attributs(self) -> list[str]:
        """Colonnes d'attributs présentes dans le fichier."""
        return sorted(c for c in self.colonnes if c.startswith(attributs.PREFIXE_CHAMP))

    @property
    def champs_composant(self) -> tuple[str, ...]:
        """Champs comparés et modifiables : ceux du composant, puis les attributs du fichier."""
        return (*CHAMPS_COMPOSANT, *self.champs_attributs)


def avec_attributs(conn: sqlite3.Connection, lignes: list[dict]) -> list[dict]:
    """Ajoute à chaque composant ses valeurs d'attributs, en champs « attr:code »."""
    valeurs = attributs.valeurs_par_composant(conn)
    for ligne in lignes:
        for code, valeur in valeurs.get(ligne["id"], {}).items():
            ligne[attributs.champ(code)] = valeur
    return lignes


def _charger_etat(conn: sqlite3.Connection) -> EtatDepot:
    actifs = db.fetch_all(conn, "SELECT * FROM v_composant")
    tous = avec_attributs(conn, db.fetch_all(conn, "SELECT * FROM composant"))
    return EtatDepot(
        existants=[import_doublons.empreinte(c["id"], c) for c in actifs],
        par_id={c["id"]: c for c in tous},
        affectations={
            (a["ensemble_code"], a["composant_id"]): a
            for a in db.fetch_all(
                conn, "SELECT id, ensemble_code, composant_id, qte FROM affectation"
            )
        },
    )


def identiques(champ: str, actuel: Any, propose: Any) -> bool:
    if actuel is None or propose is None:
        return actuel is None and propose is None
    if champ == "statut_appro":
        actuel = composants.normaliser_statut_appro({champ: actuel})[champ]
        propose = composants.normaliser_statut_appro({champ: propose})[champ]
    if champ == "pu_releve":
        return abs(float(actuel) - float(propose)) < TOLERANCE_MONTANT
    if champ == "taux_tva":
        return abs(float(actuel) - float(propose)) < TOLERANCE_TAUX
    if isinstance(actuel, float) or isinstance(propose, float):
        return abs(float(actuel) - float(propose)) < TOLERANCE_TAUX
    if isinstance(actuel, str) or isinstance(propose, str):
        return str(actuel).strip() == str(propose).strip()
    return actuel == propose


def _inserer(
    conn: sqlite3.Connection,
    fichier: Fichier,
    numero: int,
    categorie: str,
    composant_id: str | None,
    donnees: dict,
    score: float | None = None,
) -> int:
    return db.insert_row(
        conn,
        "import_ligne",
        {
            "lot_id": fichier.lot_id,
            "numero_ligne": numero,
            "categorie": categorie,
            "composant_id": composant_id,
            "donnees_json": json.dumps({"fichier": fichier.nom, **donnees}, ensure_ascii=False),
            "score": score,
        },
    )


def _brut(lue: import_lecture.LigneLue, fichier: Fichier) -> dict[str, str]:
    return {
        ENTETES.get(champ) or fichier.entetes.get(champ, champ): valeur
        for champ, valeur in lue.brut.items()
    }


def _cle_entite(entite: dict) -> tuple:
    if entite["type"] == "fournisseur":
        return ("fournisseur", import_doublons.normaliser(entite["nom"]))
    if entite["type"] == "ensemble":
        return ("ensemble", entite["code"])
    return ("valeur_liste", entite["liste"], import_doublons.normaliser(entite["code"]))


def _canoniser(etat: EtatDepot, lue: import_lecture.LigneLue) -> None:
    """Toutes les graphies d'une même entité nouvelle (« Bossard », « bossard ») prennent
    celle rencontrée en premier dans le dépôt : une seule entité sera créée."""
    retenues = []
    for entite in lue.entites:
        retenue = etat.entites.setdefault(_cle_entite(entite), entite)
        if retenue["type"] == "fournisseur":
            lue.valeurs["fournisseur_nom"] = retenue["nom"]
        elif retenue["type"] == "ensemble":
            lue.valeurs["ensemble_code"] = retenue["code"]
        else:
            lue.valeurs[retenue["liste"]] = retenue["code"]
        retenues.append(retenue)
    lue.entites = retenues


def _entites(
    conn: sqlite3.Connection, etat: EtatDepot, fichier: Fichier, lue: import_lecture.LigneLue
) -> None:
    """Propose la création des entités citées et inconnues, une seule fois par dépôt."""
    for entite in lue.entites:
        nom = entite.get("nom") or entite.get("libelle")
        lue.avertissements.append(
            f"{TYPES_ENTITE[entite['type']]} « {nom} » inconnu : sa création est proposée "
            "dans « Nouvelles entités »."
        )
        cle = _cle_entite(entite)
        if cle in etat.entites_proposees:
            continue
        etat.entites_proposees.add(cle)
        _inserer(conn, fichier, lue.numero, "NOUVELLE_ENTITE", None, {"entite": entite})


# --- Lignes avec identifiant ------------------------------------------------------------------


def _differences(lue: import_lecture.LigneLue, fichier: Fichier, composant: dict) -> dict:
    differences = {}
    for champ in fichier.champs_composant:
        if champ not in fichier.colonnes:
            continue
        propose = lue.valeurs.get(champ)
        if propose is None and champ in ("qte_rechange", "qte_disponible"):
            propose = 0
        if propose is None and champ in NON_VIDABLES:
            lue.erreurs.append(f"champ obligatoire vidé : {ENTETES[champ]}")
            continue
        if not identiques(champ, composant.get(champ), propose):
            differences[champ] = {"actuel": composant.get(champ), "propose": propose}
    return differences


def _date_generation(meta: dict[str, str]) -> str | None:
    """Horodatage ISO de l'export ou du modèle ; None s'il manque ou est illisible."""
    valeur = meta.get("genere_le") or ""
    try:
        return datetime.fromisoformat(valeur).isoformat(timespec="seconds")
    except ValueError:
        return None


def _modifies_depuis(
    conn: sqlite3.Connection, identifiant: str, differences: dict, depuis: str
) -> None:
    """Marque les champs changés dans Nomentrace après l'export : le fichier en a une copie
    ancienne, et l'accepter défairait cette modification."""
    lignes = db.fetch_all(
        conn,
        "SELECT table_cible, cle_cible, champ, MAX(horodatage) AS quand FROM journal"
        " WHERE horodatage > ? AND ((table_cible = 'composant' AND cle_cible = ?)"
        " OR (table_cible = 'composant_attribut'"
        " AND substr(cle_cible, 1, length(?) + 1) = ? || ':'))"
        " GROUP BY table_cible, cle_cible, champ",
        (depuis, identifiant, identifiant, identifiant),
    )
    for ligne in lignes:
        champ = (
            ligne["champ"]
            if ligne["table_cible"] == "composant"
            else attributs.champ(ligne["cle_cible"].split(":", 1)[1])
        )
        if champ in differences:
            differences[champ]["modifie_le"] = ligne["quand"]


def _seulement_affectation(lue: import_lecture.LigneLue, fichier: Fichier) -> bool:
    """Ligne d'un modèle d'ensemble réduite à l'ID et à la quantité de l'ensemble."""
    return all(lue.valeurs.get(c) is None for c in fichier.champs_composant)


def _affectations(
    conn: sqlite3.Connection,
    etat: EtatDepot,
    fichier: Fichier,
    numero: int,
    composant_id: str,
    ensemble: str,
    qte: int | None,
    suppression: bool,
) -> None:
    """Proposition de création, modification ou (modèle d'ensemble) suppression d'affectation."""
    existante = etat.affectations.get((ensemble, composant_id))
    if qte:
        if existante is None:
            categorie = "CREATION_AFFECTATION"
        elif existante["qte"] != qte:
            categorie = "MODIF_AFFECTATION"
        else:
            return
    elif existante is not None and suppression:
        categorie = "SUPPRESSION_AFFECTATION"
    else:
        return
    donnees = {
        "ensemble": ensemble,
        "affectation_id": existante["id"] if existante else None,
        "qte_actuelle": existante["qte"] if existante else None,
        "qte_proposee": qte or None,
    }
    _inserer(conn, fichier, numero, categorie, composant_id, donnees)


def _analyse_avec_id(
    conn: sqlite3.Connection, etat: EtatDepot, fichier: Fichier, lue: import_lecture.LigneLue
) -> None:
    identifiant = lue.valeurs["id"]
    composant = etat.par_id.get(identifiant)
    base = {"brut": _brut(lue, fichier), "avertissements": lue.avertissements}
    if composant is None:
        if _seulement_affectation(lue, fichier):
            raisons = ["identifiant absent de la base", *lue.erreurs]
            donnees = {**base, "raisons": raisons}
            _inserer(conn, fichier, lue.numero, "INCONNU", identifiant, donnees)
            return
        # Identifiant inventé : c'est Nomentrace qui attribue les identifiants.
        lue.avertissements.append(
            f"l'identifiant « {identifiant} » n'existe pas : la ligne est traitée comme un "
            "nouveau composant, qui recevra un identifiant attribué par Nomentrace."
        )
        lue.valeurs["id"] = None
        _analyse_sans_id(conn, etat, fichier, lue)
        return
    ensemble_ligne = lue.valeurs.get("ensemble_code")
    seule = (fichier.ensemble is not None or ensemble_ligne) and _seulement_affectation(
        lue, fichier
    )
    differences = {} if seule else _differences(lue, fichier, composant)
    if lue.erreurs:
        _inserer(
            conn, fichier, lue.numero, "INVALIDE", identifiant, {**base, "raisons": lue.erreurs}
        )
        return
    bloc = lue.valeurs.get("bloc_code")
    if bloc and bloc != composant["bloc_code"]:
        lue.avertissements.append(
            f"bloc {bloc} indiqué, mais {identifiant} appartient au bloc "
            f"{composant['bloc_code']} : "
            "le bloc est figé dans l'identifiant et n'est pas modifié."
        )
    if composant["archive"]:
        lue.avertissements.append(f"{identifiant} est archivé.")
    _entites(conn, etat, fichier, lue)
    if differences and fichier.genere_le:
        _modifies_depuis(conn, identifiant, differences, fichier.genere_le)
        recents = [
            ENTETES.get(c) or fichier.entetes.get(c, c)
            for c, d in differences.items()
            if "modifie_le" in d
        ]
        if recents:
            lue.avertissements.append(
                f"modifié dans Nomentrace depuis la création de ce fichier : {', '.join(recents)}."
                " La valeur du fichier est ancienne : ces champs ne sont pas cochés."
            )
    categorie = "MODIFIE" if differences else "IDENTIQUE"
    donnees = {**base, "designation": composant["designation"], "differences": differences}
    _inserer(conn, fichier, lue.numero, categorie, identifiant, donnees)
    if composant["archive"]:
        return
    qte = lue.valeurs.get("qte_ensemble")
    if ensemble_ligne and qte:
        _affectations(conn, etat, fichier, lue.numero, identifiant, ensemble_ligne, qte, False)
    elif fichier.ensemble and "qte_ensemble" in fichier.colonnes and not ensemble_ligne:
        _affectations(conn, etat, fichier, lue.numero, identifiant, fichier.ensemble, qte, True)


# --- Lignes sans identifiant ------------------------------------------------------------------


def _id_indicatif(conn: sqlite3.Connection, etat: EtatDepot, bloc: str) -> str:
    """Identifiant qu'aurait la ligne si elle était créée : indicatif, attribué à l'application."""
    if bloc not in etat.prochains:
        suivant = composants.next_id(conn, bloc)
        coupure = suivant.rfind("-") + 1
        etat.prochains[bloc] = (suivant[:coupure], int(suivant[coupure:]))
    racine, numero = etat.prochains[bloc]
    etat.prochains[bloc] = (racine, numero + 1)
    return f"{racine}{numero:03d}"


def _candidats(etat: EtatDepot, empreinte: import_doublons.Empreinte) -> list[dict]:
    """Candidats de la base, puis des lignes à créer du même dépôt, les plus sûrs d'abord."""
    candidats = []
    for trouve in import_doublons.search(empreinte, etat.existants):
        c = etat.par_id[trouve["cle"]]
        candidats.append(
            {
                **trouve,
                "type": "composant",
                "id": c["id"],
                "designation": c["designation"],
                "fonction": c["fonction"],
                "ref_fabricant": c["ref_fabricant"],
                "bloc_code": c["bloc_code"],
                "qte_besoin": c["qte_besoin"],
            }
        )
    for trouve in import_doublons.search(empreinte, etat.a_creer):
        if trouve["fusion"]:
            ligne_id, description = trouve["cle"]
            candidats.append({**trouve, "type": "ligne", "ligne_id": ligne_id, **description})
    candidats.sort(key=lambda c: (-c["fusion"], c["type"] == "ligne", c["niveau"], -c["score"]))
    return candidats[: import_doublons.NB_CANDIDATS]


def _analyse_sans_id(
    conn: sqlite3.Connection, etat: EtatDepot, fichier: Fichier, lue: import_lecture.LigneLue
) -> None:
    import_lecture.complete_nouveau(lue, fichier.ctx)
    base = {"brut": _brut(lue, fichier), "avertissements": lue.avertissements}
    if lue.erreurs:
        _inserer(conn, fichier, lue.numero, "INVALIDE", None, {**base, "raisons": lue.erreurs})
        return
    _entites(conn, etat, fichier, lue)
    valeurs = {c: lue.valeurs.get(c) for c in ("bloc_code", *fichier.champs_composant)}
    empreinte = import_doublons.empreinte(None, valeurs)
    candidats = _candidats(etat, empreinte)
    fusion = next((c for c in candidats if c["fusion"]), None)
    affectation = None
    ensemble = lue.valeurs.get("ensemble_code") or fichier.ensemble
    if ensemble and lue.valeurs.get("qte_ensemble"):
        affectation = {"ensemble": ensemble, "qte": lue.valeurs["qte_ensemble"]}
    donnees = {
        **base,
        "valeurs": valeurs,
        "affectation": affectation,
        "candidats": candidats,
        "action_defaut": "fusionner" if fusion else "creer",
        "id_indicatif": _id_indicatif(conn, etat, valeurs["bloc_code"]),
    }
    categorie = "DOUBLON" if candidats else "NOUVEAU"
    score = candidats[0]["score"] if candidats else None
    ligne_id = _inserer(conn, fichier, lue.numero, categorie, None, donnees, score)
    if not fusion:
        description = {
            "fichier": fichier.nom,
            "numero": lue.numero,
            "designation": valeurs["designation"],
        }
        empreinte.cle = (ligne_id, description)
        etat.a_creer.append(empreinte)


# --- Dépôt ---------------------------------------------------------------------------------


def _meta(
    conn: sqlite3.Connection, classeur: import_lecture.Classeur
) -> tuple[str | None, str | None, list[str]]:
    """Bloc ou ensemble désigné par la feuille d'identification du modèle."""
    avertissements = []
    type_modele, code = classeur.meta.get("type"), classeur.meta.get("code")
    if type_modele == "bloc" and db.fetch_one(conn, "SELECT 1 FROM bloc WHERE code = ?", (code,)):
        return code, None, avertissements
    if type_modele == "ensemble":
        if db.fetch_one(conn, "SELECT 1 FROM ensemble WHERE code = ? AND archive = 0", (code,)):
            return None, code, avertissements
        avertissements.append(f"ensemble « {code} » introuvable ou archivé : quantités ignorées")
    return None, None, avertissements


def _copier(dossier: Path, nom: str, contenu: bytes) -> str:
    dossier.mkdir(parents=True, exist_ok=True)
    copie = f"{datetime.now():%Y%m%d_%H%M%S}_{nom_sur(nom)}"
    (dossier / copie).write_bytes(contenu)
    return copie


def _analyse_fichier(
    conn: sqlite3.Connection,
    etat: EtatDepot,
    depot: int | None,
    nom: str,
    contenu: bytes,
    meta_lot: dict,
) -> int:
    """Crée le lot du fichier et une proposition par ligne utile ; renvoie l'id du lot."""
    try:
        classeur = import_lecture.read_classeur(contenu, import_lecture.alias_attributs(conn))
        bloc, ensemble, avertissements = _meta(conn, classeur)
    except import_lecture.FichierIllisible as erreur:
        classeur, bloc, ensemble, avertissements = None, None, None, [str(erreur)]
    lot_id = db.insert_row(
        conn,
        "import_lot",
        {
            **meta_lot,
            "depot": depot or 0,
            "nom_fichier": nom,
            "bloc_devine": bloc,
            "ensemble_devine": ensemble,
        },
    )
    if depot is None:
        conn.execute("UPDATE import_lot SET depot = id WHERE id = ?", (lot_id,))
    ctx = import_lecture.load_contexte(conn, bloc)
    fichier = Fichier(
        lot_id,
        nom,
        classeur.colonnes if classeur else set(),
        ctx,
        ensemble,
        classeur.entetes if classeur else {},
        _date_generation(classeur.meta) if classeur else None,
    )
    if classeur is None:
        _inserer(conn, fichier, 0, "INVALIDE", None, {"brut": {}, "raisons": avertissements})
        return lot_id
    for numero, brut in classeur.lignes:
        lue = import_lecture.convert_ligne(numero, brut, ctx)
        if lue is None:
            continue
        lue.avertissements.extend(avertissements)
        _canoniser(etat, lue)
        if lue.valeurs.get("id"):
            _analyse_avec_id(conn, etat, fichier, lue)
        else:
            _analyse_sans_id(conn, etat, fichier, lue)
    return lot_id


def analyse_depot(
    conn: sqlite3.Connection,
    dossier_imports: Path,
    fichiers: list[tuple[str, bytes]],
    depose_par: str | None,
) -> int:
    """Analyse un ou plusieurs fichiers en un dépôt ; renvoie le numéro du dépôt."""
    depot = None
    with db.transaction(conn):
        etat = _charger_etat(conn)
        for nom, contenu in fichiers:
            meta_lot = {
                "depose_par": depose_par,
                "utilisateur": db.auteur(conn),
                "fichier_copie": _copier(dossier_imports, nom, contenu),
            }
            lot_id = _analyse_fichier(conn, etat, depot, nom, contenu, meta_lot)
            depot = depot or lot_id
    return depot
