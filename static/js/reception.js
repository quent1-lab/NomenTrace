// Réception d'une commande ou de plusieurs projets d'une commande commune.
import { formatDate, formatLots, formatNombre, uniteLots } from "./format.js";
import { afficherErreur, el, largeur } from "./ui.js";

function bouton(texte, onclick, principal = false) {
  return el("button", { type: "button", class: principal ? "bouton" : "bouton bouton--discret", onclick }, texte);
}

function pieces(n) {
  return `${formatNombre(n)} pièce${n > 1 ? "s" : ""}`;
}

function quantite(n, parLot) {
  return parLot > 1 ? formatLots(n, parLot) : pieces(n);
}

function preparer(ligne, projet) {
  const reste = Math.max(0, ligne.qte_commandee - ligne.qte_recue);
  const lieu = el("input", {
    class: "champ", type: "text", value: ligne.emplacement_connu ?? "", placeholder: "Non renseigné",
    "aria-label": `Emplacement de ${ligne.composant_id}`,
  });
  // Une ligne complète reste à zéro dans le détail d'une commande simple.
  return { ligne, projet, reste, lieu, qte: reste ? null : 0 };
}

function tuile(saisie, equipe, identifiant, actualiser) {
  const { ligne, projet, reste, lieu } = saisie;
  const { composant_id: id, qte_commandee: commande, qte_recue: recu, qte_par_lot: parLot } = ligne;
  const unite = uniteLots(parLot) || "pièces";
  const champ = el("input", {
    class: "champ", type: "text", inputmode: "numeric", placeholder: "À préciser",
    "aria-label": `Reçu pour ${id}, en ${unite}`, oninput: lire,
  });
  saisie.champ = champ;
  const effet = el("div", { "aria-live": "polite", class: "texte-doux" }, "À préciser");
  const tout = bouton("Tout reçu", () => fixer(reste));
  const rien = bouton("Rien reçu", () => fixer(0));
  const moins = bouton("−", () => fixer((saisie.qte ?? 0) - 1));
  const plus = bouton("+", () => fixer((saisie.qte ?? 0) + 1));
  moins.setAttribute("aria-label", `Retirer ${parLot > 1 ? "un lot" : "une pièce"} pour ${id}`);
  plus.setAttribute("aria-label", `Ajouter ${parLot > 1 ? "un lot" : "une pièce"} pour ${id}`);
  tout.setAttribute("aria-pressed", "false");
  rien.setAttribute("aria-pressed", "false");

  function fixer(n) {
    champ.value = String(Math.max(0, Math.min(reste, n)));
    lire();
  }

  function lire() {
    const texte = champ.value.trim();
    const n = Number(texte);
    const valide = /^\d+$/.test(texte) && Number.isSafeInteger(n) && n <= reste;
    const erreur = !valide && texte !== "";
    saisie.qte = valide ? n : null;
    champ.setAttribute("aria-invalid", String(erreur));
    tout.setAttribute("aria-pressed", String(saisie.qte === reste));
    rien.setAttribute("aria-pressed", String(saisie.qte === 0));
    moins.disabled = saisie.qte === 0;
    plus.disabled = saisie.qte === reste;
    if (!valide) {
      effet.className = erreur ? "texte-alerte" : "texte-doux";
      effet.textContent = erreur ? `Saisir un entier de 0 à ${formatNombre(reste)}.` : "À préciser";
    } else {
      effet.className = n === reste ? "texte-conforme" : "texte-surveiller";
      const ajout = n ? `+ ${pieces(n * parLot)} en stock` : "Aucune entrée";
      effet.textContent = `${ajout} · Reste ${quantite(reste - n, parLot)}`;
    }
    actualiser();
  }

  return el("article", { class: "reception__tuile", "aria-label": [equipe, ligne.designation, id].filter(Boolean).join(" · ") },
    el("div", { class: "reception__ligne" }, el("strong", {}, ligne.designation || "—"),
      equipe ? el("span", { class: "etiquette" }, equipe) : null),
    el("div", { class: "reception__ligne" }, identifiant(ligne, projet),
      el("span", { class: "texte-doux texte-petit" }, parLot > 1 ? formatLots(1, parLot) : "À l’unité")),
    el("div", { class: "reception__ligne" },
      el("span", {}, "Commandé ", el("strong", {}, formatLots(commande, parLot))),
      el("span", {}, "Déjà reçu ", el("strong", {}, formatLots(recu, parLot)))),
    el("div", { class: "barre barre--fine" },
      largeur(el("div", { class: "barre__remplissage" }), 100 * recu / commande)),
    el("div", { class: "reception__ligne" }, "Reste à recevoir", el("strong", {}, quantite(reste, parLot))),
    el("div", { class: "reception__choix" }, tout, rien),
    el("span", {}, `Reçu maintenant, en ${unite}`),
    el("div", { class: "reception__quantite" }, moins, champ, plus),
    effet,
    el("label", {}, "Emplacement", lieu),
  );
}

function bilan(saisies) {
  const renseignees = saisies.filter((s) => s.qte !== null);
  const total = renseignees.reduce((somme, s) => somme + s.qte * s.ligne.qte_par_lot, 0);
  return { nombre: renseignees.length, total };
}

