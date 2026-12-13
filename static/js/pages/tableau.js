// Tableau de bord (#/) : lecture de la traçabilité, sans saisie. Le contenu suit l'état du
// projet (démarrage, chiffrage, achats, montage), calculé par le serveur et jamais affiché.
// Sur un ordinateur, tout tient sur un écran sans défilement ; sur téléphone, quatre cartes
// courtes (budget, à traiter, échéances, avancement) et le reste masqué.

import { api } from "../api.js";
import { formatMontant, formatNombre, formatPourcent } from "../format.js";
import { lienRoute } from "../router.js";
import { estAdmin, modeLocal } from "../session.js";
import { couleurBloc, el, largeur, rangsBlocs } from "../ui.js";
import { graphiqueDepenses } from "./tableau_depenses.js";
import { lienFiche } from "../fiche_composant.js";

const LARGEUR_TELEPHONE = 800;
const DETAILS_MAX = 3;
const CENTIME = 0.005;

let nettoyer = null;

// --- Petits éléments -------------------------------------------------------------------

function panneau(classe, titre, precision, ...enfants) {
  return el(
    "section",
    { class: `tb-panneau ${classe}` },
    el("h2", {}, titre, precision ? el("small", {}, precision) : null),
    ...enfants,
  );
}

function montantRond(valeur) {
  return `${formatNombre(Math.round(valeur))} €`;
}

function pluriel(n, singulier, plurielTexte = `${singulier}s`) {
  return n > 1 ? plurielTexte : singulier;
}

function dateCourte(iso) {
  if (!iso) return "";
  const [, mois, jour] = iso.split("-");
  return `${jour}/${mois}`;
}

function joursEntre(debut, fin) {
  return Math.round((Date.parse(fin) - Date.parse(debut)) / 86400000);
}

function barre(classe, pourcent) {
  return largeur(el("span", { class: classe }), pourcent);
}

function decale(element, pourcent) {
  element.style.left = `${Math.max(0, Math.min(100, pourcent))}%`;
  return element;
}

function segments(parts, classe = "tb-segments") {
  const total = parts.reduce((s, p) => s + p.n, 0) || 1;
  return el("div", { class: classe }, parts.map((p) => barre(`tb-seg ${p.classe}`, (p.n / total) * 100)));
}

function compte(parts) {
  return el(
    "div",
    { class: "tb-compte" },
    parts.map((p) => el("div", {}, el("b", {}, formatNombre(p.n)), el("i", { class: `tb-pastille ${p.classe}` }), p.libelle)),
  );
}

function legende(...elements) {
  return el("div", { class: "tb-legende" }, ...elements);
}

function cle(classe, texte) {
  return el("span", {}, el("i", { class: `tb-cle ${classe}` }), texte);
}

// --- Budget ----------------------------------------------------------------------------

// Barre à puces : commandé, puis à commander (hachuré), trait du budget, dépassement en rouge.
function barreBudget(budget, commande, reste, { chiffrage = false } = {}) {
  const fin = commande + reste;
  const echelle = Math.max(budget || 0, fin) || 1;
  const pct = (v) => (v / echelle) * 100;
  const conteneur = el("div", { class: "tb-bullet" });
  if (commande > 0) {
    conteneur.append(decale(barre("tb-bullet__seg tb-commande", pct(commande)), 0));
    conteneur.lastChild.textContent = `Commandé ${formatMontant(commande)}`;
  }
  if (reste > 0) {
    const seg = decale(barre("tb-bullet__seg tb-hachure", pct(reste)), pct(commande));
    seg.textContent = chiffrage ? `Estimé ${formatMontant(reste)}` : `≈ ${montantRond(reste)}`;
    conteneur.append(seg);
  }
  if (budget && fin > budget + CENTIME) {
    conteneur.append(decale(barre("tb-bullet__depasse", pct(fin - budget)), pct(budget)));
  }
  if (budget) conteneur.append(decale(el("span", { class: "tb-bullet__budget" }), pct(budget)));
  return conteneur;
}

