// Commandes communes d'un dossier : panneau de la page du dossier (/d/<code>/) et page d'une
// commune (/d/<code>/#/communes/CC-NNN). Ses lignes vivent dans les projets, son en-tête et
// ses frais dans le dossier ; le serveur calcule la part de chaque projet.

import { api, lienFichierCommune } from "../api.js";
import { sectionDocuments } from "../documents.js";
import { lireLimites } from "../envoi.js";
import { badgeStatut } from "../badges.js";
import { aujourdhui, formatDate, formatLots, formatMontant, formatNombre, formatPourcent, libelle, lireNombre } from "../format.js";
import { champChoix, champNombre, champTexte, champZone, ligneChamp, lireFormulaire, suivreModifications } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { afficherErreur, el, enregistrerFichier, idComposantSaisie, lienExterne, masquerErreur } from "../ui.js";
import { tableAjoutStock } from "../recap_stock.js";
import { reception } from "../reception.js";
import { TYPES_COMMANDE } from "../valeurs.js";
import { ouvrirSuivi } from "../pages/achats_suivi.js";
import { afficherCompte, formulairePanneau, icone, outil } from "./elements.js";
import { champPrix, confirmerCommande, nomsManquants, preparerCommune, STATUTS_CHOISIS } from "./communes_preparation.js";

function adresseCommune(dossier, numero) {
  return `/d/${dossier}/#/communes/${numero}`;
}

function champDate(nom, valeur) {
  return el("input", { class: "champ champ--date", type: "date", name: nom, value: valeur ?? "" });
}

