// Écran composants (#/composants) : table filtrable et triable, édition en ligne,
// création et fiche dans un panneau latéral. Filtres, tri et fiche ouverte sont dans l'URL.

import { api } from "../api.js";
import { OPERATIONS, PREFIXE, attribut, attributsActifs, chargerAttributs, ecrireFiltre, formatAttribut, libelleFiltre, lireFiltre, optionsListe, TEXTE_SANS_OBJET, titreAttribut } from "../attributs.js";
import { editerCellule } from "../edition.js";
import { formatMontant, formatNombre, libelle, situationBudget } from "../format.js";
import { fermerPanneau } from "../panneau.js";
import { remplacerRoute } from "../router.js";
import { aPermission, ecritBloc, peutEcrire } from "../session.js";
import { afficherErreur, classeBloc, el, enregistrerFichier, lienProduit, masquerErreur, rangsBlocs } from "../ui.js";
import { choixStatutAppro, statutApproSaisi, valeursListe } from "../valeurs.js";
import { ouvrirCreation } from "./composants_creation.js";
import { ouvrirFiche } from "./composants_fiche.js";
import { ouvrirAffectationLot, ouvrirModificationLot } from "./composants_lot.js";
import { vueRemplir } from "./composants_remplir.js";
import { lienFournisseur, statutsFournisseurs } from "./fournisseurs_commun.js";

const FILTRES_TEXTE = ["q", "bloc", "ensemble", "mode_appro", "statut_appro", "statut_choix", "criticite", "fournisseur", "cree_par"];
const FILTRES_CASES = ["a_chiffrer", "a_commander", "non_affecte", "ecart_affectation", "ensemble_seul", "a_voir", "cree_par_inconnu"];
// Colonne facultative « Créé par », rangée dans le paramètre cols avec les caractéristiques.
const COL_CREE_PAR = "_cree_par";

let etat = null;

// --- Colonnes ------------------------------------------------------------------------------

function celluleAffectee(c) {
  const texte = c.nb_ensembles > 0 ? `${formatNombre(c.qte_affectee)} (${c.nb_ensembles} ens.)` : "0";
  const ecart = c.nb_ensembles > 0 && c.ecart_affectation !== 0;
  if (!ecart) return texte;
  const sens = c.ecart_affectation > 0 ? "de moins" : "de plus";
  return [
    el("span", { class: "pastille", title: `${Math.abs(c.ecart_affectation)} pièce(s) affectée(s) ${sens} que le besoin (${c.qte_besoin})` }),
    texte,
  ];
}

function cellulePuReleve(c) {
  if (c.pu_releve === null) {
    return c.mode_appro === "Achat" ? el("span", { class: "a-chiffrer" }, "à chiffrer") : "—";
  }
  return [formatMontant(c.pu_releve), " ", el("span", { class: "texte-doux" }, c.base_prix_releve)];
}