function phraseBudget(marge, budget, suite) {
  if (budget === null || budget === undefined) {
    return el("div", { class: "tb-reponse" }, el("b", {}, "Budget non défini"));
  }
  const depasse = marge < -CENTIME;
  return el(
    "div",
    { class: "tb-reponse" },
    el("b", { class: depasse ? "texte-alerte" : "" }, formatMontant(Math.abs(marge))),
    el("span", {}, depasse ? suite.depassement : suite.marge),
  );
}

function blocLePlusDepasse(blocs) {
  const depasses = blocs.filter((b) => b.budget_cible_ht !== null && b.marge_prevue_ht < -CENTIME);
  depasses.sort((a, b) => a.marge_prevue_ht - b.marge_prevue_ht);
  return depasses[0] ?? null;
}

function resumeTelephone(lignes, bloc) {
  return el(
    "p",
    { class: "tb-resume seul-tel" },
    lignes.join(" · "),
    bloc ? el("br") : null,
    bloc ? el("span", { class: "texte-alerte" }, `${bloc.nom} dépasse son budget de ${montantRond(-bloc.marge_prevue_ht)}`) : null,
  );
}

function sousLigne(...elements) {
  return el("div", { class: "tb-sous" }, elements.filter(Boolean));
}

function chiffre(libelle, valeur) {
  return el("span", {}, `${libelle} `, el("b", {}, valeur));
}

function panneauBudget(d) {
  const p = d.pilotage;
  const commande = p.montant_engage_ht + p.engage_sans_devis_ht;
  const reste = p.reste_a_commander_ht;
  const precision = p.budget_ht === null ? "" : `${formatMontant(p.budget_ht)} HT`;
  const bloc = blocLePlusDepasse(d.blocs);
  const sansPrix = p.nb_sans_prix_a_commander;
  const sansPrixTexte = sansPrix ? `${formatNombre(sansPrix)} ${pluriel(sansPrix, "composant")} encore sans prix` : "";
  const echelle = el("div", { class: "tb-echelle" }, el("span", {}, "0 €"), p.budget_ht ? el("span", {}, `budget ${montantRond(p.budget_ht)}`) : null);
  const traitBudget = p.budget_ht ? el("span", {}, el("i", { class: "tb-cle tb-cle--trait" }), "budget") : null;
  const horsBlocs = p.non_reparti_ht > CENTIME ? chiffre("Frais et écarts hors blocs", formatMontant(p.non_reparti_ht)) : null;
  if (d.phase === "chiffrage") {
    return panneau(
      "tb-budget",
      "Budget",
      precision,
      phraseBudget(p.marge_prevue_ht, p.budget_ht, {
        marge: `de marge si l'estimation tient${sansPrixTexte ? ` · ${sansPrixTexte}` : ""}`,
        depassement: `de dépassement si l'estimation tient${sansPrixTexte ? ` · ${sansPrixTexte}` : ""}`,
      }),
      resumeTelephone([`Estimé ${montantRond(p.estimation_finale_ht)}`, "rien de commandé"], bloc),
      barreBudget(p.budget_ht, 0, reste, { chiffrage: true }),
      echelle,
      legende(cle("tb-hachure", "estimé au prix relevé"), traitBudget),
      sousLigne(
        el("span", {}, "Rien n'est encore commandé"),
        chiffre("Devis demandés", formatNombre(d.achats.devis_demandes)),
        chiffre("Devis reçus", formatNombre(d.achats.devis_recus)),
      ),
    );
  }
  if (d.phase === "montage") {
    return panneau(
      "tb-budget",
      "Budget",
      precision,
      phraseBudget(p.marge_prevue_ht, p.budget_ht, {
        marge: "de marge · tous les achats sont passés",
        depassement: "de dépassement · tous les achats sont passés",
      }),
      resumeTelephone([`Commandé ${montantRond(commande)}`], bloc),
      barreBudget(p.budget_ht, commande, 0),
      echelle,
      legende(cle("tb-commande", "commandé"), traitBudget),
      sousLigne(chiffre("Reçu", formatMontant(p.recu_ht)), chiffre("Valeur du stock restant", formatMontant(p.valeur_stock)), horsBlocs),
    );
  }
  return panneau(
    "tb-budget",
    "Budget",
    precision,
    phraseBudget(p.marge_prevue_ht, p.budget_ht, {
      marge: "de marge prévue une fois tout acheté",
      depassement: "de dépassement prévu une fois tout acheté",
    }),
    resumeTelephone([`Commandé ${montantRond(commande)}`, `reste ≈ ${montantRond(reste)} à commander`], bloc),
    barreBudget(p.budget_ht, commande, reste),
    echelle,
    legende(cle("tb-commande", "commandé"), cle("tb-hachure", "à commander, estimé"), traitBudget),
    sousLigne(
      chiffre("Reçu", formatMontant(p.recu_ht)),
      chiffre("À commander, estimé au prix relevé", formatMontant(reste)),
      horsBlocs,
      sansPrix ? el("span", { class: "texte-surveiller" }, sansPrixTexte) : null,
    ),
  );
}

