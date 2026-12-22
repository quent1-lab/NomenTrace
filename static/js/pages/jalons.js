// Écran Jalons : frise et liste des jalons, instantanés pris ou prévus, fiche du jalon choisi
// (chiffres du jour de la prise, « Voir le projet au… », « Comparer à aujourd'hui »).

import { api } from "../api.js";
import { aujourdhui, formatDate, formatMontant, formatNombre, formatPourcent } from "../format.js";
import { lienInstantane } from "../instantane.js";
import { lienRoute, remplacerRoute } from "../router.js";
import { estAdmin } from "../session.js";
import { afficherErreur, afficherInformation, el } from "../ui.js";
import { cadenas } from "./ensembles_commun.js";

let etat = null;

const JOUR_MS = 86400000;
// Écart minimal entre deux noms d'un même rang de la frise, en pourcentage de sa largeur.
const ECART_NOMS = 16;

function pris(jalon) {
  return Boolean(jalon.instantane_le);
}

function synthese(jalon) {
  try {
    return JSON.parse(jalon.instantane_synthese || "null");
  } catch {
    return null;
  }
}

function joursEntre(debut, fin) {
  return Math.round((Date.parse(fin.slice(0, 10)) - Date.parse(debut.slice(0, 10))) / JOUR_MS);
}

function pastilleInstantane(jalon) {
  if (pris(jalon)) return el("span", { class: "avancement avancement--recu" }, `Instantané du ${formatDate(jalon.instantane_le)}`);
  if (jalon.instantane) return el("span", { class: "avancement avancement--hors-achat" }, `Instantané prévu le ${formatDate(jalon.date)}`);
  return el("span", { class: "texte-doux texte-petit" }, "Pas d'instantané");
}

// --- Frise ------------------------------------------------------------------------------------

function frise(jalons) {
  const jour = aujourdhui();
  const dates = [...jalons.map((j) => j.date), jour].map((d) => Date.parse(d));
  const debut = Math.min(...dates);
  const etendue = Math.max(Math.max(...dates) - debut, JOUR_MS);
  const part = (iso) => 4 + ((Date.parse(iso) - debut) / etendue) * 92;
  const position = (iso) => `${part(iso)}%`;
  // Noms aux extrémités alignés vers l'intérieur : ils ne sortent pas du cadre.
  const ancrage = (iso) => (part(iso) < 20 ? " frise__nom--debut" : part(iso) > 80 ? " frise__nom--fin" : "");
  const bande = el("div", { class: "frise", "aria-hidden": "true" }, el("div", { class: "frise__ligne" }));
  // Deux rangs de noms, au-dessus et au-dessous ; un nom sans place libre sur aucun des deux
  // n'est pas écrit (le jalon reste dans la liste, et son nom en info-bulle sur le losange).
  const fins = [-Infinity, -Infinity];
  jalons.forEach((j) => {
    const choisi = j.id === etat.choisi;
    const x = part(j.date);
    const rang = fins.findIndex((fin) => x - fin >= ECART_NOMS);
    if (rang >= 0) fins[rang] = x;
    const losange = el("div", { class: `frise__losange${pris(j) ? " frise__losange--plein" : ""}${choisi ? " frise__losange--choisi" : ""}`, title: `${j.nom}, ${formatDate(j.date)}` });
    const nom = el("div", { class: `frise__nom${ancrage(j.date)}${rang === 1 ? " frise__nom--bas" : ""}${rang < 0 ? " frise__nom--masque" : ""}${choisi ? " frise__nom--choisi" : ""}`, title: j.nom }, j.nom);
    losange.style.left = position(j.date);
    nom.style.left = position(j.date);
    bande.append(losange, nom);
  });
  // Près du bord droit, le libellé passe à gauche du trait pour ne pas être coupé.
  const repere = el("div", { class: `frise__aujourdhui${part(jour) > 85 ? " frise__aujourdhui--droite" : ""}` }, el("span", {}, "Aujourd'hui"));
  repere.style.left = position(jour);
  bande.append(repere);
  return el("div", {},
    bande,
    el("p", { class: "texte-doux texte-petit frise__legende" }, "Losange plein : jalon avec instantané. Losange vide : sans instantané ou instantané à venir."),
  );
}

// --- Liste ------------------------------------------------------------------------------------

// Jalon posé par le dossier (PLA-04) : lu dans le projet, réglé dans les paramètres communs.
export function etiquetteDossier() {
  return el("span", { class: "etiquette-dossier" }, cadenas("Posé par le dossier : il se règle dans ses paramètres communs"), "Dossier");
}

