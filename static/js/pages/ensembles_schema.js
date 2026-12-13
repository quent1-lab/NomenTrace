// Vue « Schéma » de l'écran ensembles : l'arborescence dessinée en SVG, de gauche à droite,
// depuis le nœud du projet, et au téléphone une liste en retrait teintée par branche. Chaque
// nœud montre son coût cumulé face à son budget, un avancement, ou la somme d'un attribut
// nombre (la masse) avec sa part dans le parent ; un clic ouvre le détail de l'ensemble.

import { api } from "../api.js";
import { attribut, chargerAttributs, formatAttribut, titreAttribut } from "../attributs.js";
import { formatMontant, formatNombre, formatPourcent, libelle } from "../format.js";
import { naviguer } from "../router.js";
import { afficherErreur, el, largeur } from "../ui.js";
import { TRACE_CADENAS } from "./ensembles_commun.js";

const SVG = "http://www.w3.org/2000/svg";
const LARGEUR = 230;
const HAUTEUR = 78;
const ECART_COLONNES = 64;
const ECART_LIGNES = 14;
const MARGE = 12;
const LONGUEUR_NOM = 28;

function svg(balise, attributs = {}, ...enfants) {
  const element = document.createElementNS(SVG, balise);
  for (const [cle, valeur] of Object.entries(attributs)) {
    if (valeur === null || valeur === undefined || valeur === false) continue;
    if (cle.startsWith("on") && typeof valeur === "function") element.addEventListener(cle.slice(2), valeur);
    else element.setAttribute(cle, valeur);
  }
  for (const enfant of enfants.flat()) {
    if (enfant === null || enfant === undefined || enfant === false) continue;
    element.append(enfant instanceof Node ? enfant : document.createTextNode(String(enfant)));
  }
  return element;
}

function tronquer(texte, longueur) {
  return texte.length > longueur ? `${texte.slice(0, longueur - 1)}…` : texte;
}

// Place les nœuds : une colonne par niveau, les feuilles les unes sous les autres, chaque
// parent centré sur ses enfants.
function placer(racine, enfantsDe) {
  let prochaineLigne = 0;
  const visiter = (noeud, niveau) => {
    const enfants = enfantsDe.get(noeud.code) ?? [];
    enfants.forEach((e) => visiter(e, niveau + 1));
    noeud.x = MARGE + niveau * (LARGEUR + ECART_COLONNES);
    if (enfants.length) {
      noeud.y = (enfants[0].y + enfants[enfants.length - 1].y) / 2;
    } else {
      noeud.y = MARGE + prochaineLigne * (HAUTEUR + ECART_LIGNES);
      prochaineLigne += 1;
    }
  };
  visiter(racine, 0);
  return prochaineLigne;
}

function lien(parent, enfant) {
  const x1 = parent.x + LARGEUR;
  const y1 = parent.y + HAUTEUR / 2;
  const x2 = enfant.x;
  const y2 = enfant.y + HAUTEUR / 2;
  const milieu = (x1 + x2) / 2;
  return svg("path", { class: "schema__lien", d: `M${x1},${y1} C${milieu},${y1} ${milieu},${y2} ${x2},${y2}` });
}

// Modes de couleur : ce que la jauge et la bande de gauche de chaque nœud racontent.
const MODES = {
  budget: {
    titre: "Dépense sur budget",
    legende: [["conforme", "dans le budget"], ["alerte", "au-delà du budget"], ["neutre", "sans budget"]],
    etat: (n) => (n.budget ? { part: n.depense / n.budget, niveau: n.depense > n.budget ? "alerte" : "conforme" } : { part: 0, niveau: "neutre" }),
    texte: (n) => `${formatMontant(n.depense)} / ${n.budget === null ? "budget non défini" : formatMontant(n.budget)}`,
  },
  appro: {
    titre: "Avancement d'appro",
    legende: [["conforme", "tout reçu"], ["surveiller", "en partie reçu"], ["alerte", "rien reçu"], ["neutre", "rien à acheter"]],
    etat: (n) => {
      if (!n.aAcheter) return { part: 0, niveau: "neutre" };
      const part = n.recus / n.aAcheter;
      return { part, niveau: part >= 1 ? "conforme" : part > 0 ? "surveiller" : "alerte" };
    },
    texte: (n) => (n.aAcheter ? `${n.recus} / ${n.aAcheter} composant(s) reçu(s)` : "rien à acheter"),
  },
  montage: {
    titre: "Avancement de montage",
    legende: [["conforme", "tout monté"], ["surveiller", "en partie monté"], ["alerte", "rien monté"], ["neutre", "aucune pièce"]],
    etat: (n) => {
      if (n.montagePct === null) return { part: 0, niveau: "neutre" };
      const part = n.montagePct / 100;
      return { part, niveau: part >= 1 ? "conforme" : part > 0 ? "surveiller" : "alerte" };
    },
    texte: (n) => (n.montagePct === null ? "aucune pièce affectée" : `${formatPourcent(n.montagePct, 0)} des pièces montées`),
  },
  statut: {
    titre: "Statut de montage",
    legende: [["neutre", libelle("Non commence")], ["surveiller", libelle("En cours")], ["info", libelle("Monte")], ["conforme", libelle("Valide")]],
    etat: (n) => ({ part: null, niveau: { "En cours": "surveiller", Monte: "info", Valide: "conforme" }[n.statut] ?? "neutre" }),
    texte: (n) => (n.statut ? libelle(n.statut) : ""),
  },
};

