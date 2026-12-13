"""Composants : liste filtrée, fiche, création avec identifiant généré, modification, archivage."""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import (
    actions_composant,
    attributs,
    attributs_requetes,
    fournisseurs,
    historique,
    journal,
    listes,
    obligatoires,
    parametres,
    prix_achat,
    saisie,
    visas,
)

CHAMPS_MODIFIABLES: frozenset[str] = frozenset(
    {
        "fonction",
        "designation",
        "mode_appro",
        "qte_besoin",
        "ref_fabricant",
        "fabricant",
        "fournisseur_nom",
        "lien_produit",
        "qte_rechange",
        "qte_disponible",
        "qte_par_lot",
        "pu_releve",
        "base_prix_releve",
        "taux_tva",
        "statut_choix",
        "statut_appro",
        "criticite",
        "origine_exigence",
        "note_technique",
    }
)

# Colonnes de v_composant autorisées pour le tri : seule tolérance d'interpolation SQL.
COLONNES_TRI: frozenset[str] = frozenset(
    {
        "id",
        "bloc_code",
        "fonction",
        "designation",
        "ref_fabricant",
        "mode_appro",
        "fournisseur_nom",
        "qte_a_acheter",
        "qte_affectee",
        "pu_ht",
        "total_ht",
        "statut_choix",
        "statut_appro",
        "criticite",
        "avancement",
        "stock_actuel",
    }
)


@dataclass
class FiltresComposants:
    """Filtres cumulables de la liste des composants."""

    bloc: str | None = None
    ensemble: str | None = None
    # Par défaut, un ensemble inclut ses sous-ensembles ; vrai = ses affectations seules.
    ensemble_seul: bool = False
    mode_appro: str | None = None
    statut_appro: str | None = None
    statut_choix: str | None = None
    criticite: str | None = None
    fournisseur: str | None = None
    a_chiffrer: bool = False
    # Achat ni commandé ni reçu (avancement « A commander »).
    a_commander: bool = False
    non_affecte: bool = False
    ecart_affectation: bool = False
    # Composants sans visa valable d'un responsable.
    a_voir: bool = False
    # Auteur de la création (journal) ; « inconnu » : créés avant les comptes, sans auteur.
    cree_par: str | None = None
    cree_par_inconnu: bool = False
    q: str | None = None
    tri: str = "id"
    ordre: str = "asc"
    # Filtres d'attribut « code:operation[:valeur] », renseignés par la route (paramètre
    # répété ?attr=…) : hors du constructeur pour que FastAPI ne les lise pas comme un corps.
    attr: list[str] = field(default_factory=list, init=False)


# Composants créés par une personne : l'auteur de leur ligne « creation » du journal.
_CREES_PAR = (
    "id IN (SELECT cle_cible FROM journal WHERE table_cible = 'composant'"
    " AND champ = 'creation' AND utilisateur = ?)"
)
# Composants sans auteur connu : créés avant les comptes (journal sans utilisateur).
_CREES_INCONNU = (
    "id NOT IN (SELECT cle_cible FROM journal WHERE table_cible = 'composant'"
    " AND champ = 'creation' AND utilisateur IS NOT NULL)"
)


def createurs_par_composant(conn: sqlite3.Connection) -> dict[str, str]:
    """Auteur de la création de chaque composant qui en a un : {id: nom}."""
    lignes = conn.execute(
        "SELECT cle_cible, utilisateur FROM journal WHERE table_cible = 'composant'"
        " AND champ = 'creation' AND utilisateur IS NOT NULL ORDER BY id"
    ).fetchall()
    return {ligne[0]: ligne[1] for ligne in lignes}


def list_createurs(conn: sqlite3.Connection) -> dict:
    """Personnes qui ont créé les composants en cours, et nombre de composants sans auteur."""
    createurs = createurs_par_composant(conn)
    ids = [ligne[0] for ligne in conn.execute("SELECT id FROM composant WHERE archive = 0")]
    compte: dict[str, int] = {}
    for identifiant in ids:
        nom = createurs.get(identifiant)
        if nom is not None:
            compte[nom] = compte.get(nom, 0) + 1
    connus = sum(compte.values())
    return {
        "createurs": [{"nom": n, "nb": compte[n]} for n in sorted(compte, key=str.casefold)],
        "inconnus": len(ids) - connus,
    }