// `cle` nomme la colonne pour l'export Excel, qui reprend les colonnes dans cet ordre.
const COLONNES = [
  { cle: "id", titre: "ID", tri: "id", classe: "code colonne-fixe", rendu: (c) => c.id },
  { cle: "bloc_code", titre: "Bloc", tri: "bloc_code", rendu: (c) => el("span", { class: `etiquette-bloc ${classeBloc(etat.rangs.get(c.bloc_code) ?? 0)}` }, c.bloc_code) },
  { cle: "fonction", titre: "Fonction", tri: "fonction", classe: "tronque", rendu: (c) => c.fonction, infobulle: (c) => c.fonction },
  { cle: "designation", titre: "Désignation", tri: "designation", classe: "tronque tronque--large", rendu: (c) => c.designation, infobulle: (c) => c.designation },
  { cle: "lien_produit", titre: "", classe: "colonne-lien", rendu: (c) => lienProduit(c.lien_produit), aide: "Page produit" },
  { cle: "ref_fabricant", titre: "Réf fabricant", tri: "ref_fabricant", classe: "tronque", rendu: (c) => c.ref_fabricant ?? "", infobulle: (c) => c.ref_fabricant },
  { cle: "mode_appro", titre: "Mode appro", tri: "mode_appro", rendu: (c) => libelle(c.mode_appro) },
  {
    cle: "fournisseur_nom",
    titre: "Fournisseur",
    tri: "fournisseur_nom",
    classe: "tronque",
    rendu: (c) => lienFournisseur(c.fournisseur_nom, etat.statutsFournisseurs.get(c.fournisseur_nom)),
    edition: { champ: "fournisseur_nom", type: "choix", vide: true, options: () => etat.fournisseurs.map((f) => [f.nom, f.nom]) },
  },
  { cle: "qte_besoin", titre: "Besoin", classe: "nombre", rendu: (c) => formatNombre(c.qte_besoin), edition: { champ: "qte_besoin", type: "entier" } },
  { cle: "qte_rechange", titre: "Rech.", classe: "nombre", rendu: (c) => formatNombre(c.qte_rechange), edition: { champ: "qte_rechange", type: "entier" }, aide: "Quantité de rechange" },
  { cle: "qte_disponible", titre: "Dispo.", classe: "nombre", rendu: (c) => formatNombre(c.qte_disponible), edition: { champ: "qte_disponible", type: "entier" }, aide: "Quantité déjà disponible sans achat (stock existant, prêt…)" },
  { cle: "qte_a_acheter", titre: "À acheter", tri: "qte_a_acheter", classe: "nombre", rendu: (c) => formatNombre(c.qte_a_acheter) },
  { cle: "qte_affectee", titre: "Qté affectée", tri: "qte_affectee", classe: "nombre", rendu: celluleAffectee },
  { cle: "pu_releve", titre: "PU relevé", classe: "nombre", rendu: cellulePuReleve, edition: { champ: "pu_releve", type: "prix" } },
  { cle: "pu_ht", titre: "PU HT", tri: "pu_ht", classe: "nombre", rendu: (c) => formatMontant(c.pu_ht) },
  { cle: "total_ht", titre: "Total HT", tri: "total_ht", classe: "nombre fort", rendu: (c) => formatMontant(c.total_ht) },
  { cle: "statut_choix", titre: "Statut choix", tri: "statut_choix", rendu: (c) => libelle(c.statut_choix) || "—", edition: { champ: "statut_choix", type: "choix", vide: true, options: (c) => valeursListe("statut_choix", { valeurCourante: c.statut_choix }) } },
  { cle: "statut_appro", titre: "Statut appro", tri: "statut_appro", rendu: (c) => libelle(c.statut_appro), edition: { champ: "statut_appro", type: "choix", vide: false, saisie: statutApproSaisi, options: (c) => choixStatutAppro(c) } },
  { cle: "criticite", titre: "Criticité", tri: "criticite", rendu: (c) => libelle(c.criticite) || "—", edition: { champ: "criticite", type: "choix", vide: true, options: (c) => valeursListe("criticite", { valeurCourante: c.criticite }) } },
  { cle: "avancement", titre: "Avancement", tri: "avancement", rendu: (c) => el("span", { class: `avancement avancement--${c.avancement.replace(/\s/g, "-").toLowerCase()}` }, libelle(c.avancement)) },
];

// Colonnes affichées : les colonnes fixes, puis les attributs choisis (paramètre cols).
function colonnesAttributs() {
  return etat.filtres.cols
    .map((code) => attribut(code))
    .filter((a) => a && a.actif)
    .map((a) => ({
      cle: `${PREFIXE}${a.code}`,
      titre: titreAttribut(a),
      tri: `${PREFIXE}${a.code}`,
      classe: a.type === "nombre" ? "nombre" : "",
      rendu: (c) => (c.sans_objet?.includes(a.code) ? el("span", { class: "texte-doux" }, TEXTE_SANS_OBJET) : formatAttribut(a, c.attributs?.[a.code])),
      aide: "Caractéristique : se modifie dans la fiche",
    }));
}

function colonnesFacultatives() {
  if (!etat.filtres.cols.includes(COL_CREE_PAR)) return [];
  return [{ cle: "cree_par", titre: "Créé par", classe: "tronque", rendu: (c) => c.cree_par ?? el("span", { class: "texte-doux" }, "Inconnu"), infobulle: (c) => c.cree_par }];
}

function colonnes() {
  return [...COLONNES, ...colonnesFacultatives(), ...colonnesAttributs()];
}

// --- URL et filtres -------------------------------------------------------------------------

function lireFiltres(parametres) {
  const filtres = { tri: parametres.get("tri") || "id", ordre: parametres.get("ordre") || "asc" };
  for (const cle of FILTRES_TEXTE) filtres[cle] = parametres.get(cle) || "";
  for (const cle of FILTRES_CASES) filtres[cle] = ["1", "true"].includes(parametres.get(cle));
  filtres.attr = parametres.getAll("attr");
  filtres.cols = (parametres.get("cols") || "").split(",").filter(Boolean);
  filtres.mode = parametres.get("mode") === "remplir" ? "remplir" : "";
  filtres.incomplets = parametres.get("incomplets") !== "0";
  return filtres;
}

function parametresUrl() {
  const p = {};
  for (const cle of FILTRES_TEXTE) if (etat.filtres[cle]) p[cle] = etat.filtres[cle];
  for (const cle of FILTRES_CASES) if (etat.filtres[cle]) p[cle] = 1;
  if (etat.filtres.tri !== "id") p.tri = etat.filtres.tri;
  if (etat.filtres.ordre !== "asc") p.ordre = etat.filtres.ordre;
  if (etat.filtres.attr.length) p.attr = etat.filtres.attr;
  if (etat.filtres.cols.length) p.cols = etat.filtres.cols.join(",");
  if (etat.ficheOuverte) p.fiche = etat.ficheOuverte;
  if (etat.filtres.mode) p.mode = etat.filtres.mode;
  if (etat.filtres.mode && !etat.filtres.incomplets) p.incomplets = 0;
  return p;
}

