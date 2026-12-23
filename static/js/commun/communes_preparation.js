// Préparation commune à la création et à l'ajout. Les saisies restent dans leurs
// champs jusqu'à la réponse du serveur, y compris si une ligne est refusée.
import { api } from "../api.js";
import { formatLots, formatMontant, lireNombre } from "../format.js";
import { champChoix, champNombre, champTexte, champZone, ligneChamp } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { el, idComposantSaisie, masquerErreur } from "../ui.js";
import { STATUTS_COMMANDE, TYPES_COMMANDE } from "../valeurs.js";
import { nomProjet } from "./elements.js";

export const STATUTS_CHOISIS = STATUTS_COMMANDE.filter((s) => !["Livre partiel", "Livre"].includes(s));

// Une commune cite ses projets hors ligne par leur code : l'écran montre leur nom.
export function nomsManquants(commune) {
  return commune.manquants.map((code) => commune.projets.find((p) => p.projet === code)?.nom ?? code);
}

export function confirmerCommande(lignes, incomplet = false) {
  const n = lignes.length;
  const equipes = new Set(lignes.map((l) => l.projet)).size;
  const effet = `${n} ligne${n > 1 ? "s" : ""} de ${equipes} équipe${equipes > 1 ? "s" : ""}`;
  return confirm(`Passer à « Commandé » ?\n${effet} ${n === 1 ? "passe" : "passent"} à « Commandée ». Aucun mouvement de stock.` +
    (incomplet ? "\nSeules les équipes en ligne sont comptées. Le total est incomplet." : ""));
}

// Un prix proposé peut avoir plus de deux décimales (conversion de TTC en HT).
export function champPrix(prix) {
  const champ = champNombre("pu_ht_devis", prix, 2, { placeholder: "Sans prix" });
  if (prix != null && Math.abs(lireNombre(champ.value) - prix) > Number.EPSILON) {
    champ.value = String(prix).replace(".", ",");
  }
  return champ;
}

function besoin(p, k, fournisseur, actualiser) {
  const coche = el("input", { type: "checkbox", checked: true, onchange: actualiser });
  const qte = champNombre("qte_commandee", k.reste_a_commander_lots || 1, 0, { inputmode: "numeric" });
  const prix = champPrix(k.prix_lot_ht);
  const ligne = el("div", { class: "commune-besoin" },
    el("div", {},
      el("label", { class: "commune-choix" }, coche, el("strong", {}, k.designation || k.id)),
      idComposantSaisie(k.id, { projet: p.projet, lien: k.lien_produit }),
      el("div", { class: "texte-doux" }, `Reste à commander · ${formatLots(k.reste_a_commander_lots, k.qte_par_lot)}`),
      k.fournisseur_nom !== fournisseur
        ? el("div", { class: "texte-surveiller" }, `${k.fournisseur_nom || "Sans fournisseur"} · Vérifier le prix chez ${fournisseur}.`) : null),
    el("div", { class: "commune-prix" },
      ligneChamp("Lots", qte), ligneChamp("Prix du lot HT", prix)));
  function lire() {
    const qte_commandee = lireNombre(qte.value);
    const pu_ht_devis = lireNombre(prix.value);
    const lotsOk = Number.isSafeInteger(qte_commandee) && qte_commandee > 0;
    const prixOk = pu_ht_devis === null || (Number.isFinite(pu_ht_devis) && pu_ht_devis >= 0);
    qte.disabled = prix.disabled = !coche.checked;
    qte.setAttribute("aria-invalid", String(coche.checked && !lotsOk));
    prix.setAttribute("aria-invalid", String(coche.checked && !prixOk));
    return lotsOk && prixOk ? { projet: p.projet, composant_id: k.id, qte_commandee, pu_ht_devis } : null;
  }
  return { k, ligne, coche, lire };
}

