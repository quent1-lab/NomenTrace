// Pages communes, hors de tout projet : accueil (/), dossier (/d/<code>/), commande commune
// (/d/<code>/#/communes/CC-NNN), organisme (/o/<code>/). Le serveur sert la même page pour
// tous ; elle lit son adresse.
// Un compte qui n'a qu'un projet est envoyé directement dessus, sauf avec « ?accueil ».

import { api } from "./api.js";
import { afficherCommune } from "./commun/communes.js";
import { afficherDossier } from "./commun/dossier.js";
import { afficherCompte, carteProjet, codeDepuis, formulairePanneau, icone, nomProjet, outil, ouvrirMenu, recherche, signauxAchats, titreDossier } from "./commun/elements.js";
import { afficherOrganisme } from "./commun/organisme.js";
import { champChoix, champTexte } from "./formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "./panneau.js";
import { afficherErreur, el } from "./ui.js";

const contenu = document.getElementById("contenu-commun");
const fil = document.getElementById("fil-commun");

document.querySelector(".entete__lien").prepend(icone("cube"));

function nouvelOrganisme() {
  const nom = champTexte("nom", "", { maxlength: "80" });
  const code = champTexte("code", "", { maxlength: "40" });
  nom.addEventListener("input", () => {
    code.value = codeDepuis(nom.value);
  });
  const formulaire = formulairePanneau(
    [
      ["Nom", nom, { requis: true }],
      ["Code d'adresse", code, { requis: true, aide: "Figé après la création." }],
    ],
    "Créer l'organisme",
    async (champs) => {
      await api.createOrganisme({ nom: champs.nom.value.trim(), code: champs.code.value.trim() });
      fermerPanneau({ silencieux: true });
      await afficherAccueil();
    },
  );
  ouvrirPanneau("Nouvel organisme", formulaire);
  nom.focus();
}

function ranger(carte, dossiers) {
  const choix = champChoix("dossier", dossiers.map((d) => [d.code, `${d.organisme} › ${d.nom}`]), null, { vide: "Choisir un dossier" });
  const equipe = champTexte("nom_equipe", carte.nom_equipe ?? "", { maxlength: "80" });
  const formulaire = formulairePanneau(
    [
      ["Dossier", choix, { requis: true }],
      ["Nom d'équipe", equipe],
    ],
    "Ranger",
    async (champs) => {
      if (!champs.dossier.value) throw new Error("Choisir un dossier.");
      await api.patchProjet(carte.code, { dossier: champs.dossier.value, nom_equipe: champs.nom_equipe.value.trim() || null });
      fermerPanneau({ silencieux: true });
      await afficherAccueil();
    },
  );
  ouvrirPanneau("Ranger dans un dossier", formulaire);
}

function priorite(dossier) {
  if (dossier.achats?.nb_en_retard) return 0;
  return dossier.achats?.nb_a_receptionner ? 1 : 2;
}

function pastille(alerte, texte) {
  const retard = alerte.en_retard;
  const titre = retard ? "En retard" : "À réceptionner";
  return el("span", { class: retard ? "puce-fiche puce-fiche--alerte" : "puce-fiche signal-reception", title: titre },
    texte ? icone(retard ? "horloge" : "boite") : null, texte || titre);
}

function ligneEquipe(carte, dossier, propres) {
  const commandes = dossier.page && dossier.achats && carte.acces && !carte.hors_ligne
    ? el("a", {
        class: "bouton bouton--discret",
        href: `/d/${dossier.code}/#/commandes?equipe=${encodeURIComponent(carte.code)}`,
        "aria-label": `Commandes de ${nomProjet(carte)}`,
      }, icone("achats"), "Commandes")
    : null;
  const [premiere, ...autres] = propres;
  const fournisseur = premiere?.fournisseur_nom || "Sans fournisseur";
  return carteProjet(carte, commandes, {
    pastille: premiere ? pastille(premiere, fournisseur + (autres.length ? ` +${autres.length}` : "")) : null,
  });
}

function carteDossier(dossier) {
  const url = `/d/${dossier.code}/#/commandes?`;
  const alertes = dossier.page ? dossier.achats?.alertes ?? [] : [];
  const communes = alertes.filter((a) => a.commune);
  const propres = new Map();
  for (const alerte of alertes) {
    if (alerte.commune) continue;
    for (const { projet } of alerte.projets) {
      if (!propres.has(projet)) propres.set(projet, []);
      propres.get(projet).push(alerte);
    }
  }
  const equipes = (a) => a.projets.map((p) => p.nom).join(" + ");
  const commune = (a) => el("a", { class: "ligne-commune alerte-commune",
    href: url + `communes=1&numero=${encodeURIComponent(a.numero)}&projet=` },
    icone("equipe"), el("div", { class: "commun-texte" },
      el("strong", {}, a.fournisseur_nom || "Sans fournisseur", equipes(a) ? ` · ${equipes(a)}` : ""),
      el("small", {}, "Commune · ", el("code", {}, a.numero))),
    pastille(a), icone("droite"));
  return el("section", { class: "cadre-commun commun__dossier" },
    titreDossier(dossier, dossier.projets.length),
    dossier.page ? signauxAchats(dossier.code, dossier.achats, dossier.enveloppe_ht) : null,
    alertes.length ? el("a", { class: "ligne-commune resume-alertes", href: url + "vue=alertes" },
      el("span", { class: "commun-texte" }, alertes.map((a) =>
        [a.fournisseur_nom || "Sans fournisseur", equipes(a)].filter(Boolean).join(" · ")).join(", ")), icone("droite")) : null,
    el("div", { class: "detail-dossier" },
      dossier.projets.length ? dossier.projets.map((c) => ligneEquipe(c, dossier, propres.get(c.code) ?? []))
        : el("p", { class: "texte-doux" }, "Aucun projet dans ce dossier."),
      communes.slice(0, 3).map(commune),
      communes.length > 3 ? el("a", { class: "ligne-commune", href: url + "communes=1&vue=alertes" },
        el("strong", { class: "commun-texte" }, `${communes.length - 3} autre${communes.length > 4 ? "s" : ""}`), icone("droite")) : null));
}

