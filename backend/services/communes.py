"""Commandes communes à un dossier (phase 16) : droits, en-tête, lignes, frais, lecture.

Une commune est passée à un fournisseur pour plusieurs projets du dossier. Son en-tête et ses
frais vivent dans la référence du dossier, ses lignes dans la copie de chaque projet présent ;
les parts se déduisent (services/communes_sync.py, qui porte aussi la règle de la version).

Qui fait quoi : les responsables achats du dossier et les profils d'organisme « gestion » et
« achats et stock » créent et modifient (l'« acheteur commun ») ; quiconque voit le dossier
lit. Dans un projet, la copie est en lecture seule (déclencheurs de la migration 025).
"""

import logging
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from backend import db
from backend.erreurs import Conflit, ErreurMetier, Introuvable
from backend.services import (
    commandes,
    communes_documents,
    communes_sync,
    demande_document,
    hierarchie,
    journal,
    listes,
    parametres,
    receptions,
    reference,
)
from backend.services.communes_sync import Emplacements
from backend.services.droits import ACHATS_STOCK, GESTION, AccesRefuse, Utilisateur
from backend.services.projets import Registre

journal_log = logging.getLogger(__name__)

CHAMPS_EN_TETE: frozenset[str] = frozenset(
    {
        "type",
        "statut",
        "fournisseur_nom",
        "demande_par",
        "date_demande",
        "date_reception_devis",
        "date_commande",
        "livraison_annoncee",
        "taux_tva",
        "reference_externe",
        "lien_document",
        "commentaire",
        "date_transmission_suivi",
        "montant_commande_ht",
        "date_reception_annoncee",
        "commentaire_suivi",
        "archive",
        "mode_reel",
    }
)
CHAMPS_LIGNE: frozenset[str] = frozenset(
    {"qte_commandee", "pu_ht_devis", "statut_ligne", "commentaire"}
)
CHAMPS_FRAIS: frozenset[str] = frozenset({"type_frais", "montant_ht", "commentaire"})
# Livré et Livré partiel se déduisent des réceptions, ils ne se posent pas à la main.
STATUTS_DEDUITS: frozenset[str] = frozenset({"Livre partiel", "Livre"})


# --- Droits et emplacements ---------------------------------------------------------------------


def peut_acheter(conn: sqlite3.Connection, compte: Utilisateur, dossier: dict) -> bool:
    return (
        compte.admin_serveur
        or hierarchie.get_profil(conn, compte, dossier["organisme"]) in (GESTION, ACHATS_STOCK)
        or hierarchie.est_responsable(conn, compte, dossier["code"])
    )


def _dossier(conn: sqlite3.Connection, compte: Utilisateur, code: str, ecriture: bool) -> dict:
    dossier = hierarchie.get_dossier(conn, code)
    hierarchie.exiger_vue_dossier(conn, compte, dossier)
    if ecriture and not peut_acheter(conn, compte, dossier):
        raise AccesRefuse(
            "Les commandes communes se gèrent par les responsables achats du dossier."
        )
    return dossier


def dossier_acheteur(conn: sqlite3.Connection, compte: Utilisateur, code: str) -> dict:
    return _dossier(conn, compte, code, ecriture=True)


def contexte_documents(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    cible: tuple[str, str, bool],
) -> tuple[Emplacements, dict[str, str]]:
    """Emplacements et participants pour les documents ; en écriture, la commune doit être
    active, avoir des projets, et tous doivent être en ligne."""
    code, numero, ecriture = cible
    emp = emplacements(conn, registre, _dossier(conn, compte, code, ecriture=ecriture))
    ref = db.connect(emp.reference, creer=False)
    try:
        _get(ref, numero, active=ecriture)
        participants = communes_sync.lire_participants(ref, numero)
    finally:
        ref.close()
    if not ecriture:
        return emp, participants
    manquants = sorted(p for p in participants if p not in emp.projets)
    if manquants:
        raise ErreurMetier(
            f"Projets hors ligne : {', '.join(manquants)}. Réessayer à leur retour.", 503
        )
    if not participants:
        raise ErreurMetier("Ajouter d'abord des lignes : un document se joint aux projets.")
    return emp, participants


def lisible(base: Path) -> bool:
    """La base d'un projet en ligne s'ouvre encore ; abîmée depuis, il compte hors ligne."""
    try:
        conn = db.connect(base, creer=False)
        try:
            conn.execute("SELECT 1 FROM schema_version LIMIT 1").fetchone()
        finally:
            conn.close()
    except sqlite3.Error as erreur:
        journal_log.error("Base « %s » illisible : %s", base, erreur)
        return False
    return True