let modeCourant = "budget";

// --- Mode « attribut » : la somme d'un attribut nombre, cumulée, et sa part dans le parent ----

const PREFIXE_MODE = "attr:";

function attributDuMode(mode) {
  return mode.startsWith(PREFIXE_MODE) ? attribut(mode.slice(PREFIXE_MODE.length)) : null;
}

function texteAttribut(a, n) {
  const valeur = formatAttribut(a, n.attr.somme) || `0 ${a.unite ?? ""}`.trim();
  if (n.racine) return `${valeur} dont ${formatAttribut(a, n.attr.horsEnsemble) || "0"} hors ensemble`;
  return n.attr.part === null ? valeur : `${valeur} · ${formatPourcent(n.attr.part * 100, 0)} du parent`;
}

function texteSansValeur(n) {
  const nb = n.attr?.sansValeur ?? 0;
  return nb ? `${formatNombre(nb)} pièce(s) sans valeur` : "";
}

// Pose la somme, les pièces sans valeur et la part dans le parent sur chaque nœud.
function poserAttribut(racine, noeuds, donnees) {
  const parCode = new Map(donnees.ensembles.map((e) => [e.code, e]));
  racine.attr = {
    somme: donnees.projet.somme,
    horsEnsemble: donnees.projet.somme_hors_ensemble,
    sansValeur: donnees.projet.nb_pieces_sans_valeur,
    part: null,
  };
  const sommes = new Map(noeuds.map((n) => [n.code, parCode.get(n.code)?.somme ?? 0]));
  for (const n of noeuds) {
    const ligne = parCode.get(n.code);
    const parent = sommes.has(n.parent) ? sommes.get(n.parent) : racine.attr.somme;
    const somme = ligne?.somme ?? 0;
    n.attr = { somme, sansValeur: ligne?.nb_pieces_sans_valeur ?? 0, part: parent ? somme / parent : null };
  }
}

// Jauge (pleine à 100 %) et bande de gauche, colorées selon le mode choisi. En mode
// attribut, la bande prend la couleur de la branche et la jauge la part dans le parent.
function jauge(noeud, mode) {
  const a = attributDuMode(mode);
  const { part, niveau } = a ? { part: noeud.attr?.part ?? null, niveau: "info" } : MODES[mode].etat(noeud);
  const largeurUtile = LARGEUR - 24;
  const bande = a && !noeud.racine ? `schema__branche bloc-${noeud.branche}` : `schema__niveau--${niveau}`;
  const elements = [svg("rect", { class: `schema__bande ${bande}`, x: 0, y: 0, width: 5, height: HAUTEUR, rx: 2 })];
  if (part === null || noeud.racine) return elements;
  elements.push(svg("rect", { class: "schema__jauge-fond", x: 12, y: HAUTEUR - 14, width: largeurUtile, height: 5, rx: 2 }));
  elements.push(svg("rect", { class: `schema__jauge schema__niveau--${niveau}`, x: 12, y: HAUTEUR - 14, width: Math.max(Math.min(part, 1) * largeurUtile, 0), height: 5, rx: 2 }));
  return elements;
}

function texteNoeud(noeud, mode) {
  const a = attributDuMode(mode);
  if (a && noeud.attr) return texteAttribut(a, noeud);
  return noeud.racine ? MODES.budget.texte(noeud) : MODES[mode].texte(noeud);
}

