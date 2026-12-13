// Écran stock (#/stock) : l'état du stock groupé par emplacement (ou par bloc), avec un « − »
// et un « + » par ligne, le rangement en masse et le comptage d'un emplacement ; l'onglet
// Mouvements porte le journal (stock_mouvements.js).

import { api } from "../api.js";
import { aujourdhui, formatMontant, formatNombre, lireNombre } from "../format.js";
import { lienRoute, remplacerRoute } from "../router.js";
import { afficherAvertissements, afficherErreur, afficherInformation, classeBloc, el, masquerErreur, rangsBlocs } from "../ui.js";
import { vueMouvements } from "./stock_mouvements.js";
import { ouvrirFormulaireComplet, ouvrirGeste, ouvrirRangement } from "./stock_saisie.js";

const SANS_EMPLACEMENT = "";

let etat = null;

function adresse() {
  const p = { vue: etat.vue === "mouvements" ? "mouvements" : "", groupe: etat.groupe === "bloc" ? "bloc" : "", ...etat.filtres };
  remplacerRoute("/stock", Object.fromEntries(Object.entries(p).filter(([, v]) => v)));
}

// --- Groupes ---------------------------------------------------------------------------------

function correspond(ligne, recherche) {
  if (!recherche) return true;
  return [ligne.id, ligne.designation, ligne.emplacement, ligne.bloc_code].some((v) => (v ?? "").toLowerCase().includes(recherche));
}

// [{cle, titre, lignes}] : « Sans emplacement » en tête, puis par ordre alphabétique.
function groupes() {
  const recherche = etat.recherche.trim().toLowerCase();
  const parCle = new Map();
  const visible = (l) => l.stock_actuel !== 0 || (etat.comptage && etat.groupe !== "bloc" && (l.emplacement ?? SANS_EMPLACEMENT) === etat.comptage.cle);
  for (const ligne of etat.stock.filter((l) => visible(l) && correspond(l, recherche))) {
    const cle = etat.groupe === "bloc" ? ligne.bloc_code : ligne.emplacement ?? SANS_EMPLACEMENT;
    if (!parCle.has(cle)) parCle.set(cle, []);
    parCle.get(cle).push(ligne);
  }
  const cles = [...parCle.keys()].sort((a, b) =>
    etat.groupe === "bloc" ? (etat.rangs.get(a) ?? 99) - (etat.rangs.get(b) ?? 99) : (a === SANS_EMPLACEMENT) - (b === SANS_EMPLACEMENT) ? (a === SANS_EMPLACEMENT ? -1 : 1) : a.localeCompare(b, "fr"),
  );
  return cles.map((cle) => ({
    cle,
    titre: etat.groupe === "bloc" ? [etiquetteBloc(cle), " ", etat.nomsBlocs.get(cle) ?? ""] : cle || "Sans emplacement",
    lignes: parCle.get(cle).sort((a, b) => (a.designation ?? "").localeCompare(b.designation ?? "", "fr")),
  }));
}

function etiquetteBloc(code) {
  return el("span", { class: `etiquette-bloc ${classeBloc(etat.rangs.get(code) ?? 0)}` }, code);
}

// --- Lignes ----------------------------------------------------------------------------------

function caseLigne(ligne) {
  return el("input", {
    type: "checkbox",
    class: "stock-ligne__case si-ecriture",
    "aria-label": `Choisir ${ligne.id}`,
    checked: etat.selection.has(ligne.id),
    onchange: (e) => {
      if (e.target.checked) etat.selection.add(ligne.id);
      else etat.selection.delete(ligne.id);
      rendreEtat();
    },
  });
}

function nomLigne(ligne) {
  const precision = etat.groupe === "bloc" ? el("span", {}, ligne.emplacement ?? "Sans emplacement") : etiquetteBloc(ligne.bloc_code);
  return el(
    "div",
    { class: "stock-ligne__nom" },
    el("span", { class: "stock-ligne__designation", title: ligne.designation }, ligne.designation),
    el("span", { class: "stock-ligne__sous" }, el("a", { class: "code", href: lienRoute("/composants", { fiche: ligne.id }) }, ligne.id), precision),
  );
}