def emplacements(conn: sqlite3.Connection, registre: Registre, dossier: dict) -> Emplacements:
    ref = registre.projets.get(reference.code_reference(dossier["code"]))
    if ref is None or not lisible(ref.base):
        raise ErreurMetier("La référence du dossier est hors ligne : réessayer plus tard.", 503)
    org = registre.projets.get(reference.code_organisme(dossier["organisme"]))
    codes = reference.projets_du_dossier(conn, dossier["code"])
    en_ligne = {c for c in codes if c in registre.projets and lisible(registre.projets[c].base)}
    return Emplacements(
        dossier=dossier["code"],
        reference=ref.base,
        organisme=org.base if org else None,
        projets={c: registre.projets[c].base for c in codes if c in en_ligne},
        hors_ligne=set(codes) - en_ligne,
        documents={c: registre.projets[c].documents for c in codes if c in en_ligne},
    )


def noms_des_projets(conn: sqlite3.Connection, codes: list[str]) -> dict[str, str]:
    """Nom affiché de chaque projet : son équipe, à défaut son code."""
    noms = {}
    for code in codes:
        ligne = conn.execute("SELECT nom_equipe FROM projet WHERE code = ?", (code,)).fetchone()
        noms[code] = (ligne[0] if ligne else None) or code
    return noms


def _ouvrir_ref(emp: Emplacements, compte: Utilisateur) -> sqlite3.Connection:
    return db.connect(emp.reference, compte.nom, creer=False)


def _get(ref: sqlite3.Connection, numero: str, active: bool = True) -> dict:
    commune = communes_sync.lire_commune(ref, numero)
    if commune is None or (active and commune["archive"]):
        raise Introuvable(f"Commande commune « {numero} » introuvable ou archivée.")
    return commune


# --- Liste et lecture ---------------------------------------------------------------------------


def statut_affiche(commune: dict) -> str:
    """Statut déduit des réceptions, sinon le statut saisi.

    Le statut déduit s'écrit à la synchronisation : resté en arrière parce qu'un projet est hors
    ligne, il ne doit cacher ni une commande passée, ni un refus. Il ne compte donc que pour une
    commande passée, où il suit les réceptions.
    """
    deduit, saisi = commune["statut_deduit"], commune["statut"]
    engagee = communes_sync.est_engagee(commune["type"], saisi)
    if not (engagee and deduit and communes_sync.est_engagee(commune["type"], deduit)):
        return saisi
    return deduit


def list_communes(
    conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, code: str
) -> dict:
    """Communes non archivées du dossier, les plus récentes d'abord."""
    dossier = _dossier(conn, compte, code, ecriture=False)
    emp = emplacements(conn, registre, dossier)
    ref = db.connect(emp.reference, creer=False)
    try:
        lignes = db.fetch_all(
            ref,
            "SELECT * FROM commune WHERE archive = 0 ORDER BY cree_le DESC, numero DESC",
        )
        participants = {
            c["numero"]: communes_sync.lire_participants(ref, c["numero"]) for c in lignes
        }
        suivi_actif = parametres.suivi_actif(ref)
    finally:
        ref.close()
    noms = noms_des_projets(conn, sorted({p for ps in participants.values() for p in ps}))
    for commune in lignes:
        commune["statut_affiche"] = statut_affiche(commune)
        commune["projets"] = [noms[p] for p in participants[commune["numero"]]]
    return {
        "acheteur": peut_acheter(conn, compte, dossier),
        "suivi_actif": suivi_actif,
        "communes": lignes,
    }


def get_commune(
    conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, code: str, numero: str
) -> dict:
    """Commune avec ses lignes par projet, ses frais et la part de chaque projet.

    Une copie en retard sur la version de la commune (écriture interrompue) est rattrapée.
    """
    dossier = _dossier(conn, compte, code, ecriture=False)
    emp = emplacements(conn, registre, dossier)
    if numero in communes_sync.en_retard(emp):
        communes_sync.synchroniser(emp, numero)
    return _lecture(conn, emp, numero, peut_acheter(conn, compte, dossier))


