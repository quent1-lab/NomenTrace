// Planning du projet (#/planning) : arbre Pôle › Lot › Tâche › Sous-tâche à gauche, Gantt à
// droite. Une ligne repliée montre une seule barre de synthèse, du début de sa première tâche
// à la fin de sa dernière, remplie selon l'avancement pondéré par la durée ; dépliée, elle
// n'a pas de barre. Les pôles alternent deux fonds ; la vue se déplace dans le temps en
// glissant la souris sur le Gantt ou à la molette (Maj + molette, ou défilement horizontal). Retard, conflit « commence trop tôt », pièces attendues et réceptions
// prévues viennent du serveur, calculés à la date du jour. Au téléphone : « Mes tâches ».

import { api } from "../api.js";
import { formatDate } from "../format.js";
import { remplacerRoute } from "../router.js";
import { aPermission, nomEquipe, nomProjet, peutEcrire, reglagesImposes } from "../session.js";
import { afficherErreur, couleurCss, el, masquerErreur } from "../ui.js";
import { TAILLES, construireSvg, gabarit, telecharger } from "./planning_export.js";
import { ouvrirFicheTache, ouvrirNouvelleTache, ouvrirOrganisation, ouvrirElement } from "./planning_fiche.js";

const JOUR_MS = 86400000;
const LARGEUR_ARBRE = 392;
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const ZOOMS = [["semaine", "Semaine"], ["mois", "Mois"], ["periode", "Période"], ["projet", "Projet entier"]];
const MODES = [["poles", "Pôles"], ["lots", "Pôles et lots"], ["taches", "Jusqu’aux tâches"]];
const telephone = window.matchMedia("(max-width: 800px)");

let etat = null;

// --- Dates ------------------------------------------------------------------------------------

function jr(iso) {
  const [a, m, j] = iso.split("-").map(Number);
  return Date.UTC(a, m - 1, j) / JOUR_MS;
}

function versIso(n) {
  return new Date(n * JOUR_MS).toISOString().slice(0, 10);
}

function court(iso) {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

function pct(valeur) {
  return valeur === null || valeur === undefined ? "" : `${Math.round(valeur)} %`;
}

function initiales(nom) {
  return (nom ?? "").replace(/\./g, "").split(/\s+/).filter(Boolean).map((m) => m[0]).join("").slice(0, 3).toUpperCase();
}

// --- Données dérivées -------------------------------------------------------------------------

function indexer(donnees) {
  const membres = new Map(donnees.membres.map((m) => [m.id, m]));
  const taches = new Map();
  const parents = new Map();
  for (const pole of donnees.poles) {
    for (const lot of pole.lots) {
      for (const t of lot.taches) {
        taches.set(t.id, t);
        for (const s of t.sous_taches) {
          taches.set(s.id, s);
          parents.set(s.id, t);
        }
      }
    }
  }
  return { membres, taches, parents };
}

function couleurPole(pole, rang) {
  const rangBloc = pole.code_bloc ? etat.rangsBlocs.get(pole.code_bloc) : undefined;
  return couleurCss(`--bloc-${((rangBloc ?? rang) % 9) + 1}`);
}

// Une feuille passe les filtres ; un parent passe si une de ses feuilles passe.
function filtreActif() {
  const f = etat.filtres;
  return Boolean(f.personne || f.surveiller || f.sansTerminees);
}

function garde(noeud) {
  const enfants = noeud.lots ?? (noeud.taches ?? (noeud.sous_taches?.length ? noeud.sous_taches : null));
  // Un pôle ou un lot vide reste visible tant qu'aucun filtre ne trie les tâches.
  if (enfants) return enfants.length ? enfants.some(garde) : !filtreActif();
  const f = etat.filtres;
  if (f.sansTerminees && noeud.avancement >= 100) return false;
  const parent = etat.index.parents.get(noeud.id);
  if (f.personne) {
    const gens = [noeud.responsable_id, ...noeud.intervenants];
    if (parent) gens.push(parent.responsable_id, ...parent.intervenants);
    if (!gens.includes(f.personne)) return false;
  }
  if (f.surveiller) {
    const t = parent ?? noeud;
    if (!noeud.en_retard && !t.conflit && !t.attend_pieces && !noeud.conflit) return false;
  }
  return true;
}

function enfantsVisibles(noeud) {
  const enfants = noeud.lots ?? noeud.taches ?? noeud.sous_taches ?? [];
  return enfants.filter(garde);
}

// --- Échelle de temps ---------------------------------------------------------------------------

function vue() {
  const v = vueZoom();
  return { ...v, d0: v.d0 + etat.decalage };
}

function vueZoom() {
  const aujourdhui = jr(etat.donnees.date_du_jour);
  if (etat.zoom === "semaine") {
    const lundi = aujourdhui - ((new Date(aujourdhui * JOUR_MS).getUTCDay() + 6) % 7) - 7;
    return { d0: lundi, n: 35 };
  }
  if (etat.zoom === "mois") {
    const d = new Date(aujourdhui * JOUR_MS);
    const d0 = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - 1, 1) / JOUR_MS;
    return { d0, n: Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 2, 1) / JOUR_MS - d0 };
  }
  const periode = etat.donnees.periodes.find((p) => p.id === etat.periode);
  if (etat.zoom === "periode" && periode) return { d0: jr(periode.debut), n: jr(periode.fin) - jr(periode.debut) + 1 };
  const bornes = [etat.donnees.avancement?.debut, etat.donnees.avancement?.fin, ...etat.donnees.periodes.flatMap((p) => [p.debut, p.fin]), ...etat.donnees.jalons.map((j) => j.date)].filter(Boolean).map(jr);
  if (!bornes.length) return { d0: aujourdhui - 30, n: 120 };
  const d0 = Math.min(...bornes, aujourdhui) - 3;
  return { d0, n: Math.max(...bornes, aujourdhui) + 4 - d0 };
}