function parametresApi() {
  const p = { tri: etat.filtres.tri, ordre: etat.filtres.ordre };
  for (const cle of FILTRES_TEXTE) if (etat.filtres[cle]) p[cle] = etat.filtres[cle];
  for (const cle of FILTRES_CASES) if (etat.filtres[cle]) p[cle] = "true";
  if (etat.filtres.attr.length) p.attr = etat.filtres.attr;
  return p;
}

function majUrl() {
  remplacerRoute("/composants", parametresUrl());
}

function changerFiltre(cle, valeur) {
  etat.filtres[cle] = valeur;
  majUrl();
  // La case « avec ses sous-ensembles » n'existe que pour un ensemble qui en a.
  if (cle === "ensemble") etat.zoneFiltres.replaceWith((etat.zoneFiltres = barreFiltres()));
  rechargerListe();
}

function selectFiltre(cle, libelleVide, options) {
  const select = el("select", { class: "filtre", "aria-label": libelleVide, onchange: (e) => changerFiltre(cle, e.target.value) });
  select.append(el("option", { value: "" }, libelleVide));
  for (const [code, texte] of options) select.append(el("option", { value: code, selected: etat.filtres[cle] === code }, texte));
  return select;
}

function caseFiltre(cle, texte) {
  return el(
    "label",
    { class: "filtre-case" },
    el("input", { type: "checkbox", checked: etat.filtres[cle], onchange: (e) => changerFiltre(cle, e.target.checked) }),
    texte,
  );
}

// « Créé par » : une personne, ou « Auteur inconnu » (composants d'avant les comptes).
function selectCreePar() {
  const INCONNU = "__inconnu__";
  const courant = etat.filtres.cree_par_inconnu ? INCONNU : etat.filtres.cree_par;
  const select = el("select", { class: "filtre", "aria-label": "Créé par" }, el("option", { value: "" }, "Toutes les personnes"));
  for (const c of etat.createurs.createurs) select.append(el("option", { value: c.nom, selected: courant === c.nom }, `Créés par ${c.nom} (${c.nb})`));
  if (etat.createurs.inconnus) select.append(el("option", { value: INCONNU, selected: courant === INCONNU }, `Auteur inconnu (${etat.createurs.inconnus})`));
  select.addEventListener("change", () => {
    etat.filtres.cree_par_inconnu = select.value === INCONNU;
    changerFiltre("cree_par", select.value === INCONNU ? "" : select.value);
  });
  return select;
}

// Un ensemble qui a des sous-ensembles les inclut, sauf si l'on décoche la case.
function caseSousEnsembles() {
  const choisi = etat.ensembles.find((e) => e.code === etat.filtres.ensemble);
  if (!choisi?.nb_sous_ensembles) return null;
  return el(
    "label",
    { class: "filtre-case" },
    el("input", {
      type: "checkbox",
      checked: !etat.filtres.ensemble_seul,
      onchange: (e) => {
        changerFiltre("ensemble_seul", !e.target.checked);
      },
    }),
    "avec ses sous-ensembles",
  );
}

function barreFiltres() {
  let minuterie = null;
  const recherche = el("input", {
    class: "filtre filtre--recherche",
    type: "search",
    placeholder: "Rechercher (ID, désignation, référence…)",
    value: etat.filtres.q,
    oninput: (e) => {
      clearTimeout(minuterie);
      minuterie = setTimeout(() => changerFiltre("q", e.target.value.trim()), 300);
    },
  });
  // Les filtres proposent aussi les valeurs désactivées : des composants peuvent les porter.
  const tousLibelles = (liste) => valeursListe(liste, { inclureInactives: true });
  // Sur téléphone, seuls la recherche et ce bouton restent visibles tant qu'on ne déplie pas.
  const actifs = FILTRES_TEXTE.filter((c) => c !== "q" && etat.filtres[c]).length + FILTRES_CASES.filter((c) => etat.filtres[c]).length;
  const deplier = el(
    "button",
    { type: "button", class: "bouton bouton--discret filtres__deplier", "aria-expanded": "false" },
    actifs ? `Filtres (${actifs})` : "Filtres",
  );
  deplier.addEventListener("click", () => {
    const ouvert = deplier.parentElement.classList.toggle("filtres--ouverts");
    deplier.setAttribute("aria-expanded", String(ouvert));
  });
  return el(
    "div",
    { class: "filtres filtres--repliables" },
    recherche,
    deplier,
    selectFiltre("bloc", "Tous les blocs", etat.blocs.map((b) => [b.code, `${b.code} · ${b.nom}`])),
    selectFiltre("ensemble", "Tous les ensembles", etat.ensembles.map((e) => [e.code, `${" ".repeat(e.niveau - 1)}${e.code} · ${e.nom}`])),
    caseSousEnsembles(),
    selectFiltre("mode_appro", "Tous les modes d'appro", tousLibelles("mode_appro")),
    selectFiltre("statut_appro", "Tous les statuts d'appro", tousLibelles("statut_appro")),
    selectFiltre("statut_choix", "Tous les statuts de choix", tousLibelles("statut_choix")),
    selectFiltre("criticite", "Toutes les criticités", tousLibelles("criticite")),
    selectFiltre("fournisseur", "Tous les fournisseurs", etat.fournisseurs.map((f) => [f.nom, f.nom])),
    selectCreePar(),
    caseFiltre("a_chiffrer", "À chiffrer uniquement"),
    caseFiltre("a_commander", "À commander uniquement"),
    caseFiltre("non_affecte", "Non affecté à un ensemble"),
    caseFiltre("a_voir", "À voir (sans visa)"),
    etat.filtres.ecart_affectation ? caseFiltre("ecart_affectation", "Écart d'affectation") : null,
    el("button", { type: "button", class: "bouton bouton--discret", onclick: effacerFiltres }, "Tout effacer"),
  );
}