def _where(conn: sqlite3.Connection, filtres: FiltresComposants) -> tuple[str, list[Any]]:
    """Construit la clause WHERE à partir de fragments fixes et de paramètres liés."""
    clauses: list[str] = []
    params: list[Any] = []
    egalites = {
        "bloc_code": filtres.bloc,
        "mode_appro": filtres.mode_appro,
        "statut_appro": filtres.statut_appro,
        "statut_choix": filtres.statut_choix,
        "criticite": filtres.criticite,
        "fournisseur_nom": filtres.fournisseur,
    }
    for colonne, valeur in egalites.items():
        if valeur is not None:
            clauses.append(f"{colonne} = ?")
            params.append(valeur)
    if filtres.ensemble is not None and filtres.ensemble_seul:
        clauses.append("id IN (SELECT composant_id FROM affectation WHERE ensemble_code = ?)")
        params.append(filtres.ensemble)
    elif filtres.ensemble is not None:
        clauses.append(
            "id IN (SELECT a.composant_id FROM affectation a"
            " JOIN v_ensemble_descendant d ON d.code = a.ensemble_code WHERE d.ancetre_code = ?)"
        )
        params.append(filtres.ensemble)
    if filtres.a_chiffrer:
        clauses.append("a_chiffrer = 1")
    if filtres.a_commander:
        clauses.append("avancement = 'A commander'")
    if filtres.non_affecte:
        clauses.append("qte_affectee = 0")
    if filtres.ecart_affectation:
        clauses.append("nb_ensembles > 0 AND ecart_affectation <> 0")
    if filtres.a_voir:
        clauses.append(visas.CLAUSE_A_VOIR)
    if filtres.cree_par is not None:
        clauses.append(_CREES_PAR)
        params.append(filtres.cree_par)
    if filtres.cree_par_inconnu:
        clauses.append(_CREES_INCONNU)
    if filtres.q:
        clauses.append(
            "(id LIKE ? OR fonction LIKE ? OR designation LIKE ? OR ref_fabricant LIKE ?"
            " OR fabricant LIKE ?)"
        )
        params.extend([f"%{filtres.q}%"] * 5)
    clauses_attr, params_attr = attributs_requetes.build_filtres(conn, filtres.attr)
    clauses.extend(clauses_attr)
    params.extend(params_attr)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def list_composants(conn: sqlite3.Connection, filtres: FiltresComposants) -> list[dict]:
    """Renvoie les composants de v_composant correspondant à tous les filtres.

    Chaque composant porte ses valeurs d'attributs ({code: valeur}) sous « attributs ».
    Le tri « attr:code » trie sur un attribut, après vérification du code.
    """
    if filtres.ordre not in ("asc", "desc"):
        raise ErreurMetier("L'ordre de tri doit valoir « asc » ou « desc ».")
    source, params_source, tri = "v_composant", [], filtres.tri
    if filtres.tri.startswith(attributs.PREFIXE_CHAMP):
        code = filtres.tri.removeprefix(attributs.PREFIXE_CHAMP)
        source, params_source = attributs_requetes.build_tri(conn, code)
        tri = "_tri"
    elif filtres.tri not in COLONNES_TRI:
        raise ErreurMetier(f"Tri impossible sur « {filtres.tri} ».")
    where, params = _where(conn, filtres)
    sql = (
        f"SELECT * FROM {source}{where}"  # noqa: S608
        f" ORDER BY {tri} IS NULL, {tri} {filtres.ordre.upper()}, id"
    )
    lignes = db.fetch_all(conn, sql, (*params_source, *params))
    valeurs = attributs.valeurs_par_composant(conn)
    vises = visas.ids_vises(conn)
    createurs = createurs_par_composant(conn)
    for ligne in lignes:
        ligne.pop("_tri", None)
        ligne["attributs"], ligne["sans_objet"] = attributs.pour_api(valeurs.get(ligne["id"], {}))
        ligne["vise"] = ligne["id"] in vises
        ligne["cree_par"] = createurs.get(ligne["id"])
    return lignes


