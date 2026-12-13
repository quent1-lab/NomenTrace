// Détail d'une commande (#/achats/NUMERO) : lignes, ajout de ligne, réception.

import { api } from "../api.js";
import { bandeauArchive } from "../archivage.js";
import { sectionDocuments } from "../documents.js";
import { editerCellule } from "../edition.js";
import { aujourdhui, formatDate, formatLots, uniteLots, formatMontant, formatNombre, formatPourcent, libelle, lireNombre } from "../format.js";
import { champChoix, champComposant, ligneChamp, lireComposant, lireFormulaire, suivreModifications } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { lienRoute, naviguer } from "../router.js";
import { aPermission, codeDossier, nomAuteur, voitDossier } from "../session.js";
import { afficherAvertissements, afficherErreur, afficherInformation, el, enregistrerFichier, lienExterne, lienProduit, masquerAvertissements, masquerErreur } from "../ui.js";
import { badgeAReceptionner } from "../badges.js";
import { tableAjoutStock } from "../recap_stock.js";
import { STATUTS_COMMANDE, STATUTS_ENGAGES, STATUTS_LIGNE, valeursListe } from "../valeurs.js";

// « Reçue » et « Reçue partiel » se posent par une réception, jamais à la main.
const STATUTS_LIGNE_CHOISIS = STATUTS_LIGNE.filter((s) => !s.startsWith("Recue"));
import { badgeRetard, badgeStatut, ouvrirFormulaireCommande } from "./achats_commun.js";
import { lienFournisseur } from "./fournisseurs_commun.js";
import { idComposant, lienFiche } from "../fiche_composant.js";

// Une commande commune se gère depuis la page du dossier : sa copie est en lecture seule ici.
function modifiable() {
  return aPermission("achats") && !etat.commande?.commune;
}

function bandeauCommune(c) {
  // Une chaîne vide et non null : replaceChildren afficherait « null » en toutes lettres.
  if (!c.commune) return "";
  const dossier = codeDossier();
  const acheteur = Boolean(etat.communeAcheteur);
  const texte = acheteur
    ? "Commande commune du dossier : elle concerne aussi d'autres projets. Statut, dates et réception de vos lignes se règlent ici ; les lignes, les frais et les documents, sur la page de la commande commune."
    : "Commande commune du dossier, gérée par ses responsables achats. Ici, seule la réception de vos lignes est possible.";
  return el(
    "div",
    { class: "bandeau-avertissement bandeau-avertissement--info bandeau-commune" },
    el("span", {}, texte),
    dossier && voitDossier() ? el("a", { href: `/d/${dossier}/#/communes/${c.commune}` }, ` Ouvrir ${c.commune}`) : null,
    acheteur ? el("button", { type: "button", class: "bouton bouton--petit", onclick: modifierCommune }, "Statut et dates") : null,
  );
}

// Statut et dates de la commune, écrits dans la référence du dossier et recopiés dans chaque
// projet : la modification vaut pour tous les projets de la commande.
const STATUTS_COMMUNE = STATUTS_COMMANDE.filter((s) => !["Livre partiel", "Livre"].includes(s));
const DATES_COMMUNE = [
  ["date_demande", "Demande"],
  ["date_reception_devis", "Réception du devis"],
  ["date_commande", "Commande"],
  ["livraison_annoncee", "Livraison annoncée"],
];