function effacerFiltres() {
  const { tri, ordre, cols } = etat.filtres;
  etat.filtres = lireFiltres(new URLSearchParams());
  Object.assign(etat.filtres, { tri, ordre, cols });
  majUrl();
  etat.zoneFiltres.replaceWith((etat.zoneFiltres = barreFiltres()));
  etat.zoneAttributs.replaceWith((etat.zoneAttributs = barreAttributs()));
  rechargerListe();
}

// --- Caractéristiques : filtres et colonnes d'attributs -----------------------------------------

function changerFiltresAttributs(filtres) {
  etat.filtres.attr = filtres;
  majUrl();
  etat.zoneAttributs.replaceWith((etat.zoneAttributs = barreAttributs()));
  rechargerListe();
}

function changerColonnes(cols) {
  etat.filtres.cols = cols;
  if (etat.filtres.tri.startsWith(PREFIXE) && !cols.includes(etat.filtres.tri.slice(PREFIXE.length))) {
    etat.filtres.tri = "id";
    etat.filtres.ordre = "asc";
  }
  majUrl();
  etat.table.replaceChildren(entete(), etat.corps, etat.pied);
  rechargerListe();
}

// Saisie de la valeur selon le type et l'opération choisis.
function champsValeur(a, operation) {
  if (operation === "vide" || operation === "renseigne" || operation === "sans_objet") return [];
  if (operation === "entre") {
    return [
      el("input", { class: "filtre filtre--court", type: "text", name: "min", placeholder: "min", "aria-label": "Minimum" }),
      el("input", { class: "filtre filtre--court", type: "text", name: "max", placeholder: "max", "aria-label": "Maximum" }),
    ];
  }
  if (a.type === "liste" || a.type === "booleen") {
    const options = a.type === "booleen" ? [["1", "Oui"], ["0", "Non"]] : optionsListe(a, null, { inclureInactives: true });
    return [el("select", { class: "filtre", name: "valeur", "aria-label": "Valeur" }, options.map(([code, texte]) => el("option", { value: code }, texte)))];
  }
  return [el("input", { class: "filtre", type: "text", name: "valeur", placeholder: a.unite ? `valeur (${a.unite})` : "valeur", "aria-label": "Valeur" })];
}

function formulaireFiltreAttribut(actifs) {
  const choixAttribut = el("select", { class: "filtre", "aria-label": "Caractéristique" }, actifs.map((a) => el("option", { value: a.code }, a.libelle)));
  const choixOperation = el("select", { class: "filtre", "aria-label": "Condition" });
  const zoneValeur = el("span", { class: "actions" });
  const majOperations = () => {
    const a = attribut(choixAttribut.value);
    const operations = Object.entries(OPERATIONS).filter(([op]) => op !== "entre" || a.type === "nombre");
    choixOperation.replaceChildren(...operations.map(([op, texte]) => el("option", { value: op }, texte)));
    majValeur();
  };
  const majValeur = () => zoneValeur.replaceChildren(...champsValeur(attribut(choixAttribut.value), choixOperation.value));
  choixAttribut.addEventListener("change", majOperations);
  choixOperation.addEventListener("change", majValeur);
  const formulaire = el("form", { class: "actions" }, choixAttribut, choixOperation, zoneValeur, el("button", { type: "submit", class: "bouton bouton--discret" }, "Filtrer"));
  formulaire.addEventListener("submit", (e) => {
    e.preventDefault();
    const lu = (nom) => formulaire.querySelector(`[name="${nom}"]`)?.value.trim() ?? "";
    const filtre = { code: choixAttribut.value, operation: choixOperation.value, valeur: lu("valeur"), min: lu("min"), max: lu("max") };
    if (filtre.operation === "egal" && !filtre.valeur) return afficherErreur("Saisir la valeur recherchée.");
    if (filtre.operation === "entre" && !filtre.min && !filtre.max) return afficherErreur("Saisir au moins une borne.");
    changerFiltresAttributs([...etat.filtres.attr, ecrireFiltre(filtre)]);
  });
  majOperations();
  return formulaire;
}

