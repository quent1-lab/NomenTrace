// Saisies courtes de l'écran stock : sortir ou ajouter (« − » et « + » d'une ligne), ranger
// dans un emplacement, et le formulaire complet d'un mouvement.

import { api } from "../api.js";
import { aujourdhui, formatNombre, libelle, lireNombre } from "../format.js";
import { champChoix, champComposant, champTexte, ligneChamp, lireComposant } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { nomAuteur } from "../session.js";
import { afficherAvertissements, afficherErreur, el, masquerErreur } from "../ui.js";
import { sensImpose, TYPES_MONTAGE, valeursListe } from "../valeurs.js";

// La réception et le retour fournisseur se font depuis la commande, le stock initial par la
// fiche du composant (le serveur refuse aussi le retour fournisseur).
const TYPES_HORS_SAISIE = ["Reception achat", "Stock initial", "Retour fournisseur"];

// Fenêtre courte : centrée au bureau, feuille en bas d'écran au téléphone (style.css).
function ouvrirFenetre(contenu) {
  const fenetre = el("dialog", { class: "stock-fenetre" }, contenu);
  fenetre.addEventListener("close", () => fenetre.remove());
  fenetre.addEventListener("click", (e) => {
    if (e.target === fenetre) fenetre.close();
  });
  document.body.append(fenetre);
  fenetre.showModal();
  return fenetre;
}

// Types proposés pour un sens : ceux qui l'imposent, puis ceux de sens libre (inventaire).
function typesPourSens(sens) {
  const types = valeursListe("type_mouvement").filter(([code]) => !TYPES_HORS_SAISIE.includes(code));
  return [...types.filter(([code]) => sensImpose(code) === sens), ...types.filter(([code]) => !sensImpose(code))];
}