function modifierCommune() {
  const c = etat.communeAcheteur;
  const description = { statut: "choix", ...Object.fromEntries(DATES_COMMUNE.map(([nom]) => [nom, "texte"])) };
  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    el("p", { class: "texte-doux texte-petit" }, `Vaut pour tous les projets de ${c.numero}.`),
    ligneChamp("Statut", champChoix("statut", STATUTS_COMMUNE.map((s) => [s, libelle(s)]), STATUTS_COMMUNE.includes(c.statut) ? c.statut : "Commande"), { aide: "Livré et Livré partiel suivent les réceptions." }),
    DATES_COMMUNE.map(([nom, texte]) => ligneChamp(texte, el("input", { class: "champ", type: "date", name: nom, value: c[nom] ?? "" }))),
    el("div", { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Enregistrer"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const lu = lireFormulaire(formulaire, description, {});
    if (lu.erreur) return afficherErreur(lu.erreur);
    const modifs = Object.fromEntries(Object.entries(lu.valeurs).filter(([k, v]) => v !== c[k]));
    try {
      if (Object.keys(modifs).length) await api.patchCommuneDuDossier(codeDossier(), c.numero, modifs);
      masquerErreur();
      fermerPanneau({ silencieux: true });
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  suivreModifications(formulaire);
  ouvrirPanneau(`${c.numero} : statut et dates`, formulaire);
}

// L'acheteur commun (responsable achats, gestion ou achats et stock de l'organisme) reçoit la
// commune du dossier ; les autres, ou un dossier invisible, rien.
async function lireCommuneAcheteur(commande) {
  if (!commande.commune || !codeDossier() || !voitDossier()) return null;
  try {
    const commune = await api.getCommuneDuDossier(codeDossier(), commande.commune);
    return commune.acheteur ? commune : null;
  } catch (erreur) {
    if (erreur.statut === 403 || erreur.statut === 404) return null;
    throw erreur;
  }
}

const SEUIL_ECART_PCT = 10;
let etat = null;

function ecartPrix(ligne) {
  if (ligne.pu_ht_devis === null || !ligne.pu_ht_estime) return { texte: "—", classe: "" };
  const pct = (100 * (ligne.pu_ht_devis - ligne.pu_ht_estime)) / ligne.pu_ht_estime;
  const classe = Math.abs(pct) > SEUIL_ECART_PCT ? (pct > 0 ? "texte-alerte" : "texte-conforme") : "texte-doux";
  return { texte: `${pct > 0 ? "+" : ""}${formatPourcent(pct, 0)}`, classe };
}

function celluleEditable(ligne, definition, contenu) {
  if (!modifiable()) return el("td", { class: "nombre" }, contenu);
  const td = el("td", { class: "nombre editable" }, contenu);
  td.addEventListener("click", () =>
    editerCellule(td, definition, ligne, {
      enregistrer: (modifs) => api.patchLigne(etat.numero, ligne.id, modifs),
      terminer: (reussi) => reussi && recharger(),
    }),
  );
  return td;
}

function ligneCommande(ligne) {
  const ecart = ecartPrix(ligne);
  const attendent = ligne.ensembles.length
    ? ligne.ensembles.map((e) => el("a", { class: "etiquette", href: lienRoute(`/ensembles/${e.code}`), title: `${e.qte} affecté(s)` }, `${e.code} ×${e.qte}`))
    : el("span", { class: "texte-doux" }, "—");
  const achats = modifiable();
  // Une ligne qui a reçu des pièces suit ses réceptions et ses retours : son statut ne se choisit plus.
  const choix = achats && ligne.qte_recue === 0;
  const statut = el("td", { class: choix ? "editable" : "" }, libelle(ligne.statut_ligne));
  if (choix) {
    statut.addEventListener("click", () =>
      editerCellule(statut, { champ: "statut_ligne", type: "choix", vide: false, options: () => STATUTS_LIGNE_CHOISIS }, ligne, {
        enregistrer: (modifs) => api.patchLigne(etat.numero, ligne.id, modifs),
        terminer: (reussi) => reussi && recharger(),
      }),
    );
  }
  return el(
    "tr",
    {},
    el("td", { class: "code" }, lienFiche(ligne.composant_id, { classe: null, surChangement: recharger })),
    el("td", { class: "tronque tronque--large", title: ligne.designation }, ligne.designation),
    el("td", { class: "colonne-lien" }, lienProduit(ligne.lien_produit)),
    // Le conteneur flex reste dans la cellule : posé sur la cellule, il la sortirait du tableau
    // et décalerait les bordures de la ligne.
    el("td", {}, el("div", { class: "attendent" }, attendent)),
    celluleEditable(ligne, { champ: "qte_commandee", type: "entier" }, formatLots(ligne.qte_commandee, ligne.qte_par_lot)),
    celluleEditable(ligne, { champ: "pu_ht_devis", type: "montant" }, formatMontant(ligne.pu_ht_devis) || el("span", { class: "a-chiffrer" }, "à saisir")),
    el("td", { class: "nombre texte-doux" }, formatMontant(ligne.pu_ht_estime)),
    el("td", { class: `nombre ${ecart.classe}` }, ecart.texte),
    el("td", { class: "nombre" }, formatMontant(ligne.montant_ligne_ht)),
    el("td", { class: `nombre ${ligne.qte_recue > ligne.qte_commandee ? "texte-surveiller" : ""}` }, formatNombre(ligne.qte_recue)),
    statut,
    el("td", { class: "nombre" }, actionLigne(ligne, achats)),
  );
}

function actionLigne(ligne, achats) {
  if (!achats) return null;
  if (ligne.qte_recue > 0) {
    return el("button", { type: "button", class: "bouton-lien", title: "Rendre des pièces reçues ou corriger une réception", onclick: () => retourLigne(ligne) }, "Retour");
  }
  return el("button", { type: "button", class: "bouton-icone", title: "Supprimer la ligne", onclick: () => supprimerLigne(ligne) }, "×");
}

// Retour au fournisseur ou réception saisie par erreur : le reçu baisse et les pièces sortent du
// stock. Pour renoncer à ce qui n'est pas arrivé, ramener plutôt la quantité commandée au reçu.
function retourLigne(ligne) {
  const qte = el("input", { class: "champ champ--nombre", type: "text", inputmode: "numeric", name: "qte", value: String(ligne.qte_recue) });
  const motif = el("input", { class: "champ", type: "text", name: "motif", placeholder: "Pièce défectueuse, erreur de saisie…" });
  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    el("p", { class: "texte-doux texte-petit" }, `${formatLots(ligne.qte_recue, ligne.qte_par_lot)} reçu(s). Les pièces rendues sortent du stock ; la ligne redevient à recevoir.`),
    ligneChamp("Quantité rendue", qte, { aide: uniteLots(ligne.qte_par_lot) || null }),
    ligneChamp("Motif", motif),
    el("div", { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Enregistrer le retour"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const n = lireNombre(qte.value);
    if (!Number.isInteger(n) || n <= 0 || n > ligne.qte_recue) return afficherErreur(`Quantité entre 1 et ${ligne.qte_recue}.`);
    try {
      await api.retourLigne(etat.numero, ligne.id, { qte: n, qte_recue_lue: ligne.qte_recue, motif: motif.value.trim() || null });
      masquerErreur();
      fermerPanneau({ silencieux: true });
      afficherInformation(`Retour enregistré : ${formatLots(n, ligne.qte_par_lot)} sorti(s) du stock.`);
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  suivreModifications(formulaire);
  ouvrirPanneau(`${ligne.composant_id} : retour`, formulaire);
}

async function supprimerLigne(ligne) {
  if (!confirm(`Supprimer la ligne ${ligne.composant_id} de ${etat.numero} ?`)) return;
  try {
    await api.deleteLigne(etat.numero, ligne.id);
    masquerErreur();
    await recharger();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

function formulaireAjout() {
  const composant = champComposant("composant", etat.composants);
  const entree = composant.querySelector("input");
  const qte = el("input", { class: "champ champ--nombre", type: "text", inputmode: "numeric", name: "qte", placeholder: "Qté" });
  const pu = el("input", { class: "champ champ--nombre", type: "text", inputmode: "decimal", name: "pu", placeholder: "PU HT" });
  const aide = el("span", { class: "texte-doux texte-petit" });
  // Choisir un composant pré-remplit la quantité restant à commander et le PU HT estimé.
  entree.addEventListener("change", () => {
    const choisi = lireComposant(entree.value, etat.composants);
    if (!choisi) return;
    // La ligne compte des lots : quantité et prix sont ceux du lot.
    qte.value = String(Math.max(1, choisi.reste_a_commander_lots));
    pu.value = choisi.prix_lot_ht === null ? "" : formatNombre(choisi.prix_lot_ht, 2);
    aide.textContent = `Reste à commander : ${formatLots(choisi.reste_a_commander_lots, choisi.qte_par_lot)}, PU HT estimé : ${formatMontant(choisi.prix_lot_ht) || "non chiffré"}`;
  });
  const formulaire = el("form", { class: "formulaire-ligne formulaire-ajout" }, composant, qte, pu, el("button", { type: "submit", class: "bouton" }, "Ajouter la ligne"), aide);
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const choisi = lireComposant(entree.value, etat.composants);
    if (!choisi) return afficherErreur("Choisir un composant dans la liste (identifiant ou désignation).");
    const quantite = lireNombre(qte.value);
    if (quantite === null || Number.isNaN(quantite) || !Number.isInteger(quantite) || quantite <= 0) {
      return afficherErreur("La quantité commandée doit être un entier supérieur à zéro.");
    }
    const prix = lireNombre(pu.value);
    if (Number.isNaN(prix) || (prix !== null && prix < 0)) return afficherErreur(`PU HT illisible : « ${pu.value} ».`);
    try {
      await api.createLigne(etat.numero, { composant_id: choisi.id, qte_commandee: quantite, pu_ht_devis: prix });
      masquerErreur();
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  return formulaire;
}

// Composants du fournisseur arrivés après la demande de devis : une pastille dans le cadre
// des lignes les signale et déplie une liste à cocher, quantité et PU préremplis. Un composant
// déjà dans un autre devis en cours est montré décoché. Rien une fois la commande livrée.
function ajoutCandidats() {
  const c = etat.commande;
  if (!modifiable() || !etat.candidats.length || ["Livre", "Refuse"].includes(c.statut)) return null;
  const lignes = etat.candidats.map((k) => {
    const coche = el("input", { type: "checkbox", checked: !k.demandes_ouvertes.length, "aria-label": `Ajouter ${k.id}` });
    const qte = el("input", { class: "champ champ--nombre champ--court", type: "text", inputmode: "numeric", value: String(k.reste_a_commander_lots), "aria-label": `Quantité de ${k.id}` });
    const pu = el("input", { class: "champ champ--nombre champ--court", type: "text", inputmode: "decimal", value: k.prix_lot_ht === null ? "" : formatNombre(k.prix_lot_ht, 2), "aria-label": `PU HT de ${k.id}` });
    return {
      k,
      coche,
      qte,
      pu,
      element: el(
        "tr",
        {},
        el("td", {}, coche),
        el("td", { class: "code" }, idComposant(k.id, { lien: k.lien_produit })),
        el("td", {}, k.designation),
        el("td", { class: "nombre" }, formatLots(k.reste_a_commander_lots, k.qte_par_lot)),
        el("td", { class: "nombre" }, qte),
        el("td", { class: "nombre" }, pu),
        el("td", {}, k.demandes_ouvertes.length ? el("span", { class: "puce-fiche puce-fiche--info" }, `déjà dans ${k.demandes_ouvertes.join(", ")}`) : null),
      ),
    };
  });
  const bouton = el("button", { type: "button", class: "bouton" });
  const compter = () => {
    const n = lignes.filter((l) => l.coche.checked).length;
    bouton.textContent = n > 1 ? `Ajouter les ${n} composants` : n === 1 ? "Ajouter le composant" : "Ajouter";
    bouton.disabled = n === 0;
  };
  lignes.forEach((l) => l.coche.addEventListener("change", compter));
  compter();
  bouton.addEventListener("click", async () => {
    const choisies = [];
    for (const l of lignes.filter((x) => x.coche.checked)) {
      const quantite = lireNombre(l.qte.value);
      if (quantite === null || Number.isNaN(quantite) || !Number.isInteger(quantite) || quantite <= 0) {
        return afficherErreur(`${l.k.id} : la quantité doit être un entier supérieur à zéro.`);
      }
      const prix = lireNombre(l.pu.value);
      if (Number.isNaN(prix) || (prix !== null && prix < 0)) return afficherErreur(`${l.k.id} : PU HT illisible, « ${l.pu.value} ».`);
      choisies.push({ composant_id: l.k.id, qte_commandee: quantite, pu_ht_devis: prix });
    }
    bouton.disabled = true;
    try {
      await api.createLignes(etat.numero, choisies);
      masquerErreur();
      etat.candidatsOuverts = false;
      await recharger();
    } catch (erreur) {
      bouton.disabled = false;
      afficherErreur(erreur);
    }
  });
  const engagee = c.type === "Commande" && STATUTS_ENGAGES.includes(c.statut);
  const deroule = el(
    "div",
    { class: "ajout-commande__liste", hidden: !etat.candidatsOuverts },
    el("div", { class: "table-defilante" }, el("table", { class: "table table--dense" },
      el("thead", {}, el("tr", {}, ["", "Composant", "Désignation", "Reste à commander", "Qté", "PU HT", ""].map((t, i) => el("th", { class: [3, 4, 5].includes(i) ? "nombre" : "" }, t)))),
      el("tbody", {}, lignes.map((l) => l.element)),
    )),
    engagee || c.date_transmission_suivi
      ? el("p", { class: "texte-surveiller texte-petit" }, [
          engagee ? "Commande déjà passée : les lignes ajoutées sont à signaler au fournisseur ou au service achats." : "",
          c.date_transmission_suivi ? " Elles iront au fichier de suivi au prochain passage." : "",
        ].join("").trim())
      : null,
    el("div", { class: "actions-formulaire" }, el("span", { class: "texte-doux texte-petit" }, "Cochés d'office, sauf un composant déjà demandé dans un autre devis en cours."), bouton),
  );
  const n = etat.candidats.length;
  const pastille = el("button", {
    type: "button",
    class: "ajout-commande__pastille",
    "aria-expanded": String(etat.candidatsOuverts),
    onclick: () => {
      etat.candidatsOuverts = !etat.candidatsOuverts;
      deroule.hidden = !etat.candidatsOuverts;
      pastille.setAttribute("aria-expanded", String(etat.candidatsOuverts));
    },
  }, el("span", { class: "ajout-commande__point" }), n > 1 ? `${n} composants ${c.fournisseur_nom} restent à commander hors de cette commande` : `1 composant ${c.fournisseur_nom} reste à commander hors de cette commande`);
  return el("div", { class: "ajout-commande" }, pastille, deroule);
}

function tableLignes() {
  const entetes = ["Composant", "Désignation", "", "Attendu par", "Qté", "PU HT devis", "PU estimé", "Écart", "Montant HT", "Reçu", "Statut ligne", ""];
  const numeriques = new Set([4, 5, 6, 7, 8, 9, 11]);
  const c = etat.commande;
  return el(
    "table",
    { class: "table table--dense" },
    el("thead", {}, el("tr", {}, entetes.map((t, i) => el("th", { class: numeriques.has(i) ? "nombre" : "" }, t)))),
    el("tbody", {}, etat.lignes.map(ligneCommande)),
    el(
      "tfoot",
      {},
      el("tr", {}, el("td", { colspan: 8, class: "nombre" }, "Articles HT"), el("td", { class: "nombre" }, formatMontant(c.montant_articles_ht)), el("td", { colspan: 3 })),
      etat.frais.map(ligneFrais),
      el("tr", {}, el("td", { colspan: 8, class: "nombre fort" }, "Total HT"), el("td", { class: "nombre fort" }, formatMontant(c.total_ht)), el("td", { colspan: 3, class: "texte-doux" }, `TTC ${formatMontant(c.total_ttc)}`)),
    ),
  );
}

// --- Document de demande de devis --------------------------------------------------------

function sectionDemande() {
  const avant = el("input", { class: "champ champ--date", type: "date", "aria-label": "Réponse souhaitée avant le" });
  const telecharger = (format) => async () => {
    try {
      enregistrerFichier(await api.telechargerDemandeDevis(etat.numero, format, avant.value || null));
      masquerErreur();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  return el(
    "section",
    { class: "panneau" },
    el("h2", {}, "Demande au fournisseur"),
    el("p", { class: "texte-doux texte-petit" }, "Articles à chiffrer, sans prix ; l'en-tête reprend la structure saisie dans Paramètres › Projet."),
    el(
      "div",
      { class: "formulaire-ligne" },
      el("label", { class: "ligne-compacte" }, "Réponse souhaitée avant le ", avant),
      el("button", { type: "button", class: "bouton", onclick: telecharger("pdf") }, "Télécharger le PDF"),
      el("button", { type: "button", class: "bouton bouton--discret", onclick: telecharger("xlsx") }, "Télécharger l'Excel"),
    ),
  );
}

// --- Frais (livraison, douane, facturation…) ----------------------------------------------

function ligneFrais(frais) {
  const achats = modifiable();
  const montant = el("td", { class: achats ? "nombre editable" : "nombre" }, formatMontant(frais.montant_ht));
  if (achats) {
    montant.addEventListener("click", () =>
      editerCellule(montant, { champ: "montant_ht", type: "montant" }, frais, {
        enregistrer: (modifs) => api.patchFrais(frais.id, modifs),
        terminer: (reussi) => reussi && recharger(),
      }),
    );
  }
  const retirer = async () => {
    if (!confirm(`Retirer le frais « ${frais.type_libelle ?? frais.type_frais} » de ${etat.numero} ?`)) return;
    try {
      await api.deleteFrais(frais.id);
      masquerErreur();
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  const intitule = frais.commentaire ? `${frais.type_libelle ?? frais.type_frais} (${frais.commentaire})` : (frais.type_libelle ?? frais.type_frais);
  return el(
    "tr",
    {},
    el("td", { colspan: 8, class: "nombre" }, intitule),
    montant,
    el("td", { colspan: 2 }),
    el("td", { class: "nombre" }, achats ? el("button", { type: "button", class: "bouton-icone", title: "Retirer le frais", onclick: retirer }, "×") : null),
  );
}

function formulaireFrais() {
  const type = el("select", { class: "champ", "aria-label": "Type de frais" }, valeursListe("type_frais").map(([code, texte]) => el("option", { value: code }, texte)));
  const montant = el("input", { class: "champ champ--nombre", type: "text", inputmode: "decimal", placeholder: "Montant HT", "aria-label": "Montant HT" });
  const commentaire = el("input", { class: "champ", type: "text", placeholder: "Commentaire (facultatif)", "aria-label": "Commentaire" });
  const formulaire = el("form", { class: "formulaire-ligne formulaire-ajout" }, type, montant, commentaire, el("button", { type: "submit", class: "bouton" }, "Ajouter le frais"));
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const valeur = lireNombre(montant.value);
    if (valeur === null || Number.isNaN(valeur) || valeur < 0) return afficherErreur(`Montant illisible : « ${montant.value} ».`);
    try {
      await api.createFrais(etat.numero, { type_frais: type.value, montant_ht: valeur, commentaire: commentaire.value.trim() || null });
      masquerErreur();
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  return formulaire;
}

// --- Réception ---------------------------------------------------------------------------

function modeReception() {
  const aRecevoir = etat.lignes.filter((l) => l.statut_ligne !== "Annulee");
  const champs = new Map();
  const lignes = aRecevoir.map((l) => {
    const reste = Math.max(0, l.qte_commandee - l.qte_recue);
    const unite = uniteLots(l.qte_par_lot);
    const champ = el("input", { class: "champ-cellule champ-cellule--nombre", type: "text", inputmode: "numeric", value: String(reste), "aria-label": unite ? `Reçu pour ${l.composant_id}, en ${unite}` : `Reçu pour ${l.composant_id}` });
    // Dernier emplacement connu du composant, modifiable : où ranger cette livraison.
    const lieu = el("input", { class: "champ-cellule champ-cellule--emplacement", type: "text", value: l.emplacement_connu ?? "", placeholder: "Emplacement", "aria-label": `Emplacement de ${l.composant_id}` });
    champs.set(l.id, { champ, lieu });
    return el(
      "tr",
      {},
      el("td", { class: "code" }, idComposant(l.composant_id, { lien: l.lien_produit })),
      el("td", { class: "tronque tronque--large", title: l.designation }, l.designation),
      el("td", { class: "nombre" }, formatLots(l.qte_commandee, l.qte_par_lot)),
      el("td", { class: "nombre" }, formatLots(l.qte_recue, l.qte_par_lot)),
      el("td", { class: "nombre" }, champ, unite ? el("span", { class: "unite-saisie" }, unite) : null),
      el("td", {}, lieu),
    );
  });
  const date = el("input", { class: "champ champ--date", type: "date", value: aujourdhui() });
  // Emplacement commun : remplit les lignes laissées vides, et vaut pour elles à la validation.
  const emplacement = el("input", { class: "champ", type: "text", placeholder: "ex. Armoire A - bac 3", "aria-label": "Même emplacement pour tous" });
  const remplir = () => {
    const valeur = emplacement.value.trim();
    if (!valeur) return;
    for (const { lieu } of champs.values()) if (!lieu.value.trim()) lieu.value = valeur;
  };
  // Par défaut, la personne connectée ; modifiable si quelqu'un d'autre a reçu le colis.
  const parQui = el("input", { class: "champ", type: "text", value: nomAuteur() });
  const valider = async () => {
    const detail = [];
    for (const [id, { champ, lieu }] of champs) {
      const n = lireNombre(champ.value);
      if (n === null) continue;
      if (Number.isNaN(n) || !Number.isInteger(n) || n < 0) return afficherErreur(`Quantité reçue invalide : « ${champ.value} ».`);
      // La quantité déjà reçue lue ici : une réception passée entre-temps est refusée.
      detail.push({ id, qte: n, qte_recue_lue: etat.lignes.find((l) => l.id === id).qte_recue, emplacement: lieu.value.trim() || null });
    }
    try {
      const resultat = await api.receptionner(etat.numero, { date: date.value || null, emplacement: emplacement.value.trim() || null, par_qui: parQui.value.trim() || null, lignes: detail });
      masquerErreur();
      // La consigne « valider la réception » est remplie : seuls restent les avertissements.
      masquerAvertissements();
      afficherAvertissements(resultat.avertissements);
      etat.reception = false;
      etat.recap = { date: date.value || aujourdhui(), entrees: resultat.entrees.filter((e) => e.pieces > 0) };
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  return el(
    "section",
    { class: "panneau panneau--reception" },
    el("h2", {}, "Réception de la livraison"),
    el("p", { class: "texte-doux" }, "Saisir la quantité reçue dans cette livraison, en lots pour un composant vendu par lot ; elle s'ajoute aux réceptions précédentes. La validation met à jour les lignes, le stock (en pièces) et le statut de la commande. L'emplacement de chaque ligne propose le dernier connu du composant."),
    el("div", { class: "formulaire-ligne" }, el("label", { class: "ligne-compacte" }, "Date ", date), el("label", { class: "ligne-compacte" }, "Reçu par ", parQui)),
    el(
      "div",
      { class: "reception-commun" },
      el("span", {}, "Même emplacement pour tous"),
      emplacement,
      el("button", { type: "button", class: "bouton bouton--discret", onclick: remplir }, "Remplir les lignes vides"),
    ),
    el(
      "div",
      { class: "table-defilante" },
      el(
      "table",
      { class: "table table--dense" },
      el("thead", {}, el("tr", {}, ["Composant", "Désignation", "Commandé", "Déjà reçu", "Reçu cette fois", "Emplacement"].map((t, i) => el("th", { class: i >= 2 && i <= 4 ? "nombre" : "" }, t)))),
      el("tbody", {}, lignes),
      ),
    ),
    el(
      "div",
      { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => { etat.reception = false; rendre(); } }, "Annuler"),
      el("button", { type: "button", class: "bouton", onclick: valider }, "Valider la réception"),
    ),
  );
}

// Ce que la dernière réception a ajouté au stock, et où : reste affiché jusqu'à « Fermer ».
function recapStock() {
  if (!etat.recap) return "";
  const fermer = () => {
    etat.recap = null;
    rendre();
  };
  return tableAjoutStock(etat.recap, { fermer });
}

// Livrée (par son statut ou d'après le suivi du service achats) avec des lignes non reçues.
function bandeauAReceptionner(c, receptionnable) {
  if (!c.a_receptionner || etat.reception) return "";
  const origine = c.statut === "Livre"
    ? "Commande au statut « Livrée »"
    : `Arrivée annoncée par le service achats le ${formatDate(c.date_reception_annoncee)}`;
  return el(
    "div",
    { class: "a-receptionner" },
    el("span", {}, `${origine} : ${c.nb_lignes_a_recevoir} ligne(s) attendent leur entrée en stock.`),
    receptionnable ? el("button", { type: "button", class: "bouton si-achats", onclick: () => { etat.reception = true; rendre(); } }, "Réceptionner le reste") : null,
  );
}

// --- Page -----------------------------------------------------------------------------------

// Date d'une commande transmise au suivi du service achats : confirmée (police bleue dans
// son fichier) ou estimée. Hors suivi, la mention n'aurait pas de sens.
function confirmation(date, confirmee) {
  if (!date || !etat.commande.date_transmission_suivi) return null;
  return el("span", { class: "texte-doux texte-petit" }, confirmee ? " (confirmée)" : " (estimée)");
}

// Ce que le suivi du service achats a appris de la commande (option du projet).
function blocSuivi(c) {
  if (!c.date_transmission_suivi) {
    if (!modifiable() || !etat.lignes.length) return null;
    const transmettre = async () => {
      if (!c.date_reception_devis && !confirm("La date de réception du devis est vide : la colonne « date devis » du fichier restera vide jusqu'à ce qu'elle soit saisie ici (le fichier sera alors complété au passage suivant). Transmettre quand même ?")) return;
      try {
        await api.patchCommande(c.numero, { date_transmission_suivi: aujourdhui() });
        masquerErreur();
        await recharger();
      } catch (erreur) {
        afficherErreur(erreur);
      }
    };
    return el(
      "p",
      { class: "suivi-commande si-suivi" },
      el("span", { class: "texte-doux" }, "Pas encore transmise au suivi du service achats. "),
      el("button", { type: "button", class: "bouton bouton--petit", onclick: transmettre }, "Transmettre au suivi"),
    );
  }
  const elements = [`Transmise au suivi le ${formatDate(c.date_transmission_suivi)}`];
  if (c.montant_commande_ht !== null) elements.push(`montant de la commande ${formatMontant(c.montant_commande_ht)} HT`);
  if (c.date_reception_annoncee) elements.push(`réception annoncée le ${formatDate(c.date_reception_annoncee)}`);
  if (c.commentaire_suivi) elements.push(`« ${c.commentaire_suivi} »`);
  return el("p", { class: "suivi-commande texte-doux" }, `${elements.join(" · ")}.`);
}

function infos() {
  const c = etat.commande;
  const statut = el("select", { class: "filtre", "aria-label": "Statut de la commande", disabled: !modifiable() }, STATUTS_COMMANDE.map((s) => el("option", { value: s, selected: s === c.statut }, libelle(s))));
  statut.addEventListener("change", async () => {
    try {
      await api.patchCommande(c.numero, { statut: statut.value });
      masquerErreur();
      await recharger();
    } catch (erreur) {
      statut.value = c.statut;
      afficherErreur(erreur);
    }
  });
  const lien = c.lien_document ? lienExterne(c.lien_document, "ouvrir") : "—";
  const paires = [
    ["Fournisseur", lienFournisseur(c.fournisseur_nom, etat.fournisseurs.find((f) => f.nom === c.fournisseur_nom)?.statut)],
    ["Statut", statut],
    ["Demandée par", c.demande_par ?? "—"],
    ["Référence externe", c.reference_externe ?? "—"],
    ["Demande", formatDate(c.date_demande) || "—"],
    ["Devis reçu", formatDate(c.date_reception_devis) || "—"],
    ["Commandée le", [formatDate(c.date_commande) || "—", confirmation(c.date_commande, c.date_commande_confirmee)]],
    ["Livraison annoncée", [formatDate(c.livraison_annoncee) || "—", confirmation(c.livraison_annoncee, c.livraison_confirmee), " ", badgeRetard(c)]],
    ["Réception réelle", formatDate(c.date_reception_reelle) || "—"],
    ["TVA", formatPourcent(c.taux_tva * 100, 1)],
    ["Document", lien],
  ];
  return el(
    "section",
    { class: "panneau" },
    el("dl", { class: "infos-commande" }, paires.flatMap(([t, v]) => [el("dt", {}, t), el("dd", {}, v)])),
    c.commentaire ? el("p", { class: "texte-doux" }, c.commentaire) : null,
    blocSuivi(c),
    c.type === "Commande" && !STATUTS_ENGAGES.includes(c.statut)
      ? el("p", { class: "texte-doux texte-petit" }, "Cette commande n'est pas encore engagée : passer son statut à « Commandé » pour qu'elle compte dans le montant engagé et puisse être réceptionnée.")
      : null,
  );
}

function rendre() {
  const c = etat.commande;
  const receptionnable = c.type === "Commande" && STATUTS_ENGAGES.includes(c.statut) && c.nb_lignes_a_recevoir > 0;
  if (!receptionnable) etat.reception = false;
  etat.conteneur.replaceChildren(
    el("p", { class: "fil" }, el("a", { href: "#/achats" }, "← Achats")),
    el(
      "div",
      { class: "titre-page" },
      el("h1", {}, `${c.numero} `, el("span", { class: "etiquette" }, c.type), " ", badgeStatut(c), " ", badgeAReceptionner(c), c.commune ? el("span", { class: "etiquette etiquette--commune" }, `Commune ${c.commune}`) : null),
      el(
        "div",
        { class: "actions" },
        receptionnable && !etat.reception ? el("button", { type: "button", class: "bouton si-achats", onclick: () => { etat.reception = true; rendre(); } }, "Réceptionner") : null,
        c.commune ? null : el("button", { type: "button", class: "bouton bouton--discret si-achats", onclick: () => ouvrirFormulaireCommande({ commande: c, fournisseurs: etat.fournisseurs, surEnregistre: recharger, surLivraison: ouvrirReceptionLivree }) }, "Modifier"),
        // Une commande qui a reçu des pièces reste dans la liste : archivée, son reçu sortirait des calculs.
        c.commune || etat.lignes.some((l) => l.qte_recue > 0) ? null : el("button", { type: "button", class: "bouton bouton--danger si-achats", onclick: archiver }, "Archiver"),
      ),
    ),
    bandeauCommune(c),
    bandeauAReceptionner(c, receptionnable),
    recapStock(),
    infos(),
    etat.lignes.length && !etat.reception && !c.commune ? sectionDemande() : "",
    etat.reception
      ? modeReception()
      : el(
          "section",
          { class: "panneau" },
          el("h2", {}, "Lignes"),
          ajoutCandidats(),
          etat.lignes.length || etat.frais.length ? tableLignes() : el("p", { class: "texte-doux" }, "Aucune ligne pour l'instant."),
          el("p", { class: "texte-doux texte-petit" }, `L'écart entre le PU du devis et le PU estimé est coloré au-delà de ${SEUIL_ECART_PCT} %.`),
          modifiable() ? el("h3", { class: "sous-titre" }, "Ajouter une ligne") : null,
          modifiable() ? formulaireAjout() : null,
          modifiable() ? el("h3", { class: "sous-titre" }, "Ajouter un frais") : null,
          modifiable() ? formulaireFrais() : null,
        ),
    el(
      "div",
      { class: "panneau" },
      sectionDocuments({
        documents: etat.documents,
        typeParDefaut: etat.commande.type === "Devis" ? "Devis" : "Bon de commande",
        aide: "Ils apparaissent aussi dans la fiche de chaque composant de la commande.",
        deposer: (donnees, progression) => api.deposerDocumentsCommande(etat.numero, donnees, progression),
        depot: modifiable(),
        surChangement: recharger,
      }),
    ),
  );
}

async function archiver() {
  if (!confirm(`Archiver la commande ${etat.numero} ?`)) return;
  try {
    await api.archiveCommande(etat.numero);
    masquerErreur();
    naviguer("/achats");
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

// « Livrée » choisi dans le formulaire avec des lignes à recevoir : la réception s'ouvre,
// pré-remplie des quantités restantes ; elle passera la commande à « Livrée ».
async function ouvrirReceptionLivree() {
  etat.reception = true;
  await recharger();
  afficherInformation("Pour passer la commande à « Livrée », valider la réception des lignes restantes : les pièces entrent au stock et le statut suit.");
}

async function recharger() {
  const [commande, lignes, frais, composants, documents, candidats] = await Promise.all([
    api.getCommande(etat.numero),
    api.getLignes(etat.numero),
    api.getFrais(etat.numero),
    api.getComposants({ tri: "id" }),
    api.getDocumentsCommande(etat.numero),
    api.getCandidatsCommande(etat.numero),
  ]);
  const communeAcheteur = await lireCommuneAcheteur(commande);
  Object.assign(etat, { commande, lignes, frais, composants, documents, candidats, communeAcheteur });
  rendre();
}

// Une commande archivée : son en-tête seul, et le bandeau pour la remettre en service.
function afficherCommandeArchivee(conteneur, parametres, c) {
  conteneur.replaceChildren(
    el("p", { class: "fil" }, el("a", { href: "#/achats" }, "← Achats")),
    el("div", { class: "titre-page" }, el("h1", {}, `${c.numero} `, badgeStatut(c))),
    bandeauArchive({
      element: c,
      texte: "Elle n'apparaît plus dans les listes ni dans les montants engagés. Désarchivée, elle revient avec ses lignes et ses documents.",
      classeDroit: "si-achats",
      desarchiver: c.commune ? null : () => api.desarchiveCommande(c.numero),
      apres: () => afficherDetailCommande(conteneur, parametres, c.numero),
    }),
    el("p", {}, "Fournisseur : ", c.fournisseur_nom ?? "non renseigné", c.date_commande ? ` · commandée le ${formatDate(c.date_commande)}` : ""),
  );
}

export async function afficherDetailCommande(conteneur, parametres, numero) {
  // #/achats/NUMERO?reception=1 : arrivée depuis une liste « à réceptionner », réception ouverte.
  const reception = parametres?.get("reception") === "1";
  etat = { conteneur, numero, reception, recap: null, candidatsOuverts: true, fournisseurs: await api.getFournisseurs() };
  try {
    const commande = await api.getCommande(numero);
    if (commande.archive) {
      afficherCommandeArchivee(conteneur, parametres, commande);
      return;
    }
    await recharger();
  } catch (erreur) {
    if (erreur.statut !== 404) throw erreur;
    conteneur.replaceChildren(
      el("p", { class: "fil" }, el("a", { href: "#/achats" }, "← Achats")),
      el("h1", {}, "Commande introuvable"),
      el("p", { class: "texte-doux" }, `La commande « ${numero} » n'existe pas ou a été archivée.`),
    );
  }
}
