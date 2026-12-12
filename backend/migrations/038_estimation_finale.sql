-- 038 : estimation finale (DON-04).
-- Part commandée au prix du devis (une ligne engagée sans prix de devis compte au prix relevé
-- de la pièce) et reste à commander au prix relevé, en lots entiers. La marge prévue
-- (budget - estimation finale) ne peut plus dépasser le reste à engager, contrairement à
-- l'ancien écart calculé sur le coût de la nomenclature au seul prix relevé.
-- Les colonnes existantes (cout_ht, ecart_budget_ht, montant_engage_ht...) sont gardées.

DROP VIEW v_composant;

CREATE VIEW v_composant AS
WITH
achats AS (
    SELECT composant_id,
           SUM(qte_commandee * qte_par_lot)                AS qte_commandee,
           SUM(qte_recue * qte_par_lot)                    AS qte_recue,
           TOTAL(qte_commandee * COALESCE(pu_ht_devis, 0)) AS montant_commande_ht,
           TOTAL(CASE WHEN pu_ht_devis IS NULL THEN qte_commandee * qte_par_lot END)
                                                            AS qte_commandee_sans_devis,
           TOTAL(qte_recue * COALESCE(pu_ht_devis, 0))     AS montant_recu_ht,
           TOTAL(CASE WHEN pu_ht_devis IS NULL THEN qte_recue * qte_par_lot END)
                                                            AS qte_recue_sans_devis
    FROM v_ligne_engagee
    GROUP BY composant_id
),
devis AS (
    SELECT l.composant_id,
           MAX(CASE c.statut WHEN 'Devis valide' THEN 3
                             WHEN 'Devis recu' THEN 2
                             WHEN 'Devis demande' THEN 1
                             ELSE 0 END)           AS etape_devis
    FROM ligne_commande l
    JOIN commande c ON c.numero = l.commande_numero
    WHERE c.archive = 0 AND l.statut_ligne <> 'Annulee'
    GROUP BY l.composant_id
),
stock AS (
    SELECT composant_id,
           SUM(CASE sens WHEN 'Entree' THEN qte ELSE -qte END) AS stock_actuel
    FROM mouvement_stock
    GROUP BY composant_id
),
affect AS (
    SELECT a.composant_id,
           SUM(a.qte)                       AS qte_affectee,
           COUNT(DISTINCT a.ensemble_code)  AS nb_ensembles
    FROM affectation a
    JOIN ensemble e ON e.code = a.ensemble_code AND e.archive = 0
    GROUP BY a.composant_id
),
prix AS (
    SELECT c.*,
           MAX(0, c.qte_besoin + c.qte_rechange - c.qte_disponible) AS qte_a_acheter,
           CASE WHEN c.base_prix_releve = 'TTC' THEN c.pu_releve / (1 + c.taux_tva)
                ELSE c.pu_releve END                                  AS prix_lot_ht
    FROM composant c
    WHERE c.archive = 0
),
base AS (
    SELECT p.*,
           p.prix_lot_ht / p.qte_par_lot                              AS pu_ht,
           (p.qte_a_acheter + p.qte_par_lot - 1) / p.qte_par_lot      AS nb_lots_a_acheter,
           COALESCE(ac.qte_commandee, 0)       AS qte_commandee,
           COALESCE(ac.qte_recue, 0)           AS qte_recue,
           COALESCE(ac.montant_commande_ht, 0) AS montant_commande_ht,
           COALESCE(ac.qte_commandee_sans_devis, 0) AS qte_commandee_sans_devis,
           COALESCE(ac.montant_recu_ht, 0)     AS montant_recu_ht,
           COALESCE(ac.qte_recue_sans_devis, 0) AS qte_recue_sans_devis,
           COALESCE(dv.etape_devis, 0)         AS etape_devis,
           COALESCE(s.stock_actuel, 0)         AS stock_actuel,
           COALESCE(af.qte_affectee, 0)        AS qte_affectee,
           COALESCE(af.nb_ensembles, 0)        AS nb_ensembles
    FROM prix p
    LEFT JOIN achats ac ON ac.composant_id = p.id
    LEFT JOIN devis dv  ON dv.composant_id = p.id
    LEFT JOIN stock s   ON s.composant_id = p.id
    LEFT JOIN affect af ON af.composant_id = p.id
)
SELECT b.id, b.bloc_code, b.fonction, b.designation, b.ref_fabricant, b.fabricant,
       b.mode_appro, b.fournisseur_nom, b.lien_produit, b.qte_besoin, b.qte_rechange,
       b.qte_disponible, b.pu_releve, b.base_prix_releve, b.taux_tva, b.statut_choix,
       CASE WHEN b.statut_appro NOT IN ('Non lance', 'Devis demande', 'Devis recu',
                                        'A commander', 'Commande', 'Recu partiel', 'Recu',
                                        'Couvert stock')
                 THEN b.statut_appro
            WHEN b.mode_appro <> 'Achat' THEN b.mode_appro
            WHEN b.qte_a_acheter = 0 THEN 'Couvert stock'
            WHEN b.qte_recue >= b.qte_a_acheter THEN 'Recu'
            WHEN b.qte_recue > 0 THEN 'Recu partiel'
            WHEN b.qte_commandee > 0 THEN 'Commande'
            WHEN b.etape_devis = 3 THEN 'A commander'
            WHEN b.etape_devis = 2 THEN 'Devis recu'
            WHEN b.etape_devis = 1 THEN 'Devis demande'
            ELSE 'Non lance' END                   AS statut_appro,
       b.statut_appro                              AS statut_appro_saisi,
       b.criticite, b.origine_exigence, b.note_technique, b.cree_le, b.modifie_le,
       b.archive, b.remplace_par, b.qte_par_lot,
       b.qte_a_acheter, b.prix_lot_ht, b.pu_ht, b.nb_lots_a_acheter, b.qte_commandee,
       b.qte_recue, b.montant_commande_ht, b.stock_actuel, b.qte_affectee, b.nb_ensembles,
       b.pu_ht * (1 + b.taux_tva) AS pu_ttc,
       CASE WHEN b.mode_appro = 'Achat' THEN b.nb_lots_a_acheter * b.prix_lot_ht ELSE 0 END
           AS total_ht,
       CASE WHEN b.mode_appro = 'Achat'
            THEN b.nb_lots_a_acheter * b.prix_lot_ht * (1 + b.taux_tva) ELSE 0 END
           AS total_ttc,
       b.qte_besoin - b.qte_affectee                AS ecart_affectation,
       MAX(0, b.qte_a_acheter - b.qte_commandee)    AS reste_a_commander,
       (MAX(0, b.qte_a_acheter - b.qte_commandee) + b.qte_par_lot - 1) / b.qte_par_lot
           AS reste_a_commander_lots,
       MAX(0, b.qte_commandee - b.qte_recue)        AS reste_a_recevoir,
       CASE WHEN b.mode_appro = 'Achat' AND b.pu_releve IS NULL THEN 1 ELSE 0 END
           AS a_chiffrer,
       CASE WHEN b.mode_appro <> 'Achat' OR b.qte_a_acheter = 0 THEN 'Hors achat'
            WHEN b.qte_recue >= b.qte_a_acheter THEN 'Recu'
            WHEN b.qte_commandee > 0 THEN 'Commande'
            ELSE 'A commander' END                  AS avancement,
       -- Estimation finale (DON-04).
       b.montant_commande_ht + COALESCE(b.qte_commandee_sans_devis * b.pu_ht, 0) AS engage_ht,
       b.montant_recu_ht + COALESCE(b.qte_recue_sans_devis * b.pu_ht, 0) AS recu_ht,
       CASE WHEN b.mode_appro = 'Achat'
            THEN COALESCE((MAX(0, b.qte_a_acheter - b.qte_commandee) + b.qte_par_lot - 1)
                          / b.qte_par_lot * b.prix_lot_ht, 0)
            ELSE 0 END AS reste_a_commander_ht,
       b.montant_commande_ht + COALESCE(b.qte_commandee_sans_devis * b.pu_ht, 0)
           + CASE WHEN b.mode_appro = 'Achat'
            THEN COALESCE((MAX(0, b.qte_a_acheter - b.qte_commandee) + b.qte_par_lot - 1)
                          / b.qte_par_lot * b.prix_lot_ht, 0)
            ELSE 0 END AS estimation_finale_ht,
       CASE WHEN b.mode_appro = 'Achat' AND b.pu_releve IS NULL
             AND b.qte_a_acheter > b.qte_commandee THEN 1 ELSE 0 END
           AS sans_prix_a_commander