function echelle(largeur) {
  const v = vue();
  const ppj = largeur / v.n;
  const X = (j) => (j - v.d0) * ppj;
  const clip = (a, b) => {
    const x0 = Math.max(0, a);
    const x1 = Math.min(largeur, b);
    return x1 > x0 ? { x: x0, w: x1 - x0 } : null;
  };
  return { ...v, ppj, X, clip, largeur };
}

// --- Construction des lignes --------------------------------------------------------------------

// Feuilles visibles (tâches sans sous-tâche, sous-tâches) sous un nœud, filtres appliqués.
function feuillesVisibles(noeud) {
  const enfants = enfantsVisibles(noeud);
  if (!enfants.length) return noeud.lots || noeud.taches ? [] : [noeud];
  return enfants.flatMap(feuillesVisibles);
}

// Barre de synthèse d'une ligne repliée : du début de la première feuille visible à la fin de
// la dernière, avancement pondéré par la durée (même formule que les vues du serveur).
function synthese(noeud) {
  const datees = feuillesVisibles(noeud).filter((f) => f.debut && f.fin);
  if (!datees.length) return null;
  let duree = 0;
  let faite = 0;
  for (const f of datees) {
    const d = jr(f.fin) - jr(f.debut) + 1;
    duree += d;
    faite += (d * (f.avancement ?? 0)) / 100;
  }
  const debut = datees.map((f) => f.debut).sort()[0];
  const fin = datees.map((f) => f.fin).sort().at(-1);
  return { id: noeud.id, nom: noeud.nom, debut, fin, avancement: duree ? (faite / duree) * 100 : 0, synthese: true };
}

function segment(e, couleur, sousTache, haut, hauteur, avecPct) {
  if (!e.debut || !e.fin) return null;
  const xa = etat.e.X(jr(e.debut));
  const xb = etat.e.X(jr(e.fin) + 1);
  const c = etat.e.clip(xa, xb);
  if (!c) return null;
  const fait = Math.max(0, Math.min(100, ((xa + (xb - xa) * (e.avancement ?? 0) / 100 - c.x) / c.w) * 100));
  const nom = avecPct ? `${e.nom} · ${pct(e.avancement)}` : e.nom;
  return { e, x: c.x, w: Math.max(2, c.w - 2), haut, hauteur, couleur, sousTache, fait, nom, termine: (e.avancement ?? 0) >= 100 };
}

function idsTaches(noeud) {
  if (noeud.lots) return noeud.lots.flatMap(idsTaches);
  if (noeud.taches) return noeud.taches.map((t) => t.id);
  return [noeud.id];
}

function livraisonsDe(ids) {
  return etat.donnees.receptions.filter((r) => ids === null || r.taches.some((t) => ids.includes(t)));
}

// Noms des jalons du projet sur des rangs successifs pour qu'ils ne se chevauchent pas en vue
// large ; passé le dernier rang, le nom précédent du rang le plus libre est raccourci.
const RANGS_JALONS = 3;
const PAS_RANG_JALON = 18;
let mesureJalon = null;

function largeurNomJalon(nom) {
  mesureJalon ??= document.createElement("canvas").getContext("2d");
  mesureJalon.font = `11px ${getComputedStyle(document.body).fontFamily}`;
  return Math.ceil(mesureJalon.measureText(nom).width);
}

function placerJalons(jalons) {
  const { X, largeur } = etat.e;
  const places = jalons.map((j) => ({ j, x: X(jr(j.date)) })).filter((p) => p.x >= 0 && p.x <= largeur).sort((a, b) => a.x - b.x);
  const fins = [];
  const derniers = [];
  for (const p of places) {
    const w = largeurNomJalon(p.j.nom);
    // Nom à gauche du losange quand il ne tient pas à droite, au bord de la vue.
    p.gauche = largeur - p.x - 12 < w && p.x - 12 >= w;
    const debut = p.gauche ? p.x - 9 - w : p.x - 6;
    let rang = fins.findIndex((f) => f <= debut);
    if (rang < 0 && fins.length < RANGS_JALONS) rang = fins.length;
    if (rang < 0) {
      rang = fins.indexOf(Math.min(...fins));
      const prec = derniers[rang];
      if (!prec.gauche) prec.max = Math.max(0, debut - 4 - (prec.x + 9));
    }
    p.rang = rang;
    p.max = p.gauche ? w : Math.min(w, Math.max(0, largeur - p.x - 12));
    fins[rang] = p.gauche ? p.x + 6 : p.x + 9 + p.max + 8;
    derniers[rang] = p;
  }
  return { places, rangs: Math.max(1, fins.length) };
}

function construireLignes() {
  const lignes = [];
  const filtre = etat.filtres.pole || etat.filtres.personne || etat.filtres.surveiller || etat.filtres.sansTerminees;
  const poles = etat.donnees.poles.filter((p) => (!etat.filtres.pole || p.id === etat.filtres.pole) && garde(p));
  const visibles = poles.flatMap(idsTaches).filter((id) => garde(etat.index.taches.get(id)));
  const receptions = livraisonsDe(filtre ? visibles : null);
  if (receptions.some((r) => etat.e.clip(etat.e.X(jr(r.date_prevue)) - 6, etat.e.X(jr(r.date_prevue)) + 6))) {
    lignes.push({ type: "tete", nom: "Réceptions prévues", hauteur: 30, segments: [], livraisons: receptions, jalons: [] });
  }
  const jalonsProjet = etat.donnees.jalons.filter((j) => !j.pole_id);
  if (jalonsProjet.some((j) => etat.e.clip(etat.e.X(jr(j.date)) - 6, etat.e.X(jr(j.date)) + 6))) {
    const { places, rangs } = placerJalons(jalonsProjet);
    lignes.push({ type: "tete", nom: "Jalons du projet", hauteur: 30 + PAS_RANG_JALON * (rangs - 1), segments: [], livraisons: [], jalons: [], places });
  }
  poles.forEach((pole, rang) => ajouter(lignes, pole, 0, pole.couleur, rang % 2 === 1));
  return lignes;
}