def _lecture(conn: sqlite3.Connection, emp: Emplacements, numero: str, acheteur: bool) -> dict:
    ref = db.connect(emp.reference, creer=False)
    try:
        commune = _get(ref, numero, active=False)
        participants = communes_sync.lire_participants(ref, numero)
        frais = communes_sync.lire_frais(ref, numero)
        reel_lignes = communes_sync.lire_reel_lignes(ref, commune)
        suivi_actif = parametres.suivi_actif(ref)
        types_frais = db.fetch_all(
            ref,
            "SELECT code, libelle, actif FROM valeur_liste WHERE liste = 'type_frais'"
            " ORDER BY ordre, libelle",
        )
    finally:
        ref.close()
    manquants = sorted(p for p in participants if p not in emp.projets)
    lignes = {
        p: communes_sync.lignes_du_projet(emp.projets[p], n)
        for p, n in participants.items()
        if p in emp.projets
    }
    parts = communes_sync.repartir(lignes, frais, commune["montant_commande_ht"], reel_lignes)
    noms = noms_des_projets(conn, list(participants))
    projets = [
        {
            "projet": p,
            "nom": noms[p],
            "numero_local": n,
            "lignes": lignes.get(p, []),
            "part": parts.get(p),
            "hors_ligne": p in manquants,
        }
        for p, n in participants.items()
    ]
    return {
        **commune,
        "dossier": emp.dossier,
        # Lu des lignes elles-mêmes : juste même si une synchronisation est en retard. Sans toutes
        # les lignes (projet hors ligne), le dernier statut connu.
        "statut_affiche": statut_affiche(commune)
        if manquants
        else communes_sync.statut_deduit(
            commune["type"], commune["statut"], [ligne for lp in lignes.values() for ligne in lp]
        ),
        "acheteur": acheteur,
        "suivi_actif": suivi_actif,
        "projets": projets,
        "frais": frais,
        "nb_presents": sum(1 for p in parts.values() if p["present"]),
        "estime_ht": sum(p["estime_ht"] for p in parts.values()),
        "manquants": manquants,
        "types_frais": types_frais,
        "documents": communes_documents.lister(emp, participants),
        "nom_dossier": _nom_dossier(conn, emp.dossier),
    }


def _nom_dossier(conn: sqlite3.Connection, code: str) -> dict:
    ligne = conn.execute(
        "SELECT d.nom, o.code AS organisme, o.nom AS nom_organisme FROM dossier d"
        " JOIN organisme o ON o.code = d.organisme WHERE d.code = ?",
        (code,),
    ).fetchone()
    return dict(ligne) if ligne else {}


def list_fournisseurs(emp: Emplacements) -> list[str]:
    """Noms de la liste de l'organisme (fournisseurs validés, non archivés)."""
    if emp.organisme is None:
        return []
    org = db.connect(emp.organisme, creer=False)
    try:
        return [
            ligne[0]
            for ligne in org.execute(
                "SELECT nom FROM fournisseur WHERE archive = 0 AND statut = 'Valide' ORDER BY nom"
            ).fetchall()
        ]
    finally:
        org.close()


def list_candidats(
    conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, code: str
) -> list[dict]:
    """Composants achetés et actifs de chaque projet en ligne, avec leur reste à commander.

    L'écran en tire la liste à cocher (fournisseur de la commune, reste > 0) et le choix
    à la main (tout composant actif du projet).
    """
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)
    noms = noms_des_projets(conn, list(emp.projets))
    resultat = []
    for projet, base in sorted(emp.projets.items()):
        lecture = db.connect(base, creer=False)
        try:
            composants = db.fetch_all(
                lecture,
                "SELECT id, designation, fournisseur_nom, reste_a_commander,"
                " reste_a_commander_lots, qte_par_lot, pu_ht, prix_lot_ht, lien_produit"
                " FROM v_composant WHERE mode_appro = 'Achat' ORDER BY id",
            )
        finally:
            lecture.close()
        resultat.append({"projet": projet, "nom": noms[projet], "composants": composants})
    return resultat


# --- En-tête ------------------------------------------------------------------------------------


def _prochain_numero(ref: sqlite3.Connection, emp: Emplacements) -> str:
    numeros = [0, *communes_sync.numeros_des_projets(list(emp.projets.values()))]
    for (numero,) in ref.execute("SELECT numero FROM commune").fetchall():
        correspondance = communes_sync.MOTIF_NUMERO.match(numero)
        if correspondance:
            numeros.append(int(correspondance.group(1)))
    return f"CC-{max(numeros) + 1:03d}"