async function agir(action) {
  try {
    await action();
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

// --- Panneau de la page du dossier ---------------------------------------------------------------

function bouton(texte, onclick, principal = false) {
  return el("button", { type: "button", class: principal ? "bouton" : "bouton bouton--discret", onclick }, texte);
}

function suivi(code, retour, titre) {
  return bouton(titre, () => ouvrirSuivi(retour, {
    analyser: (d, p) => api.analyserSuiviCommunes(code, d, p),
    appliquer: (d) => api.appliquerSuiviCommunes(code, d),
  }));
}

function quantites(recu, commande) {
  return recu == null || commande == null ? "—" : `${formatNombre(recu)} / ${formatNombre(commande)}`;
}

function ligneListe(code, c, achat) {
  const manquants = achat?.manquants ?? c.manquants ?? [];
  const equipes = achat?.projets.map((p) => p.nom) ?? c.projets;
  const recu = achat?.qte_recue ?? c.qte_recue;
  const commande = achat?.qte_commandee ?? c.qte_commandee;
  const retard = achat?.en_retard;
  const date = formatDate(c.livraison_annoncee);
  return el("a", { class: "ligne-commune ligne-achat", href: adresseCommune(code, c.numero) },
    el("div", { class: "commun-texte" },
      el("strong", {}, c.fournisseur_nom || "Sans fournisseur"), " ", el("code", {}, c.numero),
      el("small", {}, equipes.join(" + ") || "Aucune équipe"),
      manquants.length ? el("small", { class: "texte-surveiller" }, `Hors ligne · ${manquants.join(", ")}`) : null,
      badgeStatut({ statut: c.statut_affiche })),
    el("div", { class: "achat-montant" },
      c.montant_commande_ht == null ? null : el("strong", {}, `${formatMontant(c.montant_commande_ht)} réel HT`),
      manquants.length || c.estime_ht == null ? null
        : el(c.montant_commande_ht == null ? "strong" : "small", {}, formatMontant(c.estime_ht), " estimés HT"),
      el("small", {}, manquants.length ? "Incomplet" : recu == null || commande == null ? "Quantités inconnues" : `Reçu ${quantites(recu, commande)}`),
      el("small", { class: retard ? "texte-alerte" : "" }, date ? (retard ? "Retard · " : "Prévue le ") + date : "Sans date")),
    icone("droite"));
}

export function panneauCommunes(code) {
  const section = el("section", { class: "liste-communes" }, el("h2", {}, "Commandes communes"), el("p", { class: "texte-doux" }, "Chargement…"));
  // Le registre porte les quantités. Une panne de sa lecture ne bloque pas la liste.
  Promise.all([api.getCommunes(code), api.getRegistreAchats(code).catch(() => null)])
    .then(([{ acheteur, suivi_actif: suiviActif, communes }, registre]) => {
      const achats = new Map(registre?.commandes.filter((a) => a.commune).map((a) => [a.numero, a]));
      const vues = ["Toutes", "Devis", "En livraison", "Terminées"];
      const filtre = champChoix("vue", vues, "Toutes");
      filtre.setAttribute("aria-label", "Filtrer les commandes communes");
      filtre.addEventListener("change", () => filtrer(filtre.value));
      const liste = el("div");
      function filtrer(vue) {
        const selection = communes.filter(({ statut_affiche: statut }) => {
          if (vue === "Toutes") return true;
          if (["Livre", "Refuse"].includes(statut)) return vue === "Terminées";
          if (["Commande", "Livre partiel"].includes(statut)) return vue === "En livraison";
          return vue === "Devis";
        });
        liste.replaceChildren(...(selection.length
          ? selection.map((c) => ligneListe(code, c, achats.get(c.numero)))
          : [el("p", { class: "texte-doux" }, communes.length ? "Aucune commande pour ce filtre." : "Aucune commande commune.")]));
      }
      filtrer("Toutes");
      const creer = () => preparerCommune(code, null, (c) => window.location.assign(adresseCommune(code, c.numero))).catch(afficherErreur);
      const ajouter = outil("plus", "Nouvelle commande commune", creer);
      ajouter.classList.remove("bouton--discret");
      section.replaceChildren(
        el("div", { class: "titre-commun" }, el("h2", {}, "Commandes communes"),
          acheteur ? ajouter : el("span", { class: "etiquette" }, "Lecture seule")),
        el("div", { class: "cadre-commun" },
          communes.length || (acheteur && suiviActif) ? el("div", { class: "actions" },
            communes.length ? filtre : null,
            acheteur && suiviActif ? suivi(code, () => window.location.reload(), "Suivi du service achats") : null) : null,
          liste),
        el("p", { class: "texte-doux texte-petit" }, registre
          ? "Chaque équipe compte sa part dans son engagé."
          : "Registre indisponible. Les quantités peuvent manquer."));
    })
    .catch((erreur) => {
      section.replaceChildren(el("h2", {}, "Commandes communes"), el("p", { class: "texte-alerte" }, erreur.message));
    });
  return section;
}

// --- Page d'une commune --------------------------------------------------------------------------

let etat = null;

function modifiable(c) {
  return c.acheteur && !c.archive;
}

function actives(p) {
  return p.lignes.filter((l) => l.statut_ligne !== "Annulee");
}

function enregistrerStatut(c, modifs) {
  if (modifs.statut === "Commande") {
    const lignes = c.projets.flatMap((p) => actives(p)
      .filter((l) => l.statut_ligne === "A commander")
      .map(() => ({ projet: p.projet })));
    if (!confirmerCommande(lignes, c.manquants.length > 0)) return;
    modifs.type = "Commande";
  }
  agir(async () => {
    await api.patchCommune(etat.code, etat.numero, modifs);
    fermerPanneau({ silencieux: true });
    await recharger();
  });
}

function ajouterComposants() {
  preparerCommune(etat.code, etat.commune, (resultat) => {
    etat.commune = resultat;
    rendre();
  }).catch(afficherErreur);
}

function etapes(c) {
  const indice = { "A demander": 0, "Devis demande": 1, "Devis recu": 1, "Devis valide": 2,
    Commande: 3, "Livre partiel": 4, Livre: 5 }[c.statut_affiche];
  if (indice == null) return el("p", { class: "texte-doux" }, "Devis refusé. Aucun engagement.");
  return el("ol", { class: "etapes", "aria-label": "Étapes de la commande" },
    ["Besoins", "Devis", "Validation", "Commande", "Réception"].map((nom, i) => {
      const fait = i < indice || (i === 2 && indice === 2);
      const classe = fait ? "etapes__etape--faite" : i === indice ? "etapes__etape--courante" : "";
      return el("li", { class: `etapes__etape ${classe}`, "aria-current": i === indice ? "step" : null },
        el("span", { class: "etapes__numero" }, fait ? "✓" : i + 1), nom);
    }));
}

function prochaineAction(c) {
  if (!modifiable(c)) return el("span", { class: "etiquette" }, "Lecture seule");
  const lignes = c.projets.flatMap(actives);
  if (["Livre", "Refuse"].includes(c.statut_affiche)) return null;
  if (!lignes.length) return c.manquants.length ? null : bouton("Ajouter des composants", ajouterComposants, true);
  const avancer = (texte, statut, date) => bouton(texte, () => {
    const modifs = { statut };
    if (date && !c[date]) modifs[date] = aujourdhui();
    enregistrerStatut(c, modifs);
  }, true);
  switch (c.statut_affiche) {
    case "A demander": return avancer("Marquer le devis demandé", "Devis demande", "date_demande");
    case "Devis demande": return avancer("Marquer le devis reçu", "Devis recu", "date_reception_devis");
    case "Devis recu": return avancer("Valider le devis", "Devis valide");
    case "Devis valide": return avancer("Passer commande", "Commande");
    case "Commande":
    case "Livre partiel": {
      const n = lignes.filter((l) => l.qte_recue < l.qte_commandee).length;
      if (c.type !== "Commande" || !n) return null;
      const texte = n === 1 ? "Réceptionner la dernière ligne" : `Réceptionner les ${formatNombre(n)} lignes restantes`;
      const lancer = bouton(texte, () => { etat.reception = true; rendre(); }, true);
      lancer.classList.add("reception__lancer");
      return lancer;
    }
  }
  return null;
}

async function recharger() {
  etat.commune = await api.getCommune(etat.code, etat.numero);
  rendre();
}

function modifier() {
  const c = etat.commune;
  const description = {
    type: "choix",
    statut: "choix",
    demande_par: "texte",
    reference_externe: "texte",
    date_demande: "texte",
    date_reception_devis: "texte",
    date_commande: "texte",
    livraison_annoncee: "texte",
    taux_tva: "taux",
    date_transmission_suivi: "texte",
    montant_commande_ht: "montant",
    date_reception_annoncee: "texte",
    commentaire_suivi: "texte",
    lien_document: "texte",
    commentaire: "texte",
  };
  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    el("fieldset", {}, el("legend", {}, "Commande"),
      ligneChamp("Type", champChoix("type", TYPES_COMMANDE, c.type)),
      ligneChamp("Statut", champChoix("statut", STATUTS_CHOISIS, STATUTS_CHOISIS.includes(c.statut) ? c.statut : "Commande"), { aide: "Livré et Livré partiel suivent les réceptions." }),
      ligneChamp("Demandée par", champTexte("demande_par", c.demande_par)),
      ligneChamp("Référence externe", champTexte("reference_externe", c.reference_externe)),
    ),
    el("fieldset", {}, el("legend", {}, "Dates"),
      ligneChamp("Demande", champDate("date_demande", c.date_demande)),
      ligneChamp("Réception du devis", champDate("date_reception_devis", c.date_reception_devis)),
      ligneChamp("Commande", champDate("date_commande", c.date_commande), { aide: "Renseignée automatiquement au passage en Commande si vide." }),
      ligneChamp("Livraison annoncée", champDate("livraison_annoncee", c.livraison_annoncee)),
    ),
    ligneChamp("Taux de TVA (%)", champNombre("taux_tva", c.taux_tva * 100, 1)),
    ligneChamp("Montant réel HT", champNombre("montant_commande_ht", c.montant_commande_ht ?? null, 2), { aide: "Un montant saisi ici remplace le réel du suivi. Il inclut les frais et se répartit au prorata des estimés." }),
    el("fieldset", { hidden: !c.suivi_actif }, el("legend", {}, "Suivi du service achats"),
      ligneChamp("Transmise au suivi le", champDate("date_transmission_suivi", c.date_transmission_suivi)),
      ligneChamp("Réception annoncée", champDate("date_reception_annoncee", c.date_reception_annoncee)),
      ligneChamp("Commentaire", champTexte("commentaire_suivi", c.commentaire_suivi)),
    ),
    ligneChamp("Lien du document", champTexte("lien_document", c.lien_document, { type: "url" })),
    ligneChamp("Commentaire", champZone("commentaire", c.commentaire)),
    el("div", { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Enregistrer"),
    ),
  );
  const valeursInitiales = Object.fromEntries([...formulaire.elements].map((champ) => [champ.name, champ.value]));
  formulaire.addEventListener("submit", (e) => {
    e.preventDefault();
    const lu = lireFormulaire(formulaire, description, { taux_tva: "Taux de TVA", montant_commande_ht: "Montant réel" });
    if (lu.erreur) return afficherErreur(lu.erreur);
    const modifs = Object.fromEntries(Object.entries(lu.valeurs).filter(([k, v]) => v !== c[k]));
    // Un montant affiché à deux décimales ne doit pas écraser le réel du suivi
    // lors d'un simple changement de date, ni changer son mode de répartition.
    for (const nom of ["montant_commande_ht", "taux_tva", "statut"]) {
      const champ = formulaire.elements.namedItem(nom);
      if (champ.value === valeursInitiales[nom]) delete modifs[nom];
    }
    enregistrerStatut(c, modifs);
  });
  suivreModifications(formulaire);
  ouvrirPanneau(`Modifier ${c.numero}`, formulaire);
}

function archiver() {
  if (!confirm(`Archiver la commande commune ${etat.numero} ? Ses copies dans les projets sont archivées aussi.`)) return;
  agir(async () => {
    await api.archiveCommune(etat.code, etat.numero);
    window.location.assign(`/d/${etat.code}/`);
  });
}

async function changerStatutLigne(projet, ligne, statut) {
  await api.patchLigneCommune(etat.code, etat.numero, projet.projet, ligne.id, { statut_ligne: statut });
  fermerPanneau({ silencieux: true });
  await recharger();
}

// Une ligne déjà reçue, même en partie, ne se retire plus.
function retraitLigne(projet, ligne) {
  if (ligne.qte_recue > 0) return el("p", { class: "texte-doux" }, "Cette ligne a des pièces reçues : elle ne peut plus être annulée ni supprimée.");
  const supprimer = () => {
    if (!confirm(`Supprimer la ligne ${ligne.composant_id} ?`)) return;
    agir(async () => {
      await api.deleteLigneCommune(etat.code, etat.numero, projet.projet, ligne.id);
      fermerPanneau({ silencieux: true });
      await recharger();
    });
  };
  return el("fieldset", {}, el("legend", {}, "Retirer de la commande"),
    el("p", { class: "texte-doux" }, "Annulée, la ligne reste visible et peut être rétablie. Supprimée, elle disparaît."),
    el("div", { class: "actions" },
      bouton("Annuler la ligne", () => agir(() => changerStatutLigne(projet, ligne, "Annulee"))),
      el("button", { type: "button", class: "bouton bouton--danger", onclick: supprimer }, "Supprimer la ligne")));
}

function modifierLigne(projet, ligne) {
  const formulaire = formulairePanneau(
    [
      ["Quantité en lots", champNombre("qte_commandee", ligne.qte_commandee, 0), { requis: true }],
      ["Prix du lot HT", champPrix(ligne.pu_ht_devis)],
      ["Commentaire", champTexte("commentaire", ligne.commentaire)],
    ],
    "Enregistrer",
    async (champs) => {
      const qte = lireNombre(champs.qte_commandee.value);
      const pu = lireNombre(champs.pu_ht_devis.value);
      if (!Number.isInteger(qte) || qte <= 0) throw new Error("La quantité doit être un entier positif.");
      if (qte < ligne.qte_recue) throw new Error("La quantité ne peut pas être inférieure au reçu.");
      if (pu != null && (!Number.isFinite(pu) || pu < 0)) throw new Error("Prix du lot invalide.");
      await api.patchLigneCommune(etat.code, etat.numero, projet.projet, ligne.id, { qte_commandee: qte, pu_ht_devis: pu, commentaire: champs.commentaire.value.trim() || null });
      fermerPanneau({ silencieux: true });
      await recharger();
    },
  );
  formulaire.append(retraitLigne(projet, ligne));
  suivreModifications(formulaire);
  ouvrirPanneau(`${ligne.composant_id} · ${projet.nom}`, formulaire);
}

function actionLigne(projet, ligne) {
  if (!modifiable(etat.commune)) return null;
  return ligne.statut_ligne === "Annulee"
    ? bouton("Rétablir", () => agir(() => changerStatutLigne(projet, ligne, "A commander")))
    : bouton("Modifier", () => modifierLigne(projet, ligne));
}

function lignesProjet(p) {
  const lignes = actives(p);
  const recu = lignes.reduce((s, l) => s + l.qte_recue, 0);
  const commande = lignes.reduce((s, l) => s + l.qte_commandee, 0);
  const copie = p.numero_local && !p.hors_ligne && etat.acces.has(p.projet)
    ? el("a", { class: "bouton bouton--discret", href: `/p/${encodeURIComponent(p.projet)}/#/achats/${encodeURIComponent(p.numero_local)}` },
        `Ouvrir ${p.numero_local}`) : p.numero_local;
  return el("section", { class: "panneau" },
    el("div", { class: "titre-section" }, el("h3", {}, p.nom), copie,
      p.hors_ligne ? el("span", { class: "etiquette etiquette--attention" }, "Hors ligne")
        : el("span", { class: "etiquette" }, `Reçu · ${quantites(recu, commande)} lots`)),
    commande ? el("progress", { class: "barre barre--fine", max: commande, value: recu, "aria-label": "Lots reçus" }) : null,
    p.lignes.map((l) => el("article", { class: "commune-ligne" },
      el("div", { class: "registre__bilan" }, el("strong", {}, l.designation || "—"),
        el("span", { class: "etiquette" }, libelle(l.statut_ligne))),
      el("div", { class: "registre__bilan" },
        idComposantSaisie(l.composant_id, { lien: l.lien_produit, projet: p.projet }),
        el("span", {}, `Reçu · ${formatNombre(l.qte_recue)} / ${formatLots(l.qte_commandee, l.qte_par_lot)}`)),
      l.pu_ht_devis == null ? el("span", { class: "texte-surveiller" }, "Sans prix")
        : el("span", {}, `${formatMontant(l.pu_ht_devis)} × ${formatNombre(l.qte_commandee)} = ${formatMontant(l.pu_ht_devis * l.qte_commandee)} HT`),
      l.commentaire ? el("div", { class: "texte-doux" }, l.commentaire) : null,
      actionLigne(p, l))));
}

function sectionLignes() {
  const c = etat.commune;
  const ajout = modifiable(c) && (c.projets.some((p) => actives(p).length) || c.manquants.length || ["Livre", "Refuse"].includes(c.statut_affiche));
  return el("section", {},
    el("div", { class: "titre-section" }, el("h2", {}, "Lignes par équipe"),
      ajout ? bouton("Ajouter des composants", ajouterComposants) : null),
    c.projets.length ? el("div", { class: "grille-cartes" }, c.projets.map(lignesProjet))
      : el("p", { class: "texte-doux" }, "Aucune ligne pour l'instant."));
}

function formulaireFrais() {
  const c = etat.commune;
  const actifs = c.types_frais.filter((t) => t.actif);
  const type = champChoix("type_frais", actifs.map((t) => [t.code, t.libelle]), actifs[0]?.code ?? null);
  type.setAttribute("aria-label", "Type de frais");
  const montant = champNombre("montant_ht", null, 2, { placeholder: "€ HT", "aria-label": "Montant HT" });
  const commentaire = champTexte("commentaire", "", { placeholder: "Commentaire", "aria-label": "Commentaire" });
  const ajouter = () =>
    agir(async () => {
      const valeur = lireNombre(montant.value);
      if (valeur === null || Number.isNaN(valeur) || valeur < 0) throw new Error("Montant du frais illisible.");
      await api.createFraisCommune(etat.code, etat.numero, { type_frais: type.value, montant_ht: valeur, commentaire: commentaire.value.trim() || null });
      await recharger();
    });
  return el("div", { class: "formulaire-ligne formulaire-ligne--repli" }, type, montant, commentaire, el("button", { type: "button", class: "bouton bouton--discret", onclick: ajouter }, "Ajouter un frais"));
}

function cout() {
  const c = etat.commune;
  const libelles = Object.fromEntries(c.types_frais.map((t) => [t.code, t.libelle]));
  const n = c.manquants.length ? 0 : c.nb_presents;
  const retirer = (f) => agir(async () => {
    await api.deleteFraisCommune(etat.code, etat.numero, f.id);
    await recharger();
  });
  const frais = c.frais.reduce((s, f) => s + f.montant_ht, 0);
  const montant = (titre, valeur) => el("div", { class: "registre__part" }, titre, el("strong", {}, formatMontant(valeur) || "—"));
  return el("section", { class: "panneau" },
    el("h2", {}, "Coût de la commune"),
    montant("Estimé HT, frais inclus", c.manquants.length ? null : c.estime_ht),
    montant("Frais HT", frais),
    c.frais.map((f) => el("div", { class: "registre__part" },
      el("span", {}, libelles[f.type_frais] ?? f.type_frais, f.commentaire ? ` · ${f.commentaire}` : ""),
      el("span", {}, formatMontant(f.montant_ht), n ? ` · ${formatMontant(f.montant_ht / n)} par équipe (${n})` : ""),
      modifiable(c) ? bouton("Retirer", () => retirer(f)) : null)),
    modifiable(c) ? formulaireFrais() : null,
    montant("Réel HT", c.montant_commande_ht),
    el("p", { class: "texte-doux texte-petit" }, explicationReel(c)));
}

function infos() {
  const c = etat.commune;
  const paires = [
    ["Demande", formatDate(c.date_demande) || "—"],
    ["Demandée par", c.demande_par || "—"],
    ["Devis reçu le", formatDate(c.date_reception_devis) || "—"],
    ["Commandée le", formatDate(c.date_commande) || "—"],
    ["Livraison annoncée", formatDate(c.livraison_annoncee) || "—"],
    ["Réception réelle", formatDate(c.date_reception_reelle) || "—"],
    ["TVA", formatPourcent(c.taux_tva * 100, 1)],
    ["Référence", c.reference_externe || "—"],
    ["Document", c.lien_document ? lienExterne(c.lien_document, "Ouvrir") : "—"],
  ];
  return el(
    "section",
    { class: "panneau" },
    el("h2", {}, "En-tête et dates"),
    el("dl", { class: "infos-commune" }, paires.flatMap(([t, v]) => [el("dt", {}, t), el("dd", {}, v)])),
    c.commentaire ? el("p", { class: "texte-doux" }, c.commentaire) : null,
  );
}

function explicationReel(c) {
  if (c.montant_commande_ht == null) return "Le montant réel, saisi dans « Modifier l’en-tête » ou lu dans le suivi du service achats, sera réparti entre les projets.";
  if (c.mode_reel === "lignes") return "Réel lu ligne par ligne dans le suivi du service achats : chaque projet a la somme de ses lignes, plus sa part des frais.";
  return "Réel pour toute la commande, réparti au prorata de l'estimé. Frais à parts égales entre les projets présents.";
}

function repartition() {
  const c = etat.commune;
  const presents = c.projets.filter((p) => p.part);
  const sansPrix = c.projets.some((p) => actives(p).some((l) => l.pu_ht_devis == null));
  return el("section", { class: "panneau" },
    el("h2", {}, "Répartition par équipe"),
    c.manquants.length ? el("p", { class: "fiche__note" }, "Répartition suspendue jusqu’au retour des projets hors ligne.")
      : presents.length ? presents.map(({ nom, part }) => el("div", { class: "registre__part" },
          el("strong", {}, nom),
          el("span", { class: "texte-doux" }, `Articles ${formatMontant(part.lignes_ht)} · Frais ${formatMontant(part.frais_ht)}`),
          el("strong", {}, `Estimé ${formatMontant(part.estime_ht)} HT`),
          part.reel_ht == null ? null : el("strong", {}, `Réel ${formatMontant(part.reel_ht)} HT`)))
        : el("p", { class: "texte-doux" }, "Aucune part à répartir."),
    sansPrix ? el("p", { class: "texte-surveiller" }, "Les lignes sans prix comptent pour zéro dans l’estimé et peuvent fausser les parts.") : null);
}

function sectionReception() {
  return reception({
    commande: etat.commune,
    contexte: etat.commune.nom_dossier.nom,
    auteur: etat.auteur,
    groupes: etat.commune.projets,
    dateInitiale: aujourdhui(),
    identifiant: (l, projet) => {
      const id = idComposantSaisie(l.composant_id, { lien: l.lien_produit, projet });
      if (!etat.acces.has(projet)) id.firstChild.replaceWith(el("code", {}, l.composant_id));
      return id;
    },
    annuler: () => { etat.reception = false; rendre(); },
    valider: async (livraison) => {
      // La commune ne transmet aux projets que les lignes reçues.
      const lignes = livraison.lignes.filter((l) => l.qte > 0);
      const resultat = await api.receptionnerCommune(etat.code, etat.numero, { ...livraison, lignes });
      masquerErreur();
      etat.reception = false;
      etat.commune = resultat;
      etat.recap = { date: livraison.date || aujourdhui(), entrees: resultat.entrees.filter((e) => e.pieces > 0) };
      rendre();
      if (resultat.avertissements?.length) afficherErreur(new Error(resultat.avertissements.join(" ")));
    },
  });
}

// Ce que la dernière réception a ajouté au stock de chaque projet : reste jusqu'à « Fermer ».
function recapStock() {
  if (!etat.recap) return "";
  const fermer = () => {
    etat.recap = null;
    rendre();
  };
  const noms = Object.fromEntries(etat.commune.projets.map((p) => [p.projet, p.nom]));
  const recap = tableAjoutStock(etat.recap, { fermer, projets: noms });
  recap.querySelector("button").classList.add("bouton--discret");
  return recap;
}

// Documents : joints à la copie de chaque projet, montrés ici une fois chacun.
function panneauDocuments() {
  const c = etat.commune;
  const premiere = (d) => d.copies[0];
  const documents = sectionDocuments({
      documents: c.documents,
      typeParDefaut: c.type === "Devis" ? "Devis" : "Bon de commande",
      aide: c.projets.length ? "Joints à la commande de chaque projet ; ils apparaissent aussi dans la fiche de chaque composant." : "Ajouter d'abord des lignes : un document se joint aux projets de la commande.",
      depot: c.acheteur && !c.archive && c.projets.length > 0,
      deposer: (donnees, progression) => api.deposerDocumentsCommune(etat.code, etat.numero, donnees, progression),
      surChangement: recharger,
      lien: (d) => lienFichierCommune(etat.code, etat.numero, premiere(d).projet, premiere(d).id),
      retirer: (d) => api.retirerDocumentCommune(etat.code, etat.numero, d.empreinte),
      // Réglages imposés par le dossier : les limites d'un projet valent pour tous.
      limites: () => lireLimites(c.projets.find((p) => !p.hors_ligne)?.projet),
  });
  documents.querySelector('button[type="submit"]')?.classList.add("bouton--discret");
  return el("section", { class: "panneau" }, documents);
}

// Demande de devis au fournisseur : les articles de tous les projets, regroupés.
function demandeDevis() {
  const c = etat.commune;
  if (!c.acheteur || !c.projets.length) return null;
  const avant = el("input", { class: "champ champ--date", type: "date", "aria-label": "Réponse souhaitée avant le" });
  const telecharger = (format) => () =>
    agir(async () => enregistrerFichier(await api.telechargerDemandeDevisCommune(etat.code, etat.numero, format, avant.value || null)));
  return el(
    "section",
    { class: "panneau" },
    el("h2", {}, "Demande au fournisseur"),
    el("p", { class: "texte-doux texte-petit" }, "Les articles de tous les projets, un même article regroupé ; aucun prix."),
    el("div", { class: "formulaire-ligne formulaire-ligne--repli" },
      el("label", { class: "ligne-compacte" }, "Réponse avant le ", avant),
      el("button", { type: "button", class: "bouton bouton--discret", onclick: telecharger("pdf") }, "PDF"),
      el("button", { type: "button", class: "bouton bouton--discret", onclick: telecharger("xlsx") }, "Excel"),
    ),
  );
}

// Option du dossier : sans elle, seule une transmission déjà faite reste lisible.
function blocSuivi() {
  const c = etat.commune;
  if (!c.suivi_actif && !c.date_transmission_suivi) return null;
  const transmettre = () => agir(async () => {
    if (!c.date_reception_devis && !confirm("Sans date de réception du devis, la date du devis restera vide dans le fichier. Transmettre quand même ?")) return;
    await api.patchCommune(etat.code, etat.numero, { date_transmission_suivi: aujourdhui() });
    await recharger();
  });
  return el("section", { class: "panneau" }, el("h2", {}, "Suivi du service achats"),
    el("p", {}, c.date_transmission_suivi ? `Transmise le ${formatDate(c.date_transmission_suivi)}` : "Pas encore transmise."),
    c.date_reception_annoncee ? el("p", {}, `Réception annoncée le ${formatDate(c.date_reception_annoncee)}`) : null,
    c.commentaire_suivi ? el("p", {}, c.commentaire_suivi) : null,
    modifiable(c) && c.suivi_actif ? el("div", { class: "actions" },
      !c.date_transmission_suivi && c.projets.length ? bouton("Transmettre au suivi", transmettre) : null,
      suivi(etat.code, recharger, "Mettre à jour le classeur du dossier")) : null);
}

function rendre() {
  const c = etat.commune;
  document.title = `${c.numero} · Nomentrace`;
  const titre = el("div", { class: "titre-section" },
    el("h1", {}, `${c.numero} · ${c.fournisseur_nom}`),
    el("span", { class: "etiquette" }, c.type), badgeStatut({ statut: c.statut_affiche }),
    c.archive ? el("span", { class: "etiquette" }, "Archivée") : null);
  const absence = c.manquants.length ? el("div", { class: "fiche__note", role: "status" },
    `Projets hors ligne · ${nomsManquants(c).join(", ")}. Les quantités sont incomplètes.`) : null;
  if (c.compte) etat.auteur = c.compte.local ? "" : c.compte.nom;
  if (etat.reception) {
    etat.contenu.replaceChildren(el("div", { class: "commune-fiche" }, sectionReception()));
    return;
  }
  const reel = c.montant_commande_ht != null;
  const montant = reel ? c.montant_commande_ht : c.manquants.length ? null : c.estime_ht;
  const action = prochaineAction(c);
  const recevoir = action?.classList.contains("reception__lancer");
  etat.contenu.replaceChildren(el("div", { class: "commune-fiche commun__principal" },
    el("section", { class: "panneau" }, titre, absence, recevoir ? action : null, etapes(c),
      el("div", { class: "registre__part" },
        el("span", {}, `Livraison prévue · ${formatDate(c.livraison_annoncee) || "—"}`),
        montant == null ? null : el("strong", {}, `${reel ? "Réel" : "Estimé"} HT · ${formatMontant(montant)}`),
        recevoir ? null : action)),
    recapStock(),
    el("div", { class: "commun__colonnes" },
      el("div", { class: "commun__principal" }, repartition(), sectionLignes()),
      el("aside", { class: "commun__cote" }, cout(), demandeDevis(), panneauDocuments(), blocSuivi(), infos(),
        modifiable(c) ? el("div", { class: "actions" },
          bouton("Modifier l’en-tête", modifier),
          el("button", { type: "button", class: "bouton bouton--danger", onclick: archiver }, "Archiver")) : null))));
}

export async function afficherCommune(code, numero, { contenu, fil }) {
  fermerPanneau({ silencieux: true });
  const adresse = window.location.hash;
  const [commune, dossier] = await Promise.all([api.getCommune(code, numero), api.getDossier(code)]);
  if (adresse !== window.location.hash) return;
  const acces = new Set(dossier.projets.filter((p) => p.acces && !p.hors_ligne).map((p) => p.code));
  etat = { code, numero, contenu, commune, acces, reception: false, recap: null };
  afficherCompte(commune.compte, { retour: { href: "#/", titre: `Retour à ${commune.nom_dossier.nom}` } });
  fil.replaceChildren();
  rendre();
}
