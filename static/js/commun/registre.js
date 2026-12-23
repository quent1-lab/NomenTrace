// Registre du dossier. Les montants et les alertes sont portés par les commandes.
// Les parts des projets servent à filtrer et à expliquer la répartition.
import { api, lienFichierCommune, lienFichierDocument } from "../api.js";
import { badgeAReceptionner, badgeStatut } from "../badges.js";
import { sectionDocuments } from "../documents.js";
import { lireLimites } from "../envoi.js";
import { aujourdhui, formatDate, formatMontant, formatNombre } from "../format.js";
import { champChoix, champTexte, ligneChamp } from "../formulaire.js";
import { fermerPanneau, ouvrirPanneau } from "../panneau.js";
import { reception } from "../reception.js";
import { lienRoute } from "../router.js";
import {
  afficherAvertissements, afficherErreur, afficherInformation, el, idComposantSaisie,
  masquerAvertissements, masquerErreur,
} from "../ui.js";
import { STATUTS_COMMANDE } from "../valeurs.js";

import { icone, outil, recherche } from "./elements.js";

export const telephone = window.matchMedia("(max-width: 800px)");

const DATES = [
  ["date_demande", "Demande"],
  ["date_reception_devis", "Devis reçu"],
  ["date_commande", "Commande"],
  ["livraison_annoncee", "Livraison prévue"],
  ["date_reception_annoncee", "Réception annoncée"],
];
const STATUTS_MANUELS = STATUTS_COMMANDE.filter((s) => !["Livre", "Livre partiel"].includes(s));
const NATURES = { Reel: "Réel", Estime: "Estimé", Devis: "Devis" };

function bouton(texte, onclick, principal = false) {
  return el("button", { type: "button", class: principal ? "bouton" : "bouton bouton--discret", onclick }, texte);
}

function projetPropre(c) {
  return c.commune ? "" : c.projets[0].projet;
}

function devis(c) {
  return !c.engagee && c.statut !== "Refuse";
}

function perimetre(r) {
  if (r.complet) return null;
  return el("div", { class: "fiche__note", role: "status" },
    el("strong", {}, "Registre incomplet. Les totaux sont partiels."),
    r.fermes.length ? el("div", {}, `Accès limité aux commandes communes pour les équipes suivantes · ${r.fermes.join(", ")}`) : null,
    r.hors_ligne.length ? el("div", {}, `Projets hors ligne ou illisibles · ${r.hors_ligne.join(", ")}`) : null);
}

function reperes(r, filtres, filtrer) {
  const t = r.totaux;
  function repere(cle, titre, nombre, classe) {
    const actif = filtres.vue === cle;
    return el("button", {
      type: "button", class: "registre__repere", "aria-pressed": String(actif),
      onclick: () => filtrer({ vue: actif ? "" : cle }),
    }, el("strong", { class: nombre ? classe : "texte-doux" }, formatNombre(nombre)), " ", titre);
  }
  return el("div", { class: "commun-pile" },
    el("div", { class: "registre__totaux" },
      el("span", {}, "Engagé HT · ", el("strong", {}, formatMontant(t.engage_ht)),
        t.dont_estime_ht != null && Math.abs(t.dont_estime_ht - t.engage_ht) >= 0.005
          ? el("small", {}, `dont ${formatMontant(t.dont_estime_ht)} estimés`) : null),
      el("small", {}, `Devis hors engagé · ${formatMontant(t.devis_ht)}`)),
    el("div", { class: "registre__reperes" },
      repere("retard", "en retard", t.nb_en_retard, "texte-alerte"),
      repere("reception", "à réceptionner", t.nb_a_receptionner, "texte-surveiller"),
      repere("devis", "devis", r.commandes.filter(devis).length, "texte-doux")));
}

function selection(r, f) {
  const terme = recherche(f.q || "");
  return r.commandes.filter((c) =>
    (!terme || recherche(`${c.numero} ${c.fournisseur_nom ?? ""}`).includes(terme)) &&
    (!f.equipe || c.projets.some((p) => p.projet === f.equipe)) &&
    (!f.statut || c.statut === f.statut) &&
    (!f.communes || c.commune) &&
    (f.vue !== "alertes" || c.en_retard || c.a_receptionner) &&
    (f.vue !== "retard" || c.en_retard) &&
    (f.vue !== "reception" || c.a_receptionner) &&
    (f.vue !== "engage" || c.engagee) &&
    (f.vue !== "devis" || devis(c)));
}

