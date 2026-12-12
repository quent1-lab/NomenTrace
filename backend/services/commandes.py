"""Commandes et lignes de commande."""

import json
import re
import sqlite3
from datetime import date
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import composants, fournisseurs, journal, parametres

CHAMPS_COMMANDE: frozenset[str] = frozenset(
    {
        "type",
        "statut",
        "fournisseur_nom",
        "demande_par",
        "date_demande",
        "date_reception_devis",
        "date_commande",
        "livraison_annoncee",
        "date_reception_reelle",
        "taux_tva",
        "reference_externe",
        "lien_document",
        "commentaire",
        "date_transmission_suivi",
        "montant_commande_ht",
        "date_commande_confirmee",
        "livraison_confirmee",
        "date_reception_annoncee",
        "commentaire_suivi",
    }
)
CHAMPS_LIGNE: frozenset[str] = frozenset(
    {"qte_commandee", "pu_ht_devis", "date_reception", "statut_ligne", "commentaire"}
)
# Posés par la réception et le retour, jamais choisis à la main.
STATUTS_LIGNE_RECUS: frozenset[str] = frozenset({"Recue", "Recue partiel"})
_MOTIF_NUMERO = re.compile(r"^CMD-(\d+)$")
STATUTS_ENGAGES: frozenset[str] = frozenset({"Commande", "Livre partiel", "Livre"})


def _est_engagee(commande: dict) -> bool:
    return commande["type"] == "Commande" and commande["statut"] in STATUTS_ENGAGES


def type_au_statut(commande: dict) -> dict[str, str]:
    """Un statut de commande passée (commandé, livré en partie, livré) fait le type Commande :
    un devis à ce statut n'engagerait rien et ses composants resteraient « à commander »."""
    if commande.get("statut") in STATUTS_ENGAGES and commande.get("type") != "Commande":
        return {"type": "Commande"}
    return {}


def _marquer_lignes_commandees(conn: sqlite3.Connection, numero: str) -> None:
    """Quand la commande est passée, ses lignes « À commander » deviennent « Commandée »."""
    for (identifiant,) in conn.execute(
        "SELECT id FROM ligne_commande WHERE commande_numero = ? AND statut_ligne = ?",
        (numero, "A commander"),
    ).fetchall():
        journal.update_with_journal(
            conn,
            "ligne_commande",
            identifiant,
            {"statut_ligne": "Commandee"},
            frozenset({"statut_ligne"}),
        )


def date_devis_au_statut(avant: dict, apres: dict) -> dict[str, str]:
    """Passage à « Devis reçu » sans date de réception du devis : celle du jour."""
    if (
        apres.get("statut") == "Devis recu"
        and avant.get("statut") != "Devis recu"
        and not apres.get("date_reception_devis")
    ):
        return {"date_reception_devis": date.today().isoformat()}
    return {}


# Chaque commande porte ce qui attend sa réception (v_reception_attendue, migration 033).
SQL_COMMANDES = """
SELECT v.*, COALESCE(r.nb_lignes_a_recevoir, 0) AS nb_lignes_a_recevoir,
       COALESCE(r.a_receptionner, 0) AS a_receptionner
FROM v_commande v LEFT JOIN v_reception_attendue r ON r.numero = v.numero
WHERE (? IS NULL OR v.statut = ?) AND (? IS NULL OR v.fournisseur_nom = ?)
ORDER BY v.numero DESC
"""
SQL_COMMANDE = """
SELECT v.*, COALESCE(r.nb_lignes_a_recevoir, 0) AS nb_lignes_a_recevoir,
       COALESCE(r.a_receptionner, 0) AS a_receptionner
FROM v_commande v LEFT JOIN v_reception_attendue r ON r.numero = v.numero
WHERE v.numero = ?
"""


def list_commandes(
    conn: sqlite3.Connection, statut: str | None = None, fournisseur: str | None = None
) -> list[dict]:
    """Renvoie les commandes non archivées avec leurs totaux."""
    return db.fetch_all(
        conn,
        SQL_COMMANDES,
        (statut, statut, fournisseur, fournisseur),
    )


def get_commande(conn: sqlite3.Connection, numero: str) -> dict:
    """Renvoie une commande non archivée avec ses totaux."""
    commande = db.fetch_one(conn, SQL_COMMANDE, (numero,))
    if commande is None:
        raise Introuvable(f"Commande « {numero} » introuvable ou archivée.")
    return commande