function nomPole(jalon) {
  return etat.poles.find((p) => p.id === jalon.pole_id)?.nom ?? null;
}

function tableJalons(jalons) {
  const lignes = jalons.map((j) => {
    const pole = nomPole(j);
    // Toute la ligne s'ouvre ; le clic du bouton, utile au clavier, remonte jusqu'à elle.
    return el("tr", { class: `ligne-cliquable${j.id === etat.choisi ? " ligne-choisie" : ""}`, onclick: () => choisir(j.id) },
      el("td", {},
        el("button", { type: "button", class: "bouton-lien" }, j.nom),
        pole ? el("span", { class: "texte-doux texte-petit" }, ` · ${pole}`) : null,
        j.doublon_dossier ? el("div", { class: "planning-periodes__doublon" }, "Même nom qu'un jalon du dossier. Si c'est le même, archivez le vôtre.") : null,
      ),
      el("td", {}, formatDate(j.date)),
      el("td", {}, j.du_dossier ? etiquetteDossier() : el("span", { class: "texte-doux" }, "Projet")),
      el("td", {}, pastilleInstantane(j)),
    );
  });
  return el("div", { class: "defilement-x" },
    el("table", { class: "table table--jalons" },
      el("thead", {}, el("tr", {}, el("th", {}, "Jalon"), el("th", {}, "Date"), el("th", {}, "Origine"), el("th", {}, "Instantané"))),
      el("tbody", {}, lignes),
    ),
  );
}

// --- Nouveau jalon ----------------------------------------------------------------------------