function ouvert(noeud, niveau) {
  if (etat.bascule.has(noeud.id)) return etat.bascule.get(noeud.id);
  if (niveau === 0) return etat.mode !== "poles";
  if (niveau === 1) return etat.mode === "taches";
  return false;
}

function ajouter(lignes, noeud, niveau, couleur, bande) {
  const enfants = enfantsVisibles(noeud);
  const aEnfants = enfants.length > 0;
  const estOuvert = aEnfants && ouvert(noeud, niveau);
  let segments = [];
  let hauteur = 30;
  if (aEnfants && !estOuvert && niveau <= 1) {
    const total = synthese(noeud);
    const s = total ? segment(total, couleur, false, 4, 22, true) : null;
    segments = s ? [s] : [];
  } else if (!aEnfants || niveau >= 2) {
    const s = segment(noeud, couleur, niveau === 3, 4, 22, aEnfants);
    segments = s ? [s] : [];
  }
  const livraisons = estOuvert ? [] : livraisonsDe(idsTaches(noeud).filter((id) => etat.index.taches.has(id)));
  if (livraisons.length) {
    hauteur += 8;
    segments.forEach((s) => (s.haut += 8));
  }
  const niveaux = ["pole", "lot", "tache", "sous"];
  lignes.push({
    type: niveaux[niveau],
    noeud,
    niveau,
    couleur,
    bande,
    nom: noeud.nom,
    hauteur,
    aEnfants: aEnfants && niveau <= 2,
    ouvert: estOuvert,
    segments,
    livraisons,
    jalons: niveau === 0 ? etat.donnees.jalons.filter((j) => j.pole_id === noeud.id) : [],
  });
  if (estOuvert) enfants.forEach((e) => ajouter(lignes, e, niveau + 1, couleur, bande));
}

// --- Rendu du Gantt ---------------------------------------------------------------------------

function bouton(texte, actif, action, extra = {}) {
  return el("button", { type: "button", class: `segmente__bouton${actif ? " segmente__bouton--actif" : ""}`, "aria-pressed": actif ? "true" : "false", onclick: action, ...extra }, texte);
}

function barreOutils() {
  const periodes = etat.donnees.periodes;
  return el(
    "div",
    { class: "planning-outils" },
    el("div", { class: "segmente", role: "group", "aria-label": "Zoom" }, ZOOMS.map(([code, texte]) => bouton(texte, etat.zoom === code, () => changer({ zoom: code }), { disabled: code === "periode" && !periodes.length }))),
    etat.decalage
      ? el("button", { type: "button", class: "bouton bouton--petit bouton--discret", title: "Revenir à la vue d’origine du zoom", onclick: () => decaler(-etat.decalage) }, "Recentrer")
      : null,
    etat.zoom === "periode" && periodes.length
      ? el("div", { class: "segmente", role: "group", "aria-label": "Période" }, periodes.map((p) => bouton(p.nom, etat.periode === p.id, () => changer({ periode: p.id }))))
      : null,
    el("div", { class: "segmente", role: "group", "aria-label": "Dépliage" }, MODES.map(([code, texte]) => bouton(texte, etat.mode === code, () => { etat.bascule.clear(); changer({ mode: code }); }))),
  );
}

function choix(libelleTexte, options, valeur, surChangement) {
  const select = el("select", { class: "champ champ--compact", onchange: (e) => surChangement(e.target.value) }, options.map(([code, texte]) => el("option", { value: code, selected: code === valeur }, texte)));
  return el("label", { class: "planning-filtre" }, libelleTexte, select);
}

function bascule(texte, actif, action, aide) {
  return el("button", { type: "button", class: `bouton bouton--petit bouton--discret planning-bascule${actif ? " planning-bascule--active" : ""}`, "aria-pressed": actif ? "true" : "false", title: aide, onclick: action }, texte);
}

function barreFiltres() {
  const f = etat.filtres;
  const moi = etat.donnees.moi;
  const personnes = [["", "Tout le monde"], ...etat.donnees.membres.map((m) => [m.id, m.id === moi ? `${m.nom} (moi)` : m.nom])];
  const actif = f.pole || f.personne || f.surveiller || f.sansTerminees;
  return el(
    "div",
    { class: "planning-filtres" },
    choix("Pôle", [["", "Tous"], ...etat.donnees.poles.map((p) => [p.id, p.nom])], f.pole, (v) => filtrer({ pole: v })),
    choix("Personne", personnes, f.personne, (v) => filtrer({ personne: v })),
    moi ? bascule("Mes tâches", f.personne === moi, () => filtrer({ personne: f.personne === moi ? "" : moi }), "Responsable ou intervenant") : null,
    bascule("À surveiller", f.surveiller, () => filtrer({ surveiller: !f.surveiller }), "En retard, commence trop tôt ou pièces attendues"),
    bascule("Masquer les terminées", f.sansTerminees, () => filtrer({ sansTerminees: !f.sansTerminees }), "Tâches à 100 %"),
    actif ? el("button", { type: "button", class: "bouton-lien", onclick: () => filtrer({ pole: "", personne: "", surveiller: false, sansTerminees: false }) }, "Tout afficher") : null,
    el("span", { class: "planning-filtres__espace" }),
    legende(),
  );
}