// --- À traiter -------------------------------------------------------------------------

const COULEUR_NIVEAU = { alerte: "tb-n--alerte", surveiller: "tb-n--surveiller", info: "tb-n--info" };

function ligneDetail(detail) {
  let valeur = detail.valeur ?? "";
  if (detail.montant !== undefined) valeur = formatMontant(detail.montant);
  if (detail.date) valeur = `${valeur ? `${valeur} ` : ""}le ${dateCourte(detail.date)}`.trim();
  return el(
    "li",
    {},
    el("a", { href: lienRoute(...separer(detail.lien)) }, el("span", {}, detail.texte), el("span", { class: detail.alerte ? "texte-alerte" : "texte-doux" }, valeur)),
  );
}

// « /achats?retard=1 » → ["/achats", { retard: "1" }] pour lienRoute.
function separer(lien) {
  const [chemin, requete = ""] = lien.split("?");
  return [chemin, Object.fromEntries(new URLSearchParams(requete))];
}

function groupe(point, nbDetails) {
  const montres = point.details.slice(0, nbDetails);
  const autres = point.nombre - montres.length;
  return el(
    "div",
    { class: "tb-groupe" },
    el(
      "a",
      { href: lienRoute(...separer(point.lien)) },
      el("span", { class: `tb-n ${COULEUR_NIVEAU[point.niveau]}` }, formatNombre(point.nombre)),
      el("span", {}, point.libelle),
      el("span", { class: "tb-chevron", "aria-hidden": "true" }, "›"),
    ),
    montres.length
      ? el("ul", { class: "tb-detail" }, montres.map(ligneDetail), autres > 0 && nbDetails > 0 ? el("li", { class: "tb-plus" }, `et ${autres} ${pluriel(autres, "autre")}`) : null)
      : null,
  );
}

function panneauATraiter(d) {
  const { points, non_affectes: nonAffectes } = d.a_traiter;
  const titre = d.phase === "chiffrage" ? "Pour avancer" : "À traiter";
  const total = points.reduce((s, p) => s + p.nombre, 0);
  const section = panneau("tb-traiter", titre, points.length ? `${points.length} ${pluriel(points.length, "point")}` : "");
  const corps = el("div", { class: "tb-traiter__corps" });
  const note =
    nonAffectes > 0 && d.phase !== "chiffrage"
      ? el("p", { class: "tb-note" }, `${formatNombre(nonAffectes)} ${pluriel(nonAffectes, "composant n'est", "composants ne sont")} dans aucun ensemble · `, el("a", { href: lienRoute("/composants", { non_affecte: 1 }) }, "voir"))
      : null;
  section.append(corps);
  if (note) section.append(note);
  const rendre = (nb) => corps.replaceChildren(...(points.length ? points.map((p) => groupe(p, nb)) : [el("p", { class: "tb-vide" }, total === 0 ? "Rien à traiter." : "")]));
  rendre(DETAILS_MAX);
  // Le détail se réduit jusqu'à tenir dans la hauteur laissée au panneau.
  section.ajuster = () => {
    for (let nb = DETAILS_MAX; nb >= 0; nb -= 1) {
      rendre(nb);
      if (section.scrollHeight <= section.clientHeight + 1) return;
    }
  };
  return section;
}

// --- Échéances -------------------------------------------------------------------------