def next_numero(conn: sqlite3.Connection) -> str:
    """Prochain numéro CMD-NNN : plus grand numéro existant plus un, archivées comprises."""
    numeros = [0]
    for (numero,) in conn.execute("SELECT numero FROM commande").fetchall():
        correspondance = _MOTIF_NUMERO.match(numero)
        if correspondance:
            numeros.append(int(correspondance.group(1)))
    return f"CMD-{max(numeros) + 1:03d}"


def create_commande(conn: sqlite3.Connection, valeurs: dict[str, Any]) -> dict:
    """Crée une commande avec un numéro généré par le serveur."""
    with db.transaction(conn):
        fournisseurs.ensure_fournisseur(conn, valeurs.get("fournisseur_nom"))
        if valeurs.get("taux_tva") is None:
            valeurs["taux_tva"] = parametres.get_taux_tva_defaut(conn)
        valeurs = {**valeurs, **type_au_statut(valeurs)}
        numero = next_numero(conn)
        db.insert_row(conn, "commande", {"numero": numero, **valeurs})
        journal.write_journal(conn, "commande", numero, "creation", None, "créée")
    return get_commande(conn, numero)


def _check_livraison(avant: dict, apres: dict) -> None:
    """« Livrée » à la main, avec des lignes encore à recevoir : refusé. Le stock n'entre que
    par la réception, qui passe d'elle-même la commande à « Livrée » une fois tout reçu."""
    if (
        apres.get("statut") == "Livre"
        and avant["statut"] != "Livre"
        and avant["nb_lignes_a_recevoir"]
    ):
        raise ErreurMetier(
            f"{avant['nb_lignes_a_recevoir']} ligne(s) de {avant['numero']} restent à recevoir :"
            " passer par la réception, qui ajoute les pièces au stock et passe la commande à"
            " « Livrée »."
        )


def nb_lignes_recues(conn: sqlite3.Connection, numero: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM ligne_commande WHERE commande_numero = ? AND qte_recue > 0",
        (numero,),
    ).fetchone()[0]


def _check_recu_garde(conn: sqlite3.Connection, avant: dict, apres: dict) -> None:
    """Une commande qui a reçu des pièces reste engagée : refusée, ramenée au devis ou
    passée en devis, son reçu sortirait des calculs alors que les pièces sont au stock."""
    if (
        _est_engagee(apres)
        or not _est_engagee(avant)
        or not nb_lignes_recues(conn, avant["numero"])
    ):
        return
    raise ErreurMetier(
        f"{avant['numero']} a déjà reçu des pièces : elle reste une commande passée. Pour rendre"
        " des pièces, faire un retour sur la ligne ; pour renoncer au reste, ramener la quantité"
        " commandée au reçu."
    )


def patch_commande(conn: sqlite3.Connection, numero: str, modifications: dict[str, Any]) -> dict:
    """Modifie une commande non archivée."""
    with db.transaction(conn):
        avant = get_commande(conn, numero)
        _check_livraison(avant, {**avant, **modifications})
        _check_recu_garde(conn, avant, {**avant, **modifications})
        if "fournisseur_nom" in modifications:
            fournisseurs.ensure_fournisseur(conn, modifications["fournisseur_nom"])
        apres = {**avant, **modifications}
        modifications = {**modifications, **type_au_statut(apres)}
        apres = {**avant, **modifications}
        modifications = {**modifications, **date_devis_au_statut(avant, apres)}
        if _est_engagee(apres) and not _est_engagee(avant):
            if not apres.get("date_commande"):
                modifications = {**modifications, "date_commande": date.today().isoformat()}
            _marquer_lignes_commandees(conn, numero)
        journal.update_with_journal(conn, "commande", numero, modifications, CHAMPS_COMMANDE)
    return get_commande(conn, numero)


def archive_commande(conn: sqlite3.Connection, numero: str) -> None:
    """Archive une commande."""
    with db.transaction(conn):
        get_commande(conn, numero)
        if nb_lignes_recues(conn, numero):
            raise ErreurMetier(
                f"{numero} a reçu des pièces : l'archiver retirerait ce reçu des calculs. Une"
                " commande livrée reste dans la liste, filtrable par statut."
            )
        journal.update_with_journal(
            conn, "commande", numero, {"archive": 1}, frozenset({"archive"})
        )