function legende() {
  return el(
    "div",
    { class: "planning-legende" },
    el("span", {}, el("span", { class: "planning-losange" }), "Jalon"),
    el("span", {}, el("span", { class: "planning-legende__auj" }), "Aujourd’hui"),
    el("span", {}, iconeBoite("planning-boite planning-boite--a_temps"), "Réception prévue"),
    el("span", {}, el("span", { class: "planning-legende__conflit" }), "Commence trop tôt"),
  );
}

const SVG = "http://www.w3.org/2000/svg";

function iconeBoite(classe) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 12 12");
  svg.setAttribute("class", classe);
  svg.setAttribute("aria-hidden", "true");
  const chemin = document.createElementNS(SVG, "path");
  chemin.setAttribute("d", "M1.5 3.5 6 1l4.5 2.5v5L6 11 1.5 8.5z M1.5 3.5 6 6l4.5-2.5 M6 6v5");
  svg.append(chemin);
  return svg;
}

function chevron(ouvertOuNon) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 12 12");
  svg.setAttribute("aria-hidden", "true");
  const chemin = document.createElementNS(SVG, "path");
  chemin.setAttribute("d", ouvertOuNon ? "M2.5 4.5 6 8l3.5-3.5" : "M4.5 2.5 8 6l-3.5 3.5");
  svg.append(chemin);
  return svg;
}

function pastilles(ligne) {
  const t = ligne.noeud;
  if (!t || ligne.niveau < 2) return [];
  const liste = [];
  if (t.attend_pieces) liste.push(el("span", { class: "puce-planning puce-planning--pieces", title: `Pièces non reçues : ${t.pieces_manquantes.join(", ")}` }, "Pièces"));
  if (t.en_retard && !t.a_sous_taches) liste.push(el("span", { class: "puce-planning puce-planning--alerte", title: "Fin prévue dépassée, pas terminée" }, "En retard"));
  if (t.conflit) {
    const p = etat.index.taches.get(t.conflit.precedente_id);
    liste.push(el("span", { class: "puce-planning puce-planning--alerte", title: `Commence avant la fin de « ${p?.nom ?? t.conflit.precedente_id} » (${court(t.conflit.fin_precedente)}) : ${t.conflit.jours} j de chevauchement` }, "Trop tôt"));
  }
  return liste;
}

function celluleNom(ligne) {
  const noeud = ligne.noeud;
  const span = el("span", { class: "planning-nom__texte" }, ligne.nom);
  const conteneur = el("span", { class: "planning-nom", title: ligne.nom }, span);
  // Nom coupé : il défile au survol, de la longueur qui dépasse.
  requestAnimationFrame(() => {
    const depasse = span.scrollWidth - conteneur.clientWidth;
    if (depasse > 2) {
      span.classList.add("planning-nom__texte--defile");
      span.style.setProperty("--defile", `${-depasse - 6}px`);
    }
  });
  if (!noeud) return conteneur;
  return el("button", { type: "button", class: "planning-nom__bouton", onclick: () => ouvrirLigne(ligne) }, conteneur);
}

function ligneArbre(ligne) {
  const t = ligne.noeud;
  const responsable = t?.responsable_id ? etat.index.membres.get(t.responsable_id) : null;
  const classes = ["planning-ligne", `planning-ligne--${ligne.type}`];
  if (t && ligne.niveau >= 2 && (t.avancement ?? 0) >= 100) classes.push("planning-ligne--terminee");
  if (ligne.bande) classes.push("planning-ligne--bande");
  const div = el(
    "div",
    { class: classes.join(" ") },
    el(
      "span",
      { class: "planning-ligne__chevron" },
      ligne.aEnfants
        ? el("button", { type: "button", class: "bouton-icone bouton-icone--petit", "aria-label": `${ligne.ouvert ? "Replier" : "Déplier"} ${ligne.nom}`, "aria-expanded": ligne.ouvert ? "true" : "false", onclick: () => basculer(t.id, ligne.ouvert) }, chevron(ligne.ouvert))
        : null,
    ),
    ligne.niveau === 0 ? el("span", { class: "planning-pastille" }) : null,
    celluleNom(ligne),
    pastilles(ligne),
    el("span", { class: "planning-ligne__resp" }, responsable ? el("span", { class: `planning-initiales${responsable.id === etat.donnees.moi ? " planning-initiales--moi" : ""}`, title: responsable.nom }, initiales(responsable.nom)) : null),
    el("span", { class: `planning-ligne__pct${t && (t.a_sous_taches || ligne.niveau < 2) ? " planning-ligne__pct--calcule" : ""}` }, t ? pct(t.avancement) : ""),
  );
  div.style.height = `${ligne.hauteur}px`;
  div.style.paddingLeft = `${8 + (ligne.niveau ?? 0) * 16}px`;
  if (ligne.niveau === 0) div.querySelector(".planning-pastille").style.background = ligne.couleur;
  return div;
}