/** « − » ou « + » sur une ligne : quantité, type en un geste, ensemble pour le montage. */
export function ouvrirGeste(ligne, sens, { ensembles, surEnregistrement }) {
  const sortie = sens === "Sortie";
  const types = typesPourSens(sens);
  if (!types.length) return afficherErreur(`Aucun type de mouvement actif pour ${sortie ? "une sortie" : "une entrée"} : voir les Paramètres.`);
  let qte = 1;
  let type = types[0][0];
  const valeur = el("input", { class: "stock-pas__valeur", type: "text", inputmode: "numeric", value: "1", "aria-label": "Quantité" });
  const apres = el("span", { class: "stock-pas__apres" });
  const valider = el("button", { type: "submit", class: "bouton" });
  const ensemble = champChoix("ensemble_code", ensembles.map((e) => [e.code, `${e.code} · ${e.nom}`]), null, { vide: "Choisir…" });
  const ligneEnsemble = ligneChamp("Ensemble", ensemble, { requis: true });
  const details = el(
    "details",
    { class: "stock-fenetre__details" },
    el("summary", {}, "Date, emplacement, commentaire…"),
    ligneChamp("Date", el("input", { class: "champ champ--date", type: "date", name: "date", value: aujourdhui() }), { requis: true }),
    ligneChamp("Emplacement", champTexte("emplacement", ligne.emplacement ?? ""), { aide: "Change aussi l'emplacement du composant." }),
    ligneChamp("Par qui", champTexte("par_qui", nomAuteur())),
    ligneChamp("Commentaire", champTexte("commentaire")),
  );
  const majTexte = () => {
    const lue = lireNombre(valeur.value);
    qte = Number.isInteger(lue) ? lue : null;
    const reste = qte === null ? null : ligne.stock_actuel + (sortie ? -qte : qte);
    apres.textContent = reste === null ? "" : `il en ${sortie ? "restera" : "aura"} ${formatNombre(reste)}`;
    apres.classList.toggle("texte-alerte", reste !== null && reste < 0);
    valider.textContent = `${sortie ? "Sortir" : "Ajouter"} ${qte ?? ""}`.trim();
    ligneEnsemble.hidden = !TYPES_MONTAGE.includes(type);
  };
  const pas = (delta) => {
    valeur.value = String(Math.max(1, (qte ?? 0) + delta));
    majTexte();
  };
  valeur.addEventListener("input", majTexte);
  const puces = types.map(([code, texte]) =>
    el("button", { type: "button", class: `stock-puce ${code === type ? "stock-puce--active" : ""}`, onclick: (e) => {
      type = code;
      puces.forEach((p) => p.classList.remove("stock-puce--active"));
      e.currentTarget.classList.add("stock-puce--active");
      majTexte();
    } }, texte),
  );
  const formulaire = el(
    "form",
    { class: "stock-fenetre__corps", novalidate: true },
    el("h2", {}, sortie ? "Sortir du stock" : "Ajouter au stock"),
    el("p", { class: "texte-doux texte-petit" }, `${ligne.id} · ${ligne.designation} · ${formatNombre(ligne.stock_actuel)} en stock`),
    el("div", { class: "stock-pas" },
      el("button", { type: "button", class: "stock-geste", "aria-label": "Un de moins", onclick: () => pas(-1) }, "−"),
      valeur,
      el("button", { type: "button", class: "stock-geste", "aria-label": "Un de plus", onclick: () => pas(1) }, "+"),
      apres,
    ),
    el("div", { class: "stock-puces" }, puces),
    ligneEnsemble,
    details,
    el("div", { class: "stock-fenetre__pied" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fenetre.close() }, "Annuler"),
      valider,
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (qte === null || qte <= 0) return afficherErreur("La quantité doit être un entier supérieur à zéro.");
    const montage = TYPES_MONTAGE.includes(type);
    if (montage && !ensemble.value) return afficherErreur(`Un mouvement « ${libelle(type)} » doit désigner un ensemble.`);
    const f = formulaire.elements;
    if (!f.date.value) return afficherErreur("La date est obligatoire.");
    try {
      const resultat = await api.createMouvement({
        date: f.date.value,
        composant_id: ligne.id,
        type_mouvement: type,
        sens: sensImpose(type) ? null : sens,
        qte,
        ensemble_code: montage ? ensemble.value : null,
        emplacement: f.emplacement.value.trim() || null,
        par_qui: f.par_qui.value.trim() || null,
        commentaire: f.commentaire.value.trim() || null,
      });
      masquerErreur();
      afficherAvertissements(resultat.avertissements);
      fenetre.close();
      await surEnregistrement();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  const fenetre = ouvrirFenetre(formulaire);
  majTexte();
  valeur.select();
}

/** « Ranger dans… » : un emplacement pour les composants choisis, sans mouvement de stock. */
export function ouvrirRangement(identifiants, emplacementsConnus, { surEnregistrement }) {
  const liste = el("datalist", { id: "stock-emplacements" }, emplacementsConnus.map((e) => el("option", { value: e })));
  const champ = el("input", { class: "champ", type: "text", name: "emplacement", list: "stock-emplacements", autocomplete: "off", placeholder: "Armoire, bac, tiroir…" });
  const formulaire = el(
    "form",
    { class: "stock-fenetre__corps", novalidate: true },
    el("h2", {}, `Ranger ${identifiants.length} composant${identifiants.length > 1 ? "s" : ""}`),
    el("p", { class: "texte-doux texte-petit" }, "Change l'emplacement sans toucher aux quantités. Laisser vide pour retirer l'emplacement."),
    ligneChamp("Emplacement", el("span", {}, champ, liste)),
    el("div", { class: "stock-fenetre__pied" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fenetre.close() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Ranger"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api.rangerComposants({ composants: identifiants, emplacement: champ.value.trim() || null });
      masquerErreur();
      fenetre.close();
      await surEnregistrement();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  const fenetre = ouvrirFenetre(formulaire);
  champ.focus();
}

/** Formulaire complet d'un mouvement, dans le panneau latéral. */
export function ouvrirFormulaireComplet({ composants, ensembles, surEnregistrement }) {
  const types = valeursListe("type_mouvement").filter(([code]) => !TYPES_HORS_SAISIE.includes(code));
  const type = champChoix("type_mouvement", types, types[0]?.[0] ?? null);
  const sens = champChoix("sens", [["Entree", "Entrée"], ["Sortie", "Sortie"]], "Entree");
  const texteSens = el("span", { class: "texte-doux" });
  const ensemble = champChoix("ensemble_code", ensembles.map((e) => [e.code, `${e.code} · ${e.nom}`]), null, { vide: "Choisir…" });
  const ligneEnsemble = ligneChamp("Ensemble", ensemble, { requis: true });
  // Le sens est imposé par le type (sauf inventaire) ; l'ensemble n'existe que pour le montage.
  const adapter = () => {
    const impose = sensImpose(type.value);
    sens.hidden = Boolean(impose);
    texteSens.textContent = impose ? `${impose === "Entree" ? "Entrée" : "Sortie"} (imposé par le type)` : "";
    ligneEnsemble.hidden = !TYPES_MONTAGE.includes(type.value);
  };
  type.addEventListener("change", adapter);
  const composant = champComposant("composant", composants, { requis: true });
  const formulaire = el(
    "form",
    { class: "formulaire", novalidate: true },
    el("p", { class: "note-formulaire" }, "Les réceptions d'achat se saisissent depuis la commande. Ici : montage, prêts, retours, pertes et inventaires."),
    ligneChamp("Date", el("input", { class: "champ champ--date", type: "date", name: "date", value: aujourdhui() }), { requis: true }),
    ligneChamp("Composant", composant, { requis: true }),
    ligneChamp("Type", type, { requis: true }),
    ligneChamp("Sens", el("span", {}, sens, texteSens)),
    ligneEnsemble,
    ligneChamp("Quantité", el("input", { class: "champ champ--nombre", type: "text", inputmode: "numeric", name: "qte" }), { requis: true }),
    ligneChamp("Emplacement", champTexte("emplacement"), { aide: "Change aussi l'emplacement du composant." }),
    ligneChamp("Par qui", champTexte("par_qui", nomAuteur())),
    ligneChamp("Commentaire", champTexte("commentaire")),
    el("div", { class: "actions-formulaire" },
      el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"),
      el("button", { type: "submit", class: "bouton" }, "Enregistrer le mouvement"),
    ),
  );
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = formulaire.elements;
    const choisi = lireComposant(f.composant.value, composants);
    if (!choisi) return afficherErreur("Choisir un composant dans la liste.");
    const qte = lireNombre(f.qte.value);
    if (qte === null || Number.isNaN(qte) || !Number.isInteger(qte) || qte <= 0) return afficherErreur("La quantité doit être un entier supérieur à zéro.");
    const montage = TYPES_MONTAGE.includes(type.value);
    if (montage && !ensemble.value) return afficherErreur(`Un mouvement « ${libelle(type.value)} » doit désigner un ensemble.`);
    if (!f.date.value) return afficherErreur("La date est obligatoire.");
    try {
      const resultat = await api.createMouvement({
        date: f.date.value,
        composant_id: choisi.id,
        type_mouvement: type.value,
        sens: sensImpose(type.value) ? null : sens.value,
        qte,
        ensemble_code: montage ? ensemble.value : null,
        emplacement: f.emplacement.value.trim() || null,
        par_qui: f.par_qui.value.trim() || null,
        commentaire: f.commentaire.value.trim() || null,
      });
      masquerErreur();
      afficherAvertissements(resultat.avertissements);
      fermerPanneau({ silencieux: true });
      await surEnregistrement();
    } catch (erreur) {
      afficherErreur(erreur);
    }
  });
  ouvrirPanneau("Nouveau mouvement de stock", formulaire);
  adapter();
}