function sectionOrganisme(org, bascule) {
  const titre = el(org.page ? "a" : "div", { class: "ligne-commune cadre-commun", href: org.page ? `/o/${org.code}/` : null },
    icone("ecole"), el("span", { class: "commun-texte" }, org.nom,
      org.page && org.a_valider ? el("small", {}, `${org.a_valider} fournisseur${org.a_valider > 1 ? "s" : ""} à valider`) : null),
    org.page ? icone("droite") : null);
  const dossiers = [...org.dossiers].sort((a, b) => priorite(a) - priorite(b));
  return el("section", { class: "commun-pile" },
    el("h1", { class: "titre-organisme" }, titre, bascule),
    dossiers.length ? el("div", { class: "comparaison-dossiers" }, dossiers.map(carteDossier))
      : el("p", { class: "texte-doux" }, "Aucun dossier."));
}

function rechercherProjets(dossiers, horsDossier, bouton) {
  const champ = champTexte("recherche", "", { type: "search", placeholder: "Dossier ou projet", "aria-label": "Dossier ou projet" });
  const resultats = el("div", { class: "commun-pile" });
  function filtrer() {
    const terme = recherche(champ.value);
    const correspond = (c) => recherche(nomProjet(c) + " " + c.code).includes(terme);
    const lignes = [];
    for (const d of dossiers) {
      const tous = recherche(d.nom + " " + d.code).includes(terme);
      const projets = tous ? d.projets : d.projets.filter(correspond);
      if (tous || projets.length) lignes.push(el("div", { class: "cadre-commun" },
        titreDossier(d, d.projets.length), projets.map((c) => ligneEquipe(c, d, []))));
    }
    const seuls = horsDossier.filter(correspond);
    if (seuls.length) lignes.push(el("div", { class: "cadre-commun" }, seuls.map((c) => carteProjet(c))));
    resultats.replaceChildren(...(lignes.length ? lignes : [el("p", { class: "texte-doux" }, "Aucun résultat.")]));
  }
  champ.addEventListener("input", filtrer);
  filtrer();
  ouvrirMenu("Accès rapide", el("div", { class: "commun-pile" }, champ, resultats), bouton);
}

async function afficherAccueil() {
  const accueil = await api.getAccueil();
  if (accueil.destination && !new URLSearchParams(window.location.search).has("accueil")) {
    window.location.replace(accueil.destination + window.location.hash);
    return;
  }
  fil.textContent = "Vos projets";
  const serveur = accueil.compte.admin_serveur;
  const dossiers = accueil.organismes.flatMap((o) => o.dossiers.map((d) => ({ ...d, organisme: o.nom })));
  const nombreux = dossiers.reduce((n, d) => n + d.projets.length, accueil.hors_dossier.length) >= 8;
  afficherCompte(accueil.compte, {
    creer: nouvelOrganisme,
    chercher: nombreux ? (e) => rechercherProjets(dossiers, accueil.hors_dossier, e.currentTarget) : null,
  });
  const bascule = nombreux && dossiers.length ? outil("reduire", "Résumer les dossiers", () => {
    const reduit = contenu.classList.toggle("dossiers-reduits");
    bascule.setAttribute("aria-expanded", String(!reduit));
    bascule.title = reduit ? "Afficher les projets" : "Résumer les dossiers";
    bascule.setAttribute("aria-label", bascule.title);
    bascule.replaceChildren(icone(reduit ? "ouvrir" : "reduire"));
  }) : null;
  contenu.classList.remove("dossiers-reduits");
  bascule?.setAttribute("aria-expanded", "true");
  const horsDossier = accueil.hors_dossier.map((c) =>
    carteProjet(c, serveur ? el("button", { type: "button", class: "bouton bouton--discret",
      "aria-label": `Ranger ${nomProjet(c)} dans un dossier`, onclick: () => ranger(c, dossiers) }, icone("ranger"), "Ranger") : null),
  );
  const vide = !accueil.organismes.length && !horsDossier.length;
  const sections = [
    accueil.alertes.length
      ? el("div", { class: "fiche__note", role: "alert" }, accueil.alertes.map((a) => el("p", {}, a)))
      : null,
    accueil.organismes.map((o, i) => sectionOrganisme(o, i === 0 ? bascule : null)),
    horsDossier.length
      ? el("section", {}, el("h2", {}, "Hors dossier"), el("div", { class: "cadre-commun" }, horsDossier))
      : null,
    vide ? el("p", { class: "etat-vide" }, "Aucun projet ne vous est ouvert pour l'instant.") : null,
  ];
  contenu.replaceChildren(...sections.flat().filter(Boolean));
}

async function demarrer() {
  const [, niveau, code] = window.location.pathname.match(/^\/([do])\/([a-z0-9][a-z0-9-]*)\/$/) ?? [];
  try {
    const commune = window.location.hash.match(/^#\/communes\/(CC-\d+)$/)?.[1];
    if (niveau === "d" && commune) await afficherCommune(code, commune, { contenu, fil });
    else if (niveau === "d") await afficherDossier(code, { contenu, fil });
    else if (niveau === "o") await afficherOrganisme(code, { contenu, fil });
    else await afficherAccueil();
  } catch (erreur) {
    afficherErreur(erreur);
  }
}

window.addEventListener("hashchange", demarrer);
demarrer();