function formulaireNouveau() {
  const nom = el("input", { class: "champ", type: "text", required: true, maxlength: "120" });
  const date = el("input", { class: "champ", type: "date", required: true });
  const case_ = el("input", { type: "checkbox" });
  const libelle = el("span", {}, "Prendre un instantané du projet à cette date");
  const aide = el("span", { class: "texte-doux texte-petit" });
  const majAide = () => {
    const passe = date.value && date.value <= aujourdhui();
    libelle.textContent = passe ? "Prendre un instantané du projet maintenant" : "Prendre un instantané du projet à cette date";
    aide.textContent = passe
      ? "La date est arrivée : l'instantané montrera le projet tel qu'il est aujourd'hui."
      : `Composants, achats, stock et planning seront enregistrés${date.value ? ` le ${formatDate(date.value)}` : " ce jour-là"}, pour les revoir et les comparer plus tard. Le projet continue normalement.`;
  };
  date.addEventListener("input", majAide);
  majAide();
  const formulaire = el("form", { class: "panneau jalons-nouveau" },
    el("h2", {}, "Nouveau jalon"),
    el("div", { class: "jalons-nouveau__champs" },
      el("label", { class: "jalons-nouveau__champ" }, "Nom", nom),
      el("label", { class: "jalons-nouveau__champ jalons-nouveau__champ--date" }, "Date", date),
    ),
    el("label", { class: "jalons-nouveau__case si-admin" }, case_, el("span", {}, libelle, el("br"), aide)),
    el("div", { class: "actions" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => { etat.nouveau = false; dessiner(); } }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Créer le jalon"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const jalon = await api.createElementPlanning("jalons", { nom: nom.value.trim(), date: date.value });
      if (case_.checked && estAdmin()) await api.demanderInstantane(jalon.id);
      etat.nouveau = false;
      etat.choisi = jalon.id;
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  return formulaire;
}

// --- Fiche du jalon choisi --------------------------------------------------------------------

function tuile(titre, valeur) {
  return el("div", { class: "tuile-jalon" }, el("div", { class: "texte-doux texte-petit" }, titre), el("div", { class: "tuile-jalon__valeur" }, valeur || "—"));
}

function lignePrise(jalon) {
  const heure = jalon.instantane_le.slice(11, 16);
  const ecart = joursEntre(jalon.date, jalon.instantane_le);
  const texte = ecart > 0 ? `(${ecart === 1 ? "un jour" : `${formatNombre(ecart)} jours`} après la date du jalon)` : null;
  // Instantané refait : la date de la toute première prise reste dite.
  const refait = jalon.instantane_premier_le ? `refait ; première prise le ${formatDate(jalon.instantane_premier_le)}` : null;
  return el("p", { class: "texte-petit" },
    `Instantané pris le ${formatDate(jalon.instantane_le)}${heure ? ` à ${heure.replace(":", " h ")}` : ""} `,
    texte ? el("span", { class: "texte-surveiller" }, texte) : null,
    refait ? el("span", { class: "texte-doux" }, ` (${refait})`) : null,
  );
}

function tuiles(jalon) {
  const s = synthese(jalon);
  if (!s) return null;
  return el("div", { class: "tuiles-jalon" },
    tuile("Composants", formatNombre(s.pilotage?.nb_composants)),
    // Estimation finale depuis DON-04 (migration 038) ; un instantané plus ancien n'a que le coût.
    s.pilotage?.estimation_finale_ht === undefined || s.pilotage?.estimation_finale_ht === null
      ? tuile("Coût estimé", formatMontant(s.pilotage?.cout_ht))
      : tuile("Estimation finale", formatMontant(s.pilotage.estimation_finale_ht)),
    tuile("Achats reçus", formatPourcent(s.pilotage?.avancement_appro_pct, 0)),
    tuile("Planning", formatPourcent(s.planning?.avancement, 0)),
  );
}

// Écart de calcul : chiffres de l'instantané relus avec les règles d'aujourd'hui, comparés à ceux
// enregistrés le jour de la prise. Une phrase seulement s'il y en a un.
const CLES_RECALCUL = ["nb_composants", "cout_ht", "montant_engage_ht", "avancement_appro_pct"];

async function noteRecalcul(jalon, zone) {
  const s = synthese(jalon);
  if (!s?.pilotage) return;
  let comparaison;
  try {
    comparaison = await api.getComparaison(jalon.id);
  } catch {
    return; // La comparaison elle-même dira ce qui ne va pas.
  }
  const differe = comparaison.synthese.some((ligne) => {
    if (!CLES_RECALCUL.includes(ligne.cle)) return false;
    const enregistre = s.pilotage[ligne.cle];
    if (enregistre === null || enregistre === undefined || ligne.avant === null) return enregistre !== ligne.avant;
    return Math.abs(enregistre - ligne.avant) >= 0.01;
  });
  if (differe && etat.choisi === jalon.id) {
    zone.replaceChildren(el("p", { class: "texte-doux texte-petit" },
      "Depuis cet instantané, les règles de calcul ont changé : la comparaison montre ses chiffres recalculés avec les règles d'aujourd'hui."));
  }
}

function menuActions(jalon) {
  const archiver = async () => {
    const question = pris(jalon)
      ? `Archiver le jalon « ${jalon.nom} » ? Il disparaît de la liste ; son instantané est gardé.`
      : `Archiver le jalon « ${jalon.nom} » ?`;
    if (!confirm(question)) return;
    try {
      await api.archiverElementPlanning("jalons", jalon.id);
      etat.choisi = null;
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  const refaire = async () => {
    const question = `Refaire l'instantané du jalon « ${jalon.nom} » ?\n\nIl montrera le projet tel qu'il est maintenant. `
      + `L'instantané du ${formatDate(jalon.instantane_le)} ne sera plus consultable ; il reste gardé dans les sauvegardes.`;
    if (!confirm(question)) return;
    try {
      await api.refaireInstantane(jalon.id);
      afficherInformation("Instantané refait.");
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  // Un jalon du dossier ne s'archive que dans les paramètres communs ; son instantané se refait.
  if (jalon.du_dossier && !pris(jalon)) return null;
  return el("details", { class: `menu-jalon ${pris(jalon) ? "si-admin" : "si-planning"}` },
    el("summary", { class: "bouton-icone", "aria-label": "Autres actions", title: "Autres actions" }, "⋯"),
    el("div", { class: "menu-jalon__liste" },
      pris(jalon) ? el("button", { type: "button", class: "bouton bouton--discret", onclick: refaire }, "Refaire l'instantané") : null,
      jalon.du_dossier ? null : el("button", { type: "button", class: "bouton bouton--discret", onclick: archiver }, "Archiver le jalon"),
    ),
  );
}

function actionsSansInstantane(jalon) {
  if (jalon.du_dossier) {
    return el("div", { class: "fiche-jalon__actions" },
      el("p", { class: "texte-petit" }, jalon.instantane
        ? `Instantané prévu le ${formatDate(jalon.date)} dans chaque projet du dossier. Le projet continue normalement.`
        : "Pas d'instantané prévu dans ce projet à ce jalon."),
    );
  }
  const passe = jalon.date <= aujourdhui();
  const demander = async () => {
    try {
      const resultat = await api.demanderInstantane(jalon.id);
      afficherInformation(resultat.instantane_le ? "Instantané pris." : `Instantané prévu le ${formatDate(jalon.date)}.`);
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  const annuler = async () => {
    try {
      await api.annulerInstantane(jalon.id);
      await recharger();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  };
  if (jalon.instantane) {
    return el("div", { class: "fiche-jalon__actions" },
      el("p", { class: "texte-petit" }, `Instantané prévu le ${formatDate(jalon.date)}. Le projet continue normalement.`),
      el("button", { type: "button", class: "bouton bouton--discret si-admin", onclick: annuler }, "Annuler l'instantané prévu"),
    );
  }
  return el("div", { class: "fiche-jalon__actions si-admin" },
    passe ? el("p", { class: "texte-doux texte-petit" }, "La date de ce jalon est passée : l'instantané montrera le projet tel qu'il est aujourd'hui.") : null,
    el("button", { type: "button", class: "bouton", onclick: demander }, passe ? "Prendre un instantané maintenant" : "Prendre un instantané du projet à cette date"),
  );
}

function fiche(jalon) {
  const pole = nomPole(jalon);
  const recalcul = el("div");
  const corps = [
    el("div", { class: "fiche-jalon__tete" },
      el("div", {}, el("h2", {}, jalon.nom), el("div", { class: "texte-doux" }, `${formatDate(jalon.date)} · ${jalon.du_dossier ? "jalon posé par le dossier" : pole ? `jalon du pôle ${pole}` : "jalon du projet"}`)),
      menuActions(jalon),
    ),
  ];
  if (pris(jalon)) {
    const jour = formatDate(jalon.instantane_le);
    corps.push(
      lignePrise(jalon),
      tuiles(jalon),
      recalcul,
      el("div", { class: "fiche-jalon__actions" },
        el("a", { class: "bouton", href: lienInstantane(jalon.id) }, `Voir le projet au ${jour}`),
        el("a", { class: "bouton bouton--discret", href: lienRoute(`/jalons/${jalon.id}/comparaison`) }, "Comparer à aujourd'hui"),
      ),
    );
    noteRecalcul(jalon, recalcul);
  } else {
    corps.push(actionsSansInstantane(jalon));
  }
  return el("aside", { class: "panneau fiche-jalon" }, corps);
}

// --- Écran ------------------------------------------------------------------------------------

function choisir(id) {
  etat.choisi = id;
  remplacerRoute("/jalons", { jalon: id });
  dessiner();
}

function dessiner() {
  const jalons = etat.jalons;
  const nbPris = jalons.filter(pris).length;
  const compte = `${formatNombre(jalons.length)} jalon${jalons.length > 1 ? "s" : ""}, ${formatNombre(nbPris)} instantané${nbPris > 1 ? "s" : ""}`;
  const choisi = jalons.find((j) => j.id === etat.choisi);
  const gauche = el("div", { class: "jalons__liste" },
    jalons.length
      ? el("section", { class: "panneau" }, frise(jalons), tableJalons(jalons))
      : el("section", { class: "panneau" }, el("p", { class: "texte-doux" }, "Aucun jalon pour l'instant. Un jalon marque une date du projet ; il peut garder un instantané du projet ce jour-là.")),
    etat.nouveau ? formulaireNouveau() : null,
  );
  etat.conteneur.replaceChildren(
    el("div", { class: "titre-page" },
      el("div", { class: "titre-page__groupe" }, el("h1", {}, "Jalons"), el("span", { class: "texte-doux texte-petit" }, compte)),
      el("button", { type: "button", class: "bouton si-planning", onclick: () => { etat.nouveau = true; dessiner(); } }, "Nouveau jalon"),
    ),
    el("div", { class: "jalons" }, gauche, choisi ? fiche(choisi) : null),
  );
}

async function recharger() {
  const planning = await api.getPlanning();
  etat.jalons = [...planning.jalons].sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
  etat.poles = planning.poles ?? [];
  if (!etat.jalons.some((j) => j.id === etat.choisi)) {
    etat.choisi = [...etat.jalons].reverse().find(pris)?.id ?? etat.jalons[0]?.id ?? null;
  }
  dessiner();
}

export async function afficherJalons(conteneur, parametres) {
  etat = { conteneur, jalons: [], poles: [], choisi: parametres.get("jalon"), nouveau: false };
  await recharger();
}
