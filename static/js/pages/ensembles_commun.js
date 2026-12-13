// Éléments partagés par la vue d'ensemble et le détail d'un ensemble.

import { api } from "../api.js";
import { formatMarge, formatMontant, formatNombre, formatPourcent, libelle, niveauMarge, situationBudget } from "../format.js";
import { champChoix, champNombre, champTexte, champZone, ligneChamp, lireFormulaire, suivreModifications } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { aPermission, estAdmin } from "../session.js";
import { afficherErreur, classeBloc, el, largeur, masquerErreur } from "../ui.js";
import { STATUTS_MONTAGE } from "../valeurs.js";

// Barre segmentée : part de chaque bloc dans l'ensemble. Sur le coût HT, ou sur le nombre
// de pièces quand rien n'est chiffré (composants fournis ou prix manquants).
export function barreRepartition(lignes, rangs) {
  if (!lignes.length) return el("p", { class: "texte-doux repartition__vide" }, "Aucun composant affecté.");
  const totalCout = lignes.reduce((s, r) => s + r.cout_ht, 0);
  const surCout = totalCout > 0;
  const total = surCout ? totalCout : lignes.reduce((s, r) => s + r.nb_pieces, 0);
  const segments = lignes.map((r) => {
    const segment = el("div", {
      class: `repartition__segment ${classeBloc(rangs.get(r.bloc_code) ?? 0)}`,
      title: `${r.bloc_code} : ${surCout ? formatMontant(r.cout_ht) : `${r.nb_pieces} pièce(s)`}`,
    });
    return largeur(segment, (100 * (surCout ? r.cout_ht : r.nb_pieces)) / total);
  });
  const legende = lignes.map((r) =>
    el(
      "span",
      { class: "repartition__legende-item" },
      el("span", { class: `repartition__pastille ${classeBloc(rangs.get(r.bloc_code) ?? 0)}` }),
      `${r.bloc_code} ${surCout ? formatPourcent((100 * r.cout_ht) / totalCout, 0) : `${r.nb_pieces} pc`}`,
    ),
  );
  return el(
    "div",
    { class: "repartition" },
    el("div", { class: "repartition__barre" }, segments),
    el("div", { class: "repartition__legende" }, legende, el("span", { class: "texte-doux" }, surCout ? "(sur le coût HT)" : "(sur les pièces, rien n'est chiffré)")),
  );
}

export function barreProgression(libelleTexte, valeur, total, vide) {
  const pourcent = total > 0 ? (100 * valeur) / total : 0;
  return el(
    "div",
    { class: "progression" },
    el(
      "div",
      { class: "carte__avancement-libelle" },
      el("span", {}, libelleTexte),
      el("span", {}, total > 0 ? `${formatNombre(valeur)} / ${formatNombre(total)}` : vide),
    ),
    el("div", { class: "barre" }, largeur(el("div", { class: "barre__remplissage" }), pourcent)),
  );
}

// Montant d'un ensemble, signalé partiel s'il manque des prix. Le coût matière compte toutes
// les pièces affectées ; la dépense (champ « depense_ht ») déduit le stock interne et compte les
// pièces achetées au prix moyen prévu (devis pour la part commandée, relevé pour le reste).
export function texteCout(ensemble, champ = "cout_ht") {
  const partiel = ensemble.nb_lignes_non_chiffrees > 0;
  return [
    formatMontant(ensemble[champ]),
    partiel ? el("span", { class: "a-chiffrer", title: `${ensemble.nb_lignes_non_chiffrees} composant(s) à acheter sans prix` }, " (partiel)") : null,
  ];
}

export function texteDepense(ensemble) {
  return texteCout(ensemble, "depense_ht");
}

// Sélecteur du statut de montage, enregistré dès qu'il change.
export function selectStatutMontage(ensemble, surChangement) {
  if (!aPermission("ensembles")) return el("span", {}, libelle(ensemble.statut_montage));
  const select = el("select", { class: "filtre", "aria-label": "Statut de montage" });
  for (const statut of STATUTS_MONTAGE) {
    select.append(el("option", { value: statut, selected: statut === ensemble.statut_montage }, libelle(statut)));
  }
  select.addEventListener("click", (e) => e.stopPropagation());
  select.addEventListener("change", async () => {
    select.disabled = true;
    try {
      await api.patchEnsemble(ensemble.code, { statut_montage: select.value });
      masquerErreur();
      await surChangement();
    } catch (erreur) {
      select.value = ensemble.statut_montage;
      select.disabled = false;
      afficherErreur(erreur);
    }
  });
  return select;
}