def get_composant(conn: sqlite3.Connection, identifiant: str) -> dict:
    """Renvoie un composant non archivé tel que calculé par v_composant."""
    composant = db.fetch_one(conn, "SELECT * FROM v_composant WHERE id = ?", (identifiant,))
    if composant is None:
        raise Introuvable(f"Composant « {identifiant} » introuvable ou archivé.")
    return composant


def get_existant(conn: sqlite3.Connection, identifiant: str) -> dict:
    """Renvoie la ligne brute d'un composant, archivé compris."""
    composant = db.fetch_one(conn, "SELECT * FROM composant WHERE id = ?", (identifiant,))
    if composant is None:
        raise Introuvable(f"Composant « {identifiant} » introuvable.")
    return composant


def get_fiche(conn: sqlite3.Connection, identifiant: str) -> dict:
    """Renvoie la fiche complète : composant, affectations, commandes, mouvements, journal.

    Un composant archivé garde une fiche en lecture seule : c'est son historique (celui d'un
    composant reclassé dans un autre bloc, par exemple). `remplace` liste les composants
    archivés que celui-ci remplace.
    """
    composant = db.fetch_one(conn, "SELECT * FROM v_composant WHERE id = ?", (identifiant,))
    affectations_sql = (
        "SELECT * FROM v_ensemble_composant WHERE composant_id = ? ORDER BY ensemble_code"
    )
    if composant is None:
        composant = get_existant(conn, identifiant)
        affectations_sql = (
            "SELECT a.id AS affectation_id, a.ensemble_code, e.nom AS ensemble_nom,"
            " a.qte AS qte_affectee FROM affectation a JOIN ensemble e ON e.code = a.ensemble_code"
            " WHERE a.composant_id = ? ORDER BY a.ensemble_code"
        )
    cle = (identifiant,)
    if "emplacement" not in composant:
        ligne = db.fetch_one(conn, "SELECT emplacement FROM composant WHERE id = ?", cle)
        composant = {**composant, "emplacement": ligne["emplacement"] if ligne else None}
    valeurs = attributs.get_valeurs(conn, identifiant)
    valeurs_api, sans_objet = attributs.pour_api(valeurs)
    if composant.get("archive"):
        composant = {**composant, **journal.get_archivage(conn, "composant", identifiant)}
    return {
        "composant": composant,
        # Un composant archivé n'a plus rien à faire.
        "actions": []
        if composant.get("archive")
        else actions_composant.list_actions(conn, composant, valeurs),
        "remplace": [
            ligne["id"]
            for ligne in db.fetch_all(
                conn, "SELECT id FROM composant WHERE remplace_par = ? ORDER BY id", cle
            )
        ],
        "attributs": valeurs_api,
        "sans_objet": sans_objet,
        "dernier_achat": prix_achat.dernier_achat(conn, composant),
        "visa": visas.get_visa(conn, identifiant),
        "affectations": db.fetch_all(conn, affectations_sql, cle),
        "lignes_commande": db.fetch_all(
            conn,
            "SELECT l.*, c.type, c.statut, c.fournisseur_nom, c.date_commande,"
            " c.livraison_annoncee, c.date_reception_annoncee"
            " FROM ligne_commande l JOIN commande c ON c.numero = l.commande_numero"
            " WHERE l.composant_id = ? AND c.archive = 0 ORDER BY l.id",
            cle,
        ),
        "mouvements": db.fetch_all(
            conn, "SELECT * FROM mouvement_stock WHERE composant_id = ? ORDER BY date, id", cle
        ),
        "historique": historique.list_evenements_composant(conn, identifiant),
    }


def next_id(conn: sqlite3.Connection, bloc_code: str) -> str:
    """Prochain identifiant du bloc : plus grand numéro existant plus un, archivés compris."""
    racine = f"{parametres.get_prefixe_id(conn)}-{bloc_code}-"
    numeros = [0]
    for (identifiant,) in conn.execute(
        "SELECT id FROM composant WHERE bloc_code = ?", (bloc_code,)
    ).fetchall():
        suffixe = identifiant[len(racine) :] if identifiant.startswith(racine) else ""
        if suffixe.isdigit():
            numeros.append(int(suffixe))
    return f"{racine}{max(numeros) + 1:03d}"