def _check_fournisseur(emp: Emplacements, nom: str) -> None:
    if emp.organisme is not None and nom not in list_fournisseurs(emp):
        raise ErreurMetier(f"« {nom} » n'est pas un fournisseur validé de la liste de l'organisme.")


def _check_statut(valeurs: dict[str, Any]) -> None:
    if valeurs.get("statut") in STATUTS_DEDUITS:
        raise ErreurMetier(
            "Livré et Livré partiel se déduisent des réceptions : ils ne se posent pas à la main."
        )


def create_commune(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    code: str,
    valeurs: dict[str, Any],
) -> dict:
    """Crée une commune, avec ses lignes si `lignes` en donne ; un projet la rejoint avec sa
    première ligne. Une ligne fausse refuse tout, avant la moindre écriture."""
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)
    _check_fournisseur(emp, valeurs["fournisseur_nom"])
    _check_statut(valeurs)
    lignes = valeurs.pop("lignes", [])
    _check_lignes(emp, lignes)
    _check_fournisseur_des_projets(emp, valeurs["fournisseur_nom"], {x["projet"] for x in lignes})
    valeurs = {**valeurs, **commandes.type_au_statut(valeurs)}
    if valeurs.get("statut") in commandes.STATUTS_ENGAGES and not valeurs.get("date_commande"):
        valeurs["date_commande"] = date.today().isoformat()
    ref = _ouvrir_ref(emp, compte)
    try:
        if valeurs.get("taux_tva") is None:
            valeurs["taux_tva"] = parametres.get_taux_tva_defaut(ref)
        with db.transaction(ref):
            numero = _prochain_numero(ref, emp)
            db.insert_row(ref, "commune", {"numero": numero, **valeurs})
            journal.write_journal(ref, "commune", numero, "creation", None, "créée")
    finally:
        ref.close()
    journal_log.info("Commune %s créée dans le dossier %s par %s", numero, code, compte.nom)
    if lignes:
        return add_lignes(conn, registre, compte, code, numero, lignes)
    return _lecture(conn, emp, numero, True)


def patch_commune(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    code: str,
    numero: str,
    modifs: dict[str, Any],
) -> dict:
    """Modifie l'en-tête (ou archive : `archive` = 1), puis accorde les copies."""
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)
    _check_statut(modifs)
    if "fournisseur_nom" in modifs:
        _check_fournisseur(emp, modifs["fournisseur_nom"])
    ref = _ouvrir_ref(emp, compte)
    try:
        avant = _get(ref, numero)
        apres = {**avant, **modifs}
        modifs = {
            **modifs,
            **commandes.type_au_statut(apres),
            **commandes.date_devis_au_statut(avant, apres),
        }
        apres = {**apres, **modifs}
        engagee = communes_sync.est_engagee(apres["type"], apres["statut"])
        participants = set(communes_sync.lire_participants(ref, numero))
        manquants = sorted(participants - set(emp.projets))
        renonce = not engagee or modifs.get("archive")
        if renonce and manquants and communes_sync.est_engagee(avant["type"], avant["statut"]):
            raise ErreurMetier(
                f"Projets hors ligne : {', '.join(manquants)}. Impossible de savoir s'ils ont déjà"
                " reçu des pièces : réessayer à leur retour.",
                503,
            )
        if apres["fournisseur_nom"] != avant["fournisseur_nom"]:
            _check_fournisseur_des_projets(
                emp, apres["fournisseur_nom"], participants & set(emp.projets)
            )
        if renonce and _a_recu(ref, emp, numero):
            raise ErreurMetier(
                f"{numero} a déjà reçu des pièces : elle reste une commande passée, ni refusée,"
                " ni ramenée au devis, ni archivée. Pour renoncer au reste, ramener la quantité"
                " commandée des lignes au reçu."
            )
        if engagee and not apres.get("date_commande"):
            modifs = {**modifs, "date_commande": date.today().isoformat()}
        # Un montant réel saisi à la main est un total, réparti au prorata.
        if "montant_commande_ht" in modifs and "mode_reel" not in modifs:
            modifs = {**modifs, "mode_reel": "total"}
        communes_sync.augmenter_version(ref, numero)
        with db.transaction(ref):
            journal.update_with_journal(ref, "commune", numero, modifs, CHAMPS_EN_TETE)
    finally:
        ref.close()
    rapport = communes_sync.synchroniser(emp, numero, compte.nom)
    return {**_lecture(conn, emp, numero, True), "synchronisation": rapport}


