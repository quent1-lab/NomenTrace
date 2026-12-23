// Éléments partagés des pages communes : achats, cartes, compte et réglages.

import { api } from "../api.js";
import { formatMontant, formatNombre, formatPourcent } from "../format.js";
import { ligneChamp, suivreModifications } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { afficherErreur, el, masquerErreur } from "../ui.js";

const ACCES = { lecteur: "Lecteur", contributeur: "Contributeur", administrateur: "Administrateur" };

export const PROFILS = [
  ["gestion", "Gestion complète"],
  ["lecture", "Lecture de tous les projets"],
  ["achats_stock", "Achats et stock"],
];

export function recherche(texte) {
  return texte.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
}

export function nomProjet(carte) {
  return [carte.nom_projet, carte.nom_equipe].filter(Boolean).join(" · ") || carte.code;
}

export function libelleAcces(acces) {
  return acces ? ACCES[acces] : "Résumé seul";
}

const TRACES = {
  cube: "M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5",
  ecole: "M2 9l10-6 10 6H2z M5 12v6m5-6v6m4-6v6m5-6v6M2 21h20",
  dossier: "M3 19V5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z M3 10h18",
  achats: "M8 5H5v16h14V5h-3 M9 3h6v4H9z M9 12h6m-6 4h6",
  droite: "m9 5 7 7-7 7", retour: "M20 12H4m7-7-7 7 7 7", plus: "M12 5v14M5 12h14",
  menu: "M5 12h.2m6.8 0h.2m6.8 0h.2", fermer: "m6 6 12 12M6 18 18 6",
  recherche: "M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0m-2 6 5 5",
  boite: "M3 9l4-5h10l4 5v10H3z M3 10h5l1 3h6l1-3h5",
  filtre: "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zm6 10h4v4h-4z",
  horloge: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2",
  maison: "M2 11 12 3l10 8M5 9v12h5v-6h4v6h5V9", ranger: "M4 20V5h6l2 3h8v12z M8 14h8m-3-3 3 3-3 3",
  reduire: "m6 9 6-5 6 5M6 15l6 5 6-5", ouvrir: "m6 5 6 5 6-5M6 19l6-5 6 5",
  equipe: "M12 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M2 20v-1a6 5 0 0 1 12 0v1M16 5a4 4 0 0 1 0 7m1 3a5 5 0 0 1 5 5",
  calendrier: "M3 5h18v16H3z M7 3v4m10-4v4M3 10h18M8 14h2m4 0h2m-8 3h2"
};

export function icone(nom) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "commun-icone");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const trace = document.createElementNS(svg.namespaceURI, "path");
  trace.setAttribute("d", TRACES[nom]);
  if (nom === "menu") trace.setAttribute("stroke-width", "3.8");
  svg.append(trace);
  return svg;
}

export function outil(nom, titre, onclick) {
  return el("button", { type: "button", class: "bouton bouton--discret commun-outil",
    "aria-label": titre, title: titre, onclick }, icone(nom));
}

export function ouvrirMenu(titre, contenu, bouton) {
  ouvrirPanneau(titre, contenu, () => bouton.focus());
  contenu.querySelector("input, button, summary, a")?.focus();
}

export function lienCommandes(dossier, nb = dossier.achats?.nb) {
  return el("a", { class: "bouton acces-commandes", href: `/d/${dossier.code}/#/commandes`,
    "aria-label": `Commandes de ${dossier.nom}` }, icone("achats"),
    nb == null ? "Commandes" : `${formatNombre(nb)} commande${nb > 1 ? "s" : ""}`);
}

export function titreDossier(dossier, nombre) {
  const acces = dossier.page !== false;
  return el("div", { class: "titre-dossier" },
    el(acces ? "a" : "div", { class: "ligne-commune", href: acces ? `/d/${dossier.code}/` : null,
      "aria-label": acces ? `Ouvrir le dossier ${dossier.nom}` : null },
      icone("dossier"), el("div", { class: "commun-texte" }, el("h2", {}, dossier.nom),
        el("small", {}, `${formatNombre(nombre)} projet${nombre > 1 ? "s" : ""}`)),
      acces ? icone("droite") : null),
    acces ? lienCommandes(dossier) : null);
}

function barre(value, max, titre) {
  return max > 0 && value != null
    ? el("progress", { class: "barre barre--fine", max, value, "aria-label": titre }) : null;
}