function panneauEcheances(d) {
  const pl = d.planning;
  const jour = d.date_du_jour;
  const liste = el("ol", { class: "tb-chrono" }, el("li", { class: "tb-chrono--auj" }, el("span", { class: "tb-chrono__date" }, dateCourte(jour)), el("span", { class: "tb-chrono__quoi" }, "Aujourd'hui")));
  for (const e of pl.echeances) {
    const dans = joursEntre(jour, e.date);
    const quand = dans === 0 ? "aujourd'hui" : `dans ${dans} ${pluriel(dans, "jour")}`;
    const contenu =
      e.type === "jalon"
        ? el("span", { class: "tb-chrono__quoi" }, el("b", {}, e.nom), el("small", {}, quand))
        : el("a", { class: "tb-chrono__quoi", href: lienRoute(`/achats/${encodeURIComponent(e.nom)}`) }, `${e.nom}${e.detail ? ` · ${e.detail}` : ""}`, el("small", {}, `réception annoncée, ${quand}`));
    liste.append(el("li", { class: e.type === "jalon" ? "tb-chrono--jalon" : "tb-chrono--recep" }, el("span", { class: "tb-chrono__date" }, dateCourte(e.date)), contenu));
  }
  const vide = !pl.echeances.length;
  const pied = el(
    "div",
    { class: "tb-legende tb-legende--fin" },
    pl.taches_retard ? el("span", {}, el("b", { class: "texte-alerte" }, formatNombre(pl.taches_retard)), ` ${pluriel(pl.taches_retard, "tâche en retard", "tâches en retard")}`) : null,
    pl.attendent_pieces ? el("span", {}, el("b", {}, formatNombre(pl.attendent_pieces)), ` ${pluriel(pl.attendent_pieces, "attend", "attendent")} des pièces`) : null,
    el("a", { class: "tb-lien", href: lienRoute("/planning") }, "Planning ›"),
  );
  const section = panneau(
    "tb-echeances",
    "Prochaines échéances",
    pl.avancement === null || pl.avancement === undefined ? "" : `avancement du planning ${formatPourcent(pl.avancement, 0)}`,
    vide ? el("p", { class: "tb-vide" }, pl.vide ? "Aucun jalon pour l'instant." : "Rien d'annoncé à venir.") : liste,
    pied,
  );
  // Une échéance coupée par le bas du panneau est retirée plutôt que tronquée.
  section.ajuster = () => {
    if (!vide) masquerDebordement(liste);
  };
  return section;
}

// --- Avancement ------------------------------------------------------------------------

function panneauAchats(d, rangs) {
  const a = d.achats;
  const parts = [
    { n: a.recus, classe: "tb-recu", libelle: pluriel(a.recus, "reçu") },
    { n: a.en_commande, classe: "tb-en-commande", libelle: "en commande" },
    { n: a.a_commander, classe: "tb-commande", libelle: "à commander" },
    { n: a.pris_au_stock, classe: "tb-vide-seg", libelle: "pris au stock" },
  ];
  if (a.hors_achat) parts.push({ n: a.hors_achat, classe: "tb-hors", libelle: "hors achat" });
  const blocs = d.blocs.filter((b) => b.nb_recus + b.nb_en_commande + b.nb_a_commander > 0);
  const titreBlocs = blocs.length ? el("h3", { class: "tb-sous-titre pas-tel" }, "Par bloc, part reçue") : null;
  const lignesBlocs = el(
    "div",
    { class: "tb-av-blocs pas-tel" },
    blocs.map((b) =>
      el(
        "div",
        { class: "tb-av-bloc" },
        nomBloc(b, rangs),
        segments(
          [
            { n: b.nb_recus, classe: "tb-recu" },
            { n: b.nb_en_commande, classe: "tb-en-commande" },
            { n: b.nb_a_commander, classe: "tb-commande" },
          ],
          "tb-segments tb-segments--petit",
        ),
        el("span", { class: "tb-val" }, b.avancement_pct === null ? "" : formatPourcent(b.avancement_pct, 0)),
      ),
    ),
  );
  const section = panneau(
    "tb-achats",
    "Avancement des achats",
    `${formatNombre(a.total)} composants`,
    segments(parts),
    compte(parts),
    el("p", { class: "tb-resume seul-tel" }, a.receptions_7_jours ? `${a.receptions_7_jours} ${pluriel(a.receptions_7_jours, "réception attendue", "réceptions attendues")} sous 7 jours` : "Aucune réception annoncée sous 7 jours"),
    titreBlocs,
    lignesBlocs,
    el(
      "div",
      { class: "tb-mini pas-tel" },
      el("a", { href: lienRoute("/achats") }, el("b", {}, formatNombre(d.pilotage.nb_commandes_en_cours)), "commandes en cours"),
      el("div", {}, el("b", {}, formatNombre(a.receptions_7_jours)), "réceptions sous 7 jours"),
      el("a", { href: lienRoute("/stock") }, el("b", {}, formatMontant(d.pilotage.valeur_stock)), "valeur du stock"),
    ),
  );
  // Les blocs qui ne tiennent pas sont retirés ; le sous-titre part avec le dernier.
  section.ajuster = () => {
    masquerDebordement(lignesBlocs);
    if (titreBlocs) titreBlocs.hidden = blocs.length > 0 && [...lignesBlocs.children].every((l) => l.hidden);
  };
  return section;
}