// Les parts d'une commande existante changent dès qu'une équipe la rejoint.
// Ne pas répartir ses frais tant qu'il manque une copie.
function apercu(commune, projets, lignes, invalide) {
  if (invalide) return el("p", { class: "texte-alerte" }, "Saisir des lots entiers positifs et des prix positifs ou nuls.");
  const parts = new Map();
  let total = 0;
  let sansPrix = 0;
  function compter(projet, nom, l) {
    if (l.statut_ligne === "Annulee") return;
    if (l.pu_ht_devis == null) sansPrix++;
    const montant = l.qte_commandee * (l.pu_ht_devis ?? 0);
    const part = parts.get(projet) ?? { nom, montant: 0 };
    part.montant += montant;
    parts.set(projet, part);
    total += montant;
  }
  for (const p of commune?.projets ?? []) {
    for (const l of p.lignes) compter(p.projet, p.nom, l);
  }
  for (const l of lignes) compter(l.projet, projets.get(l.projet).nom, l);
  const incomplet = commune?.manquants.length > 0;
  const frais = commune?.frais.reduce((s, f) => s + f.montant_ht, 0) ?? 0;
  const partFrais = incomplet || !parts.size ? 0 : frais / parts.size;
  return el("div", {},
    [...parts.values()].map(({ nom, montant }) => el("div", { class: "registre__part" },
      nom, el("strong", {}, formatMontant(montant + partFrais)))),
    incomplet ? el("p", { class: "texte-surveiller" }, "Répartition suspendue. Seuls les articles connus sont comptés.")
      : frais ? el("p", { class: "texte-doux" }, `Dont ${formatMontant(frais)} de frais répartis à parts égales.`) : null,
    el("div", { class: "registre__part" }, incomplet ? "Sous-total HT" : "Total estimé HT",
      el("strong", {}, formatMontant(total + (incomplet ? 0 : frais)))),
    sansPrix ? el("p", { class: "texte-surveiller" }, `${sansPrix} ligne(s) sans prix comptée(s) à zéro.`) : null,
    lignes.length ? null : el("p", { class: "texte-doux" }, "Sélectionner au moins un composant."));
}

function entete() {
  return el("details", { class: "panneau panneau-repliable" },
    el("summary", {}, el("strong", {}, "Type, statut et références")),
    ligneChamp("Type", champChoix("type", TYPES_COMMANDE, "Commande")),
    ligneChamp("Statut", champChoix("statut", STATUTS_CHOISIS, "A demander")),
    ligneChamp("Demandée par", champTexte("demande_par")),
    ligneChamp("Référence externe", champTexte("reference_externe")),
    ligneChamp("Commentaire", champZone("commentaire")));
}