CHAMPS_LISTES: tuple[str, ...] = ("mode_appro", "statut_appro", "statut_choix", "criticite")

# Statuts d'appro calculés par v_composant (migration 037) : saisis, ils valent « automatique »
# et sont enregistrés comme « Non lance ». Toute autre valeur de la liste est un choix manuel.
STATUTS_APPRO_CALCULES: frozenset[str] = frozenset(
    {
        "Non lance",
        "Devis demande",
        "Devis recu",
        "A commander",
        "Commande",
        "Recu partiel",
        "Recu",
        "Couvert stock",
    }
)
STATUT_APPRO_AUTOMATIQUE = "Non lance"


def normaliser_statut_appro(valeurs: dict[str, Any]) -> dict[str, Any]:
    """Un statut d'appro calculé saisi devient « automatique » ; les autres restent tels quels."""
    if valeurs.get("statut_appro") in STATUTS_APPRO_CALCULES:
        return {**valeurs, "statut_appro": STATUT_APPRO_AUTOMATIQUE}
    return valeurs


def check_listes_saisies(conn: sqlite3.Connection, valeurs: dict[str, Any]) -> None:
    """Chaque valeur de liste saisie doit exister et être active."""
    for champ in CHAMPS_LISTES:
        if champ in valeurs:
            listes.check_valeur(conn, champ, valeurs[champ])


def ensure_bloc_ouvert(conn: sqlite3.Connection, code: str) -> None:
    """Un nouveau composant ne peut entrer que dans un bloc existant et non archivé."""
    bloc = db.fetch_one(conn, "SELECT archive FROM bloc WHERE code = ?", (code,))
    if bloc is None:
        raise Introuvable(f"Bloc « {code} » introuvable.")
    if bloc["archive"]:
        raise ErreurMetier(f"Le bloc « {code} » est archivé : il n'accepte plus de composant.")


def preview_id(conn: sqlite3.Connection, bloc_code: str) -> str:
    """Identifiant qu'aurait un composant créé maintenant dans ce bloc (indicatif)."""
    ensure_bloc_ouvert(conn, bloc_code)
    return next_id(conn, bloc_code)


def insert_composant(
    conn: sqlite3.Connection,
    valeurs: dict[str, Any],
    origine: str = journal.ORIGINE_INTERFACE,
    lot_id: int | None = None,
) -> str:
    """Insère un composant avec un identifiant généré. À appeler dans une transaction."""
    ensure_bloc_ouvert(conn, valeurs["bloc_code"])
    valeurs = normaliser_statut_appro(valeurs)
    saisie.verifier(valeurs)
    check_listes_saisies(conn, valeurs)
    fournisseurs.ensure_fournisseur(conn, valeurs.get("fournisseur_nom"))
    if valeurs.get("taux_tva") is None:
        valeurs = {**valeurs, "taux_tva": parametres.get_taux_tva_defaut(conn)}
    identifiant = next_id(conn, valeurs["bloc_code"])
    db.insert_row(conn, "composant", {"id": identifiant, **valeurs})
    journal.write_journal(conn, "composant", identifiant, "creation", None, "créé", origine, lot_id)
    return identifiant


def create_composant(
    conn: sqlite3.Connection,
    valeurs: dict[str, Any],
    apres: Callable[[str], None] | None = None,
) -> dict:
    """Crée un composant et ses caractéristiques, dans une seule transaction.

    L'identifiant est généré à l'insertion ; un champ obligatoire vide annule tout.
    `apres` reçoit l'identifiant dans la même transaction (reprise du catalogue : copie
    des fiches techniques).
    """
    valeurs = dict(valeurs)
    caracteristiques = valeurs.pop("attributs", None) or {}
    with db.transaction(conn):
        identifiant = insert_composant(conn, valeurs)
        if caracteristiques:
            attributs.set_valeurs(conn, identifiant, caracteristiques)
        obligatoires.verifier(conn, identifiant, None)
        if apres is not None:
            apres(identifiant)
    return get_composant(conn, identifiant)


