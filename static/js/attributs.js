// Attributs paramétrables (tension, matériau…) : définitions chargées depuis la base,
// affichage des valeurs et champs de saisie selon le type.

import { api } from "./api.js";
import { formatNombre, lireNombre } from "./format.js";
import { formatMesure, porteUnite } from "./unites.js";
import { el } from "./ui.js";

export const TYPES_ATTRIBUT = {
  texte: "Texte",
  nombre: "Nombre",
  liste: "Liste de valeurs",
  booleen: "Oui / non",
};
export const PREFIXE = "attr:";

let definitions = [];

export async function chargerAttributs() {
  definitions = await api.getAttributs();
  return definitions;
}

export function tousLesAttributs() {
  return definitions;
}

export function attributsActifs() {
  return definitions.filter((a) => a.actif);
}

export function attribut(code) {
  return definitions.find((a) => a.code === code) ?? null;
}

// « Tension (V) » : libellé et unité, comme en tête de colonne des exports.
export function titreAttribut(a) {
  return a.unite ? `${a.libelle} (${a.unite})` : a.libelle;
}

// Nombre sans zéros inutiles : 3,3 et non 3,30 ; 12 et non 12,00.
function nombreCourt(valeur) {
  const decimales = Math.min(6, (String(valeur).split(".")[1] ?? "").length);
  return formatNombre(valeur, decimales);
}

// « Sans objet » : l'attribut ne concerne pas ce composant (une plaque n'a pas de puissance).
// Toujours cet objet, jamais un texte : un attribut texte peut valoir « sans objet ».
export const SANS_OBJET = Object.freeze({ sans_objet: true });
export const TEXTE_SANS_OBJET = "sans objet";

export function estSansObjet(valeur) {
  return valeur !== null && typeof valeur === "object" && valeur.sans_objet === true;
}

// Valeurs d'un composant reçu de l'API ({attributs, sans_objet}) en une seule table.
export function valeursComposant(composant) {
  const valeurs = { ...(composant.attributs ?? {}) };
  for (const code of composant.sans_objet ?? []) valeurs[code] = SANS_OBJET;
  return valeurs;
}

// Valeur lisible : nombre avec son unité, libellé de liste, Oui / Non.
export function formatAttribut(a, valeur) {
  if (valeur === null || valeur === undefined) return "";
  if (estSansObjet(valeur)) return TEXTE_SANS_OBJET;
  if (a.type === "nombre" && typeof valeur !== "number") return String(valeur);
  if (a.type === "nombre") return formatMesure(valeur, a.unite) ?? (a.unite ? `${nombreCourt(valeur)} ${a.unite}` : nombreCourt(valeur));
  if (a.type === "booleen") return valeur === "1" ? "Oui" : "Non";
  if (a.type === "liste") return a.valeurs.find((v) => v.code === valeur)?.libelle ?? valeur;
  return valeur;
}

// Options d'une liste : les valeurs actives, plus la valeur courante si elle est désactivée.
export function optionsListe(a, valeurCourante = null, { inclureInactives = false } = {}) {
  return a.valeurs
    .filter((v) => v.actif || inclureInactives || v.code === valeurCourante)
    .map((v) => [v.code, v.actif ? v.libelle : `${v.libelle} (désactivée)`]);
}

/**
 * Champ de saisie d'un attribut ; renvoie { element, lire } où lire() donne { valeur }
 * (null = vide, SANS_OBJET) ou { erreur }. Taper « - » met l'attribut sans objet.
 *
 * Avec le bouton (fiche, téléphone) : « Sans objet » et « Rétablir » à côté du champ. Sans le
 * bouton (grille) : une liste propose « Sans objet » ; un champ texte sans objet se remplit
 * directement, et Suppr ou Retour arrière sur ce champ vide le rend à remplir.
 * surChangement est appelé à chaque changement de valeur ou d'état.
 */
export function champAttribut(a, valeur, { bouton: avecBouton = true, surChangement = null } = {}) {
  let sansObjet = estSansObjet(valeur);
  const base = champBrut(a, sansObjet ? null : valeur);
  const champ = base.element;
  const estListe = champ.tagName === "SELECT";
  if (estListe && !avecBouton) champ.append(el("option", { value: CODE_SANS_OBJET }, "Sans objet"));
  const bouton = avecBouton ? el("button", { type: "button", class: "bouton-lien texte-petit champ-attribut__so" }) : null;
  const signaler = () => surChangement?.();
  const majEtat = () => {
    champ.disabled = avecBouton && sansObjet;
    champ.classList.toggle("champ--sans-objet", sansObjet);
    if (!estListe) champ.placeholder = sansObjet ? TEXTE_SANS_OBJET : a.unite ?? "";
    if (estListe && !avecBouton && sansObjet) champ.value = CODE_SANS_OBJET;
    if (bouton) {
      bouton.textContent = sansObjet ? "Rétablir" : "Sans objet";
      bouton.title = sansObjet ? "Rendre cet attribut à saisir" : "Cet attribut ne concerne pas ce composant";
    }
  };
  bouton?.addEventListener("click", () => {
    sansObjet = !sansObjet;
    if (sansObjet && !estListe) champ.value = "";
    if (sansObjet && estListe) champ.value = "";
    majEtat();
    signaler();
  });
  champ.addEventListener("change", () => {
    if (estListe) {
      sansObjet = champ.value === CODE_SANS_OBJET;
    } else if (champ.value.trim() === "-") {
      champ.value = "";
      sansObjet = true;
    } else if (champ.value.trim() !== "") {
      sansObjet = false;
    }
    majEtat();
    signaler();
  });
  if (!avecBouton && !estListe) {
    champ.addEventListener("keydown", (e) => {
      if (sansObjet && champ.value === "" && (e.key === "Delete" || e.key === "Backspace")) {
        sansObjet = false;
        majEtat();
        signaler();
      }
    });
  }
  majEtat();
  return {
    element: avecBouton ? el("span", { class: "champ-attribut" }, champ, bouton) : champ,
    lire: () => (sansObjet ? { valeur: SANS_OBJET } : base.lire()),
  };
}