function choixColonnes(actifs) {
  const zone = el("div", { class: "choix-colonnes", hidden: true });
  const ordre = [COL_CREE_PAR, ...actifs.map((a) => a.code)];
  for (const [code, titre] of [[COL_CREE_PAR, "Créé par"], ...actifs.map((a) => [a.code, titreAttribut(a)])]) {
    const coche = el("input", { type: "checkbox", checked: etat.filtres.cols.includes(code) });
    coche.addEventListener("change", () => {
      const cols = coche.checked ? [...etat.filtres.cols, code] : etat.filtres.cols.filter((c) => c !== code);
      changerColonnes(ordre.filter((c) => cols.includes(c)));
    });
    zone.append(el("label", { class: "filtre-case" }, coche, titre));
  }
  return zone;
}

function barreAttributs() {
  const actifs = attributsActifs();
  const pastilles = etat.filtres.attr.map((texte, rang) =>
    el(
      "span",
      { class: "pastille-filtre" },
      libelleFiltre(lireFiltre(texte)),
      el("button", { type: "button", class: "bouton-icone", title: "Retirer ce filtre", onclick: () => changerFiltresAttributs(etat.filtres.attr.filter((_, i) => i !== rang)) }, "×"),
    ),
  );
  const colonnesChoisies = choixColonnes(actifs);
  const boutonColonnes = el(
    "button",
    { type: "button", class: "bouton bouton--discret", title: "Afficher des colonnes en plus : créé par, caractéristiques", onclick: () => (colonnesChoisies.hidden = !colonnesChoisies.hidden) },
    `Colonnes (${etat.filtres.cols.length})`,
  );
  return el(
    "div",
    {},
    el("div", { class: "filtres-attributs" }, actifs.length ? el("span", { class: "texte-doux" }, "Caractéristiques :") : null, actifs.length ? formulaireFiltreAttribut(actifs) : null, pastilles, boutonColonnes),
    colonnesChoisies,
  );
}

// --- Rendu de la table ----------------------------------------------------------------------

function trier(colonne) {
  if (!colonne.tri) return;
  if (etat.filtres.tri === colonne.tri) {
    etat.filtres.ordre = etat.filtres.ordre === "asc" ? "desc" : "asc";
  } else {
    etat.filtres.tri = colonne.tri;
    etat.filtres.ordre = "asc";
  }
  majUrl();
  etat.table.querySelector("thead").replaceWith(entete());
  rechargerListe();
}

function entete() {
  return el(
    "thead",
    {},
    el(
      "tr",
      {},
      el("th", { class: "colonne-case si-ecriture" }, caseTout()),
      colonnes().map((col) => {
        const actif = col.tri && etat.filtres.tri === col.tri;
        const fleche = actif ? (etat.filtres.ordre === "asc" ? " ▲" : " ▼") : "";
        return el(
          "th",
          {
            class: [col.classe ?? "", col.tri ? "triable" : "", col.edition ? "editable-entete" : ""].join(" "),
            title: col.aide ?? (col.edition ? "Modifiable : cliquer sur la cellule" : null),
            onclick: () => trier(col),
          },
          col.titre + fleche,
        );
      }),
    ),
  );
}