function barre(s) {
  const t = s.e;
  const enveloppe = el("div", { class: `planning-barre${s.termine ? " planning-barre--terminee" : ""}${t.conflit ? " planning-barre--conflit" : ""}`, title: `${t.nom}, du ${formatDate(t.debut)} au ${formatDate(t.fin)}, ${pct(t.avancement)}` });
  const piste = el("div", { class: "planning-barre__piste" });
  const fait = el("div", { class: "planning-barre__fait" });
  const texte = el("span", { class: "planning-barre__texte" }, t.attend_pieces ? iconeBoite("planning-boite planning-boite--pieces") : null, s.nom);
  // Même texte en clair sur la partie faite : lisible des deux côtés du remplissage.
  const texteClair = el("span", { class: "planning-barre__texte planning-barre__texte--clair", "aria-hidden": "true" }, t.attend_pieces ? iconeBoite("planning-boite planning-boite--pieces") : null, s.nom);
  texteClair.style.width = `${s.w}px`;
  fait.append(texteClair);
  piste.append(texte, fait);
  enveloppe.append(piste);
  Object.assign(enveloppe.style, { left: `${s.x}px`, width: `${s.w}px`, top: `${s.haut}px`, height: `${s.hauteur}px` });
  piste.style.background = s.sousTache ? couleurCss("--couleur-neutre-fond") : `${s.couleur}30`;
  fait.style.width = `${s.fait}%`;
  fait.style.background = s.sousTache ? `${s.couleur}aa` : s.couleur;
  // Nom coupé dans la barre : bulle du nom complet au survol, ancrée pour rester dans le Gantt.
  requestAnimationFrame(() => {
    if (texte.scrollWidth > texte.clientWidth + 1) {
      const bulle = el("span", { class: "planning-bulle" }, `${s.nom}, ${court(t.debut)} › ${court(t.fin)}`);
      if (s.x > etat.e.largeur - 260) bulle.classList.add("planning-bulle--droite");
      enveloppe.append(bulle);
    }
  });
  // Barre de synthèse d'un pôle ou d'un lot replié : un clic le déplie.
  enveloppe.addEventListener("click", () => (t.synthese ? basculer(t.id, false) : ouvrirFicheTache(t.id, contexteFiche())));
  return enveloppe;
}

function ligneTemps(ligne) {
  const div = el("div", { class: `planning-temps__ligne${ligne.bande ? " planning-temps__ligne--bande" : ""}` });
  div.style.height = `${ligne.hauteur}px`;
  ligne.segments.forEach((s) => div.append(barre(s)));
  for (const r of ligne.livraisons) {
    const x = etat.e.X(jr(r.date_prevue));
    if (x < 0 || x > etat.e.largeur) continue;
    const etats = { retard: "en retard, non reçue", apres_debut: "arrive après le début de la tâche", a_temps: "" };
    const marque = el("span", { class: "planning-reception", title: `${r.numero} (${r.fournisseur_nom ?? "sans fournisseur"}), réception prévue le ${formatDate(r.date_prevue)}${etats[r.etat] ? " : " + etats[r.etat] : ""}` }, iconeBoite(`planning-boite planning-boite--${r.etat}`));
    marque.style.left = `${x - 6}px`;
    div.append(marque);
  }
  for (const j of ligne.jalons) {
    const x = etat.e.X(jr(j.date));
    if (x < 0 || x > etat.e.largeur) continue;
    const losange = el("span", { class: "planning-losange planning-losange--gantt", title: `${j.nom}, ${formatDate(j.date)}${origine(j)}` });
    losange.style.left = `${x - 5}px`;
    losange.style.background = ligne.couleur;
    div.append(losange);
  }
  for (const p of ligne.places ?? []) {
    const titre = `${p.j.nom}, ${formatDate(p.j.date)}${origine(p.j)}`;
    const losange = el("span", { class: "planning-losange planning-losange--gantt", title: titre });
    losange.style.left = `${p.x - 5}px`;
    losange.style.top = `${9 + PAS_RANG_JALON * p.rang}px`;
    div.append(losange);
    if (p.max < 16) continue;
    const nom = el("span", { class: "planning-jalon__nom", title: titre }, p.j.nom);
    Object.assign(nom.style, { top: `${7 + PAS_RANG_JALON * p.rang}px`, maxWidth: `${p.max}px` });
    if (p.gauche) nom.style.right = `${etat.e.largeur - p.x + 9}px`;
    else nom.style.left = `${p.x + 9}px`;
    div.append(nom);
  }
  return div;
}

// Graduations de l'en-tête : semaines, ou mois coupés au bord de la vue.
function decoupage() {
  const { d0, n, X, clip, ppj } = etat.e;
  const liste = [];
  if (etat.zoom === "semaine") {
    for (let j = d0; j < d0 + n; j += 7) liste.push({ x: X(j), w: 7 * ppj, texte: `Sem. du ${court(versIso(j))}` });
    return liste;
  }
  const d = new Date(d0 * JOUR_MS);
  let a = d.getUTCFullYear();
  let m = d.getUTCMonth();
  for (;;) {
    const debut = Date.UTC(a, m, 1) / JOUR_MS;
    if (debut >= d0 + n) break;
    const c = clip(X(debut), X(Date.UTC(a, m + 1, 1) / JOUR_MS));
    if (c) liste.push({ ...c, texte: c.w < 28 ? "" : etat.zoom === "projet" || c.w < 90 ? MOIS_COURTS[m] : `${MOIS[m]} ${a}` });
    m += 1;
    if (m > 11) {
      m = 0;
      a += 1;
    }
  }
  return liste;
}

// Bulle d'un jalon ou d'une période posé par le dossier (PLA-04) : même dessin, origine dite.
function origine(element) {
  return element.du_dossier ? `\nPosé par le dossier « ${reglagesImposes() ?? etat.donnees.dossier_planning} »` : "";
}

function entete() {
  const bandes = el("div", { class: "planning-entete__bandes" });
  etat.donnees.periodes.forEach((p, i) => {
    const c = etat.e.clip(etat.e.X(jr(p.debut)), etat.e.X(jr(p.fin) + 1));
    if (!c) return;
    const b = el("div", { class: `planning-entete__periode${i % 2 ? "" : " planning-entete__periode--paire"}`, title: `${p.nom}, du ${formatDate(p.debut)} au ${formatDate(p.fin)}${origine(p)}` }, p.nom);
    Object.assign(b.style, { left: `${c.x}px`, width: `${c.w}px` });
    bandes.append(b);
  });
  const graduations = el("div", { class: "planning-entete__graduations" });
  for (const gr of decoupage()) {
    const g = el("div", { class: "planning-entete__graduation" }, gr.texte);
    Object.assign(g.style, { left: `${gr.x}px`, width: `${gr.w}px` });
    graduations.append(g);
  }
  const tempsEntete = el("div", { class: "planning-entete__temps" }, bandes, graduations);
  tempsEntete.style.width = `${etat.e.largeur}px`;
  tempsEntete.style.flex = "none";
  return el("div", { class: "planning-entete" }, el("div", { class: "planning-entete__arbre" }, el("span", { class: "planning-entete__nom" }, "Pôle, lot, tâche"), el("span", { class: "planning-ligne__resp", title: "Responsable" }, "Resp."), el("span", { class: "planning-ligne__pct" }, "Av.")), tempsEntete);
}