def _a_recu(ref: sqlite3.Connection, emp: Emplacements, numero: str) -> bool:
    """Une copie de la commune a reçu des pièces (les projets hors ligne ne sont pas lus)."""
    participants = communes_sync.lire_participants(ref, numero)
    return any(
        ligne["qte_recue"] > 0
        for p, n in participants.items()
        if p in emp.projets
        for ligne in communes_sync.lignes_du_projet(emp.projets[p], n)
    )


def dater_devis(
    conn: sqlite3.Connection, registre: Registre, compte: Utilisateur, cible: tuple[str, str]
) -> None:
    """Un devis joint à une commune sans date de réception du devis : celle du jour."""
    code, numero = cible
    emp = emplacements(conn, registre, _dossier(conn, compte, code, ecriture=True))
    ref = db.connect(emp.reference, creer=False)
    try:
        date_devis = _get(ref, numero)["date_reception_devis"]
    finally:
        ref.close()
    if not date_devis:
        patch_commune(
            conn, registre, compte, code, numero, {"date_reception_devis": date.today().isoformat()}
        )


# --- Lignes -------------------------------------------------------------------------------------


def _check_projet(emp: Emplacements, projet: str) -> None:
    if projet in emp.hors_ligne:
        raise ErreurMetier(f"Le projet « {projet} » est hors ligne : réessayer plus tard.", 503)
    if projet not in emp.projets:
        raise ErreurMetier(f"Le projet « {projet} » n'est pas dans ce dossier.")


def _check_fournisseur_des_projets(emp: Emplacements, nom: str, projets: set[str]) -> None:
    """Chaque projet écrit peut porter le fournisseur de la commune."""
    for projet in sorted(projets):
        communes_sync.verifier_fournisseur(emp.projets[projet], projet, nom, emp.organisme)


def _check_lignes(emp: Emplacements, lignes: list[dict]) -> None:
    """Projets en ligne et composants actifs : à vérifier avant d'écrire dans plusieurs bases."""
    par_projet: dict[str, set[str]] = {}
    for ligne in lignes:
        _check_projet(emp, ligne["projet"])
        par_projet.setdefault(ligne["projet"], set()).add(ligne["composant_id"])
    for projet, identifiants in par_projet.items():
        base = db.connect(emp.projets[projet], creer=False)
        try:
            actifs = {i for (i,) in base.execute("SELECT id FROM composant WHERE archive = 0")}
        finally:
            base.close()
        absents = sorted(identifiants - actifs)
        if absents:
            raise Introuvable(f"Composant « {absents[0]} » introuvable ou archivé.")


def _numero_local(
    ref: sqlite3.Connection, emp: Emplacements, commune: dict, projet: str, auteur: str
) -> str:
    """Numéro de la copie du projet : créée dans le projet d'abord, inscrite ensuite."""
    participants = communes_sync.lire_participants(ref, commune["numero"])
    if projet in participants:
        return participants[projet]
    numero_local = communes_sync.creer_copie(emp.projets[projet], auteur, commune, emp.organisme)
    with db.transaction(ref):
        db.insert_row(
            ref,
            "commune_projet",
            {"numero": commune["numero"], "projet": projet, "numero_local": numero_local},
        )
    return numero_local


def _inserer_lignes(
    base: Any,
    auteur: str,
    commune: dict,
    numero_local: str,
    lignes: list[dict],
    organisme: Any = None,
) -> None:
    conn = db.connect(base, auteur, creer=False)
    try:
        engagee = communes_sync.est_engagee(commune["type"], commune["statut"])
        with communes_sync.ouverte(conn):
            communes_sync.assurer_copie(conn, commune, numero_local, organisme)
            for ligne in lignes:
                composant = db.fetch_one(
                    conn,
                    "SELECT qte_par_lot FROM composant WHERE id = ? AND archive = 0",
                    (ligne["composant_id"],),
                )
                if not composant:
                    raise Introuvable(
                        f"Composant « {ligne['composant_id']} » introuvable ou archivé."
                    )
                valeurs = {k: v for k, v in ligne.items() if k != "projet"}
                # La ligne compte des lots : la taille du lot y est figée à sa création.
                valeurs["qte_par_lot"] = composant["qte_par_lot"]
                valeurs["statut_ligne"] = "Commandee" if engagee else "A commander"
                identifiant = db.insert_row(
                    conn, "ligne_commande", {"commande_numero": numero_local, **valeurs}
                )
                journal.write_journal(
                    conn,
                    "commande",
                    numero_local,
                    f"ligne {identifiant}",
                    None,
                    ligne["composant_id"],
                )
    finally:
        conn.close()


