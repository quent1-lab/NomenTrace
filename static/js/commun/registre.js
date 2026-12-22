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
  function repere(cle, titre, nombre, classe, detail) {
    const actif = filtres.vue === cle;
    return el("button", {
      type: "button", class: "registre__repere", "aria-pressed": String(actif),
      onclick: () => filtrer({ vue: actif ? "" : cle }),
    }, titre, el("strong", { class: nombre ? classe : "texte-doux" }, formatNombre(nombre)), detail);
  }
  return el("div", { class: "registre__reperes" },
    repere("retard", "En retard", t.nb_en_retard, "texte-alerte"),
    repere("reception", "À réceptionner", t.nb_a_receptionner, "texte-surveiller"),
    el("div", { class: "registre__repere" }, "Engagé HT", el("strong", {}, formatMontant(t.engage_ht)),
      el("small", {}, `dont ${formatMontant(t.dont_estime_ht)} estimés`)),
    repere("devis", "Devis en cours", r.commandes.filter(devis).length, "texte-doux",
      el("small", {}, `${formatMontant(t.devis_ht)} HT hors engagé`)));
}

function recherche(texte) {
  return texte.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
}

function selection(r, f) {
  const terme = recherche(f.q || "");
  return r.commandes.filter((c) =>
    (!terme || recherche(`${c.numero} ${c.fournisseur_nom ?? ""}`).includes(terme)) &&
    (!f.equipe || c.projets.some((p) => p.projet === f.equipe)) &&
    (!f.statut || c.statut === f.statut) &&
    (!f.communes || c.commune) &&
    (f.vue !== "retard" || c.en_retard) &&
    (f.vue !== "reception" || c.a_receptionner) &&
    (f.vue !== "engage" || c.engagee) &&
    (f.vue !== "devis" || devis(c)));
}

function barreFiltres(r, f, filtrer, effacer) {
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
  return el("div", { class: "registre__filtres" }, champ,
    choix("equipe", "Toutes les équipes", r.projets.map((p) => [p.code, p.nom])),
    choix("statut", "Tous les statuts", STATUTS_COMMANDE), communes,
    bouton("Effacer les filtres", effacer));
}

function etat(c) {
  return el("div", { class: "registre__etat" }, badgeStatut(c),
    c.en_retard ? el("span", { class: "puce-fiche puce-fiche--alerte" }, "En retard") : null,
    badgeAReceptionner(c));
}

function quantites(c) {
  return `${formatNombre(c.qte_recue)} / ${formatNombre(c.qte_commandee)}`;
}

function montant(c, part) {
  return el("div", {}, el("strong", {}, formatMontant(c.montant_ht)),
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
  // Le bouton natif couvre la ligne entière, y compris en présentation carte.
  const numero = el("button", {
    type: "button", class: "registre__numero code", onclick: () => ouvrir(c),
    "aria-label": [`Voir le détail de ${c.numero}`, noms, fournisseur].filter(Boolean).join(" · "),
  }, c.numero);
  return el("tr", {},
    el("td", {}, numero, c.commune ? el("small", {}, "Commune") : null),
    el("td", {}, noms || "Aucune part disponible", manquants(c)),
    el("td", {}, el("strong", {}, fournisseur)),
    el("td", {}, etat(c)),
    el("td", { "data-titre": "Commande" }, formatDate(c.date_commande) || "—"),
    el("td", { "data-titre": "Livraison prévue" }, formatDate(c.livraison_annoncee) || "—"),
    el("td", { class: "nombre", "data-titre": "Reçu / commandé" }, quantites(c)),
    el("td", { class: "nombre", "data-titre": "Montant HT" }, montant(c, part)));
}

function resultats(r, f, ouvrir) {
  const lignes = selection(r, f);
  // Sans exclusion, conserver la précision du cumul serveur avant arrondi.
  const engage = lignes.length === r.totaux.nb ? r.totaux.engage_ht
    : lignes.reduce((total, c) => total + (c.engagee ? c.montant_ht : 0), 0);
  const titres = ["Numéro", "Équipe", "Fournisseur", "Statut", "Commande", "Livraison prévue", "Reçu / commandé", "Montant HT"];
  return [
    el("div", { class: "registre__bilan", role: "status" },
      el("strong", {}, f.vue === "engage" ? "Commandes engagées" : "Commandes affichées",
        ` · ${formatNombre(lignes.length)} sur ${formatNombre(r.totaux.nb)}`),
      el("span", {}, "Engagé de la sélection HT · ", el("strong", {}, formatMontant(engage))),
      f.equipe && lignes.some((c) => c.commune) ? el("small", {}, "Communes comptées en totalité") : null),
    lignes.length ? el("div", { class: "registre__liste" },
      el("table", { class: "table" },
        el("thead", {}, el("tr", {}, titres.map((t, i) => el("th", { scope: "col", class: i >= 6 ? "nombre" : "" }, t)))),
        el("tbody", {}, lignes.map((c) => ligne(c, f.equipe, ouvrir)))))
      : el("p", { class: "etat-vide" }, "Aucune commande à afficher."),
  ];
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
  const groupes = c.commune ? (await api.getCommune(dossier.code, c.numero)).projets
    : [{ lignes: await api.getLignesProjet(projet, c.numero) }];
  return reception({
    groupes, dateInitiale: aujourdhui(), auteur: c.commune ? null : dossier.compte.nom,
    identifiant: (l, p) => idComposantSaisie(l.composant_id, { lien: l.lien_produit, projet: p || projet }),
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
  const titre = el("div", { class: "titre-section" },
    el("h1", {}, `Commandes · ${dossier.nom}`),
    el("a", { class: "bouton bouton--discret", href: "#/" }, "Retour au dossier"));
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

  function rendreListe() {
    liste.replaceChildren(...resultats(registre, filtres, ouvrir));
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
        barreFiltres(registre, filtres, filtrer, () => filtrer(null)), liste);
      rendreListe();
      liste.lastElementChild.scrollTop = defilement;
    }
    const commande = registre.commandes.find((c) => c.numero === numero && projetPropre(c) === projet);
    if (commande) montrerCommande(commande);
    else if (numero) afficherErreur("Cette commande n’est plus disponible dans le registre.");
    else if (derniereCommande) {
      const index = selection(registre, filtres).indexOf(derniereCommande);
      liste.querySelectorAll(".registre__numero")[index]?.focus({ preventScroll: true });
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
  return { charger, afficher };
}