// Retire les enfants coupés par le bas de leur conteneur plutôt que de les tronquer.
function masquerDebordement(conteneur) {
  for (const enfant of conteneur.children) enfant.hidden = false;
  if (window.innerWidth <= LARGEUR_TELEPHONE) return;
  const bas = conteneur.getBoundingClientRect().bottom;
  for (const enfant of conteneur.children) if (enfant.getBoundingClientRect().bottom > bas + 1) enfant.hidden = true;
}

function panneauChiffrage(d) {
  const a = d.achats;
  const parts = [
    { n: a.chiffres, classe: "tb-recu", libelle: pluriel(a.chiffres, "chiffré") },
    { n: a.pris_au_stock, classe: "tb-vide-seg", libelle: "pris au stock" },
    { n: a.sans_prix, classe: "tb-en-commande", libelle: "sans prix" },
  ];
  if (a.hors_achat) parts.push({ n: a.hors_achat, classe: "tb-hors", libelle: "hors achat" });
  return panneau(
    "tb-achats",
    "Avancement du chiffrage",
    `${formatNombre(a.total)} composants`,
    segments(parts),
    compte(parts),
    el("h3", { class: "tb-sous-titre pas-tel" }, "Rattachés à un ensemble"),
    el("div", { class: "pas-tel" }, segments([{ n: a.affectes, classe: "tb-commande" }, { n: a.total - a.affectes, classe: "tb-vide-seg" }], "tb-segments tb-segments--petit")),
    el("p", { class: "tb-note pas-tel" }, `${formatNombre(a.affectes)} sur ${formatNombre(a.total)} composants, pour préparer le montage`),
    d.devis_attente.length ? el("h3", { class: "tb-sous-titre pas-tel" }, "Devis en attente") : null,
    d.devis_attente.length
      ? el(
          "ul",
          { class: "tb-detail tb-detail--plat pas-tel" },
          d.devis_attente.map((c) => ligneDetail({ texte: `${c.fournisseur_nom ?? "sans fournisseur"} · ${c.nb_lignes} ${pluriel(c.nb_lignes, "ligne")}`, valeur: c.date_demande ? "demandé" : "", date: c.date_demande, lien: `/achats/${encodeURIComponent(c.numero)}` })),
        )
      : null,
  );
}

const STATUT_MONTAGE = {
  Valide: { classe: "tb-recu", texte: "validé" },
  Monte: { classe: "tb-commande", texte: "monté" },
  "En cours": { classe: "tb-en-commande", texte: null },
  "Non commence": { classe: "tb-vide-seg", texte: "pas commencé" },
};