def add_lignes(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    code: str,
    numero: str,
    lignes: list[dict],
) -> dict:
    """Ajoute des lignes, chacune dans la copie de son projet (créée au besoin)."""
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)
    _check_lignes(emp, lignes)
    par_projet: dict[str, list[dict]] = {}
    for ligne in lignes:
        par_projet.setdefault(ligne["projet"], []).append(ligne)
    ref = _ouvrir_ref(emp, compte)
    try:
        deja = set(communes_sync.lire_participants(ref, numero))
        fournisseur = _get(ref, numero)["fournisseur_nom"]
        _check_fournisseur_des_projets(emp, fournisseur, set(par_projet))
        communes_sync.augmenter_version(ref, numero)
        commune = _get(ref, numero)
        locaux = {p: _numero_local(ref, emp, commune, p, compte.nom) for p in par_projet}
        participants = communes_sync.lire_participants(ref, numero)
    finally:
        ref.close()
    for projet, lignes_projet in par_projet.items():
        _inserer_lignes(
            emp.projets[projet], compte.nom, commune, locaux[projet], lignes_projet, emp.organisme
        )
        if projet not in deja:
            communes_documents.recopier(emp, participants, projet, compte.nom)
    rapport = communes_sync.synchroniser(emp, numero, compte.nom)
    return {**_lecture(conn, emp, numero, True), "synchronisation": rapport}


def _ecrire_ligne(
    emp: Emplacements, compte: Utilisateur, numero: str, projet: str, action: Any
) -> None:
    """Version d'abord, puis l'écriture dans la copie du projet (règle de la version)."""
    _check_projet(emp, projet)
    ref = _ouvrir_ref(emp, compte)
    try:
        _get(ref, numero)
        numero_local = communes_sync.lire_participants(ref, numero).get(projet)
        if numero_local is None:
            raise Introuvable(f"Le projet « {projet} » n'a pas de ligne dans {numero}.")
        communes_sync.augmenter_version(ref, numero)
    finally:
        ref.close()
    base = db.connect(emp.projets[projet], compte.nom, creer=False)
    try:
        with communes_sync.ouverte(base):
            action(base, numero_local)
    finally:
        base.close()


def _get_ligne(conn: sqlite3.Connection, numero_local: str, identifiant: int) -> dict:
    ligne = db.fetch_one(
        conn,
        "SELECT * FROM ligne_commande WHERE id = ? AND commande_numero = ?",
        (identifiant, numero_local),
    )
    if ligne is None:
        raise Introuvable(f"Ligne {identifiant} introuvable.")
    return ligne


def patch_ligne(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    cible: tuple[str, str, str, int],
    modifs: dict[str, Any],
) -> dict:
    """Modifie une ligne (quantité, prix, commentaire, annulation) ; cible : dossier, commune,
    projet, identifiant."""
    code, numero, projet, identifiant = cible
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)

    def modifier(base: sqlite3.Connection, numero_local: str) -> None:
        ligne = _get_ligne(base, numero_local, identifiant)
        commandes.check_modif_ligne(ligne, modifs)
        valeurs = dict(modifs)
        if ligne["qte_recue"] > 0 and "qte_commandee" in valeurs:
            complete = ligne["qte_recue"] >= valeurs["qte_commandee"]
            valeurs["statut_ligne"] = "Recue" if complete else "Recue partiel"
        journal.update_with_journal(base, "ligne_commande", identifiant, valeurs, CHAMPS_LIGNE)

    _ecrire_ligne(emp, compte, numero, projet, modifier)
    rapport = communes_sync.synchroniser(emp, numero, compte.nom)
    return {**_lecture(conn, emp, numero, True), "synchronisation": rapport}


def delete_ligne(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    cible: tuple[str, str, str, int],
) -> dict:
    """Supprime une ligne sans réception ; refusé une fois des pièces reçues."""
    code, numero, projet, identifiant = cible
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)

    def supprimer(base: sqlite3.Connection, numero_local: str) -> None:
        ligne = _get_ligne(base, numero_local, identifiant)
        if ligne["qte_recue"] > 0:
            raise Conflit(
                "Des pièces ont déjà été reçues sur cette ligne : elle ne peut pas être "
                "supprimée. Pour renoncer au reste, ramener la quantité commandée au reçu."
            )
        base.execute("DELETE FROM ligne_commande WHERE id = ?", (identifiant,))
        journal.write_journal(
            base, "commande", numero_local, f"ligne {identifiant}", ligne["composant_id"], None
        )

    _ecrire_ligne(emp, compte, numero, projet, supprimer)
    rapport = communes_sync.synchroniser(emp, numero, compte.nom)
    return {**_lecture(conn, emp, numero, True), "synchronisation": rapport}