def unarchive_commande(conn: sqlite3.Connection, numero: str) -> None:
    """Remet une commande archivée en service ; une commande commune se gère depuis le dossier."""
    with db.transaction(conn):
        ligne = db.fetch_one(conn, "SELECT commune FROM commande WHERE numero = ?", (numero,))
        if ligne is None:
            raise Introuvable(f"Commande « {numero} » introuvable.")
        if ligne["commune"]:
            raise Conflit(
                f"La commande « {numero} » vient d'une commande commune : elle se gère depuis"
                " le dossier."
            )
        journal.unarchive(conn, "commande", numero)


def get_commande_ou_archivee(conn: sqlite3.Connection, numero: str) -> dict:
    """La commande avec ses totaux, ou sa seule ligne si elle est archivée."""
    ligne = db.fetch_one(conn, "SELECT * FROM commande WHERE numero = ?", (numero,))
    if ligne is None or not ligne["archive"]:
        return get_commande(conn, numero)
    return {**ligne, **journal.get_archivage(conn, "commande", numero)}


def list_lignes(conn: sqlite3.Connection, numero: str) -> list[dict]:
    """Renvoie les lignes d'une commande, avec la désignation et le montant de chaque ligne."""
    get_commande(conn, numero)
    lignes = db.fetch_all(
        conn,
        "SELECT l.*, c.designation, c.bloc_code, c.lien_produit, c.prix_lot_ht AS pu_ht_estime,"
        # Dernier emplacement connu du composant : la réception le propose.
        " (SELECT m.emplacement FROM mouvement_stock m WHERE m.composant_id = l.composant_id"
        "  AND m.emplacement IS NOT NULL ORDER BY m.date DESC, m.id DESC LIMIT 1)"
        "  AS emplacement_connu,"
        " l.qte_commandee * l.pu_ht_devis AS montant_ligne_ht,"
        " (SELECT json_group_array(json_object('code', a.ensemble_code, 'qte', a.qte))"
        "  FROM affectation a WHERE a.composant_id = l.composant_id) AS ensembles"
        " FROM ligne_commande l LEFT JOIN v_composant c ON c.id = l.composant_id"
        " WHERE l.commande_numero = ? ORDER BY l.id",
        (numero,),
    )
    # Les ensembles où le composant est affecté : qui attend cette livraison.
    for ligne in lignes:
        ligne["ensembles"] = sorted(json.loads(ligne["ensembles"]), key=lambda e: e["code"])
    return lignes


def _get_ligne(conn: sqlite3.Connection, numero: str, identifiant: int) -> dict:
    ligne = db.fetch_one(
        conn,
        "SELECT * FROM ligne_commande WHERE id = ? AND commande_numero = ?",
        (identifiant, numero),
    )
    if ligne is None:
        raise Introuvable(f"Ligne {identifiant} introuvable dans la commande {numero}.")
    return ligne


def _inserer_ligne(conn: sqlite3.Connection, commande: dict, valeurs: dict[str, Any]) -> int:
    """Insère une ligne, « Commandée » si la commande est déjà passée. Dans une transaction."""
    composant = composants.get_composant(conn, valeurs["composant_id"])
    # La ligne compte des lots : la taille du lot y est figée à sa création.
    valeurs = {**valeurs, "qte_par_lot": composant["qte_par_lot"]}
    if _est_engagee(commande) and valeurs.get("statut_ligne") == "A commander":
        valeurs = {**valeurs, "statut_ligne": "Commandee"}
    numero = commande["numero"]
    identifiant = db.insert_row(conn, "ligne_commande", {"commande_numero": numero, **valeurs})
    journal.write_journal(
        conn, "commande", numero, f"ligne {identifiant}", None, valeurs["composant_id"]
    )
    return identifiant


def create_ligne(conn: sqlite3.Connection, numero: str, valeurs: dict[str, Any]) -> dict:
    """Ajoute une ligne à une commande."""
    with db.transaction(conn):
        identifiant = _inserer_ligne(conn, get_commande(conn, numero), valeurs)
    return _get_ligne(conn, numero, identifiant)