function barreFiltres(r, f, filtrer, effacer, etatFiltres) {
  // Une session de frappe occupe une seule entrée dans l'historique.
  let saisie = false;
  const champ = champTexte("q", f.q, {
    type: "search", placeholder: "Numéro ou fournisseur", "aria-label": "Numéro ou fournisseur",
    oninput: () => {
      filtrer({ q: champ.value }, saisie);
      saisie = true;
    },
    onblur: () => { saisie = false; },
  });
  function choix(cle, libelle, valeurs) {
    const select = champChoix(cle, valeurs, f[cle], { vide: libelle });
    select.setAttribute("aria-label", libelle);
    select.addEventListener("change", () => filtrer({ [cle]: select.value }));
    return select;
  }
  const communes = bouton("Communes", () => filtrer({ communes: f.communes ? "" : "1" }));
  communes.setAttribute("aria-pressed", String(Boolean(f.communes)));
  const nombre = [f.equipe, f.statut, f.communes].filter(Boolean).length;
  const bascule = bouton("", () => {
    etatFiltres.ouvert = !etatFiltres.ouvert;
    bascule.setAttribute("aria-expanded", String(etatFiltres.ouvert));
  });
  bascule.classList.add("registre__bascule");
  bascule.setAttribute("aria-expanded", String(etatFiltres.ouvert));
  bascule.setAttribute("aria-controls", "choix-registre");
  bascule.append(icone("filtre"), nombre ? `Filtres (${nombre})` : "Filtres");
  return el("div", { class: "registre__filtres" }, champ, bascule,
    el("div", { id: "choix-registre" },
      choix("equipe", "Toutes les équipes", r.projets.map((p) => [p.code, p.nom])),
      choix("statut", "Tous les statuts", STATUTS_COMMANDE), communes),
    outil("fermer", "Effacer les filtres", effacer));
}

function etat(c) {
  return el("div", { class: "registre__etat" }, badgeStatut(c),
    c.en_retard ? el("span", { class: "puce-fiche puce-fiche--alerte" }, "En retard") : null,
    badgeAReceptionner(c));
}

function quantites(c) {
  if (c.qte_recue == null || c.qte_commandee == null) return "Inconnu";
  return `${formatNombre(c.qte_recue)} / ${formatNombre(c.qte_commandee)}`;
}

function montant(c, part) {
  return el("div", {}, el("strong", {}, formatMontant(c.montant_ht) || "Inconnu"),
    el("small", { class: "texte-doux" }, NATURES[c.nature_montant]),
    part ? el("small", {}, `dont ${formatMontant(part.montant_ht)} pour ${part.nom}`) : null);
}

function manquants(c) {
  return c.manquants.length
    ? el("small", { class: "texte-surveiller" }, `Parts manquantes · ${c.manquants.join(", ")}`) : null;
}