# --- Demande de devis ------------------------------------------------------------------------


def get_demande_devis(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    cible: tuple[str, str],
    reponse_avant: str | None,
) -> dict:
    """Données du document de demande de devis : la structure, le logo et le nom du projet
    du dossier, la fiche du fournisseur dans la liste de l'organisme, et les articles de tous
    les projets, regroupés."""
    code, numero = cible
    emp = emplacements(conn, registre, _dossier(conn, compte, code, ecriture=True))
    ref = db.connect(emp.reference, creer=False)
    org = db.connect(emp.organisme, creer=False) if emp.organisme else None
    try:
        commune = _get(ref, numero)
        lignes = []
        for projet, numero_local in communes_sync.lire_participants(ref, numero).items():
            if projet in emp.projets:
                lignes += _articles_demande(emp.projets[projet], numero_local)
        demandeur = demande_document.demandeur(ref, compte)
        return demande_document.assembler(
            ref, org, commune, demande_document.regrouper(lignes), demandeur, reponse_avant
        )
    finally:
        ref.close()
        if org is not None:
            org.close()


def _articles_demande(base: Any, numero_local: str) -> list[dict]:
    lecture = db.connect(base, creer=False)
    try:
        return db.fetch_all(
            lecture,
            "SELECT c.ref_fabricant, c.designation, c.fabricant, l.qte_commandee AS qte,"
            " l.qte_par_lot,"
            " c.lien_produit FROM ligne_commande l JOIN composant c ON c.id = l.composant_id"
            " WHERE l.commande_numero = ? AND l.statut_ligne <> 'Annulee' ORDER BY l.id",
            (numero_local,),
        )
    finally:
        lecture.close()


# --- Réception, des deux côtés ------------------------------------------------------------------


def receive_dans_le_projet(
    conn: sqlite3.Connection,
    conn_comptes: sqlite3.Connection,
    registre: Registre,
    projet: str,
    numero: str,
    reception: dict[str, Any],
) -> dict:
    """Réception depuis un projet. Pour la copie d'une commune : version de la commune
    augmentée d'abord, réception dans le projet, puis synchronisation (statut déduit)."""
    commune = commandes.get_commande(conn, numero).get("commune")
    if commune is None:
        return receptions.receive_commande(conn, numero, reception)
    ligne = conn_comptes.execute("SELECT dossier FROM projet WHERE code = ?", (projet,)).fetchone()
    if ligne is None or ligne[0] is None:
        raise ErreurMetier("Ce projet n'est plus dans le dossier de la commande commune.")
    emp = emplacements(conn_comptes, registre, hierarchie.get_dossier(conn_comptes, ligne[0]))
    ref = db.connect(emp.reference, db.auteur(conn), creer=False)
    try:
        _get(ref, commune)
        communes_sync.augmenter_version(ref, commune)
    finally:
        ref.close()
    resultat = receptions.receive_commande(conn, numero, reception)
    rapport = communes_sync.synchroniser(emp, commune, db.auteur(conn))
    return {**resultat, "synchronisation": rapport}


def receive_commune(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    cible: tuple[str, str],
    reception: dict[str, Any],
) -> dict:
    """Réception depuis la commune : chaque projet reçoit ses lignes dans sa base. Les lignes
    et les quantités lues sont toutes vérifiées avant la première écriture."""
    code, numero = cible
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)
    reception = {**reception, "date": reception.get("date") or date.today().isoformat()}
    par_projet: dict[str, list[dict]] = {}
    for ligne in reception["lignes"]:
        _check_projet(emp, ligne["projet"])
        par_projet.setdefault(ligne["projet"], []).append(ligne)
    ref = _ouvrir_ref(emp, compte)
    try:
        _get(ref, numero)
        locaux = communes_sync.lire_participants(ref, numero)
        if set(par_projet) - set(locaux):
            raise ErreurMetier("Une ligne saisie n'appartient à aucun projet de la commande.")
        _verifier_lues(emp, locaux, par_projet)
        communes_sync.augmenter_version(ref, numero)
    finally:
        ref.close()
    avertissements: list[str] = []
    entrees: list[dict] = []
    for projet, lignes in par_projet.items():
        base = db.connect(emp.projets[projet], compte.nom, creer=False)
        try:
            with communes_sync.ouverte(base):
                recue = {**reception, "lignes": lignes}
                messages, ajouts = receptions.receive_lignes(base, locaux[projet], recue)
                avertissements += messages
                entrees += [{**ajout, "projet": projet} for ajout in ajouts]
        finally:
            base.close()
    rapport = communes_sync.synchroniser(emp, numero, compte.nom)
    lecture = _lecture(conn, emp, numero, True)
    return {
        **lecture,
        "avertissements": avertissements,
        "entrees": entrees,
        "synchronisation": rapport,
    }