function panneauMontage(d) {
  const ens = d.montage;
  const nb = (statut) => ens.filter((e) => e.statut_montage === statut).length;
  const parts = [
    { n: nb("Valide"), classe: "tb-recu", libelle: pluriel(nb("Valide"), "validé") },
    { n: nb("Monte"), classe: "tb-commande", libelle: pluriel(nb("Monte"), "monté") },
    { n: nb("En cours"), classe: "tb-en-commande", libelle: "en cours" },
    { n: nb("Non commence"), classe: "tb-vide-seg", libelle: "pas commencé" },
  ];
  return panneau(
    "tb-montage",
    "Avancement du montage",
    ens.length ? `${ens.length} ${pluriel(ens.length, "ensemble")} · ${nb("Valide")} ${pluriel(nb("Valide"), "validé")}` : "",
    ens.length ? el("div", { class: "seul-tel" }, segments(parts), compte(parts)) : null,
    el(
      "div",
      { class: "tb-liste pas-tel" },
      ens.length
        ? ens.map((e) => {
            const s = STATUT_MONTAGE[e.statut_montage];
            const pct = e.statut_montage === "En cours" ? e.pct_monte ?? 0 : e.statut_montage === "Non commence" ? 0 : 100;
            return el(
              "a",
              { class: "tb-ens", href: lienRoute(`/ensembles/${encodeURIComponent(e.code)}/montage`) },
              el("span", { class: "tb-nom" }, e.nom),
              el("span", { class: "tb-mb" }, barre(`tb-mb__plein ${s.classe}`, pct)),
              el("span", { class: "tb-val" }, s.texte ?? formatPourcent(pct, 0)),
            );
          })
        : el("p", { class: "tb-vide" }, "Aucun composant n'est affecté à un ensemble."),
    ),
    ens.length ? legende(cle("tb-recu", "validé"), cle("tb-commande", "monté"), cle("tb-en-commande", "en cours, part des pièces sorties du stock")) : null,
  );
}

// --- Par bloc --------------------------------------------------------------------------

function nomBloc(bloc, rangs) {
  const pastille = el("i");
  pastille.style.background = couleurBloc(rangs.get(bloc.code) ?? 0);
  return el("a", { class: "tb-nom", href: lienRoute("/composants", { bloc: bloc.code }), title: bloc.nom }, pastille, el("span", {}, bloc.nom));
}

function valeurBloc(b) {
  if (b.budget_cible_ht === null) return el("span", { class: "tb-val" }, `${montantRond(b.estimation_finale_ht)}, sans budget`);
  if (b.marge_prevue_ht < -CENTIME) return el("span", { class: "tb-val texte-alerte" }, `+${montantRond(-b.marge_prevue_ht)} dépassé`);
  return el("span", { class: "tb-val" }, `${montantRond(b.marge_prevue_ht)} de marge`);
}

function panneauBlocs(d, rangs, classe) {
  const p = d.pilotage;
  const blocs = d.blocs.filter((b) => b.nb_composants > 0 || b.budget_cible_ht);
  const echelle = Math.max(1, ...blocs.map((b) => Math.max(b.budget_cible_ht ?? 0, b.estimation_finale_ht)), p.non_reparti_ht);
  const pct = (v) => (v / echelle) * 100;
  const chiffrage = d.phase === "chiffrage";
  const lignes = blocs.map((b) => {
    const commande = chiffrage ? 0 : b.engage_ht;
    const reste = d.phase === "montage" ? 0 : b.reste_a_commander_ht;
    const mb = el("span", { class: "tb-mb" });
    if (commande > 0) mb.append(barre("tb-mb__plein tb-commande", pct(commande)));
    if (reste > 0) mb.append(decale(barre("tb-mb__plein tb-hachure", pct(reste)), pct(commande)));
    if (b.budget_cible_ht !== null && b.marge_prevue_ht < -CENTIME) mb.append(decale(barre("tb-mb__depasse", pct(-b.marge_prevue_ht)), pct(b.budget_cible_ht)));
    if (b.budget_cible_ht !== null) mb.append(decale(el("span", { class: "tb-mb__budget" }), pct(b.budget_cible_ht)));
    return el("div", { class: "tb-ligne-bloc" }, nomBloc(b, rangs), mb, valeurBloc(b));
  });
  if (!chiffrage && p.non_reparti_ht > CENTIME) {
    lignes.push(
      el(
        "div",
        { class: "tb-ligne-bloc tb-ligne-bloc--hors" },
        el("span", { class: "tb-nom" }, "Hors blocs (frais)"),
        el("span", { class: "tb-mb" }, barre("tb-mb__plein tb-hors", pct(p.non_reparti_ht))),
        el("span", { class: "tb-val" }, montantRond(p.non_reparti_ht)),
      ),
    );
  }
  const precisions = {
    chiffrage: "estimé face au budget du bloc",
    achats: "commandé et à commander, face au budget du bloc",
    montage: "coût final face au budget du bloc",
  };
  return panneau(
    `tb-blocs ${classe}`,
    "Par bloc",
    precisions[d.phase],
    lignes.length ? el("div", { class: "tb-liste" }, lignes) : el("p", { class: "tb-vide" }, "Aucun bloc."),
  );
}