function ligne(c) {
  const tr = el("tr", { "data-id": c.id, class: [c.id === etat.ficheOuverte ? "ligne--selection" : "", etat.selection.has(c.id) ? "ligne--cochee" : ""].join(" "), onclick: () => ouvrirFicheComposant(c.id) });
  const coche = el("input", { type: "checkbox", checked: etat.selection.has(c.id), "aria-label": `Sélectionner ${c.id}`, title: "Maj + clic : coche ou décoche toute la plage depuis la case précédente" });
  let plage = false;
  coche.addEventListener("click", (e) => {
    plage = e.shiftKey;
  });
  coche.addEventListener("change", () => {
    const debut = plage ? etat.composants.findIndex((x) => x.id === etat.derniereCoche) : -1;
    etat.derniereCoche = c.id;
    if (debut >= 0) {
      cocherPlage(debut, etat.composants.findIndex((x) => x.id === c.id), coche.checked);
      return;
    }
    if (coche.checked) etat.selection.add(c.id);
    else etat.selection.delete(c.id);
    tr.classList.toggle("ligne--cochee", coche.checked);
    rendreSelection();
  });
  // Maj + clic ne doit pas sélectionner le texte du tableau entre les deux cases.
  const caseLigne = el("td", { class: "colonne-case si-ecriture", onclick: (e) => e.stopPropagation() }, coche);
  caseLigne.addEventListener("mousedown", (e) => {
    if (e.shiftKey) e.preventDefault();
  });
  tr.append(caseLigne);
  // Cellules modifiables seulement dans les blocs de l'utilisateur.
  const modifiable = ecritBloc(c.bloc_code);
  for (const col of colonnes()) {
    const editable = col.edition && modifiable;
    const td = el("td", { class: [col.classe ?? "", editable ? "editable" : ""].join(" "), title: col.infobulle?.(c) ?? null }, col.rendu(c));
    if (editable) {
      td.addEventListener("click", (e) => {
        e.stopPropagation();
        editerCellule(td, col.edition, etat.parId.get(c.id), {
          enregistrer: (modifs) => enregistrerModif(c.id, modifs),
          terminer: () => rendreLigne(c.id),
        });
      });
    }
    tr.append(td);
  }
  return tr;
}

// Maj + clic : toutes les lignes affichées entre les deux cases prennent l'état de la dernière.
function cocherPlage(a, b, cocher) {
  for (const x of etat.composants.slice(Math.min(a, b), Math.max(a, b) + 1)) {
    if (cocher) etat.selection.add(x.id);
    else etat.selection.delete(x.id);
  }
  rendreCorps();
}

function rendreLigne(id) {
  const ancienne = etat.corps.querySelector(`tr[data-id="${CSS.escape(id)}"]`);
  // Une autre cellule de la ligne est encore en cours d'édition : elle rafraîchira la ligne.
  if (!ancienne || ancienne.querySelector(".cellule--edition")) return;
  ancienne.replaceWith(ligne(etat.parId.get(id)));
}

function rendreCorps() {
  const remplir = etat.filtres.mode === "remplir";
  etat.zoneListe.hidden = remplir;
  etat.zoneRemplir.hidden = !remplir;
  if (remplir) {
    rendreRemplir();
    return;
  }
  etat.corps.replaceChildren(...etat.composants.map(ligne));
  rendrePied();
  rendreSelection();
}

// --- Remplir les attributs (DON-05) -----------------------------------------------------------

// Les attributs choisis en colonnes, sinon tous les attributs actifs.
function attributsARemplir() {
  const actifs = attributsActifs();
  const choisis = actifs.filter((a) => etat.filtres.cols.includes(a.code));
  return choisis.length ? choisis : actifs;
}

function rendreRemplir() {
  const incomplets = el("input", { type: "checkbox", checked: etat.filtres.incomplets });
  incomplets.addEventListener("change", () => {
    etat.filtres.incomplets = incomplets.checked;
    majUrl();
    rendreRemplir();
  });
  etat.compteur.textContent = `${formatNombre(etat.composants.length)} résultat(s)`;
  etat.zoneRemplir.replaceChildren(
    el("div", { class: "barre-resultats" }, el("label", { class: "filtre-case" }, incomplets, "À compléter seulement"), el("span", { class: "texte-doux texte-petit" }, "Colonnes : les attributs choisis dans « Colonnes », sinon tous.")),
    vueRemplir(etat.composants, attributsARemplir(), { seulementIncomplets: etat.filtres.incomplets, ouvrir: ouvrirFicheComposant }),
  );
}

function changerMode(mode) {
  etat.filtres.mode = mode;
  majUrl();
  etat.zoneMode.replaceWith((etat.zoneMode = barreMode()));
  rendreCorps();
}

function barreMode() {
  const onglet = (code, titre, classe = "") =>
    el("button", { type: "button", role: "tab", class: `${code === etat.filtres.mode ? "onglet onglet--actif" : "onglet"} ${classe}`.trim(), "aria-selected": String(code === etat.filtres.mode), onclick: () => changerMode(code) }, titre);
  return el("nav", { class: "onglets", role: "tablist" }, onglet("", "Consulter"), onglet("remplir", "Remplir les attributs", "si-ecriture"));
}

// --- Sélection et modifications en masse ------------------------------------------------------

// Case de tête : prend ou laisse tous les composants filtrés, même hors de l'écran.
function caseTout() {
  const coche = el("input", { type: "checkbox", class: "case-tout", "aria-label": "Sélectionner tous les composants filtrés" });
  coche.addEventListener("change", () => {
    etat.selection = coche.checked ? new Set(etat.composants.map((c) => c.id)) : new Set();
    rendreCorps();
  });
  return coche;
}