def create_lignes(
    conn: sqlite3.Connection, numero: str, lignes: list[dict[str, Any]]
) -> list[dict]:
    """Ajoute plusieurs lignes d'un coup, toutes ou aucune (composants arrivés après la
    demande de devis, cochés sur la page de la commande)."""
    with db.transaction(conn):
        commande = get_commande(conn, numero)
        identifiants = [_inserer_ligne(conn, commande, valeurs) for valeurs in lignes]
    return [_get_ligne(conn, numero, identifiant) for identifiant in identifiants]


def patch_ligne(
    conn: sqlite3.Connection, numero: str, identifiant: int, modifications: dict[str, Any]
) -> dict:
    """Modifie une ligne de commande. Le reçu n'y bouge pas ; une ligne qui a reçu des pièces
    ne s'annule pas et ne descend pas sous son reçu (ramener la quantité au reçu renonce au
    reste et la ligne passe « Reçue »)."""
    with db.transaction(conn):
        ligne = _get_ligne(conn, numero, identifiant)
        check_modif_ligne(ligne, modifications)
        if ligne["qte_recue"] > 0 and "qte_commandee" in modifications:
            complete = ligne["qte_recue"] >= modifications["qte_commandee"]
            modifications = {
                **modifications,
                "statut_ligne": "Recue" if complete else "Recue partiel",
            }
        journal.update_with_journal(
            conn, "ligne_commande", identifiant, modifications, CHAMPS_LIGNE
        )
        if ligne["qte_recue"] > 0 and "qte_commandee" in modifications:
            statut_apres_reception(conn, numero)
    return _get_ligne(conn, numero, identifiant)


def check_modif_ligne(ligne: dict, modifications: dict[str, Any]) -> None:
    statut = modifications.get("statut_ligne")
    if statut in STATUTS_LIGNE_RECUS:
        raise ErreurMetier("Le statut « reçue » se pose par une réception, pas à la main.")
    if ligne["qte_recue"] <= 0:
        return
    if statut is not None:
        raise ErreurMetier(
            "Des pièces ont été reçues sur cette ligne : son statut suit la réception. Pour"
            " rendre des pièces, faire un retour ; pour renoncer au reste, ramener la quantité"
            " commandée au reçu."
        )
    qte = modifications.get("qte_commandee")
    if qte is not None and qte < ligne["qte_recue"]:
        raise ErreurMetier(
            f"{ligne['qte_recue']} reçu(s) sur cette ligne : la quantité commandée ne descend"
            " pas en dessous. Pour rendre des pièces, faire un retour."
        )


def statut_apres_reception(conn: sqlite3.Connection, numero: str) -> None:
    """Statut d'une commande passée d'après ses lignes : rien reçu, partiel ou livrée."""
    commande = get_commande(conn, numero)
    if commande["statut"] not in STATUTS_ENGAGES:
        return
    lignes = conn.execute(
        "SELECT COUNT(CASE WHEN qte_recue > 0 THEN 1 END),"
        " COUNT(CASE WHEN statut_ligne <> 'Annulee' AND qte_recue < qte_commandee THEN 1 END)"
        " FROM ligne_commande WHERE commande_numero = ?",
        (numero,),
    ).fetchone()
    statut = "Commande" if not lignes[0] else "Livre partiel" if lignes[1] else "Livre"
    modifs = {"statut": statut}
    if statut != "Livre":
        modifs["date_reception_reelle"] = None
    elif not commande.get("date_reception_reelle"):
        modifs["date_reception_reelle"] = date.today().isoformat()
    journal.update_with_journal(
        conn, "commande", numero, modifs, frozenset({"statut", "date_reception_reelle"})
    )


def delete_ligne(conn: sqlite3.Connection, numero: str, identifiant: int) -> None:
    """Supprime une ligne, refusé si des pièces ont déjà été reçues."""
    with db.transaction(conn):
        ligne = _get_ligne(conn, numero, identifiant)
        if ligne["qte_recue"] > 0:
            raise Conflit(
                "Des pièces ont déjà été reçues sur cette ligne : elle ne peut pas être "
                "supprimée. Pour rendre des pièces, faire un retour ; pour renoncer au reste, "
                "ramener la quantité commandée au reçu."
            )
        conn.execute("DELETE FROM ligne_commande WHERE id = ?", (identifiant,))
        journal.write_journal(
            conn, "commande", numero, f"ligne {identifiant}", ligne["composant_id"], None
        )