function panneauPlusGros(d) {
  const estimation = d.pilotage.estimation_finale_ht || 1;
  const max = Math.max(1, ...d.plus_gros.map((c) => c.total_ht));
  return panneau(
    "tb-gros",
    "Plus gros postes",
    "où chercher une économie",
    el(
      "div",
      { class: "tb-liste" },
      d.plus_gros.map((c) =>
        lienFiche(c.id, {
          classe: "tb-poste",
          contenu: [
            el("span", { class: "tb-nom", title: c.designation }, c.designation),
            el("span", { class: "tb-mb" }, barre("tb-mb__plein tb-commande", (c.total_ht / max) * 100)),
            el("span", { class: "tb-val" }, `${montantRond(c.total_ht)} · ${formatPourcent((c.total_ht / estimation) * 100, 0)}`),
          ],
        }),
      ),
    ),
  );
}

function panneauDepenses(d, classe) {
  const zone = el("div", { class: "tb-graphe" });
  const section = panneau(`tb-depenses pas-tel ${classe}`, "Dépenses dans le temps", "commandé cumulé", zone);
  section.ajuster = () => graphiqueDepenses(zone, d);
  return section;
}

// --- Démarrage -------------------------------------------------------------------------

function etape(numero, fait, titre, texte, bouton) {
  return el(
    "li",
    { class: fait ? "tb-etape tb-etape--fait" : "tb-etape" },
    el("span", { class: "tb-rond" }, fait ? "✓" : String(numero)),
    el("span", {}, el("b", {}, titre), el("small", {}, texte)),
    bouton,
  );
}

function boutonEtape(fait, texte, chemin, parametres = {}) {
  return el("a", { class: fait ? "bouton bouton--discret" : "bouton", href: lienRoute(chemin, parametres) }, fait ? "Modifier" : texte);
}

function panneauDemarrage(d) {
  const s = d.demarrage;
  const etapes = [
    etape(1, s.blocs.length > 0, "Découper le projet en blocs", s.blocs.length ? `${s.blocs.length} ${pluriel(s.blocs.length, "bloc")} : ${s.blocs.join(", ")}` : "Le découpage de suivi propre au projet", estAdmin() ? boutonEtape(s.blocs.length > 0, "Blocs", "/parametres", { onglet: "blocs" }) : null),
    etape(2, s.budget !== null, "Fixer le budget", s.budget !== null ? `${formatMontant(s.budget)} HT` : "Le budget du projet, en HT", estAdmin() ? boutonEtape(s.budget !== null, "Budget", "/parametres") : null),
    etape(3, s.composants > 0, "Ajouter les composants", "Depuis un fichier Excel ou un par un", el("a", { class: "bouton si-ecriture", href: lienRoute("/imports") }, "Importer")),
    etape(4, s.ensembles > 0, "Créer les ensembles", "Le découpage physique, pour suivre le montage", el("a", { class: "bouton bouton--discret si-ensembles", href: lienRoute("/parametres", { onglet: "ensembles" }) }, "Ensembles")),
  ];
  if (!modeLocal()) {
    const fait = d.planning.nb_membres > 1;
    etapes.push(etape(5, fait, "Inviter l'équipe", "Chacun suit les composants de ses blocs", estAdmin() ? boutonEtape(fait, "Utilisateurs", "/parametres", { onglet: "utilisateurs" }) : null));
  }
  const faites = etapes.filter((e) => e.classList.contains("tb-etape--fait")).length;
  return el(
    "section",
    { class: "tb-panneau tb-demarrage" },
    el(
      "div",
      { class: "tb-demarrage__corps" },
      el("h2", {}, "Bienvenue dans le projet"),
      el("p", { class: "tb-intro" }, `${etapes.length === 5 ? "Cinq" : "Quatre"} étapes pour que le tableau de bord commence à suivre votre projet.`),
      el("div", { class: "tb-progression" }, barre("tb-recu", (faites / etapes.length) * 100)),
      el("p", { class: "tb-intro tb-intro--petit" }, `${faites} ${pluriel(faites, "étape")} sur ${etapes.length}`),
      el("ol", { class: "tb-etapes" }, etapes),
    ),
  );
}