// --- Budget d'ensemble -------------------------------------------------------------------------

const SVG = "http://www.w3.org/2000/svg";
// Tracé du cadenas (grille 24 × 24), partagé avec le schéma.
export const TRACE_CADENAS = ["M7 11V8a5 5 0 0 1 10 0v3", "M5 11h14v10H5z"];

// Cadenas d'un budget verrouillé, à la place d'une étiquette.
export function cadenas(titre = "Budget verrouillé : il garde le montant saisi") {
  const icone = document.createElementNS(SVG, "svg");
  icone.setAttribute("class", "icone icone--cadenas");
  icone.setAttribute("viewBox", "0 0 24 24");
  icone.setAttribute("role", "img");
  icone.setAttribute("aria-label", titre);
  const infobulle = document.createElementNS(SVG, "title");
  infobulle.textContent = titre;
  icone.append(infobulle);
  for (const d of TRACE_CADENAS) {
    const trace = document.createElementNS(SVG, "path");
    trace.setAttribute("d", d);
    icone.append(trace);
  }
  return icone;
}

// Budget calculé (ou verrouillé) d'un ensemble, avec la mention du verrou.
export function texteBudget(ensemble) {
  if (ensemble.budget_ht === null || ensemble.budget_ht === undefined) {
    return el("span", { class: "texte-doux", title: "Aucun budget projet défini dans les paramètres" }, "non défini");
  }
  return [
    formatMontant(ensemble.budget_ht),
    ensemble.budget_verrouille ? cadenas() : null,
  ];
}

// Colonnes « Marge » : budget − montant cumulé, négative en cas de dépassement.
export function texteMarge(ecart) {
  if (ecart === null || ecart === undefined) return "";
  return el("span", { class: `ecart--${niveauMarge(ecart)}` }, formatMarge(ecart));
}

// Marge restante ou dépassement d'un ensemble, avec son titre : [titre, valeur]. Le budget
// se compare d'abord à ce qui reste à dépenser ; `sur = "cout"` le compare au coût matière.
export function situationEnsemble(ensemble, sur = "depense") {
  const ecart = sur === "cout" ? ensemble.ecart_budget_ht : ensemble.ecart_depense_ht;
  const s = situationBudget(ecart, ensemble.budget_ht);
  const texte = s.pourcent ? `${s.montant} (${s.pourcent})` : s.montant;
  const titre = sur === "cout" ? `${s.titre} sur le coût matière` : s.titre;
  return [titre, el("span", { class: `ecart--${s.niveau}` }, texte)];
}

// Alerte portée par un parent dont les sous-ensembles verrouillés dépassent le budget.
export function alerteDepassement(depassement, classe = "") {
  if (!depassement) return null;
  return el(
    "p",
    { class: `texte-alerte texte-petit ${classe}` },
    `Sous-ensembles verrouillés et composants propres dépassent ce budget de ${formatMontant(depassement)} : les autres sous-ensembles reçoivent 0.`,
  );
}

// --- Formulaire -------------------------------------------------------------------------------

const DESCRIPTION = { nom: "texte", ordre: "entier", description: "texte", responsable: "texte", parent_code: "choix", budget_cible_ht: "montant" };
const LIBELLES = { ordre: "Ordre d'affichage", budget_cible_ht: "Budget cible HT" };

// L'ensemble et ses descendants : aucun d'eux ne peut devenir son parent.
function exclus(ensembles, code) {
  const resultat = new Set([code]);
  let ajout = true;
  while (ajout) {
    ajout = false;
    for (const e of ensembles) {
      if (!resultat.has(e.code) && resultat.has(e.parent_code)) {
        resultat.add(e.code);
        ajout = true;
      }
    }
  }
  return resultat;
}