def check_disponible(actuel: dict, modifications: dict[str, Any]) -> None:
    """La quantité déjà disponible ne descend pas sous ce que le stock en a déjà consommé.

    Elle tient le mouvement « Stock initial » (migration 031) : la baisser retire autant de
    pièces du stock, qui ne devient jamais négatif (migration 032).
    """
    nouveau = modifications.get("qte_disponible")
    if nouveau is None or nouveau >= actuel["qte_disponible"]:
        return
    stock = actuel["stock_actuel"] - (actuel["qte_disponible"] - nouveau)
    if stock < 0:
        minimum = actuel["qte_disponible"] - actuel["stock_actuel"]
        raise ErreurMetier(
            f"Le stock de {actuel['id']} deviendrait négatif ({stock}) : des pièces déjà "
            f"disponibles ont servi. La quantité déjà disponible ne descend pas sous {minimum}."
        )


def check_lot(actuel: dict, modifications: dict[str, Any]) -> None:
    """Le prix relevé est celui du lot : changer le lot d'un composant chiffré sans revoir
    son prix dans la même requête fausserait le total à acheter."""
    lot = modifications.get("qte_par_lot")
    if lot is None or lot == actuel["qte_par_lot"] or actuel["pu_releve"] is None:
        return
    if "pu_releve" not in modifications:
        raise ErreurMetier(
            f"Le prix relevé ({actuel['pu_releve']} € par lot de {actuel['qte_par_lot']}) est"
            f" celui du lot : indiquer le prix du lot de {lot} en même temps que sa taille."
        )


# Champs de ligne que le report d'un lot réécrit, avec journal.
CHAMPS_LIGNE_LOT: frozenset[str] = frozenset({"qte_par_lot", "qte_commandee"})