function rendreSelection() {
  const n = etat.selection.size;
  const total = etat.composants.length;
  const tete = etat.table.querySelector(".case-tout");
  if (tete) {
    tete.checked = n > 0 && n === total;
    tete.indeterminate = n > 0 && n < total;
  }
  etat.barreSelection.hidden = n === 0;
  if (!n) return;
  const ids = () => etat.composants.map((c) => c.id).filter((id) => etat.selection.has(id));
  const apres = async () => {
    etat.selection = new Set();
    await apresChangement();
  };
  etat.barreSelection.replaceChildren(
    el("strong", {}, `${formatNombre(n)} sélectionné${n > 1 ? "s" : ""}`),
    n < total
      ? el("span", { class: "texte-petit" }, `sur ${formatNombre(total)} · `, el("button", { type: "button", class: "bouton-lien", onclick: () => choisirTout(true) }, `prendre les ${formatNombre(total)}`))
      : "",
    el("span", { class: "barre-selection__espace" }),
    el("button", { type: "button", class: "bouton", onclick: () => ouvrirModificationLot({ ids: ids(), fournisseurs: etat.fournisseurs, surApplique: apres }) }, "Modifier…"),
    el("button", { type: "button", class: "bouton", onclick: () => ouvrirAffectationLot({ ids: ids(), ensembles: etat.ensembles, surApplique: apres }) }, "Affecter à un ensemble…"),
    el("button", { type: "button", class: "bouton-lien", onclick: () => choisirTout(false) }, "Tout désélectionner"),
  );
}

function choisirTout(prendre) {
  etat.selection = prendre ? new Set(etat.composants.map((c) => c.id)) : new Set();
  rendreCorps();
}

function rendrePied() {
  const total = etat.composants.reduce((somme, c) => somme + (c.total_ht ?? 0), 0);
  etat.pied.replaceChildren(
    el(
      "tr",
      {},
      el("td", { colspan: COLONNES.length - 6 + (peutEcrire() ? 1 : 0), class: "texte-doux" }, `${etat.composants.length} composant(s) affiché(s)`),
      el("td", { class: "nombre" }, "Total HT"),
      el("td", { class: "nombre fort" }, formatMontant(total)),
      el("td", { colspan: 4 + colonnesFacultatives().length + colonnesAttributs().length }),
    ),
  );
  etat.compteur.textContent = `${etat.composants.length} résultat(s)`;
  // Visa en lot : seulement sur la liste « À voir », pour les responsables.
  const nb = etat.composants.length;
  etat.boutonViser.hidden = !(etat.filtres.a_voir && nb && aPermission("achats"));
  etat.boutonViser.textContent = `Viser ${nb > 1 ? `les ${nb} composants affichés` : "le composant affiché"}`;
}

async function viserListe() {
  const ids = etat.composants.map((c) => c.id);
  if (!confirm(`Poser votre visa sur ${ids.length} composant(s) ? Ils sortiront de la liste « À voir » jusqu'à leur prochaine modification.`)) return;
  etat.boutonViser.disabled = true;
  try {
    await api.viserComposants(ids);
    masquerErreur();
    await rechargerListe();
  } catch (erreur) {
    afficherErreur(erreur);
  } finally {
    etat.boutonViser.disabled = false;
  }
}

// --- Indicateurs en tête d'écran ----------------------------------------------------------

async function rendreIndicateurs() {
  const p = await api.getPilotage();
  // Même marge que le tableau de bord : budget moins l'estimation finale.
  const situation = situationBudget(p.marge_prevue_ht === null ? null : -p.marge_prevue_ht, p.budget_ht);
  etat.indicateurs.replaceChildren(
    el("span", {}, "Estimation finale HT ", el("strong", {}, formatMontant(p.estimation_finale_ht))),
    p.budget_ht !== null ? el("span", {}, `${situation.titre} `, el("strong", { class: `ecart--${situation.niveau}` }, situation.montant)) : "",
    el("span", {}, "À chiffrer ", el("strong", { class: p.nb_a_chiffrer ? "texte-surveiller" : "" }, formatNombre(p.nb_a_chiffrer))),
    el("span", {}, "Composants ", el("strong", {}, formatNombre(p.nb_composants))),
  );
}

// --- Données ---------------------------------------------------------------------------------

let numeroRequete = 0;

async function rechargerListe() {
  // Seule la réponse à la dernière requête est affichée (saisie rapide dans la recherche).
  const numero = ++numeroRequete;
  const composants = await api.getComposants(parametresApi());
  if (numero !== numeroRequete) return;
  etat.parId = new Map(composants.map((c) => [c.id, c]));
  etat.composants = composants;
  // On ne modifie jamais en masse un composant qu'on ne voit plus.
  etat.selection = new Set([...etat.selection].filter((id) => etat.parId.has(id)));
  rendreCorps();
}

async function enregistrerModif(id, modifs) {
  // Date de modification connue de la ligne : une modification faite entre-temps est signalée.
  const maj = await api.patchComposant(id, { ...modifs, modifie_le: etat.parId.get(id).modifie_le });
  etat.parId.set(id, maj);
  etat.composants = etat.composants.map((c) => (c.id === id ? maj : c));
  rendrePied();
  await rendreIndicateurs();
}