function ligne(c, equipe, ouvrir) {
  const part = c.commune && c.projets.find((p) => p.projet === equipe);
  const noms = c.projets.map((p) => p.nom).join(", ");
  const fournisseur = c.fournisseur_nom || "Sans fournisseur";
  const action = {
    type: "button", onclick: () => ouvrir(c), "data-commande": `${projetPropre(c)}/${c.numero}`,
    "aria-label": [`Voir le détail de ${c.numero}`, noms, fournisseur].filter(Boolean).join(" · "),
  };
  if (telephone.matches) {
    return el("button", { ...action, class: "ligne-commune ligne-achat" },
      el("span", { class: "commun-texte" },
        el("strong", {}, fournisseur), " ", el("code", {}, c.numero),
        el("small", {}, noms || "Aucune part disponible", c.commune ? " · Commune" : null), manquants(c),
        c.statut !== "Commande" ? badgeStatut(c) : null,
        badgeAReceptionner(c)),
      el("span", { class: "achat-montant" },
        el("strong", {}, formatMontant(c.montant_ht) || "Inconnu"),
        el("small", {}, NATURES[c.nature_montant], " HT"),
        part ? el("small", {}, `dont ${formatMontant(part.montant_ht)} pour ${part.nom}`) : null,
        el("small", {}, c.manquants.length ? "Réception incomplète" : `Reçu ${quantites(c)}`)),
      icone("droite"));
  }
  const numero = el("button", { ...action, class: "registre__numero code" }, c.numero);
  return el("tr", {},
    el("td", {}, numero, c.commune ? el("small", {}, "Commune") : null),
    el("td", {}, noms || "Aucune part disponible", manquants(c)),
    el("td", {}, el("strong", {}, fournisseur)),
    el("td", {}, etat(c)),
    el("td", {}, formatDate(c.date_commande) || "—"),
    el("td", {}, formatDate(c.livraison_annoncee) || "—"),
    el("td", { class: "nombre" }, quantites(c)),
    el("td", { class: "nombre" }, montant(c, part)));
}

// Livrée d'après son statut, mais encore à entrer en stock : elle reste à traiter.
function terminee(c) {
  return c.statut === "Refuse" || (c.statut === "Livre" && !c.a_receptionner);
}

function livraisons(lignes, equipe, ouvrir) {
  const groupes = new Map();
  for (const c of lignes) {
    const date = c.livraison_annoncee;
    const cle = terminee(c) ? "3" : !date ? "2" : (c.en_retard ? "0" : "1") + date;
    if (!groupes.has(cle)) groupes.set(cle, []);
    groupes.get(cle).push(c);
  }
  return el("div", { class: "commun-pile" }, [...groupes.keys()].sort().map((cle) => {
    const retard = cle.startsWith("0");
    const titre = cle === "3" ? "Terminées" : cle === "2" ? "Sans date" : `Livraison du ${formatDate(cle.slice(1))}`;
    return el("section", {},
      el("h2", { class: retard ? "texte-alerte" : "" }, icone("calendrier"), titre,
        retard ? el("span", { class: "puce-fiche puce-fiche--alerte" }, "En retard") : null),
      el("div", { class: "cadre-commun" }, groupes.get(cle).map((c) => ligne(c, equipe, ouvrir))));
  }));
}

function resultats(r, f, ouvrir) {
  const lignes = selection(r, f);
  // Sans exclusion, conserver la précision du cumul serveur avant arrondi.
  const tout = lignes.length === r.totaux.nb;
  const engage = tout ? r.totaux.engage_ht
    : lignes.reduce((total, c) => total + (c.engagee ? c.montant_ht : 0), 0);
  const titres = ["Numéro", "Équipe", "Fournisseur", "Statut", "Commande", "Livraison prévue", "Reçu / commandé", "Montant HT"];
  const nombre = formatNombre(lignes.length);
  const titre = f.vue === "engage" ? "Commandes engagées" : f.vue === "alertes" ? "Commandes en alerte" : "";
  const bilan = el("div", { class: "registre__bilan", role: "status" },
    el("strong", {}, titre ? titre + " · " : "",
      tout && !titre ? `${nombre} commande${lignes.length > 1 ? "s" : ""}` : `${nombre} sur ${formatNombre(r.totaux.nb)}`),
    !tout ? el("span", {}, "Sélection engagée HT · ", el("strong", {}, formatMontant(engage))) : null,
    f.equipe && lignes.some((c) => c.commune) ? el("small", {}, "Communes comptées en totalité") : null);
  if (!lignes.length) return [bilan, el("p", { class: "etat-vide" }, "Aucune commande à afficher.")];
  if (telephone.matches) return [bilan, livraisons(lignes, f.equipe, ouvrir)];
  return [bilan, el("div", { class: "registre__liste" },
    el("table", { class: "table" },
      el("thead", {}, el("tr", {}, titres.map((t, i) => el("th", { scope: "col", class: i >= 6 ? "nombre" : "" }, t)))),
      el("tbody", {}, lignes.map((c) => ligne(c, f.equipe, ouvrir)))))];
}