function fondTemps() {
  const fond = el("div", { class: "planning-temps__fond" });
  etat.donnees.periodes.forEach((p, i) => {
    const c = etat.e.clip(etat.e.X(jr(p.debut)), etat.e.X(jr(p.fin) + 1));
    if (!c) return;
    const b = el("div", { class: `planning-temps__periode${i % 2 ? "" : " planning-temps__periode--paire"}` });
    Object.assign(b.style, { left: `${c.x}px`, width: `${c.w}px` });
    fond.append(b);
  });
  const x = etat.e.X(jr(etat.donnees.date_du_jour));
  if (x >= 0 && x <= etat.e.largeur) {
    const trait = el("div", { class: "planning-temps__aujourdhui" });
    trait.style.left = `${x}px`;
    fond.append(trait);
  }
  return fond;
}

function rendreGantt() {
  const zone = etat.zoneGantt;
  const largeur = Math.max(320, Math.floor(zone.clientWidth - LARGEUR_ARBRE - 2));
  etat.e = echelle(largeur);
  const lignes = construireLignes();
  const arbre = el("div", { class: "planning-arbre" }, lignes.map(ligneArbre));
  const temps = el("div", { class: "planning-temps" }, fondTemps(), lignes.map(ligneTemps));
  temps.style.width = `${largeur}px`;
  glisserDansLeTemps(temps);
  const vide = !etat.donnees.poles.length
    ? el("p", { class: "texte-doux planning-vide" }, "Le planning est vide. ", aPermission("planning") ? el("button", { type: "button", class: "bouton-lien", onclick: () => ouvrirOrganisation(contexteFiche()) }, "Organiser les pôles et les lots") : "Un administrateur ou la permission planning l’organise.")
    : !lignes.some((l) => l.noeud)
      ? el("p", { class: "texte-doux planning-vide" }, "Aucune tâche ne répond aux filtres.")
      : null;
  zone.replaceChildren(...[entete(), el("div", { class: "planning-corps" }, arbre, temps), vide].filter(Boolean));
}

// --- Déplacement dans le temps ----------------------------------------------------------------

// Glisser la souris sur le Gantt (hors d'une barre) ou faire défiler à l'horizontale décale
// la vue d'autant de jours ; « Aujourd'hui » la recentre. Le décalage n'est pas mémorisé.
function decaler(jours) {
  const arrondi = Math.round(jours);
  if (!arrondi) return 0;
  etat.decalage += arrondi;
  rendreGantt();
  etat.zoneOutils.replaceChildren(barreOutils());
  return arrondi;
}

function glisserDansLeTemps(temps) {
  temps.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest(".planning-barre, .planning-reception, .planning-losange")) return;
    e.preventDefault();
    let origine = e.clientX;
    let image = null;
    temps.classList.add("planning-temps--glisse");
    const bouger = (m) => {
      if (image) return;
      image = requestAnimationFrame(() => {
        image = null;
        const jours = decaler((origine - m.clientX) / etat.e.ppj);
        origine -= jours * etat.e.ppj;
      });
    };
    const lacher = () => {
      window.removeEventListener("pointermove", bouger);
      window.removeEventListener("pointerup", lacher);
      document.querySelector(".planning-temps")?.classList.remove("planning-temps--glisse");
    };
    window.addEventListener("pointermove", bouger);
    window.addEventListener("pointerup", lacher);
  });
  temps.addEventListener(
    "wheel",
    (e) => {
      const dx = e.shiftKey ? e.deltaY || e.deltaX : e.deltaX;
      if (!dx || (Math.abs(e.deltaX) < Math.abs(e.deltaY) && !e.shiftKey)) return;
      e.preventDefault();
      etat.molette = (etat.molette ?? 0) + dx / etat.e.ppj;
      const jours = decaler(etat.molette);
      etat.molette -= jours;
    },
    { passive: false },
  );
}

// --- Téléphone : Mes tâches ---------------------------------------------------------------------

function feuilles() {
  const liste = [];
  for (const t of etat.index.taches.values()) {
    if (t.a_sous_taches) continue;
    liste.push(t);
  }
  return liste;
}