function dessinerNoeud(noeud, mode) {
  const classes = ["schema__noeud"];
  if (noeud.racine) classes.push("schema__noeud--racine");
  if (noeud.depassement && !attributDuMode(mode)) classes.push("schema__noeud--alerte");
  const budget = noeud.budget === null ? "budget non défini" : formatMontant(noeud.budget);
  const infobulle = [
    noeud.racine ? `${noeud.nom} (projet)` : `${noeud.nom} (${noeud.code})`,
    `Coût matière HT cumulé : ${formatMontant(noeud.cout)}`,
    `À dépenser HT cumulé : ${formatMontant(noeud.depense)}`,
    `Budget HT : ${budget}${noeud.verrouille ? " (verrouillé)" : ""}`,
    noeud.depassement ? `Sous-ensembles verrouillés et composants propres au-delà de ce budget : ${formatMontant(noeud.depassement)}` : null,
  ].filter(Boolean).join("\n");
  const ouvrir = noeud.racine ? null : () => naviguer(`/ensembles/${noeud.code}`);
  const sansValeur = attributDuMode(mode) ? texteSansValeur(noeud) : "";
  return svg(
    "g",
    {
      class: classes.join(" "),
      transform: `translate(${noeud.x},${noeud.y})`,
      tabindex: ouvrir ? "0" : null,
      role: ouvrir ? "link" : null,
      onclick: ouvrir,
      onkeydown: ouvrir ? (e) => e.key === "Enter" && ouvrir() : null,
    },
    svg("title", {}, infobulle),
    svg("rect", { class: "schema__cadre", width: LARGEUR, height: HAUTEUR, rx: 6 }),
    svg("text", { class: "schema__nom", x: 12, y: 21 }, tronquer(noeud.nom, LONGUEUR_NOM)),
    svg(
      "text",
      { class: "schema__code", x: 12, y: 38 },
      noeud.racine ? "projet" : noeud.code,
      sansValeur ? svg("tspan", { class: "schema__manque" }, ` · ${sansValeur}`) : null,
    ),
    noeud.verrouille
      ? svg("g", { class: "schema__cadenas", transform: `translate(${LARGEUR - 26},8) scale(0.75)` }, TRACE_CADENAS.map((d) => svg("path", { d })))
      : null,
    svg("text", { class: "schema__montants", x: 12, y: 55 }, texteNoeud(noeud, mode)),
    jauge(noeud, mode),
  );
}

// --- Liste en retrait (téléphone) : tout l'arbre lisible en défilant, une teinte par branche ---

function ligneListe(noeud, mode, enfantsDe) {
  const a = attributDuMode(mode);
  const etat = a ? { part: noeud.attr?.part ?? null, niveau: "info" } : MODES[mode].etat(noeud);
  const ouvrir = noeud.racine ? null : () => naviguer(`/ensembles/${noeud.code}`);
  const classes = ["arbre-liste__ligne", `arbre-liste__ligne--niveau-${Math.min(noeud.niveau ?? 0, 4)}`];
  if (noeud.racine) classes.push("arbre-liste__ligne--racine");
  else classes.push(`bloc-${noeud.branche}`);
  if (noeud.niveau === 1) classes.push("arbre-liste__ligne--branche");
  const aEnfants = (enfantsDe.get(noeud.code) ?? []).length > 0;
  const texte = texteNoeud(noeud, mode);
  const sansValeur = a ? texteSansValeur(noeud) : "";
  return el(
    ouvrir ? "a" : "div",
    { class: classes.join(" "), href: ouvrir ? `#/ensembles/${noeud.code}` : null },
    el(
      "span",
      { class: "arbre-liste__nom" },
      el("span", { class: "arbre-liste__fleche", "aria-hidden": "true" }, aEnfants && !noeud.racine ? "▾" : ""),
      noeud.nom,
      el("span", { class: "arbre-liste__code" }, noeud.racine ? "projet" : noeud.code),
    ),
    el("span", { class: "arbre-liste__texte" }, texte),
    etat.part === null || noeud.racine
      ? null
      : el("span", { class: "arbre-liste__barre" }, largeur(el("span", { class: `arbre-liste__remplissage schema__niveau--${etat.niveau}` }), Math.min(etat.part, 1) * 100)),
    sansValeur ? el("span", { class: "arbre-liste__manque" }, sansValeur) : null,
  );
}

function vueListe(racine, enfantsDe, mode) {
  const lignes = [];
  const parcourir = (noeud) => {
    lignes.push(ligneListe(noeud, mode, enfantsDe));
    for (const enfant of enfantsDe.get(noeud.code) ?? []) parcourir(enfant);
  };
  parcourir(racine);
  return el("div", { class: "arbre-liste" }, lignes);
}