const CODE_SANS_OBJET = "__sans_objet";

// Ce qui est attendu pour un attribut : « nombre, en g », « liste : Acier, Inox », « oui ou non ».
export function attenduAttribut(a) {
  if (a.type === "nombre") return a.unite ? `nombre, en ${a.unite}` : "nombre";
  if (a.type === "booleen") return "oui ou non";
  if (a.type === "liste") {
    const actives = a.valeurs.filter((v) => v.actif).map((v) => v.libelle);
    return actives.length > 4 ? `liste : ${actives.slice(0, 4).join(", ")}…` : `liste : ${actives.join(", ")}`;
  }
  return "texte";
}

function champBrut(a, valeur) {
  if (a.type === "liste" || a.type === "booleen") {
    const options = a.type === "booleen" ? [["1", "Oui"], ["0", "Non"]] : optionsListe(a, valeur);
    const select = el("select", { class: "champ", name: `${PREFIXE}${a.code}` }, el("option", { value: "" }, "—"));
    for (const [code, texte] of options) select.append(el("option", { value: code, selected: code === valeur }, texte));
    if (valeur === null || valeur === undefined) select.value = "";
    return { element: select, lire: () => ({ valeur: select.value || null }) };
  }
  if (a.type === "nombre") {
    const texte = valeur === null || valeur === undefined ? "" : nombreCourt(valeur);
    const input = el("input", { class: "champ champ--nombre", type: "text", inputmode: "decimal", name: `${PREFIXE}${a.code}`, value: texte });
    const lire = () => {
      if (input.value.trim() === "") return { valeur: null };
      // « 0,35 kg » part tel quel : le serveur le convertit dans l'unité de l'attribut.
      if (porteUnite(input.value)) return { valeur: input.value.trim().replace(/^−/, "-") };
      const brut = input.value.trim();
      const nombre = lireNombre(brut.replace(/^−/, "-"));
      if (nombre === null || Number.isNaN(nombre)) return { erreur: `${a.libelle} : « ${input.value} » n'est pas un nombre.` };
      return { valeur: nombre };
    };
    return { element: input, lire };
  }
  const input = el("input", { class: "champ", type: "text", name: `${PREFIXE}${a.code}`, value: valeur ?? "" });
  return { element: input, lire: () => ({ valeur: input.value.trim() || null }) };
}

// --- Filtres « code:operation[:valeur] » de la liste des composants ----------------------------

export const OPERATIONS = {
  egal: "est égal à",
  entre: "entre",
  renseigne: "est renseigné",
  vide: "est vide",
  sans_objet: "est sans objet",
};

export function lireFiltre(texte) {
  const [code, operation, ...reste] = texte.split(":");
  const valeur = reste.join(":");
  if (operation === "entre") {
    const [min = "", max = ""] = valeur.split(":");
    return { code, operation, min, max };
  }
  return { code, operation, valeur };
}

export function ecrireFiltre({ code, operation, valeur = "", min = "", max = "" }) {
  if (operation === "entre") return `${code}:entre:${min}:${max}`;
  if (operation === "egal") return `${code}:egal:${valeur}`;
  return `${code}:${operation}`;
}

// Texte d'une pastille de filtre : « Tension entre 5 et 50 V ».
export function libelleFiltre(filtre) {
  const a = attribut(filtre.code);
  if (!a) return filtre.code;
  if (filtre.operation === "vide") return `${a.libelle} non renseigné`;
  if (filtre.operation === "sans_objet") return `${a.libelle} sans objet`;
  if (filtre.operation === "renseigne") return `${a.libelle} renseigné`;
  if (filtre.operation === "entre") {
    const unite = a.unite ? ` ${a.unite}` : "";
    if (filtre.min && filtre.max) return `${a.libelle} entre ${filtre.min} et ${filtre.max}${unite}`;
    return filtre.min ? `${a.libelle} ≥ ${filtre.min}${unite}` : `${a.libelle} ≤ ${filtre.max}${unite}`;
  }
  const affiche = a.type === "nombre" ? `${filtre.valeur}${a.unite ? ` ${a.unite}` : ""}` : formatAttribut(a, filtre.valeur);
  return `${a.libelle} = ${affiche}`;
}