FROM base b;

DROP VIEW v_pilotage;

CREATE VIEW v_pilotage AS
WITH
param AS (
    SELECT CAST((SELECT valeur FROM parametre WHERE cle = 'budget_ht') AS REAL) AS budget_ht
),
comp AS (
    SELECT COUNT(*)                                                  AS nb_composants,
           COUNT(CASE WHEN mode_appro = 'Achat' THEN 1 END)          AS nb_achat,
           COUNT(CASE WHEN mode_appro <> 'Achat' THEN 1 END)         AS nb_hors_achat,
           COALESCE(SUM(a_chiffrer), 0)                              AS nb_a_chiffrer,
           COUNT(CASE WHEN criticite = 'Bloquant'
                       AND avancement IN ('A commander', 'Commande') THEN 1 END)
                                                                     AS nb_bloquants_ouverts,
           TOTAL(total_ht)                                           AS cout_ht,
           TOTAL(total_ttc)                                          AS cout_ttc,
           TOTAL(MAX(stock_actuel, 0) * pu_ht)                       AS valeur_stock,
           COUNT(CASE WHEN avancement = 'Recu' THEN 1 END) * 100.0
               / NULLIF(COUNT(CASE WHEN avancement <> 'Hors achat' THEN 1 END), 0)
                                                                     AS avancement_appro_pct,
           COUNT(CASE WHEN qte_affectee = 0 THEN 1 END)              AS nb_composants_non_affectes,
           COUNT(CASE WHEN nb_ensembles > 0 AND ecart_affectation <> 0 THEN 1 END)
                                                                 AS nb_composants_ecart_affectation,
           COALESCE(SUM(sans_prix_a_commander), 0)                   AS nb_sans_prix_a_commander,
           TOTAL(engage_ht)                                          AS engage_reparti_ht,
           TOTAL(reste_a_commander_ht)                               AS reste_a_commander_ht
    FROM v_composant
),
-- Lignes engagées sans prix de devis, d'une commande sans montant réel saisi : comptées au
-- prix relevé de la pièce (composants archivés compris). Reçu : lignes seules, sans frais.
lignes AS (
    SELECT TOTAL(CASE WHEN l.pu_ht_devis IS NULL AND vc.montant_commande_ht IS NULL
                      THEN l.qte_commandee * l.qte_par_lot * p.pu_ht END) AS engage_sans_devis_ht,
           TOTAL(l.qte_recue * COALESCE(l.pu_ht_devis, l.qte_par_lot * p.pu_ht)) AS recu_ht,
           COUNT(DISTINCT l.commande_numero)                     AS nb_commandes_engagees
    FROM v_ligne_engagee l
    JOIN v_commande vc ON vc.numero = l.commande_numero
    JOIN (SELECT id,
                 CASE WHEN base_prix_releve = 'TTC' THEN pu_releve / (1 + taux_tva)
                      ELSE pu_releve END / qte_par_lot AS pu_ht
          FROM composant) p ON p.id = l.composant_id
),
engage AS (
    -- Par commande engagée : le montant réel saisi par l'établissement s'il est connu,
    -- sinon lignes + frais (v_commande.total_ht).
    SELECT TOTAL(COALESCE(montant_commande_ht, total_ht)) AS montant_engage_ht
    FROM v_commande
    WHERE engagee = 1
),
cmd AS (
    SELECT COUNT(*) AS nb_commandes,
           COUNT(CASE WHEN statut IN ('Devis demande', 'Devis recu', 'Devis valide',
                                      'Commande', 'Livre partiel') THEN 1 END)
               AS nb_commandes_en_cours,
           COUNT(CASE WHEN livraison_annoncee < date('now', 'localtime')
                       AND date_reception_reelle IS NULL
                       AND statut NOT IN ('Livre', 'Refuse') THEN 1 END)
               AS nb_commandes_retard
    FROM commande
    WHERE archive = 0
)
SELECT comp.*,
       param.budget_ht,
       comp.cout_ht - param.budget_ht                                AS ecart_budget_ht,
       (comp.cout_ht - param.budget_ht) * 100.0 / NULLIF(param.budget_ht, 0)
                                                                     AS ecart_budget_pct,
       comp.cout_ht * 100.0 / NULLIF(param.budget_ht, 0)             AS consommation_pct,
       engage.montant_engage_ht,
       param.budget_ht - engage.montant_engage_ht                    AS reste_a_engager_ht,
       cmd.*,
       (SELECT COUNT(*) FROM ensemble WHERE archive = 0)             AS nb_ensembles,
       lignes.engage_sans_devis_ht,
       lignes.recu_ht,
       lignes.nb_commandes_engagees,
       (engage.montant_engage_ht + lignes.engage_sans_devis_ht + comp.reste_a_commander_ht) AS estimation_finale_ht,
       param.budget_ht - (engage.montant_engage_ht + lignes.engage_sans_devis_ht + comp.reste_a_commander_ht) AS marge_prevue_ht,
       (param.budget_ht - (engage.montant_engage_ht + lignes.engage_sans_devis_ht + comp.reste_a_commander_ht)) * 100.0 / NULLIF(param.budget_ht, 0) AS marge_prevue_pct,
       -- Frais, écart au montant réel et composants archivés : engagés mais hors des blocs.
       engage.montant_engage_ht + lignes.engage_sans_devis_ht - comp.engage_reparti_ht
           AS non_reparti_ht