function rendreTelephone(conteneur) {
  const moi = etat.donnees.moi;
  // Sans choix fait ici, ses propres tâches ; « Tout le monde » est un choix, retenu à part.
  const personne = etat.filtres.personne || (etat.toutLeMonde ? "" : moi) || "";
  const aujourdhui = jr(etat.donnees.date_du_jour);
  const groupes = [["En retard", []], ["Échéance cette semaine", []], ["Échéance ce mois-ci", []], ["Plus tard", []]];
  for (const t of feuilles()) {
    if (t.avancement >= 100) continue;
    const parent = etat.index.parents.get(t.id);
    const gens = [t.responsable_id, ...t.intervenants, ...(parent ? [parent.responsable_id, ...parent.intervenants] : [])];
    if (personne && !gens.includes(personne)) continue;
    const fin = jr(t.fin);
    const rang = t.en_retard ? 0 : fin - aujourdhui <= 7 ? 1 : fin - aujourdhui <= 31 ? 2 : 3;
    groupes[rang][1].push(t);
  }
  const personnes = [["", "Tout le monde"], ...etat.donnees.membres.map((m) => [m.id, m.id === moi ? `${m.nom} (moi)` : m.nom])];
  conteneur.replaceChildren(
    el("div", { class: "titre-page" }, el("h1", {}, moi && personne === moi ? "Mes tâches" : "Tâches")),
    choix("Personne", personnes, personne, (v) => {
      etat.toutLeMonde = !v;
      filtrer({ personne: v });
    }),
    ...groupes.filter(([, liste]) => liste.length).map(([titre, liste]) =>
      el("section", { class: "planning-mobile__groupe" }, el("h2", { class: titre === "En retard" ? "texte-alerte" : "" }, titre), liste.sort((a, b) => a.fin.localeCompare(b.fin)).map(carteTache)),
    ),
    groupes.every(([, liste]) => !liste.length) ? el("p", { class: "texte-doux" }, "Aucune tâche en cours.") : "",
    el("p", { class: "texte-doux texte-petit planning-mobile__note" }, "Le Gantt complet s’ouvre sur ordinateur."),
  );
}

function cheminDe(t) {
  for (const pole of etat.donnees.poles) {
    for (const lot of pole.lots) {
      if (lot.id === t.lot_id) {
        const parent = etat.index.parents.get(t.id);
        return { texte: [pole.nom, lot.nom, parent?.nom].filter(Boolean).join(" › "), couleur: pole.couleur };
      }
    }
  }
  return { texte: "", couleur: couleurCss("--couleur-neutre") };
}

function carteTache(t) {
  const { texte, couleur } = cheminDe(t);
  const peut = aPermission("planning") || [t.responsable_id, ...t.intervenants].includes(etat.donnees.moi);
  const carte = el(
    "article",
    { class: "planning-carte" },
    el("span", { class: "texte-doux texte-petit" }, texte),
    el("button", { type: "button", class: "planning-carte__nom", onclick: () => ouvrirFicheTache(t.id, contexteFiche()) }, t.nom),
    el("span", { class: "texte-doux texte-petit" }, `${court(t.debut)} › ${court(t.fin)}`),
    el("div", { class: "planning-carte__puces" }, pastilles({ noeud: t, niveau: 2 })),
    peutEcrire() && peut
      ? el("div", { class: "planning-carte__avancement", role: "group", "aria-label": `Avancement de ${t.nom}` }, [0, 25, 50, 75, 100].map((v) => bouton(`${v} %`, Math.round(t.avancement) === v, () => regler(t.id, v))))
      : el("span", { class: "texte-petit" }, `Avancement ${pct(t.avancement)}`),
  );
  carte.style.borderLeftColor = couleur;
  return carte;
}