def report_lot(
    conn: sqlite3.Connection,
    actuel: dict,
    modifications: dict[str, Any],
    origine: str = journal.ORIGINE_INTERFACE,
    lot_id: int | None = None,
) -> None:
    """Le lot du composant a changé : ses lignes de devis encore « à demander », que le
    fournisseur n'a pas vues, prennent la nouvelle taille à pièces égales, arrondies au lot
    supérieur. Une ligne déjà demandée garde le lot sous lequel elle a été envoyée ; une copie
    de commande commune, tenue par sa commune, n'est pas touchée. Dans une transaction."""
    nouveau = modifications.get("qte_par_lot")
    if nouveau is None or nouveau == actuel["qte_par_lot"]:
        return
    lignes = db.fetch_all(
        conn,
        "SELECT l.id, l.qte_commandee, l.qte_par_lot FROM ligne_commande l"
        " JOIN commande c ON c.numero = l.commande_numero"
        " WHERE l.composant_id = ? AND c.type = 'Devis' AND c.statut = 'A demander'"
        " AND c.archive = 0 AND c.commune IS NULL AND l.statut_ligne = 'A commander'",
        (actuel["id"],),
    )
    for ligne in lignes:
        pieces = ligne["qte_commandee"] * ligne["qte_par_lot"]
        lots = max(1, (pieces + nouveau - 1) // nouveau)
        journal.update_with_journal(
            conn,
            "ligne_commande",
            ligne["id"],
            {"qte_par_lot": nouveau, "qte_commandee": lots},
            CHAMPS_LIGNE_LOT,
            origine,
            lot_id=lot_id,
        )


def patch_composant(
    conn: sqlite3.Connection, identifiant: str, modifications: dict[str, Any]
) -> dict:
    """Modifie un composant non archivé, champ par champ, avec journal.

    Les caractéristiques passées sous « attributs » sont écrites dans la même transaction :
    champs et caractéristiques s'enregistrent ensemble ou pas du tout. Si `modifie_le` est
    fourni et que le composant a été modifié depuis, rien n'est écrit : la modification de
    l'autre personne est signalée au lieu d'être écrasée.
    """
    modifications = dict(modifications)
    lu = modifications.pop("modifie_le", None)
    caracteristiques = modifications.pop("attributs", None) or {}
    with db.transaction(conn):
        actuel = get_composant(conn, identifiant)
        if lu is not None and lu != actuel["modifie_le"]:
            raise Conflit(_message_conflit(conn, identifiant))
        modifier_composant(conn, actuel, modifications, caracteristiques)
    return get_composant(conn, identifiant)


def modifier_composant(
    conn: sqlite3.Connection,
    actuel: dict,
    modifications: dict[str, Any],
    caracteristiques: dict[str, Any],
) -> bool:
    """Applique champs et caractéristiques à un composant lu, dans la transaction de l'appelant.

    Renvoie vrai si quelque chose a changé. Sert à la fiche et à la modification en masse.
    """
    identifiant = actuel["id"]
    modifications = normaliser_statut_appro(modifications)
    # Une valeur désactivée déjà portée par le composant reste acceptée telle quelle.
    check_listes_saisies(
        conn, {k: v for k, v in modifications.items() if k in CHAMPS_LISTES and v != actuel[k]}
    )
    saisie.verifier(modifications, modifications.keys())
    check_lot(actuel, modifications)
    check_disponible(actuel, modifications)
    if "fournisseur_nom" in modifications:
        fournisseurs.ensure_fournisseur(conn, modifications["fournisseur_nom"])
    changes = journal.update_with_journal(
        conn, "composant", identifiant, modifications, CHAMPS_MODIFIABLES
    )
    report_lot(conn, actuel, modifications)
    ecrites = attributs.set_valeurs(conn, identifiant, caracteristiques)
    touches = set(modifications) | {f"{attributs.PREFIXE_CHAMP}{c}" for c in caracteristiques}
    obligatoires.verifier(conn, identifiant, touches)
    if changes or ecrites:
        conn.execute(
            "UPDATE composant SET modifie_le = ? WHERE id = ?",
            (datetime.now().isoformat(timespec="seconds"), identifiant),
        )
    return bool(changes or ecrites)


def _message_conflit(conn: sqlite3.Connection, identifiant: str) -> str:
    derniere = db.fetch_one(
        conn,
        "SELECT utilisateur, horodatage FROM journal WHERE table_cible = 'composant'"
        " AND cle_cible = ? AND champ IS NOT 'visa' ORDER BY id DESC LIMIT 1",
        (identifiant,),
    )
    auteur = f" par {derniere['utilisateur']}" if derniere and derniere["utilisateur"] else ""
    quand = f" à {derniere['horodatage'][11:16]}" if derniere else ""
    return (
        f"{identifiant} a été modifié{auteur}{quand} pendant votre saisie. Recharger la fiche"
        " pour voir sa version actuelle, puis refaire la modification."
    )


def patch_attributs(conn: sqlite3.Connection, identifiant: str, valeurs: dict[str, Any]) -> dict:
    """Enregistre les caractéristiques d'un composant non archivé ; None efface une valeur."""
    with db.transaction(conn):
        get_composant(conn, identifiant)
        ecrites = attributs.set_valeurs(conn, identifiant, valeurs)
        obligatoires.verifier(
            conn, identifiant, {f"{attributs.PREFIXE_CHAMP}{code}" for code in valeurs}
        )
        if ecrites:
            conn.execute(
                "UPDATE composant SET modifie_le = ? WHERE id = ?",
                (datetime.now().isoformat(timespec="seconds"), identifiant),
            )
    return attributs.pour_api(attributs.get_valeurs(conn, identifiant))[0]


def archive_composant(conn: sqlite3.Connection, identifiant: str) -> None:
    """Archive un composant : il disparaît des listes mais reste en base."""
    with db.transaction(conn):
        get_composant(conn, identifiant)
        journal.update_with_journal(
            conn, "composant", identifiant, {"archive": 1}, frozenset({"archive"})
        )


def unarchive_composant(conn: sqlite3.Connection, identifiant: str) -> None:
    """Remet un composant archivé dans les listes et les calculs.

    Refusé pour un composant reclassé (son remplaçant porte la suite) et dans un bloc archivé.
    """
    with db.transaction(conn):
        composant = get_existant(conn, identifiant)
        if composant["remplace_par"]:
            raise Conflit(
                f"Le composant « {identifiant} » a été reclassé : il est remplacé par "
                f"« {composant['remplace_par']} »."
            )
        bloc = db.fetch_one(
            conn, "SELECT archive FROM bloc WHERE code = ?", (composant["bloc_code"],)
        )
        if bloc is not None and bloc["archive"]:
            raise Conflit(
                f"Le bloc « {composant['bloc_code']} » est archivé : désarchivez-le d'abord."
            )
        journal.unarchive(conn, "composant", identifiant)