function gestes(ligne) {
  const ouvrir = (sens) => ouvrirGeste(ligne, sens, { ensembles: etat.ensembles, surEnregistrement: recharger });
  return el(
    "div",
    { class: "stock-ligne__gestes si-ecriture" },
    el("button", { type: "button", class: "stock-geste", "aria-label": `Sortir ${ligne.id}`, onclick: () => ouvrir("Sortie") }, "−"),
    el("button", { type: "button", class: "stock-geste", "aria-label": `Ajouter ${ligne.id}`, onclick: () => ouvrir("Entree") }, "+"),
  );
}

function ligneStock(ligne) {
  return el(
    "div",
    { class: `stock-ligne ${etat.selection.has(ligne.id) ? "stock-ligne--choisie" : ""}` },
    caseLigne(ligne),
    nomLigne(ligne),
    el("span", { class: "stock-ligne__qte" }, formatNombre(ligne.stock_actuel)),
    gestes(ligne),
  );
}

// --- Comptage d'un emplacement ----------------------------------------------------------------

function ligneComptee(ligne) {
  const ecart = el("span", { class: "stock-ecart" });
  const champ = el("input", { class: "stock-compte", type: "text", inputmode: "numeric", "aria-label": `Compté pour ${ligne.id}`, value: etat.comptage.valeurs.get(ligne.id) ?? "" });
  const majEcart = () => {
    const lue = lireNombre(champ.value);
    if (champ.value.trim() === "") etat.comptage.valeurs.delete(ligne.id);
    else etat.comptage.valeurs.set(ligne.id, champ.value);
    const valide = Number.isInteger(lue) && lue >= 0;
    const diff = valide ? lue - ligne.stock_actuel : null;
    ecart.textContent = diff === null ? (champ.value.trim() ? "?" : "") : diff === 0 ? "✓" : `${diff > 0 ? "+" : "−"}${formatNombre(Math.abs(diff))}`;
    ecart.className = `stock-ecart ${diff === 0 ? "texte-conforme" : diff === null ? "texte-alerte" : "texte-surveiller"}`;
    majBarreComptage();
  };
  champ.addEventListener("input", majEcart);
  queueMicrotask(majEcart);
  return el(
    "div",
    { class: "stock-ligne stock-ligne--comptage" },
    el("span"),
    el("div", { class: "stock-ligne__nom" },
      el("span", { class: "stock-ligne__designation", title: ligne.designation }, ligne.designation),
      el("span", { class: "stock-ligne__sous" }, el("span", { class: "code" }, ligne.id), `attendu ${formatNombre(ligne.stock_actuel)}`),
    ),
    champ,
    ecart,
  );
}

function bilanComptage() {
  const groupe = etat.stock.filter((l) => (l.emplacement ?? SANS_EMPLACEMENT) === etat.comptage.cle);
  let comptes = 0;
  let ecarts = 0;
  let invalides = 0;
  for (const ligne of groupe) {
    if (!etat.comptage.valeurs.has(ligne.id)) continue;
    const lue = lireNombre(etat.comptage.valeurs.get(ligne.id));
    if (!Number.isInteger(lue) || lue < 0) invalides += 1;
    else {
      comptes += 1;
      if (lue !== ligne.stock_actuel) ecarts += 1;
    }
  }
  return { total: groupe.length, comptes, ecarts, invalides };
}

function majBarreComptage() {
  const barre = etat.zoneEtat.querySelector(".stock-comptage__bilan");
  if (!barre) return;
  const b = bilanComptage();
  barre.textContent = `${b.comptes} compté${b.comptes > 1 ? "s" : ""} sur ${b.total} · ${b.ecarts} écart${b.ecarts > 1 ? "s" : ""}${b.invalides ? ` · ${b.invalides} illisible${b.invalides > 1 ? "s" : ""}` : ""}`;
}