export async function preparerCommune(code, commune, terminer) {
  const [candidats, fournisseurs, dossier] = await Promise.all([
    api.getCandidatsCommune(code, commune?.numero),
    commune ? [] : api.getFournisseursCommune(code),
    api.getDossier(code),
  ]);
  const absents = new Set(commune ? nomsManquants(commune) : []);
  for (const carte of dossier.projets) if (carte.hors_ligne) absents.add(nomProjet(carte));
  for (const p of candidats) if (p.hors_ligne) absents.add(p.nom);
  const projets = new Map(candidats.filter((p) => !p.hors_ligne).map((p) => [p.projet, p]));
  const fournisseur = commune ? null : champChoix("fournisseur_nom", fournisseurs.map((f) => [f, f]), null,
    { vide: "Choisir un fournisseur", requis: true });
  const groupes = el("div", { class: "commun__principal" });
  const bilan = el("div", { "aria-live": "polite" });
  const erreur = el("div", { class: "texte-alerte", role: "alert" });
  const envoyer = el("button", { class: "bouton", type: "submit" }, commune ? "Ajouter les lignes" : "Créer la commande commune");
  const equipe = champChoix("projet", [...projets.values()].map((p) => [p.projet, p.nom]), null, { vide: "Choisir une équipe" });
  const composant = champChoix("composant", [], null);
  const ajouter = el("button", { type: "button", class: "bouton bouton--discret", onclick: ajouterManuel }, "Ajouter à la sélection");
  const manuel = el("details", { class: "panneau panneau-repliable" },
    el("summary", {}, el("strong", {}, "Ajouter à la main")),
    ligneChamp("Équipe", equipe), ligneChamp("Composant", composant, { aide: "Tous fournisseurs confondus." }), ajouter);
  const contenu = el("div", { class: "commun__colonnes" },
    el("div", { class: "commun__principal" }, el("h3", {}, "Besoins par équipe"), groupes, manuel, commune ? null : entete()),
    el("aside", { class: "panneau commun__cote" },
      el("h3", {}, commune ? "Estimation après ajout" : "Répartition par équipe HT"), bilan, erreur,
      el("div", { class: "actions" },
        el("button", { type: "button", class: "bouton bouton--discret", onclick: () => fermerPanneau() }, "Annuler"), envoyer)));
  const formulaire = el("form", { class: "commune-preparation", onsubmit: valider },
    commune ? el("strong", {}, `${commune.numero} · ${commune.fournisseur_nom}`) : ligneChamp("Fournisseur validé", fournisseur),
    absents.size ? el("p", { class: "fiche__note" }, `Projets hors ligne · ${[...absents].join(", ")}`) : null,
    !commune && !fournisseurs.length ? el("p", { class: "texte-surveiller" }, "Aucun fournisseur validé dans cet organisme.") : null,
    contenu);

  // Un jeu de saisies par fournisseur : en changer puis revenir ne perd rien.
  const parFournisseur = new Map();
  let selections = new Map();
  let nom;
  function choisirFournisseur() {
    nom = commune?.fournisseur_nom ?? fournisseur.value;
    contenu.hidden = !nom;
    const connues = parFournisseur.get(nom);
    selections = connues ?? new Map();
    parFournisseur.set(nom, selections);
    if (!connues) for (const p of projets.values()) {
      selections.set(p.projet, { choix: p.composants
        .filter((k) => k.fournisseur_nom === nom && k.reste_a_commander_lots > 0)
        .map((k) => besoin(p, k, nom, actualiser)) });
    }
    equipe.value = "";
    afficherGroupes();
  }

  function proposer() {
    const p = projets.get(equipe.value);
    const presents = new Set((selections.get(equipe.value)?.choix ?? []).map((s) => s.k));
    const possibles = p?.composants.filter((k) => !presents.has(k)) ?? [];
    composant.replaceChildren(el("option", { value: "" }, p && !possibles.length ? "Tous figurent dans la liste" : "Choisir un composant"),
      ...possibles.map((k) => el("option", { value: k.id }, [k.id, k.designation, k.fournisseur_nom].filter(Boolean).join(" · "))));
    ajouter.disabled = true;
  }

  function ajouterManuel() {
    const p = projets.get(equipe.value);
    const k = p.composants.find((x) => x.id === composant.value);
    const s = besoin(p, k, nom, actualiser);
    selections.get(p.projet).choix.push(s);
    afficherGroupes();
    s.coche.focus();
  }

  function afficherGroupes() {
    groupes.replaceChildren();
    for (const [codeProjet, groupe] of selections) {
      const { choix } = groupe;
      if (!choix.length) continue;
      const tous = el("button", { type: "button", class: "bouton bouton--discret", onclick: () => {
        const cocher = choix.some((s) => !s.coche.checked);
        for (const s of choix) s.coche.checked = cocher;
        actualiser();
      } });
      groupe.bouton = tous;
      groupes.append(el("section", { class: "panneau" },
        el("div", { class: "titre-section" }, el("h3", {}, projets.get(codeProjet).nom), tous),
        choix.map((s) => s.ligne)));
    }
    if (!groupes.childElementCount) groupes.append(el("p", { class: "texte-doux" }, "Aucun besoin restant chez ce fournisseur."));
    proposer();
    actualiser();
  }

  function actualiser() {
    const lignes = [];
    let invalide = false;
    for (const { choix, bouton } of selections.values()) {
      if (!choix.length) continue;
      bouton.replaceChildren(choix.every((s) => s.coche.checked) ? "Tout décocher" : "Tout cocher");
      for (const s of choix) {
        const ligne = s.lire();
        if (!s.coche.checked) continue;
        if (ligne) lignes.push(ligne);
        else invalide = true;
      }
    }
    bilan.replaceChildren(apercu(commune, projets, lignes, invalide));
    envoyer.disabled = invalide || !lignes.length;
    return lignes;
  }

  async function valider(e) {
    e.preventDefault();
    if (formulaire.inert || !nom) return;
    const lignes = actualiser();
    if (envoyer.disabled) return;
    const valeurs = { fournisseur_nom: nom, lignes };
    if (!commune) {
      for (const cle of ["type", "statut", "demande_par", "reference_externe", "commentaire"]) {
        const valeur = formulaire.elements.namedItem(cle).value.trim();
        if (valeur) valeurs[cle] = valeur;
      }
      if (valeurs.statut === "Commande") {
        if (!confirmerCommande(lignes)) return;
        valeurs.type = "Commande";
      }
    }
    formulaire.inert = true;
    erreur.replaceChildren();
    let resultat;
    try {
      resultat = commune ? await api.addLignesCommune(code, commune.numero, lignes) : await api.createCommune(code, valeurs);
      masquerErreur();
      fermerPanneau({ silencieux: true });
    } catch (echec) {
      formulaire.inert = false;
      erreur.replaceChildren(el("span", {}, echec.message));
      erreur.scrollIntoView({ block: "nearest" });
      return;
    }
    terminer(resultat);
  }

  fournisseur?.addEventListener("change", choisirFournisseur);
  equipe.addEventListener("change", proposer);
  composant.addEventListener("change", () => { ajouter.disabled = !composant.value; });
  groupes.addEventListener("input", actualiser);
  choisirFournisseur();
  ouvrirPanneau(commune ? "Ajouter des composants" : "Nouvelle commande commune", formulaire);
  fournisseur?.focus();
}