function choixParent(ensembles, ensemble, parentInitial) {
  const interdits = ensemble ? exclus(ensembles, ensemble.code) : new Set();
  const options = ensembles
    .filter((e) => !interdits.has(e.code))
    .map((e) => [e.code, `${"\u2003".repeat(e.niveau - 1)}${e.nom} (${e.code})`]);
  return champChoix("parent_code", options, ensemble ? ensemble.parent_code : parentInitial, { vide: "Aucun (premier niveau)" });
}

/** Panneau de création (ensemble absent) ou de modification d'un ensemble. */
export async function ouvrirFormulaireEnsemble({ ensemble = null, ordreSuggere = 1, parentInitial = null, surEnregistre }) {
  const creation = ensemble === null;
  const ensembles = await api.getEnsembles();
  const code = champTexte("code", ensemble?.code ?? "", { disabled: !creation, maxlength: "20", autocomplete: "off" });
  code.addEventListener("input", () => {
    code.value = code.value.toUpperCase().replace(/[^A-Z0-9-]/g, "");
  });
  const budget = champNombre("budget_cible_ht", ensemble?.budget_cible_ht ?? null, 2);
  const verrou = el("input", { type: "checkbox", name: "budget_verrouille", checked: Boolean(ensemble?.budget_verrouille) });
  // Verrouiller sans montant saisi : on part du budget calculé actuel.
  verrou.addEventListener("change", () => {
    if (verrou.checked && !budget.value.trim() && ensemble?.budget_ht != null) budget.value = formatNombre(ensemble.budget_ht, 2);
  });
  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    ligneChamp("Code", code, { requis: true, aide: creation ? "Majuscules, chiffres et tirets, sans espace. Il ne pourra plus être modifié." : "Le code d'un ensemble n'est pas modifiable." }),
    ligneChamp("Nom", champTexte("nom", ensemble?.nom ?? ""), { requis: true }),
    ligneChamp("Ensemble parent", choixParent(ensembles, ensemble, parentInitial)),
    ligneChamp("Ordre d'affichage", champNombre("ordre", ensemble?.ordre ?? ordreSuggere), { aide: "Ordre parmi les ensembles de même parent." }),
    ligneChamp("Responsable", champTexte("responsable", ensemble?.responsable ?? "")),
    ligneChamp("Description", champZone("description", ensemble?.description ?? "")),
    // Les budgets restent à l'administrateur.
    estAdmin() ? ligneChamp("Budget cible HT", budget, { aide: "Pris en compte seulement si le budget est verrouillé. Sinon, le budget est calculé : une part égale de ce qui reste du budget du parent, après ses ensembles verrouillés et ses composants propres." }) : null,
    estAdmin() ? el("label", { class: "filtre-case" }, verrou, "Verrouiller le budget sur ce montant") : null,
    el("div", { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, creation ? "Créer l'ensemble" : "Enregistrer"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const { budget_cible_ht: _budget, ...sansBudget } = DESCRIPTION;
    const lu = lireFormulaire(formulaire, estAdmin() ? DESCRIPTION : sansBudget, LIBELLES);
    if (lu.erreur) return afficherErreur(lu.erreur);
    if (creation && !code.value) return afficherErreur("Le code de l'ensemble est obligatoire.");
    if (!lu.valeurs.nom) return afficherErreur("Le nom de l'ensemble est obligatoire.");
    if (verrou.checked && lu.valeurs.budget_cible_ht === null) return afficherErreur("Saisir un budget cible HT avant de verrouiller le budget.");
    const valeurs = { ...lu.valeurs, ordre: lu.valeurs.ordre ?? 0, budget_verrouille: verrou.checked };
    if (!estAdmin()) {
      delete valeurs.budget_cible_ht;
      delete valeurs.budget_verrouille;
    }
    try {
      const resultat = creation
        ? await api.createEnsemble({ code: code.value, ...valeurs })
        : await api.patchEnsemble(ensemble.code, valeurs);
      masquerErreur();
      fermerPanneau({ silencieux: true });
      await surEnregistre(resultat);
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  if (!creation) suivreModifications(formulaire);
  ouvrirPanneau(creation ? "Nouvel ensemble" : `Modifier l'ensemble ${ensemble.code}`, formulaire);
  (creation ? code : formulaire.elements.namedItem("nom")).focus();
}

// --- Duplication -----------------------------------------------------------------------------

function champCodeEnsemble(valeur = "") {
  const champ = champTexte("code", valeur, { maxlength: "20", autocomplete: "off" });
  champ.addEventListener("input", () => {
    champ.value = champ.value.toUpperCase().replace(/[^A-Z0-9-]/g, "");
  });
  return champ;
}

/** Panneau de duplication d'un ensemble, avec ou sans ses affectations et sous-ensembles. */
export async function ouvrirDuplication(ensemble, surCree) {
  const ensembles = await api.getEnsembles();
  const code = champCodeEnsemble();
  const nom = champTexte("nom", `${ensemble.nom} (copie)`);
  const parent = choixParent(ensembles, null, ensemble.parent_code);
  const affectations = el("input", { type: "checkbox", checked: true });
  const sousEnsembles = el("input", { type: "checkbox" });
  const zoneCodes = el("div", { class: "duplication__codes", hidden: true });
  const codes = new Map(); // ancien code → champ du nouveau code
  const modifies = new Set();

  // Codes proposés pour les sous-ensembles, recalculés quand le code principal change ;
  // un code retouché à la main n'est plus remplacé.
  let minuterie = null;
  const majCodes = async () => {
    if (!sousEnsembles.checked) return;
    const proposition = await api.getPropositionCopie(ensemble.code, code.value || ensemble.code);
    if (!codes.size) {
      zoneCodes.replaceChildren(
        el("p", { class: "texte-doux texte-petit" }, "Nouveau code de chaque sous-ensemble copié :"),
        el(
          "table",
          { class: "table table--dense" },
          el("tbody", {}, proposition.map((p) => {
            const champ = champCodeEnsemble(p.code_propose);
            champ.addEventListener("input", () => modifies.add(p.code));
            codes.set(p.code, champ);
            return el("tr", {}, el("td", { class: "code" }, p.code), el("td", {}, p.nom), el("td", {}, champ));
          })),
        ),
      );
      return;
    }
    for (const p of proposition) if (!modifies.has(p.code)) codes.get(p.code).value = p.code_propose;
  };
  code.addEventListener("input", () => {
    clearTimeout(minuterie);
    minuterie = setTimeout(() => majCodes().catch(afficherErreur), 300);
  });
  sousEnsembles.addEventListener("change", () => {
    zoneCodes.hidden = !sousEnsembles.checked;
    majCodes().catch(afficherErreur);
  });

  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    el("p", { class: "texte-doux" }, `Copie de ${ensemble.nom} (${ensemble.code}). Le statut de montage repart de « Non commencé » et le budget verrouillé n'est pas repris.`),
    ligneChamp("Nouveau code", code, { requis: true, aide: "Majuscules, chiffres et tirets. Il ne pourra plus être modifié." }),
    ligneChamp("Nom", nom, { requis: true }),
    ligneChamp("Ensemble parent", parent),
    el(
      "div",
      { class: "formulaire__options" },
      el("label", { class: "filtre-case" }, affectations, "Copier les composants affectés, avec leurs quantités"),
      ensemble.nb_sous_ensembles ? el("label", { class: "filtre-case" }, sousEnsembles, `Copier aussi les ${ensemble.nb_sous_ensembles} sous-ensemble(s)`) : null,
    ),
    zoneCodes,
    el("div", { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Dupliquer"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!code.value) return afficherErreur("Le nouveau code est obligatoire.");
    if (!nom.value.trim()) return afficherErreur("Le nom est obligatoire.");
    const corps = {
      code: code.value,
      nom: nom.value.trim(),
      parent_code: parent.value || null,
      avec_affectations: affectations.checked,
      avec_sous_ensembles: sousEnsembles.checked,
      codes: Object.fromEntries([...codes].map(([ancien, champ]) => [ancien, champ.value])),
    };
    try {
      const copie = await api.copierEnsemble(ensemble.code, corps);
      masquerErreur();
      fermerPanneau({ silencieux: true });
      await surCree(copie);
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  ouvrirPanneau(`Dupliquer l'ensemble ${ensemble.code}`, formulaire);
  code.focus();
}
