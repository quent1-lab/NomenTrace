// Remplir les attributs (DON-05) : au bureau, une grille composants × attributs où chaque
// cellule s'enregistre en la quittant ; au téléphone, une carte par composant avec ses
// attributs les uns sous les autres et ce qui est attendu. « Sans objet » se pose par « - »
// (grille), par la liste, ou par son bouton (carte). Le CSS montre la grille ou les cartes.

import { api } from "../api.js";
import { attenduAttribut, champAttribut, estSansObjet, SANS_OBJET, titreAttribut, valeursComposant } from "../attributs.js";
import { lienFiche } from "../fiche_composant.js";
import { formatNombre } from "../format.js";
import { afficherErreur, el, largeur, lienProduit } from "../ui.js";

function aRemplir(composant, attributs) {
  const valeurs = valeursComposant(composant);
  return attributs.filter((a) => valeurs[a.code] === undefined || valeurs[a.code] === null).length;
}

// Range la valeur enregistrée dans le composant affiché, sans recharger la liste.
function poser(composant, code, valeur) {
  composant.attributs = { ...(composant.attributs ?? {}) };
  composant.sans_objet = (composant.sans_objet ?? []).filter((c) => c !== code);
  delete composant.attributs[code];
  if (estSansObjet(valeur)) composant.sans_objet.push(code);
  else if (valeur !== null && valeur !== undefined) composant.attributs[code] = valeur;
}

// Champ qui s'enregistre à chaque changement ; l'état (✓, erreur) s'affiche dans `etat`.
function champEnregistre(composant, a, { bouton, etat, apres }) {
  const valeurs = valeursComposant(composant);
  let champ = null;
  const enregistrer = async () => {
    const lu = champ.lire();
    if (lu.erreur) {
      etat.replaceChildren(el("span", { class: "remplir__erreur" }, lu.erreur));
      return;
    }
    etat.replaceChildren(el("span", { class: "texte-doux" }, "…"));
    try {
      const reponse = await api.putAttributsComposant(composant.id, { [a.code]: lu.valeur });
      poser(composant, a.code, estSansObjet(lu.valeur) ? SANS_OBJET : (reponse[a.code] ?? null));
      etat.replaceChildren(el("span", { class: "remplir__ok", title: "Enregistré" }, "✓"));
      apres();
    } catch (erreur) {
      etat.replaceChildren(el("span", { class: "remplir__erreur" }, erreur.message));
      afficherErreur(erreur);
    }
  };
  champ = champAttribut(a, valeurs[a.code] ?? null, { bouton, surChangement: () => enregistrer() });
  return champ.element;
}

// Identifiant : la fiche s'ouvre sur place ; l'icône à côté ouvre la page produit dans un
// nouvel onglet, quand le composant en a une.
function identifiant(c, ouvrir) {
  const produit = lienProduit(c.lien_produit);
  return [lienFiche(c.id, { ouvrir }), produit ? " " : null, produit];
}

function grille(composants, attributs, apres, ouvrir) {
  const ligne = (c) => {
    const reste = el("td", { class: "nombre" });
    const majReste = (signaler = true) => {
      const n = aRemplir(c, attributs);
      reste.replaceChildren(n ? formatNombre(n) : el("span", { class: "remplir__ok" }, "✓"));
      if (signaler) apres();
    };
    majReste(false);
    return el(
      "tr",
      {},
      el("td", { class: "id" }, identifiant(c, ouvrir)),
      el("td", { class: "remplir__designation" }, c.designation),
      attributs.map((a) => {
        const etat = el("span", { class: "remplir__etat" });
        return el("td", { class: "remplir__cellule" }, champEnregistre(c, a, { bouton: false, etat, apres: majReste }), etat);
      }),
      reste,
    );
  };
  return el(
    "div",
    { class: "table-defilante remplir__grille" },
    el(
      "table",
      { class: "table table--dense" },
      el("thead", {}, el("tr", {}, el("th", {}, "Identifiant"), el("th", {}, "Désignation"), attributs.map((a) => el("th", {}, titreAttribut(a))), el("th", { class: "nombre" }, "À remplir"))),
      el("tbody", {}, composants.map(ligne)),
    ),
  );
}

function cartes(composants, attributs, apres, ouvrir) {
  const carte = (c) => {
    const tete = el("span");
    const majTete = (signaler = true) => {
      const n = aRemplir(c, attributs);
      tete.replaceChildren(n ? el("span", { class: "remplir__reste" }, `${formatNombre(n)} à remplir`) : el("span", { class: "remplir__ok" }, "✓ complet"));
      if (signaler) apres();
    };
    majTete(false);
    return el(
      "div",
      { class: "remplir__carte" },
      el("div", { class: "remplir__carte-tete" }, el("span", { class: "id" }, identifiant(c, ouvrir)), tete),
      el("div", { class: "remplir__carte-designation" }, c.designation),
      attributs.map((a) => {
        const etat = el("span", { class: "remplir__etat" });
        return el(
          "div",
          { class: "remplir__attribut" },
          el("span", { class: "remplir__libelle" }, a.libelle, el("span", { class: "remplir__attendu" }, attenduAttribut(a))),
          champEnregistre(c, a, { bouton: true, etat, apres: majTete }),
          etat,
        );
      }),
    );
  };
  return el("div", { class: "remplir__cartes" }, composants.map(carte));
}

/** Vue « Remplir les attributs » des composants filtrés, sur les attributs choisis.
 * `ouvrir(id)` ouvre la fiche d'un composant dans le panneau. */
export function vueRemplir(composants, attributs, { seulementIncomplets, ouvrir }) {
  if (!attributs.length) return el("p", { class: "texte-doux" }, "Aucun attribut actif : créez-en dans Paramètres › Attributs.");
  const lignes = seulementIncomplets ? composants.filter((c) => aRemplir(c, attributs) > 0) : composants;
  const barre = el("span", { class: "barre" }, el("span", { class: "barre__remplissage" }));
  const texte = el("span", { class: "texte-doux texte-petit" });
  const progression = () => {
    const complets = composants.filter((c) => aRemplir(c, attributs) === 0).length;
    largeur(barre.firstChild, composants.length ? (complets * 100) / composants.length : 0);
    texte.textContent = `${formatNombre(complets)} composant(s) sur ${formatNombre(composants.length)} complet(s)`;
  };
  progression();
  return el(
    "div",
    { class: "remplir" },
    el("div", { class: "remplir__progression" }, barre, texte),
    el("p", { class: "texte-doux texte-petit" }, "Enregistré en quittant la cellule, Tab passe à la suivante. Un nombre peut porter son unité (0,35 kg). « - » ou « Sans objet » : l'attribut ne concerne pas ce composant ; Suppr sur une cellule sans objet la rend à remplir."),
    lignes.length ? [grille(lignes, attributs, progression, ouvrir), cartes(lignes, attributs, progression, ouvrir)] : el("p", { class: "texte-doux" }, "Tout est rempli pour ces composants."),
  );
}