function formulaireStatut(code, c, initial, retour, actualiser) {
  const statut = STATUTS_MANUELS.includes(c.statut) ? champChoix("statut", STATUTS_MANUELS, initial) : null;
  const enregistrer = el("button", { class: "bouton", type: "submit" }, "Enregistrer");
  const formulaire = el("form", { class: "formulaire" },
    statut ? ligneChamp("Statut", statut) : badgeStatut(c),
    el("p", { class: "texte-doux" }, "Les statuts Livré et Livré partiel suivent les réceptions en stock."),
    DATES.map(([cle, titre]) => ligneChamp(titre, champTexte(cle, c[cle], { type: "date" }))),
    el("div", { class: "actions-formulaire" }, bouton("Annuler", retour), enregistrer));
  formulaire.addEventListener("submit", async (e) => {
    e.preventDefault();
    const modifs = {};
    if (statut && statut.value !== c.statut) modifs.statut = statut.value;
    for (const [cle] of DATES) {
      const valeur = formulaire.elements.namedItem(cle).value || null;
      if (valeur !== c[cle]) modifs[cle] = valeur;
    }
    if (!Object.keys(modifs).length) return retour();
    formulaire.inert = true;
    try {
      const resultat = c.commune ? await api.patchCommune(code, c.numero, modifs)
        : await api.patchCommandeProjet(projetPropre(c), c.numero, modifs);
      await actualiser(resultat);
    } catch (erreur) {
      formulaire.inert = false;
      afficherErreur(erreur);
    }
  });
  return formulaire;
}

async function documents(code, c, retour, actualiser) {
  const projet = projetPropre(c);
  const n = c.numero;
  const commune = c.commune ? await api.getCommune(code, n) : null;
  const options = commune ? {
    documents: commune.documents,
    limites: () => lireLimites(commune.projets[0]?.projet),
    depot: commune.acheteur && !commune.archive && commune.projets.length > 0,
    aide: commune.projets.length ? "Le document sera joint à chaque projet de la commande."
      : "Ajoutez d’abord des lignes dans la commande commune.",
    lien: (d) => lienFichierCommune(code, n, d.copies[0].projet, d.copies[0].id),
    deposer: (donnees, suivi) => api.deposerDocumentsCommune(code, n, donnees, suivi),
    retirer: (d) => api.retirerDocumentCommune(code, n, d.empreinte),
  } : {
    documents: await api.getDocumentsCommandeProjet(projet, n),
    limites: () => lireLimites(projet),
    lien: (d) => lienFichierDocument(d.id, projet),
    deposer: (donnees, suivi) => api.deposerDocumentsCommandeProjet(projet, n, donnees, suivi),
    retirer: (d) => api.retirerDocumentProjet(projet, d.id),
  };
  return el("div", {}, bouton("Retour à la commande", retour),
    sectionDocuments({ ...options, typeParDefaut: c.type === "Devis" ? "Devis" : "Bon de commande",
      surChangement: () => actualiser() }));
}

async function recevoir(dossier, c, retour, actualiser) {
  const projet = projetPropre(c);
  const commande = c.commune ? await api.getCommune(dossier.code, c.numero) : c;
  const groupes = c.commune ? commande.projets : [{ lignes: await api.getLignesProjet(projet, c.numero) }];
  return reception({
    commande, contexte: c.commune ? dossier.nom : c.projets[0].nom,
    groupes, dateInitiale: aujourdhui(), auteur: dossier.compte.local ? "" : dossier.compte.nom,
    identifiant: (l, p) => {
      const code = p || projet;
      const id = idComposantSaisie(l.composant_id, { lien: l.lien_produit, projet: code });
      if (!dossier.projets.some((e) => e.code === code && e.acces && !e.hors_ligne)) {
        id.firstChild.replaceWith(el("code", {}, l.composant_id));
      }
      return id;
    },
    annuler: retour,
    valider: async (livraison) => {
      const resultat = c.commune
        ? await api.receptionnerCommune(dossier.code, c.numero, {
            ...livraison, lignes: livraison.lignes.filter((l) => l.qte > 0),
          })
        : await api.receptionnerProjet(projet, c.numero, livraison);
      await actualiser(resultat);
    },
  });
}