async function regler(identifiant, avancement) {
  try {
    await api.patchTache(identifiant, { avancement });
    masquerErreur();
    await recharger();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

// --- État, navigation -------------------------------------------------------------------------

function contexteFiche() {
  return { donnees: etat.donnees, index: etat.index, recharger, rangsBlocs: etat.rangsBlocs };
}

function ouvrirLigne(ligne) {
  if (ligne.niveau >= 2) ouvrirFicheTache(ligne.noeud.id, contexteFiche());
  else ouvrirElement(ligne.niveau === 0 ? "poles" : "lots", ligne.noeud, contexteFiche());
}

function basculer(id, etaitOuvert) {
  etat.bascule.set(id, !etaitOuvert);
  rendre();
}

function memoriser() {
  const f = etat.filtres;
  remplacerRoute("/planning", { zoom: etat.zoom, periode: etat.periode, mode: etat.mode, pole: f.pole, personne: f.personne, surveiller: f.surveiller ? 1 : "", sans_terminees: f.sansTerminees ? 1 : "" });
}

function changer(modifs) {
  // Un autre zoom ou une autre période repart de sa vue d'origine.
  if ("zoom" in modifs || "periode" in modifs) etat.decalage = 0;
  Object.assign(etat, modifs);
  memoriser();
  rendre();
}

function filtrer(modifs) {
  Object.assign(etat.filtres, modifs);
  memoriser();
  rendre();
}

function rendre() {
  if (telephone.matches) {
    rendreTelephone(etat.conteneur);
    return;
  }
  if (!etat.conteneur.contains(etat.zoneGantt)) {
    etat.zoneGantt = el("section", { class: "planning-gantt", "aria-label": "Gantt" });
    etat.conteneur.replaceChildren(etat.zoneTitre, etat.zoneOutils, etat.zoneFiltres, etat.zoneGantt);
  }
  const av = etat.donnees.avancement?.avancement;
  etat.zoneTitre.querySelector(".planning-titre__avancement").textContent = av === null || av === undefined ? "" : `Avancement du projet ${pct(av)}`;
  etat.zoneOutils.replaceChildren(barreOutils());
  etat.zoneFiltres.replaceChildren(barreFiltres());
  rendreGantt();
}

async function recharger() {
  try {
    const donnees = await api.getPlanning();
    donnees.poles.forEach((p, rang) => (p.couleur = couleurPole(p, rang)));
    etat.donnees = donnees;
    etat.index = indexer(donnees);
    if (!donnees.periodes.some((p) => p.id === etat.periode)) {
      const courante = donnees.periodes.find((p) => p.debut <= donnees.date_du_jour && donnees.date_du_jour <= p.fin);
      etat.periode = (courante ?? donnees.periodes[0])?.id ?? "";
    }
    if (etat.zoom === "periode" && !donnees.periodes.length) etat.zoom = "projet";
    rendre();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

// --- Export en image ----------------------------------------------------------------------------

const choixExport = { format: "png", taille: "a4" };

function nomFichier(projet) {
  const base = (projet || "projet").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `planning-${base || "projet"}-${etat.donnees.date_du_jour}-${choixExport.taille}`;
}

function sousTitre() {
  const f = etat.filtres;
  const fin = versIso(etat.e.d0 + etat.e.n - 1);
  const periode = etat.zoom === "periode" ? etat.donnees.periodes.find((p) => p.id === etat.periode) : null;
  const zoom = periode ? `Période ${periode.nom}` : `Zoom ${ZOOMS.find(([c]) => c === etat.zoom)[1].toLowerCase()}`;
  const filtres = [
    f.pole ? `pôle ${etat.donnees.poles.find((p) => p.id === f.pole)?.nom ?? ""}` : "",
    f.personne ? `personne ${etat.index.membres.get(f.personne)?.nom ?? ""}` : "",
    f.surveiller ? "à surveiller" : "",
    f.sansTerminees ? "terminées masquées" : "",
  ].filter(Boolean);
  const av = etat.donnees.avancement?.avancement;
  return [
    `Au ${formatDate(etat.donnees.date_du_jour)}`,
    av === null || av === undefined ? "" : `avancement du projet ${pct(av)}`,
    `${zoom}, du ${formatDate(versIso(etat.e.d0))} au ${formatDate(fin)}`,
    MODES.find(([c]) => c === etat.mode)[1],
    filtres.length ? `Filtres : ${filtres.join(", ")}` : "",
  ].filter(Boolean).join(" · ");
}

// Redessine la vue affichée à la largeur de la taille choisie, sans toucher à l'écran.
async function exporter() {
  const ecran = etat.e;
  const { arbre, temps } = gabarit(choixExport.taille, ecran.largeur);
  try {
    etat.e = echelle(temps);
    const projet = [nomProjet(), nomEquipe()].filter(Boolean).join(" · ");
    const dessin = construireSvg({
      lignes: construireLignes(),
      e: etat.e,
      graduations: decoupage(),
      donnees: etat.donnees,
      index: etat.index,
      arbre,
      mm: TAILLES[choixExport.taille].mm,
      titre: projet ? `Planning · ${projet}` : "Planning",
      sousTitre: sousTitre(),
      jr,
      pct,
      initiales,
    });
    const nom = nomFichier(projet);
    await telecharger(dessin, choixExport.format, choixExport.taille, nom);
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
  } finally {
    etat.e = ecran;
  }
}

function menuExport() {
  const liste = el("div", { class: "menu-plus__liste planning-export" });
  const menu = el("details", { class: "menu-plus" }, el("summary", { class: "bouton bouton--discret", title: "Image de la vue affichée" }, "Exporter"), liste);
  const remplir = () => {
    liste.replaceChildren(
      el("span", { class: "texte-petit texte-doux" }, "Format"),
      el("div", { class: "segmente", role: "group", "aria-label": "Format" }, [["png", "PNG"], ["svg", "SVG"]].map(([code, texte]) => bouton(texte, choixExport.format === code, () => { choixExport.format = code; remplir(); }))),
      el("span", { class: "texte-petit texte-doux" }, "Taille"),
      el("div", { class: "segmente", role: "group", "aria-label": "Taille" }, Object.entries(TAILLES).map(([code, t]) => bouton(t.libelle, choixExport.taille === code, () => { choixExport.taille = code; remplir(); }))),
      el("span", { class: "texte-petit texte-doux" }, "La vue affichée : zoom, dépliage et filtres."),
      el("button", { type: "button", class: "bouton", onclick: async () => { menu.open = false; await exporter(); } }, "Télécharger"),
    );
  };
  remplir();
  return menu;
}

function titre() {
  return el(
    "div",
    { class: "titre-page planning-titre" },
    el("div", { class: "planning-titre__gauche" }, el("h1", {}, "Planning"), el("span", { class: "texte-doux texte-petit planning-titre__avancement" })),
    el(
      "div",
      { class: "planning-titre__actions" },
      menuExport(),
      el("button", { type: "button", class: "bouton bouton--discret si-planning", onclick: () => ouvrirOrganisation(contexteFiche()) }, "Organiser"),
      el("button", { type: "button", class: "bouton bouton--discret si-planning", onclick: () => ouvrirElement("jalons", null, contexteFiche()) }, "Nouveau jalon"),
      el("button", { type: "button", class: "bouton si-planning", onclick: () => ouvrirNouvelleTache(contexteFiche()) }, "Nouvelle tâche"),
    ),
  );
}

let surRedimension = null;

export async function afficherPlanning(conteneur, parametres) {
  const blocs = await api.getBlocs();
  const tries = [...blocs].sort((a, b) => a.ordre - b.ordre || a.code.localeCompare(b.code));
  const page = el("div", { class: "planning-page" });
  conteneur.replaceChildren(page);
  etat = {
    conteneur: page,
    zoom: parametres.get("zoom") || "periode",
    periode: parametres.get("periode") || "",
    mode: parametres.get("mode") || "lots",
    decalage: 0,
    bascule: new Map(),
    filtres: {
      pole: parametres.get("pole") || "",
      personne: parametres.get("personne") || "",
      surveiller: parametres.get("surveiller") === "1",
      sansTerminees: parametres.get("sans_terminees") === "1",
    },
    rangsBlocs: new Map(tries.map((b, rang) => [b.code, rang])),
    zoneTitre: titre(),
    zoneOutils: el("div"),
    zoneFiltres: el("div"),
    zoneGantt: null,
  };
  if (surRedimension) window.removeEventListener("resize", surRedimension);
  let minuterie = null;
  surRedimension = () => {
    clearTimeout(minuterie);
    minuterie = setTimeout(() => {
      if (etat?.donnees && etat.conteneur.isConnected && location.hash.startsWith("#/planning")) rendre();
    }, 150);
  };
  window.addEventListener("resize", surRedimension);
  await recharger();
}