export function vueSchema(arbre) {
  const racine = {
    code: null,
    racine: true,
    niveau: 0,
    nom: arbre.racine.nom || "Projet",
    cout: arbre.racine.cout_ht,
    depense: arbre.racine.depense_ht,
    budget: arbre.racine.budget_ht,
    depassement: arbre.racine.depassement_verrouille_ht,
  };
  // Une couleur par branche de premier niveau, dans la palette des blocs (neuf couleurs).
  const branches = new Map(arbre.ensembles.filter((e) => e.niveau === 1).map((e, i) => [e.code, (i % 9) + 1]));
  const noeuds = arbre.ensembles.map((e) => ({
    code: e.code,
    parent: e.parent_code,
    nom: e.nom,
    niveau: e.niveau,
    branche: branches.get(e.branche_code) ?? 1,
    cout: e.cumul.cout_ht,
    depense: e.cumul.depense_ht,
    budget: e.budget_ht,
    verrouille: Boolean(e.budget_verrouille),
    depassement: e.depassement_verrouille_ht,
    recus: e.cumul.nb_composants_recus,
    aAcheter: e.cumul.nb_composants_a_acheter,
    montagePct: e.cumul.avancement_montage_pct,
    statut: e.statut_montage,
  }));
  // L'API renvoie les ensembles dans l'ordre de l'arbre : les frères restent triés.
  const enfantsDe = new Map([[null, []]]);
  const connus = new Set(noeuds.map((n) => n.code));
  for (const n of noeuds) {
    const parent = connus.has(n.parent) ? n.parent : null;
    if (!enfantsDe.has(parent)) enfantsDe.set(parent, []);
    enfantsDe.get(parent).push(n);
  }
  const nbLignes = placer(racine, enfantsDe);
  const profondeur = Math.max(0, ...arbre.ensembles.map((e) => e.niveau));
  const largeurSvg = 2 * MARGE + (profondeur + 1) * LARGEUR + profondeur * ECART_COLONNES;
  const hauteur = 2 * MARGE + nbLignes * HAUTEUR + (nbLignes - 1) * ECART_LIGNES;

  const liens = [];
  for (const parent of [racine, ...noeuds]) {
    for (const enfant of enfantsDe.get(parent.code) ?? []) liens.push(lien(parent, enfant));
  }
  const dessiner = () =>
    svg(
      "svg",
      { class: "schema__dessin", width: largeurSvg, height: hauteur, viewBox: `0 0 ${largeurSvg} ${hauteur}`, role: "img", "aria-label": "Schéma de l'arborescence des ensembles" },
      liens,
      [racine, ...noeuds].map((n) => dessinerNoeud(n, modeCourant)),
    );
  // Bureau : le schéma ; téléphone : la liste en retrait (le CSS montre l'un ou l'autre).
  const zone = el("div", { class: "schema" });
  const liste = el("div", { class: "schema-liste" });
  const legende = el("div", { class: "schema__legende texte-petit" });
  const note = el("p", { class: "texte-doux texte-petit" });
  const rendre = () => {
    zone.replaceChildren(dessiner());
    liste.replaceChildren(vueListe(racine, enfantsDe, modeCourant));
    const a = attributDuMode(modeCourant);
    note.textContent = a
      ? `${a.libelle} cumulée avec les sous-ensembles, sur la quantité affectée ; la barre donne la part dans le parent. Le projet compte tout le besoin, ensembles ou non.`
      : "Chiffres cumulés avec les sous-ensembles. Un cadre rouge signale un parent dont les sous-ensembles verrouillés et les composants propres dépassent le budget.";
    legende.replaceChildren(
      ...(a ? [] : MODES[modeCourant].legende.map(([niveau, texte]) => el("span", { class: "schema__legende-item" }, el("span", { class: `schema__pastille schema__niveau--${niveau}` }), texte))),
    );
  };
  // Un attribut choisi lors d'une visite précédente attend ses chiffres : le budget d'abord.
  const modeVoulu = modeCourant;
  if (modeCourant.startsWith(PREFIXE_MODE)) modeCourant = "budget";
  const choisir = async (mode) => {
    const a = attributDuMode(mode);
    if (a) poserAttribut(racine, noeuds, await api.getAttributParEnsemble(a.code));
    modeCourant = mode;
    rendre();
  };
  const choix = el(
    "select",
    { class: "filtre", "aria-label": "Afficher", onchange: (e) => choisir(e.target.value).catch(afficherErreur) },
    Object.entries(MODES).map(([code, m]) => el("option", { value: code, selected: code === modeCourant }, m.titre)),
  );
  // Les attributs nombre actifs s'ajoutent au choix une fois chargés.
  chargerAttributs()
    .then((definitions) => {
      const nombres = definitions.filter((a) => a.actif && a.type === "nombre");
      if (!nombres.length) return;
      choix.append(el("optgroup", { label: "Attributs" }, nombres.map((a) => el("option", { value: `${PREFIXE_MODE}${a.code}` }, titreAttribut(a)))));
      if (!attributDuMode(modeVoulu)) return null;
      choix.value = modeVoulu;
      return choisir(modeVoulu);
    })
    .catch(afficherErreur);
  rendre();
  return el(
    "section",
    { class: "panneau" },
    note,
    el("div", { class: "filtres" }, el("label", { class: "filtre-case" }, "Afficher : ", choix), legende),
    zone,
    liste,
  );
}