def _verifier_lues(
    emp: Emplacements, locaux: dict[str, str], par_projet: dict[str, list[dict]]
) -> None:
    for projet, saisies in par_projet.items():
        lignes = {
            ligne["id"]: ligne
            for ligne in communes_sync.lignes_du_projet(emp.projets[projet], locaux[projet])
        }
        for saisie in saisies:
            if saisie["qte"] <= 0:
                continue
            ligne = lignes.get(saisie["id"])
            if ligne is None:
                raise Introuvable(f"Ligne {saisie['id']} introuvable.")
            receptions.check_a_recevoir(ligne, saisie["qte_recue_lue"])


# --- Frais --------------------------------------------------------------------------------------


def ecrire_frais(
    conn: sqlite3.Connection,
    registre: Registre,
    compte: Utilisateur,
    cible: tuple[str, str, int | None],
    valeurs: dict[str, Any] | None,
) -> dict:
    """Ajoute (identifiant None), modifie ou retire (valeurs None) un frais de la commune."""
    code, numero, identifiant = cible
    dossier = _dossier(conn, compte, code, ecriture=True)
    emp = emplacements(conn, registre, dossier)
    ref = _ouvrir_ref(emp, compte)
    try:
        _get(ref, numero)
        if valeurs and valeurs.get("type_frais") is not None:
            listes.check_valeur(ref, "type_frais", valeurs["type_frais"])
        communes_sync.augmenter_version(ref, numero)
        with db.transaction(ref):
            _frais(ref, numero, identifiant, valeurs)
    finally:
        ref.close()
    rapport = communes_sync.synchroniser(emp, numero, compte.nom)
    return {**_lecture(conn, emp, numero, True), "synchronisation": rapport}


def _frais(
    ref: sqlite3.Connection, numero: str, identifiant: int | None, valeurs: dict[str, Any] | None
) -> None:
    if identifiant is None:
        cree = db.insert_row(ref, "frais_commune", {"numero": numero, **(valeurs or {})})
        journal.write_journal(
            ref,
            "frais_commune",
            f"{numero}:{cree}",
            "montant_ht",
            None,
            (valeurs or {})["montant_ht"],
        )
        return
    frais = db.fetch_one(
        ref, "SELECT * FROM frais_commune WHERE id = ? AND numero = ?", (identifiant, numero)
    )
    if frais is None:
        raise Introuvable(f"Frais n° {identifiant} introuvable.")
    cle = f"{numero}:{identifiant}"
    if valeurs is None:
        ref.execute("DELETE FROM frais_commune WHERE id = ?", (identifiant,))
        journal.write_journal(
            ref,
            "frais_commune",
            cle,
            "montant_ht",
            f"{frais['type_frais']} {frais['montant_ht']}",
            None,
        )
        return
    journal.update_with_journal(
        ref, "frais_commune", identifiant, valeurs, CHAMPS_FRAIS, cle_journal=cle
    )


# --- Rattrapage au démarrage --------------------------------------------------------------------


def reprendre(conn: sqlite3.Connection, registre: Registre) -> None:
    """Communes dont une copie est en retard (écriture interrompue) : resynchronisées."""
    for (code,) in conn.execute("SELECT code FROM dossier WHERE archive = 0").fetchall():
        try:
            emp = emplacements(conn, registre, hierarchie.get_dossier(conn, code))
            for numero in communes_sync.en_retard(emp):
                communes_sync.synchroniser(emp, numero)
        except (sqlite3.Error, OSError, ErreurMetier) as erreur:
            journal_log.error("Dossier %s : communes non reprises au démarrage : %s", code, erreur)