async function apresChangement() {
  await Promise.all([rechargerListe(), rendreIndicateurs()]);
}

function ouvrirFicheComposant(id) {
  etat.ficheOuverte = id;
  majUrl();
  etat.corps.querySelectorAll(".ligne--selection").forEach((tr) => tr.classList.remove("ligne--selection"));
  etat.corps.querySelector(`tr[data-id="${CSS.escape(id)}"]`)?.classList.add("ligne--selection");
  ouvrirFiche(id, {
    ensembles: etat.ensembles,
    fournisseurs: etat.fournisseurs,
    surChangement: apresChangement,
    surDupliquer: ouvrirCreationComposant,
    surFermeture: () => {
      etat.ficheOuverte = null;
      majUrl();
      etat.corps.querySelectorAll(".ligne--selection").forEach((tr) => tr.classList.remove("ligne--selection"));
    },
  });
}

// Classeur de la liste affichée : mêmes filtres, même tri, mêmes colonnes.
async function exporterListe(evenement) {
  const bouton = evenement.currentTarget;
  bouton.disabled = true;
  try {
    enregistrerFichier(await api.exporterComposants(parametresApi(), colonnes().map((col) => col.cle)));
    masquerErreur();
  } catch (erreur) {
    afficherErreur(erreur);
  } finally {
    bouton.disabled = false;
  }
}

// modele : { composant, attributs } d'un composant à dupliquer, sinon création vierge.
function ouvrirCreationComposant(modele = null) {
  ouvrirCreation({
    blocs: etat.blocs,
    fournisseurs: etat.fournisseurs,
    blocInitial: modele?.composant.bloc_code ?? etat.filtres.bloc,
    modele,
    // Étape 2 : fermer le panneau garde le composant créé et rafraîchit la liste.
    completer: { ensembles: etat.ensembles, surFermeture: apresChangement },
    surCree: async (composant) => {
      await apresChangement();
      ouvrirFicheComposant(composant.id);
    },
  });
}

export async function afficherComposants(conteneur, parametres) {
  fermerPanneau({ silencieux: true });
  const [blocs, fournisseurs, ensembles, , createurs] = await Promise.all([api.getBlocs(), api.getFournisseurs(), api.getEnsembles(), chargerAttributs(), api.getCreateurs()]);
  etat = {
    filtres: lireFiltres(parametres),
    blocs,
    fournisseurs,
    statutsFournisseurs: statutsFournisseurs(fournisseurs),
    ensembles,
    createurs,
    selection: new Set(),
    derniereCoche: null,
    barreSelection: el("div", { class: "barre-selection si-ecriture", hidden: true }),
    rangs: rangsBlocs(blocs),
    composants: [],
    parId: new Map(),
    ficheOuverte: parametres.get("fiche") || null,
    corps: el("tbody"),
    pied: el("tfoot"),
    compteur: el("span", { class: "compteur" }),
    boutonViser: el("button", { type: "button", class: "bouton bouton--petit", hidden: true, onclick: viserListe }),
    indicateurs: el("div", { class: "indicateurs" }),
    zoneRemplir: el("div", { hidden: true }),
  };
  etat.zoneMode = barreMode();
  etat.zoneFiltres = barreFiltres();
  etat.zoneAttributs = barreAttributs();
  etat.table = el("table", { class: "table table--dense table--composants" }, entete(), etat.corps, etat.pied);
  etat.zoneListe = el(
    "div",
    {},
    el("div", { class: "barre-resultats" }, etat.compteur, etat.boutonViser, el("span", { class: "texte-doux" }, "Les colonnes soulignées se modifient sur place.")),
    etat.barreSelection,
    el("div", { class: "table-defilante" }, etat.table),
  );
  conteneur.replaceChildren(
    el(
      "div",
      { class: "titre-page" },
      el("h1", {}, "Composants"),
      el(
        "div",
        { class: "actions" },
        el("button", { type: "button", class: "bouton bouton--discret", title: "Classeur Excel de la liste affichée", onclick: exporterListe }, "Exporter"),
        el("button", { type: "button", class: "bouton si-ecriture", onclick: () => ouvrirCreationComposant() }, "+ Ajouter un composant"),
      ),
    ),
    etat.indicateurs,
    etat.zoneFiltres,
    etat.zoneAttributs,
    etat.zoneMode,
    etat.zoneListe,
    etat.zoneRemplir,
  );
  await Promise.all([rechargerListe(), rendreIndicateurs()]);
  if (etat.ficheOuverte) ouvrirFicheComposant(etat.ficheOuverte);
  if (parametres.get("nouveau")) {
    majUrl();
    ouvrirCreationComposant();
  }
}