async function validerComptage() {
  const b = bilanComptage();
  if (b.invalides) return afficherErreur("Une quantité comptée doit être un entier positif ou nul.");
  if (!b.comptes) return afficherErreur("Aucune quantité comptée : rien à enregistrer.");
  // Le stock lu au début du comptage : le serveur refuse si un mouvement est passé entre-temps.
  const comptes = [...etat.comptage.valeurs].map(([composant_id, texte]) => ({ composant_id, qte_comptee: lireNombre(texte), stock_lu: etat.comptage.lus.get(composant_id) }));
  try {
    const resultat = await api.inventorierStock({ date: aujourdhui(), comptes });
    masquerErreur();
    afficherAvertissements(resultat.avertissements);
    const n = resultat.mouvements.length;
    afficherInformation(n ? `Inventaire enregistré : ${n} mouvement${n > 1 ? "s" : ""} d'inventaire.` : "Inventaire enregistré : aucun écart.");
    etat.comptage = null;
    await recharger();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

// --- Rendu ------------------------------------------------------------------------------------

function boutonGroupe(groupe) {
  if (etat.groupe === "bloc" || etat.comptage) return null;
  if (groupe.cle === SANS_EMPLACEMENT) {
    return el("button", { type: "button", class: "bouton bouton--petit si-ecriture", onclick: () => {
      groupe.lignes.forEach((l) => etat.selection.add(l.id));
      rendreEtat();
    } }, "Ranger…");
  }
  return el("button", { type: "button", class: "bouton bouton--discret bouton--petit si-ecriture", onclick: () => {
    etat.selection.clear();
    const lus = new Map(etat.stock.filter((l) => (l.emplacement ?? SANS_EMPLACEMENT) === groupe.cle).map((l) => [l.id, l.stock_actuel]));
    etat.comptage = { cle: groupe.cle, valeurs: new Map(), lus };
    rendreEtat();
  } }, "Compter");
}

function sectionGroupe(groupe) {
  const enComptage = etat.comptage && etat.groupe !== "bloc" && etat.comptage.cle === groupe.cle;
  return el(
    "section",
    { class: `stock-groupe ${groupe.cle === SANS_EMPLACEMENT && etat.groupe !== "bloc" ? "stock-groupe--sans" : ""} ${enComptage ? "stock-groupe--comptage" : ""}` },
    el("div", { class: "stock-groupe__tete" },
      el("h2", {}, groupe.titre),
      el("span", { class: "texte-doux texte-petit" }, `${groupe.lignes.length} composant${groupe.lignes.length > 1 ? "s" : ""}`),
      enComptage ? el("span", { class: "stock-groupe__action texte-doux texte-petit" }, "Comptage en cours") : el("span", { class: "stock-groupe__action" }, boutonGroupe(groupe)),
    ),
    groupe.lignes.map((l) => (enComptage ? ligneComptee(l) : ligneStock(l))),
    enComptage
      ? el("div", { class: "stock-comptage" },
          el("span", { class: "stock-comptage__bilan" }),
          el("button", { type: "button", class: "bouton bouton--discret bouton--petit", onclick: () => {
            etat.comptage = null;
            rendreEtat();
          } }, "Abandonner"),
          el("button", { type: "button", class: "bouton bouton--petit", onclick: validerComptage }, "Valider l'inventaire"),
        )
      : null,
  );
}

function barreSelection() {
  if (!etat.selection.size) return null;
  const connus = [...new Set(etat.stock.map((l) => l.emplacement).filter(Boolean))].sort((a, b) => a.localeCompare(b, "fr"));
  return el(
    "div",
    { class: "stock-selection" },
    el("strong", {}, `${etat.selection.size} sélectionné${etat.selection.size > 1 ? "s" : ""}`),
    el("button", { type: "button", class: "bouton bouton--petit", onclick: () => ouvrirRangement([...etat.selection], connus, { surEnregistrement: async () => {
      etat.selection.clear();
      await recharger();
    } }) }, "Ranger dans…"),
    el("button", { type: "button", class: "bouton-lien", onclick: () => {
      etat.selection.clear();
      rendreEtat();
    } }, "Tout désélectionner"),
  );
}

function rendreEtat() {
  // Une sélection ne garde que les composants encore en stock.
  const presents = new Set(etat.stock.map((l) => l.id));
  [...etat.selection].filter((id) => !presents.has(id)).forEach((id) => etat.selection.delete(id));
  const liste = groupes();
  // Un seul groupe se centre sur une colonne ; la barre de sélection suit la largeur des groupes.
  etat.zoneEtat.className = `stock-etat ${liste.length === 1 ? "stock-etat--seul" : ""}`;
  etat.zoneEtat.replaceChildren(
    ...(etat.stock.some((l) => l.stock_actuel !== 0) || etat.comptage
      ? liste.length
        ? [el("div", { class: "stock-groupes" }, liste.map(sectionGroupe))]
        : [el("p", { class: "texte-doux" }, "Aucun composant ne correspond à la recherche.")]
      : [el("p", { class: "texte-doux" }, "Aucun composant en stock.")]),
    barreSelection() ?? [],
  );
}

function outilsEtat() {
  const recherche = el("input", { class: "champ stock-recherche", type: "search", placeholder: "Chercher un composant ou un emplacement", value: etat.recherche });
  recherche.addEventListener("input", () => {
    etat.recherche = recherche.value;
    rendreEtat();
  });
  const bouton = (cle, texte) =>
    el("button", { type: "button", class: `segmente__bouton ${etat.groupe === cle ? "segmente__bouton--actif" : ""}`, onclick: () => {
      etat.groupe = cle;
      etat.comptage = null;
      adresse();
      afficherContenu();
    } }, texte);
  return el("div", { class: "stock-outils" }, recherche, el("div", { class: "segmente" }, bouton("emplacement", "Par emplacement"), bouton("bloc", "Par bloc")));
}

function resume() {
  const valeur = etat.stock.reduce((s, l) => s + (l.valeur_ht ?? 0), 0);
  const n = etat.stock.filter((l) => l.stock_actuel !== 0).length;
  return el("span", { class: "stock-resume" }, el("strong", {}, formatNombre(n)), ` composant${n > 1 ? "s" : ""} en stock · `, el("strong", {}, formatMontant(valeur)), " HT");
}

function afficherContenu() {
  etat.entete.replaceChildren(
    el("div", { class: "titre-page" },
      el("div", { class: "titre-page__groupe" }, el("h1", {}, "Stock"), resume()),
      el("button", { type: "button", class: "bouton bouton--discret si-ecriture stock-formulaire", onclick: () => ouvrirFormulaireComplet({ composants: etat.composants, ensembles: etat.ensembles, surEnregistrement: recharger }) }, "Formulaire complet"),
    ),
    el("div", { class: "onglets" },
      ["etat", "mouvements"].map((vue) => el("button", { type: "button", class: `onglet ${etat.vue === vue ? "onglet--actif" : ""}`, onclick: () => {
        etat.vue = vue;
        adresse();
        afficherContenu();
      } }, vue === "etat" ? "État" : "Mouvements")),
    ),
  );
  if (etat.vue === "mouvements") {
    const vue = vueMouvements({ composants: etat.composants, ensembles: etat.ensembles, filtres: etat.filtres, surFiltre: adresse });
    etat.rechargerJournal = vue.recharger;
    etat.corps.replaceChildren(vue.element);
    vue.recharger().catch(afficherErreur);
  } else {
    etat.rechargerJournal = null;
    etat.corps.replaceChildren(outilsEtat(), etat.zoneEtat);
    rendreEtat();
  }
}

async function recharger() {
  etat.stock = await api.getStock();
  etat.entete.querySelector(".stock-resume")?.replaceWith(resume());
  if (etat.rechargerJournal) await etat.rechargerJournal();
  else rendreEtat();
}

export async function afficherStock(conteneur, parametres) {
  const [composants, ensembles, blocs, stock] = await Promise.all([api.getComposants({ tri: "id" }), api.getEnsembles(), api.getBlocs(), api.getStock()]);
  etat = {
    composants,
    ensembles,
    stock,
    rangs: rangsBlocs(blocs),
    nomsBlocs: new Map(blocs.map((b) => [b.code, b.nom])),
    vue: parametres.get("vue") === "mouvements" ? "mouvements" : "etat",
    groupe: parametres.get("groupe") === "bloc" ? "bloc" : "emplacement",
    recherche: "",
    selection: new Set(),
    comptage: null,
    rechargerJournal: null,
    filtres: {
      composant: parametres.get("composant") || "",
      type_mouvement: parametres.get("type_mouvement") || "",
      ensemble: parametres.get("ensemble") || "",
    },
    entete: el("div"),
    corps: el("div"),
    zoneEtat: el("div"),
  };
  // Un lien vers le journal filtré (fiche d'un composant, d'un ensemble) ouvre l'onglet Mouvements.
  if (Object.values(etat.filtres).some(Boolean)) etat.vue = "mouvements";
  conteneur.replaceChildren(etat.entete, etat.corps);
  afficherContenu();
}
