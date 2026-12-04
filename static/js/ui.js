// Petits outils d'interface partagés : création d'éléments et bandeau d'erreur.

import { lienRoute } from "./router.js";

// el("div", { class: "carte", onclick: f }, enfant1, "texte", ...)
export function el(balise, attributs = {}, ...enfants) {
  const element = document.createElement(balise);
  for (const [cle, valeur] of Object.entries(attributs)) {
    if (valeur === undefined || valeur === null || valeur === false) continue;
    if (cle.startsWith("on") && typeof valeur === "function") {
      element.addEventListener(cle.slice(2), valeur);
    } else if (cle === "class") {
      element.className = valeur;
    } else if (valeur === true) {
      element.setAttribute(cle, "");
    } else {
      element.setAttribute(cle, valeur);
    }
  }
  for (const enfant of enfants.flat()) {
    if (enfant === undefined || enfant === null || enfant === false) continue;
    element.append(enfant instanceof Node ? enfant : String(enfant));
  }
  return element;
}

const bandeau = document.getElementById("bandeau-erreur");
const bandeauTexte = document.getElementById("bandeau-erreur-texte");
document.getElementById("bandeau-erreur-fermer").addEventListener("click", masquerErreur);

export function afficherErreur(erreur) {
  bandeauTexte.textContent = erreur instanceof Error ? erreur.message : String(erreur);
  bandeau.hidden = false;
}

export function masquerErreur() {
  bandeau.hidden = true;
}

// Avertissements non bloquants renvoyés par le serveur (réception excédentaire, stock négatif…).
const bandeauAvertissement = document.getElementById("bandeau-avertissement");
document.getElementById("bandeau-avertissement-fermer").addEventListener("click", masquerAvertissements);

// Un message d'information (vert) s'efface seul, le temps de le lire ; un avertissement (orange)
// ou une erreur (rouge) reste jusqu'à ce qu'on le ferme. Le survol ou le focus suspend l'effacement.
let minuterieInfo = null;
let delaiInfo = 0;

function arreterMinuterie() {
  clearTimeout(minuterieInfo);
  minuterieInfo = null;
}

function lancerMinuterie() {
  arreterMinuterie();
  if (bandeauAvertissement.classList.contains("bandeau-avertissement--info") && !bandeauAvertissement.hidden) {
    minuterieInfo = setTimeout(masquerAvertissements, delaiInfo);
  }
}

bandeauAvertissement.addEventListener("mouseenter", arreterMinuterie);
bandeauAvertissement.addEventListener("focusin", arreterMinuterie);
bandeauAvertissement.addEventListener("mouseleave", lancerMinuterie);
bandeauAvertissement.addEventListener("focusout", lancerMinuterie);

export function masquerAvertissements() {
  arreterMinuterie();
  bandeauAvertissement.hidden = true;
}

export function afficherAvertissements(messages) {
  if (!messages?.length) return;
  arreterMinuterie();
  document.getElementById("bandeau-avertissement-liste").replaceChildren(...messages.map((m) => el("li", {}, m)));
  bandeauAvertissement.classList.remove("bandeau-avertissement--info");
  bandeauAvertissement.hidden = false;
}

// Message de réussite ou d'information, effacé après 5 s, plus longtemps pour un texte long.
export function afficherInformation(message) {
  document.getElementById("bandeau-avertissement-liste").replaceChildren(el("li", {}, message));
  bandeauAvertissement.classList.add("bandeau-avertissement--info");
  bandeauAvertissement.hidden = false;
  delaiInfo = Math.max(5000, String(message).length * 70);
  lancerMinuterie();
}

function tailleLisible(octets) {
  if (octets < 1024 * 1024) return `${Math.max(1, Math.round(octets / 1024))} ko`;
  return `${(octets / (1024 * 1024)).toFixed(1).replace(".", ",")} Mo`;
}

// Suivi d'un envoi de fichiers : barre et texte. maj(envoye, total, traitement) suit les
// rappels de progression de l'API ; traitement : les fichiers sont arrivés, le serveur travaille.
export function suiviEnvoi(nbFichiers, verbeTraitement = "Enregistrement") {
  const remplissage = el("div", { class: "barre__remplissage" });
  const texte = el("span", { class: "texte-doux texte-petit" });
  const element = el("div", { class: "suivi-envoi", role: "status", "aria-live": "polite" }, el("div", { class: "barre" }, remplissage), texte);
  const fichiers = `${nbFichiers} fichier${nbFichiers > 1 ? "s" : ""}`;
  function maj(envoye, total, traitement) {
    if (traitement) {
      largeur(remplissage, 100);
      element.classList.add("suivi-envoi--traitement");
      texte.textContent = `${verbeTraitement} de ${fichiers}…`;
      return;
    }
    if (!total) {
      texte.textContent = `Envoi de ${fichiers}…`;
      return;
    }
    const pourcent = Math.round((100 * envoye) / total);
    largeur(remplissage, pourcent);
    texte.textContent = `Envoi de ${fichiers} : ${tailleLisible(envoye)} sur ${tailleLisible(total)} (${pourcent} %)`;
  }
  maj(0, 0, false);
  return { element, maj };
}