function fiche(dossier, c, acheteur, actualiser) {
  const zone = el("div", { class: "registre-fiche", tabindex: "-1" });
  const href = c.commune ? `#/communes/${c.numero}` : `/p/${projetPropre(c)}/#/achats/${encodeURIComponent(c.numero)}`;
  function montrer(...elements) {
    zone.replaceChildren(...elements);
    zone.focus({ preventScroll: true });
    zone.parentElement.scrollTop = 0;
  }
  async function charger(action) {
    // Un message resté en bas d'écran couvrirait les boutons au téléphone.
    masquerAvertissements();
    zone.inert = true;
    try {
      const section = await action();
      if (zone.isConnected) montrer(section);
    } catch (erreur) {
      afficherErreur(erreur);
    } finally {
      zone.inert = false;
    }
  }
  function modifier(statut = c.statut) {
    montrer(formulaireStatut(dossier.code, c, statut, resume, actualiser));
  }
  function actions() {
    return el("div", { class: "registre__actions" },
      c.statut === "Devis recu" ? bouton("Valider le devis", () => modifier("Devis valide"), true) : null,
      c.statut === "Devis valide" ? bouton("Passer commande", () => modifier("Commande"), true) : null,
      c.engagee && c.nb_lignes_a_recevoir > 0
        ? bouton("Réceptionner", () => charger(() => recevoir(dossier, c, resume, actualiser)), true) : null,
      bouton("Statut et dates", () => modifier()),
      bouton("Déposer un document", () => charger(() => documents(dossier.code, c, resume, actualiser))));
  }
  function resume() {
    const dates = [...DATES, ["date_reception_reelle", "Réception réelle"]];
    montrer(
      el("div", { class: "registre__bilan" }, el("strong", {}, c.fournisseur_nom || "Sans fournisseur"), etat(c)),
      el("div", { class: "registre__bilan" }, "Montant HT", montant(c),
        el("a", { class: "bouton bouton--discret", href }, "Ouvrir la commande")),
      el("section", {}, el("h2", {}, "Répartition par projet"),
        c.projets.map((p) => el("div", { class: "registre__part" },
          el("div", {}, el("strong", {}, p.nom), " · ", p.numero_local, etat(p)),
          el("span", {}, `Reçu / commandé · ${quantites(p)}`), montant(p))),
        manquants(c)),
      el("dl", { class: "fiche__champs" }, dates.flatMap(([cle, titre]) => [
        el("dt", {}, titre), el("dd", {}, formatDate(c[cle]) || "—"),
      ])),
      ...(acheteur ? [actions()] : []));
  }
  return { zone, resume };
}