function repartition({ enveloppe, budgets, reste, suffixe = "HT" }) {
  const depasse = enveloppe != null && budgets != null && budgets - enveloppe >= 0.005;
  const ligne = (titre, valeur) => el("div", { class: "ligne-budget" }, `${titre} ${suffixe}`,
    el("strong", { class: depasse ? "texte-alerte" : "" }, formatMontant(valeur) || "Non fixés"));
  return el("div", { class: "repartition" },
    ligne("Budgets des projets", budgets), barre(budgets, enveloppe, "Enveloppe répartie"),
    reste == null ? null : ligne(depasse ? "Dépassement" : "Reste à répartir", Math.abs(reste)));
}

export function signauxAchats(code, achats, enveloppe, budget = null, erreur = "") {
  const url = `/d/${code}/#/commandes?vue=`;
  const detail = budget ? repartition(budget) : null;
  const montant = enveloppe == null ? "Sans enveloppe" : formatMontant(enveloppe);
  if (!achats) return el("div", {},
    el("p", { class: "texte-doux", role: "status" }, "Achats indisponibles. ", erreur || "Dossier hors ligne ou illisible."),
    el("div", { class: "repartition" }, "Enveloppe HT · ", montant), detail);
  const lien = (vue, titre, valeur, symbole, classe) =>
    el("a", { class: valeur ? classe : "", href: url + vue },
      icone(symbole), el("strong", {}, formatNombre(valeur) || "?"), titre);
  const engage = achats.engage_ht;
  return el("div", {},
    achats.complet ? null : el("p", { class: "fiche__note", role: "status" }, "Achats partiels. Certains projets sont hors ligne ou inaccessibles."),
    el("a", { class: "ligne-commune engagement", href: url + "engage" },
      el("div", { class: "commun-texte" },
        el("div", { class: "ligne-budget" }, el("small", {}, "Engagé HT"),
          el("span", {}, el("strong", {}, formatMontant(engage) || "Indisponible"),
            el("small", {}, enveloppe == null ? " · " : " sur ", montant))),
        barre(engage, enveloppe, "Engagé sur l'enveloppe")), icone("droite")),
    detail,
    el("div", { class: "signaux-achats" },
      lien("retard", "en retard", achats.nb_en_retard, "horloge", "signal-retard"),
      lien("reception", "à réceptionner", achats.nb_a_receptionner, "boite", "signal-reception")));
}

// Chaque résumé est la cible du dépliage, y compris au clavier. Garder les
// familles ouvertes après la relecture qui suit un enregistrement.
const panneauxOuverts = new Set();

export function panneauRepliable(cle, titre, resume, ...contenu) {
  const details = el("details", { class: "panneau panneau-repliable", open: panneauxOuverts.has(cle) },
    el("summary", {}, el("strong", {}, titre), resume ? el("span", { class: "texte-doux texte-petit" }, resume) : null),
    ...contenu);
  details.addEventListener("toggle", () => (details.open ? panneauxOuverts.add(cle) : panneauxOuverts.delete(cle)));
  return details;
}

export function ligneParametres(titre, resume, href) {
  return el("a", { class: "panneau lien-parametres", href },
    el("strong", {}, titre), el("span", { class: "texte-doux texte-petit" }, resume));
}

export function reglage(champs, enregistrer) {
  const formulaire = formulairePanneau(champs, "Enregistrer", enregistrer, { lateral: false });
  suivreModifications(formulaire);
  return formulaire;
}

// Montant suivi d'un projet : l'engagé, ou le coût estimé des composants tant que rien
// n'est engagé (il dit mieux où en est le projet).
export function montantSuivi(resume) {
  const engage = resume?.montant_engage_ht ?? null;
  const cout = resume?.cout_ht ?? null;
  const estime = Math.abs(engage ?? 0) < 0.005 && Math.abs(cout ?? 0) >= 0.005;
  return { estime, montant: estime ? cout : engage };
}

function resume(carte, ttc) {
  if (carte.hors_ligne) return "Hors ligne";
  if (!carte.resume) return "Résumé indisponible";
  const { estime, montant } = montantSuivi(carte.resume);
  const budget = carte.resume[ttc ? "budget_ttc" : "budget_ht"];
  const suivi = montant == null ? "Montant indisponible" : `${estime ? "Estimé" : "Engagé"} ${formatMontant(montant)}`;
  if (budget == null) return `${suivi} HT · Budget non fixé`;
  return ttc ? `${suivi} HT · Budget ${formatMontant(budget)} TTC` : `${estime ? suivi : formatMontant(montant) || suivi} sur ${formatMontant(budget)} HT`;
}