function resume(saisie, emplacement, corriger) {
  const { ligne, qte, reste, lieu } = saisie;
  const parLot = ligne.qte_par_lot;
  const recu = qte === null ? "À préciser" : qte === 0 ? "Rien reçu" : `Reçu ${quantite(qte, parLot)}`;
  const ajout = qte && parLot > 1 ? ` · + ${pieces(qte * parLot)}` : "";
  const destination = lieu.value.trim() || emplacement || "Sans emplacement";
  return el("div", { class: "reception__ligne reception__resume" },
    el("div", {},
      el("strong", {}, ligne.designation || "—"), " · ", ligne.composant_id,
      el("div", { class: qte === null ? "texte-alerte" : "" },
        recu, ajout, ` · Reste ${quantite(reste - (qte ?? 0), parLot)}`, qte ? ` · ${destination}` : "")),
    bouton("Corriger", () => corriger(saisie.champ)),
  );
}

function detail({ ligne, projet, qte, lieu }) {
  // Le serveur refuse une réception concurrente si la quantité lue a changé.
  return {
    ...(projet ? { projet } : {}),
    id: ligne.id, qte, qte_recue_lue: ligne.qte_recue, emplacement: lieu.value.trim() || null,
  };
}

/** Un groupe sans code de projet pour une commande simple, un par projet pour une commune.
 * Les champs de saisie sont conservés pendant la vérification, y compris les valeurs invalides. */
export function reception({ groupes, dateInitiale, auteur = null, identifiant, annuler, valider }) {
  const lignes = [];
  const projets = groupes.map(({ projet, nom, lignes: sources }) => {
    const actives = sources.filter((l) => l.statut_ligne !== "Annulee").map((l) => preparer(l, projet));
    lignes.push(...actives);
    return { nom, saisies: actives.filter((s) => s.reste > 0) };
  }).filter((p) => p.saisies.length);
  const saisies = projets.flatMap((p) => p.saisies);
  const completes = lignes.length - saisies.length;
  const date = el("input", { class: "champ", type: "date", value: dateInitiale });
  const parQui = auteur === null ? null : el("input", { class: "champ", type: "text", value: auteur });
  const emplacement = el("input", { class: "champ", type: "text", placeholder: "Ex. Armoire A - bac 3" });
  function remplir() {
    const valeur = emplacement.value.trim();
    if (!valeur) return;
    for (const { lieu } of lignes) if (!lieu.value.trim()) lieu.value = valeur;
  }

  const compteur = el("div", { class: "reception__ligne", "aria-live": "polite", "aria-atomic": "true" });
  function actualiser() {
    const { nombre, total } = bilan(saisies);
    compteur.replaceChildren(el("strong", {}, `${nombre} / ${saisies.length} renseignées`),
      el("span", {}, `${pieces(total)} à ajouter`));
  }

  const titre = el("h2", { tabindex: "-1" }, "Réception de la livraison");
  const formulaire = el("div", { class: "reception__pile" },
    el("div", { class: "reception__entete" },
      el("label", {}, "Date", date),
      parQui ? el("label", {}, "Reçu par", parQui) : null,
      el("label", {}, "Même emplacement pour tous", emplacement),
      bouton("Remplir les lignes vides", remplir)),
    completes ? el("span", { class: "texte-doux" }, completes === 1
      ? "1 ligne déjà complète" : `${completes} lignes déjà complètes`) : null,
    projets.map(({ nom, saisies }) => el("div", {},
      nom ? el("h3", {}, nom) : null,
      el("div", { class: "reception__grille" }, saisies.map((s) => tuile(s, nom, identifiant, actualiser))))),
  );
  const actions = el("div", { class: "reception__choix" });
  const barre = el("div", { class: "reception__barre" }, compteur, actions);
  const section = el("section", { class: "reception reception__pile" }, titre, formulaire, barre);
  const quitter = bouton("Annuler", annuler);
  const verifier = bouton("Vérifier la réception", verification, true);
  actions.append(quitter, verifier);
  actualiser();

  function retour(cible) {
    titre.textContent = "Réception de la livraison";
    section.replaceChildren(titre, formulaire, barre);
    actions.replaceChildren(quitter, verifier);
    cible.focus({ preventScroll: true });
    cible.scrollIntoView({ block: "center" });
  }

  function verification() {
    const { nombre, total } = bilan(saisies);
    const manque = nombre < saisies.length;
    const commun = emplacement.value.trim() || null;
    const personne = parQui?.value.trim() || null;
    const livraison = {
      date: date.value || null, emplacement: commun,
      ...(parQui ? { par_qui: personne } : {}), lignes: lignes.map(detail),
    };
    const controle = el("div", { class: "reception__pile" },
      el("div", {}, date.value ? `Réception du ${formatDate(date.value)}` : "Date non renseignée",
        personne ? ` · Reçu par ${personne}` : ""),
      manque ? el("strong", { class: "texte-alerte" }, "Préciser chaque quantité. Choisir « Rien reçu » pour un article absent.")
        : !total ? el("strong", { class: "texte-surveiller" }, "Aucune pièce à ajouter au stock.") : null,
      el("span", {}, "Après validation, seul un retour pourra corriger le stock."),
      projets.map(({ nom, saisies }) => el("div", {},
        nom ? el("h3", {}, nom) : null, saisies.map((s) => resume(s, commun, retour)))),
    );
    const revenir = bouton("Retour à la saisie", () => retour(titre));
    const confirmer = bouton("Valider", async () => {
      if (confirmer.disabled) return;
      confirmer.disabled = true;
      controle.inert = true;
      revenir.disabled = true;
      try {
        await valider(livraison);
      } catch (erreur) {
        afficherErreur(erreur);
        confirmer.disabled = false;
        controle.inert = false;
        revenir.disabled = false;
      }
    }, true);
    confirmer.disabled = manque || !total;
    titre.textContent = "Vérifier la réception";
    section.replaceChildren(titre, controle, barre);
    actions.replaceChildren(revenir, confirmer);
    titre.focus({ preventScroll: true });
    titre.scrollIntoView({ block: "start" });
  }

  return section;
}
