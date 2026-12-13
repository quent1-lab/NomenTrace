-- 044 : dépense d'un ensemble au prix moyen prévu (DON-04, décision du 2026-12-13).
-- Le coût matière (cout_ligne_ht) reste au PU HT relevé, stock compris. La dépense
-- (depense_ligne_ht) garde la même part de pièces à acheter (le stock couvre d'abord le besoin,
-- au prorata ; la rechange reste au projet) mais la valorise au prix moyen prévu d'une pièce :
--   pu_achat_prevu_ht = estimation_finale_ht du composant
--                       / (qte_commandee + reste_a_commander_lots * qte_par_lot)
-- c'est-à-dire la part commandée au prix du devis et le reste au prix relevé, divisés par les
-- pièces réellement achetées (lots entiers : le surplus d'un lot reste au projet, ACH-08).
-- Sans pièce achetée prévue, le PU HT ; inconnu si un achat sans prix reste à commander.
-- La somme des ensembles retombe ainsi sur l'estimation finale du composant, moins la
-- rechange, le surplus de lot et la surcommande.
-- Aucun arrondi : il se fait à la sortie de l'API.

DROP VIEW v_ensemble_composant;

CREATE VIEW v_ensemble_composant AS
WITH montage AS (
    -- Sens inverse du stock : une Sortie montage est une pièce montée.
    SELECT ensemble_code, composant_id,
           SUM(CASE type_mouvement WHEN 'Sortie montage' THEN qte
                                   WHEN 'Retour montage' THEN -qte
                                   ELSE 0 END) AS qte_montee
    FROM mouvement_stock
    WHERE ensemble_code IS NOT NULL
    GROUP BY ensemble_code, composant_id
),
prix AS (
    -- Un achat sans prix relevé qui reste à commander laisse l'estimation incomplète : le prix
    -- moyen est alors inconnu (la ligne reste « à chiffrer »), comme avec le seul prix relevé.
    SELECT id,
           CASE WHEN sans_prix_a_commander = 1 THEN NULL
                ELSE COALESCE(estimation_finale_ht
                              / NULLIF(qte_commandee + reste_a_commander_lots * qte_par_lot, 0),
                              pu_ht)
           END AS pu_achat_prevu_ht
    FROM v_composant
)
SELECT a.id                            AS affectation_id,
       a.ensemble_code,
       e.nom                           AS ensemble_nom,
       a.composant_id,
       v.designation,
       v.bloc_code,
       a.qte                           AS qte_affectee,
       v.pu_ht,
       a.qte * v.pu_ht                 AS cout_ligne_ht,
       CASE WHEN v.mode_appro <> 'Achat' THEN 0
            WHEN v.qte_besoin > 0
                THEN a.qte * p.pu_achat_prevu_ht * MAX(0, v.qte_besoin - v.qte_disponible) * 1.0
                     / v.qte_besoin
            WHEN v.qte_disponible > 0 THEN 0
            ELSE a.qte * p.pu_achat_prevu_ht
       END                             AS depense_ligne_ht,
       COALESCE(m.qte_montee, 0)       AS qte_montee,
       a.qte - COALESCE(m.qte_montee, 0) AS reste_a_monter,
       v.statut_appro,
       v.avancement,
       v.stock_actuel,
       a.commentaire,
       p.pu_achat_prevu_ht
FROM affectation a
JOIN ensemble e    ON e.code = a.ensemble_code AND e.archive = 0
JOIN v_composant v ON v.id = a.composant_id
JOIN prix p        ON p.id = a.composant_id
LEFT JOIN montage m ON m.ensemble_code = a.ensemble_code
                   AND m.composant_id = a.composant_id;