FROM comp, param, engage, cmd, lignes;

DROP VIEW v_bloc;

CREATE VIEW v_bloc AS
SELECT bl.code,
       bl.nom,
       bl.ordre,
       bl.responsable,
       bl.description,
       bl.budget_cible_ht,
       bl.archive,
       COUNT(v.id)                                   AS nb_composants,
       COALESCE(SUM(v.a_chiffrer), 0)                AS nb_a_chiffrer,
       TOTAL(v.total_ht)                             AS cout_ht,
       TOTAL(v.total_ttc)                            AS cout_ttc,
       TOTAL(v.montant_commande_ht)                  AS montant_engage_ht,
       TOTAL(v.total_ht) - bl.budget_cible_ht        AS ecart_budget,
       (TOTAL(v.total_ht) - bl.budget_cible_ht) * 100.0 / NULLIF(bl.budget_cible_ht, 0)
                                                     AS ecart_pct,
       COUNT(CASE WHEN v.avancement = 'Recu' THEN 1 END)        AS nb_recus,
       COUNT(CASE WHEN v.avancement = 'A commander' THEN 1 END) AS nb_a_commander,
       COUNT(CASE WHEN v.avancement = 'Recu' THEN 1 END) * 100.0
           / NULLIF(COUNT(CASE WHEN v.avancement <> 'Hors achat' THEN 1 END), 0)
                                                     AS avancement_pct,
       COUNT(CASE WHEN v.avancement = 'Commande' THEN 1 END)    AS nb_en_commande,
       TOTAL(v.engage_ht)                            AS engage_ht,
       TOTAL(v.reste_a_commander_ht)                 AS reste_a_commander_ht,
       TOTAL(v.estimation_finale_ht)                 AS estimation_finale_ht,
       bl.budget_cible_ht - TOTAL(v.estimation_finale_ht) AS marge_prevue_ht,
       COALESCE(SUM(v.sans_prix_a_commander), 0)     AS nb_sans_prix_a_commander
FROM bloc bl
LEFT JOIN v_composant v ON v.bloc_code = bl.code
GROUP BY bl.code;