// Propose au navigateur d'enregistrer un fichier reçu du serveur ({ contenu, nom }).
export function enregistrerFichier({ contenu, nom }) {
  const adresse = URL.createObjectURL(contenu);
  const lien = el("a", { href: adresse, download: nom });
  document.body.append(lien);
  lien.click();
  lien.remove();
  setTimeout(() => URL.revokeObjectURL(adresse), 60000);
}

// Largeur d'une barre de progression, bornée entre 0 et 100 %.
export function largeur(element, pourcent) {
  const borne = Math.max(0, Math.min(100, Number(pourcent) || 0));
  element.style.width = `${borne}%`;
  return element;
}

export function couleurCss(nomVariable) {
  return getComputedStyle(document.documentElement).getPropertyValue(nomVariable).trim();
}

// Couleur fixe d'un bloc, selon son rang dans l'ordre des blocs (palette de 9 couleurs).
export const NB_COULEURS_BLOC = 9;

export function classeBloc(rang) {
  return `bloc-${(rang % NB_COULEURS_BLOC) + 1}`;
}

export function couleurBloc(rang) {
  return couleurCss(`--bloc-${(rang % NB_COULEURS_BLOC) + 1}`);
}

// Associe à chaque code de bloc son rang, à partir de la liste triée par ordre.
export function rangsBlocs(blocs) {
  const tries = [...blocs].sort((a, b) => a.ordre - b.ordre || a.code.localeCompare(b.code));
  return new Map(tries.map((bloc, rang) => [bloc.code, rang]));
}

// Lien vers la page produit du fournisseur, ouvert dans un nouvel onglet. Seules les adresses
// http(s) sont rendues cliquables ; le clic n'ouvre pas la fiche de la ligne.
const SVG = "http://www.w3.org/2000/svg";

function iconeLienExterne() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icone-lien");
  for (const d of ["M9 2h5v5", "M14 2 7 9", "M12 9v4.5a.5.5 0 0 1-.5.5h-9a.5.5 0 0 1-.5-.5v-9a.5.5 0 0 1 .5-.5H7"]) {
    const trait = document.createElementNS(SVG, "path");
    trait.setAttribute("d", d);
    svg.append(trait);
  }
  return svg;
}

// Lien vers une adresse web saisie par un utilisateur : seules http et https sont suivies,
// et une adresse sans schéma (www.exemple.fr) s'ouvre en https. Tout autre schéma
// (javascript:, data:…) reste du texte : un lien piégé ne s'exécute jamais.
export function adresseWeb(adresse) {
  const texte = String(adresse ?? "").trim();
  if (/^https?:\/\//i.test(texte)) return texte;
  if (!texte || /^[a-z][a-z0-9+.-]*:/i.test(texte)) return null;
  return `https://${texte}`;
}

export function lienExterne(adresse, contenu = adresse) {
  const cible = adresseWeb(adresse);
  if (!cible) return el("span", { title: "Adresse non reconnue comme lien web" }, contenu);
  return el("a", { href: cible, target: "_blank", rel: "noopener noreferrer" }, contenu);
}

export function lienProduit(adresse) {
  if (!adresse || !/^https?:\/\//i.test(adresse)) return null;
  const lien = el("a", { class: "lien-produit", href: adresse, target: "_blank", rel: "noopener noreferrer", title: `Ouvrir la page produit : ${adresse}` }, iconeLienExterne());
  lien.addEventListener("click", (e) => e.stopPropagation());
  return lien;
}

// Identifiant d'un composant dans une liste de saisie : la fiche s'ouvre dans un nouvel onglet
// pour garder ce qui est coché ou saisi, le lien produit suit s'il existe. `projet` désigne le
// projet du composant quand la page n'en est pas un (commandes communes).
export function idComposantSaisie(id, { lien = null, projet = null } = {}) {
  const route = lienRoute("/composants", { fiche: id });
  const href = projet ? `/p/${encodeURIComponent(projet)}/${route}` : route;
  const fiche = el("a", { href, target: "_blank", rel: "noopener", title: "Ouvrir la fiche dans un nouvel onglet" }, id);
  return el("span", {}, fiche, lienProduit(lien) ? " " : null, lienProduit(lien));
}
