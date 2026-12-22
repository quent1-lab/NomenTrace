// Éléments partagés des pages communes : achats, cartes, compte et réglages.

import { api } from "../api.js";
import { formatMontant, formatNombre, formatPourcent } from "../format.js";
import { ligneChamp, suivreModifications } from "../formulaire.js";
import { fermerPanneau } from "../panneau.js";
import { afficherErreur, el, masquerErreur } from "../ui.js";

const ACCES = { lecteur: "Lecteur", contributeur: "Contributeur", administrateur: "Administrateur" };

export const PROFILS = [
  ["gestion", "Gestion complète"],
  ["lecture", "Lecture de tous les projets"],
  ["achats_stock", "Achats et stock"],
];

export function nomProjet(carte) {
  return [carte.nom_projet, carte.nom_equipe].filter(Boolean).join(" · ") || carte.code;
}

export function libelleAcces(acces) {
  return acces ? ACCES[acces] : "Résumé seul";
}

// Une seule cible native par action. Le lien du dossier s'étend sur le fond
// de la carte, les liens des indicateurs et des projets restent indépendants.
export function titreDossier(dossier, nombre) {
  const base = `/d/${dossier.code}/`;
  const nb = dossier.achats?.nb;
  return el("div", { class: "titre-section" },
    el("h2", {}, dossier.nom),
    el("span", { class: "etiquette" }, `${formatNombre(nombre)} projet${nombre > 1 ? "s" : ""}`,
      nb == null ? null : ` · ${formatNombre(nb)} commande${nb > 1 ? "s" : ""}`),
    el("a", { class: "bouton bouton--discret ouvrir-dossier", href: base, "aria-label": `Ouvrir le dossier ${dossier.nom}` }, "Ouvrir le dossier"),
    el("a", { class: "bouton", href: base + "#/commandes", "aria-label": `Commandes de ${dossier.nom}` }, "Commandes"));
}

export function signauxAchats(code, achats, enveloppe) {
  if (!achats) return el("p", { class: "texte-doux", role: "status" }, "Achats indisponibles. Le dossier est hors ligne ou illisible.");
  const lien = (vue, titre, valeur, classe, detail) =>
    el("a", { class: "registre__repere", href: `/d/${code}/#/commandes?vue=${vue}` },
      titre, el("strong", { class: classe }, valeur), detail);
  const { nb_en_retard: retard, nb_a_receptionner: reception, engage_ht: engage } = achats;
  const detail = el("span", { class: "texte-doux texte-petit" });
  // Sur l'accueil, l'enveloppe arrive après les totaux. Ne pas remplacer
  // le lien qui peut déjà avoir le focus.
  Promise.resolve(enveloppe).then((montant) => {
    if (montant != null) detail.append(`sur ${formatMontant(montant)} HT`);
  }).catch((erreur) => detail.append(`Enveloppe indisponible. ${erreur.message}`));
  return el("div", {},
    achats.complet ? null : el("p", { class: "fiche__note", role: "status" }, "Achats partiels. Certains projets sont hors ligne ou inaccessibles."),
    el("div", { class: "signaux-achats" },
      lien("retard", "En retard", formatNombre(retard), retard ? "texte-alerte" : "texte-doux"),
      lien("reception", "À réceptionner", formatNombre(reception), reception ? "texte-surveiller" : "texte-doux"),
      lien("engage", "Engagé HT", formatMontant(engage), Math.abs(engage) < 0.005 ? "texte-doux" : "", detail)));
}

// Chaque résumé est la cible du dépliage, y compris au clavier. Garder les
// familles ouvertes après la relecture qui suit un enregistrement.
const panneauxOuverts = new Set();

export function panneauRepliable(cle, titre, resume, ...contenu) {
  const details = el("details", { class: "panneau panneau-repliable", open: panneauxOuverts.has(cle) },
    el("summary", {}, el("strong", {}, titre), el("span", { class: "texte-doux texte-petit" }, resume)),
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
  if (carte.hors_ligne) return el("p", { class: "texte-doux texte-petit" }, "Hors ligne : sa base n'a pas pu être préparée.");
  if (!carte.resume) return el("p", { class: "texte-doux texte-petit" }, "Résumé indisponible.");
  const { avancement_appro_pct: pct } = carte.resume;
  const { estime, montant } = montantSuivi(carte.resume);
  const budget = carte.resume[ttc ? "budget_ttc" : "budget_ht"];
  const ligne = (titre, valeur) => el("div", { class: "carte__avancement-libelle" },
    el("span", {}, titre), el("span", {}, valeur || "—"));
  return [
    ligne("Approvisionnement", formatPourcent(pct, 0)),
    pct == null ? null : el("progress", { class: "barre barre--fine", max: 100, value: pct, "aria-label": "Approvisionnement" }),
    ligne(estime ? "Estimé HT" : "Engagé HT", formatMontant(montant)),
    ligne(`Budget ${ttc ? "TTC" : "HT"}`, budget == null ? "Non fixé" :
      `${formatMontant(budget)} · ${carte.resume.budget_impose ? "dossier" : "projet"}`),
  ];
}

// Carte d'un projet : lien vers le projet si le compte y a accès, sinon résumé seul.
export function carteProjet(carte, actions = null, { ttc = false, etat = null } = {}) {
  const ouvrable = carte.acces && !carte.hors_ligne;
  const tuile = el(ouvrable ? "a" : "div", {
    class: ouvrable ? "carte carte--cliquable carte--projet" : "carte carte--projet",
    href: ouvrable ? `/p/${carte.code}/` : null,
  },
    el("div", { class: "carte__entete" }, el("strong", {}, nomProjet(carte)), el("span", { class: "etiquette" }, libelleAcces(carte.acces))),
    resume(carte, ttc), etat);
  return actions ? el("div", { class: "carte-et-actions" }, tuile, el("div", { class: "carte__pied" }, actions)) : tuile;
}

// En-tête : nom du compte et déconnexion (rien en mode local, sans compte).
export function afficherCompte(compte) {
  const zone = document.getElementById("entete-compte");
  if (compte.local) return zone.replaceChildren(el("span", { class: "entete__role" }, "Mode local"));
  const sortir = async () => {
    try {
      await api.deconnecter();
    } finally {
      window.location.assign("/connexion.html");
    }
  };
  // replaceChildren écrit « null » en texte : seuls les éléments présents lui sont passés.
  const elements = [
    el("span", { class: "entete__nom" }, compte.nom),
    compte.admin_serveur ? el("span", { class: "entete__role" }, "administrateur du serveur") : null,
    el("button", { type: "button", class: "bouton bouton--petit bouton--discret", onclick: sortir }, "Se déconnecter"),
  ];
  zone.replaceChildren(...elements.filter(Boolean));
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