export function carteProjet(carte, action, { ttc = false, etat, pastille, appro = false } = {}) {
  const ouvrable = carte.acces && !carte.hors_ligne;
  const pct = carte.resume?.avancement_appro_pct;
  const acces = libelleAcces(carte.acces);
  return el("div", { class: "ligne-projet" },
    el(ouvrable ? "a" : "div", { class: "ligne-commune", href: ouvrable ? `/p/${carte.code}/` : null, title: acces },
      el("div", { class: "commun-texte" },
        el("div", { class: "nom-projet" }, el("strong", {}, nomProjet(carte)), pastille,
          !carte.acces ? el("span", { class: "etiquette" }, acces) : null),
        el("small", {}, resume(carte, ttc)), etat),
      appro && pct != null ? el("div", { class: "appro-projet" },
        el("small", {}, `Appro. ${formatPourcent(pct, 0)}`), barre(pct, 100, "Approvisionnement")) : null,
      ouvrable ? icone("droite") : null),
    action);
}

export function afficherCompte(compte, { retour, creer, chercher } = {}) {
  const zone = document.getElementById("entete-compte");
  const marque = document.querySelector(".entete--commun .entete__marque");
  marque.querySelector(".commun-retour")?.remove();
  if (retour) marque.prepend(el("a", { class: "commun-outil commun-retour", href: retour.href,
    "aria-label": retour.titre, title: retour.titre }, icone("retour")));
  const sortir = async () => {
    try {
      await api.deconnecter();
    } finally {
      window.location.assign("/connexion.html");
    }
  };
  const menu = outil("menu", "Menu du compte", () => {
    const contenu = el("div", { class: "commun-pile" },
      el("strong", {}, compte.local ? "Mode local" : compte.nom),
      compte.admin_serveur ? el("span", { class: "texte-doux" }, "Administrateur du serveur") : null,
      creer && compte.admin_serveur ? el("button", { type: "button", class: "bouton", onclick: creer }, "Nouvel organisme") : null,
      compte.local ? null : el("button", { type: "button", class: "bouton bouton--discret", onclick: sortir }, "Se déconnecter"));
    ouvrirMenu("Compte", contenu, menu);
  });
  const actions = [];
  if (chercher) actions.push(outil("recherche", "Rechercher un projet", chercher));
  if (retour) actions.push(el("a", { class: "commun-outil", href: "/?accueil", "aria-label": "Vos projets" }, icone("maison")));
  if (!compte.local || (creer && compte.admin_serveur)) actions.push(menu);
  zone.replaceChildren(...actions);
}

// Formulaire du panneau latéral : champs, puis envoi ; `envoyer` reçoit les valeurs lues.
export function formulairePanneau(champs, libelleBouton, envoyer, { lateral = true } = {}) {
  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    champs.map(([libelle, champ, options]) => ligneChamp(libelle, champ, options)),
    el(
      "div",
      { class: "actions-formulaire" },
      lateral ? el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler") : null,
      el("button", { type: "submit", class: "bouton" }, libelleBouton),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await envoyer(formulaire.elements, formulaire);
      masquerErreur();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  return formulaire;
}

// Code d'adresse proposé d'après un nom : minuscules sans accents, tirets.
export function codeDepuis(nom) {
  return nom
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40);
}

// Suppression réservée à l'administrateur du serveur : tout part à la corbeille du serveur,
// même non vide. On confirme en tapant le code ; le serveur le vérifie aussi.
export function zoneSuppression(titre, code, explication, supprimer) {
  const bouton = el("button", { type: "button", class: "bouton bouton--danger" }, titre);
  bouton.addEventListener("click", async () => {
    const saisi = prompt(`${explication}

Pour confirmer, taper le code : ${code}`);
    if (saisi === null) return;
    if (saisi.trim() !== code) return afficherErreur(`Code différent de « ${code} » : rien n'est supprimé.`);
    try {
      await supprimer(saisi.trim());
      masquerErreur();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  return el(
    "section",
    { class: "zone-retrait" },
    el("h3", {}, titre),
    el("p", { class: "texte-doux texte-petit" }, "Administrateur du serveur. Rien n'est effacé du disque : une sauvegarde est prise et les fichiers partent à la corbeille du serveur."),
    bouton,
  );
}