function panneauBudgetDemarrage(d) {
  const budget = d.pilotage.budget_ht;
  return panneau(
    "tb-budget",
    "Budget",
    "",
    el("div", { class: "tb-reponse" }, el("b", {}, budget === null ? "Non défini" : formatMontant(budget)), el("span", {}, budget === null ? "" : "HT, rien d'estimé")),
    budget === null ? null : barreBudget(budget, 0, 0),
  );
}

// --- Assemblage ------------------------------------------------------------------------

function panneaux(d) {
  const rangs = rangsBlocs(d.blocs);
  if (d.phase === "demarrage") {
    return [panneauDemarrage(d), el("div", { class: "tb-col3" }, panneauBudgetDemarrage(d), panneauEcheances(d))];
  }
  const col3 = el("div", { class: "tb-col3" }, panneauATraiter(d), panneauEcheances(d));
  if (d.phase === "chiffrage") {
    return [panneauBudget(d), col3, panneauChiffrage(d), panneauPlusGros(d), panneauBlocs(d, rangs, "tb-large")];
  }
  if (d.phase === "montage") {
    return [panneauBudget(d), col3, panneauMontage(d), panneauDepenses(d, "tb-bas-gauche"), panneauBlocs(d, rangs, "tb-bas-droite")];
  }
  return [panneauBudget(d), col3, panneauAchats(d, rangs), panneauDepenses(d, "tb-milieu-droite"), panneauBlocs(d, rangs, "tb-large")];
}

// Sur un ordinateur, la grille prend la hauteur qui reste sous l'en-tête (divisée par le
// zoom des grands écrans), puis chaque panneau s'ajuste à sa place. Si un panneau ne tient
// toujours pas (petit écran, beaucoup de blocs), la grille reprend sa hauteur naturelle et
// la page défile, plutôt que de couper des lignes.
function ajuster(grille) {
  const sections = [...grille.querySelectorAll(".tb-panneau")];
  grille.classList.remove("tb--libre");
  grille.style.height = "";
  if (window.innerWidth > LARGEUR_TELEPHONE) {
    const zoom = Number(getComputedStyle(grille).zoom) || 1;
    const marge = parseFloat(getComputedStyle(grille.parentElement).paddingBottom) || 0;
    const haut = grille.getBoundingClientRect().top / zoom;
    grille.style.height = `${Math.max(520, window.innerHeight / zoom - haut - marge)}px`;
  }
  for (const section of sections) section.ajuster?.();
  if (window.innerWidth > LARGEUR_TELEPHONE && sections.some((s) => s.scrollHeight > s.clientHeight + 2)) {
    grille.classList.add("tb--libre");
    grille.style.height = "";
    for (const section of sections) section.ajuster?.();
  }
}

export async function afficherTableau(conteneur) {
  nettoyer?.();
  const d = await api.getTableauBord();
  const grille = el("div", { class: `tb tb--${d.phase}` }, panneaux(d));
  conteneur.replaceChildren(el("div", { class: "titre-page tb-titre" }, el("h1", {}, "Tableau de bord")), grille);
  let attente = null;
  const surRedimension = () => {
    if (!grille.isConnected) return nettoyer?.();
    cancelAnimationFrame(attente);
    attente = requestAnimationFrame(() => ajuster(grille));
  };
  window.addEventListener("resize", surRedimension);
  nettoyer = () => {
    window.removeEventListener("resize", surRedimension);
    nettoyer = null;
  };
  ajuster(grille);
}