export function creerRegistre(dossier, contenu) {
  const liste = el("div", { class: "registre__resultats" });
  const cadre = el("section", { class: "registre", "aria-label": "Commandes du dossier" });
  const titre = el("div", { class: "titre-commun" },
    el("h1", {}, "Commandes", el("small", {}, dossier.nom)),
    el("a", { class: "bouton bouton--discret", href: `/o/${dossier.organisme.code}/`,
      "aria-label": `Organisme · ${dossier.organisme.nom}` }, icone("ecole"), "Organisme"));
  const etatFiltres = { ouvert: false };
  contenu.replaceChildren(cadre);
  let registre;
  let filtres;
  let version = 0;
  let derniereCommande;
  let adresseListe;

  function filtrer(modifs, remplacer = false) {
    filtres = modifs ? { ...filtres, ...modifs } : {};
    const adresse = lienRoute("/commandes", filtres);
    if (adresse !== window.location.hash) {
      if (remplacer) history.replaceState(null, "", adresse);
      else history.pushState(null, "", adresse);
    }
    // Garder le champ et sa sélection pendant la frappe.
    if (modifs && "q" in modifs) {
      adresseListe = adresse;
      rendreListe();
    } else {
      const index = [...cadre.querySelectorAll("button, select")].indexOf(document.activeElement);
      afficher();
      cadre.querySelectorAll("button, select")[index]?.focus({ preventScroll: true });
    }
  }

  function retrouver(cle) {
    const ligne = [...liste.querySelectorAll("[data-commande]")].find((b) => b.dataset.commande === cle);
    ligne?.focus({ preventScroll: true });
  }

  function rendreListe() {
    if (!registre || !actif()) return;
    const cle = document.activeElement.dataset.commande;
    liste.replaceChildren(...resultats(registre, filtres, ouvrir));
    if (cle) retrouver(cle);
  }

  function ouvrir(c) {
    const adresse = lienRoute("/commandes", { ...filtres, numero: c.numero, projet: projetPropre(c) });
    history.pushState({ ficheRegistre: true }, "", adresse);
    montrerCommande(c);
  }

  function fermer() {
    if (history.state?.ficheRegistre) history.back();
    else {
      history.replaceState(null, "", lienRoute("/commandes", filtres));
      afficher();
    }
  }

  function montrerCommande(c) {
    cadre.inert = true;
    derniereCommande = c;
    const panneau = fiche(dossier, c, registre.acheteur, async (resultat) => {
      masquerErreur();
      if (resultat) {
        masquerAvertissements();
        const messages = [...(resultat.avertissements || [])];
        const synchro = resultat.synchronisation;
        if (synchro?.manquants?.length || synchro?.perimee) messages.push("Copies des projets en attente de synchronisation.");
        if (messages.length) afficherAvertissements(messages);
        else if (resultat.entrees) {
          const pieces = resultat.entrees.reduce((somme, e) => somme + e.pieces, 0);
          afficherInformation(`Ajout au stock · ${formatNombre(pieces)} pièce${pieces > 1 ? "s" : ""}.`);
        } else afficherInformation(`${c.numero} enregistrée.`);
      }
      // Une écriture réussie ne doit jamais pouvoir être rejouée si la relecture échoue.
      if (panneau.zone.isConnected) panneau.zone.replaceChildren(el("p", {}, "Mise à jour…"));
      await charger();
    });
    ouvrirPanneau(c.commune ? `Commande commune · ${c.numero}` : c.numero, panneau.zone, fermer);
    panneau.resume();
  }

  function afficher() {
    if (!registre || !actif()) return;
    fermerPanneau({ silencieux: true });
    cadre.inert = false;
    const params = new URLSearchParams(window.location.hash.split("?")[1]);
    const { numero, projet = "", ...choix } = Object.fromEntries(params);
    filtres = choix;
    const adresse = lienRoute("/commandes", filtres);
    if (adresseListe !== adresse) {
      const defilement = adresseListe ? 0 : liste.lastElementChild?.scrollTop || 0;
      adresseListe = adresse;
      const alerte = perimetre(registre);
      cadre.replaceChildren(titre, ...(alerte ? [alerte] : []), reperes(registre, filtres, filtrer),
        barreFiltres(registre, filtres, filtrer, () => filtrer(null), etatFiltres), liste);
      rendreListe();
      liste.lastElementChild.scrollTop = defilement;
    }
    const commande = registre.commandes.find((c) => c.numero === numero && projetPropre(c) === projet);
    if (commande) montrerCommande(commande);
    else if (numero) afficherErreur("Cette commande n’est plus disponible dans le registre.");
    else if (derniereCommande) {
      retrouver(`${projetPropre(derniereCommande)}/${derniereCommande.numero}`);
      derniereCommande = null;
    }
  }

  function actif() {
    return cadre.isConnected && window.location.hash.split("?")[0] === "#/commandes";
  }

  async function charger() {
    if (!actif()) return;
    const lecture = ++version;
    if (!registre) cadre.replaceChildren(titre, el("p", {}, "Chargement des commandes…"));
    try {
      const donnees = await api.getRegistreAchats(dossier.code);
      if (lecture !== version || !actif()) return;
      masquerErreur();
      registre = donnees;
      adresseListe = null;
      afficher();
    } catch (erreur) {
      if (lecture !== version || !actif()) return;
      fermerPanneau({ silencieux: true });
      cadre.inert = false;
      registre = null;
      cadre.replaceChildren(titre, bouton("Recharger les commandes", charger));
      afficherErreur(erreur);
    }
  }
  return { charger, afficher, rendreListe };
}
