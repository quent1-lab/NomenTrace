-- 041 : date de référence des calculs datés (PLA-02).
-- Les vues qui comparaient une date à date('now') lisent v_aujourdhui. Dans la base d'un
-- projet, date_reference.jour reste vide et v_aujourdhui vaut la date du jour. L'instantané
-- d'un jalon la fixe à sa date de prise : retards et réceptions attendues y sont évalués à
-- cette date. Définitions reprises de 018 (v_commande), 033 (v_reception_attendue) et 038
-- (v_pilotage), seule la date change.

CREATE TABLE date_reference (
    id    INTEGER PRIMARY KEY CHECK (id = 1),
    jour  TEXT CHECK (jour IS NULL OR date(jour) = jour)
);
INSERT INTO date_reference (id, jour) VALUES (1, NULL);

CREATE VIEW v_aujourdhui AS
SELECT COALESCE((SELECT jour FROM date_reference WHERE id = 1), date('now', 'localtime')) AS jour;

DROP VIEW v_pilotage;
DROP VIEW v_reception_attendue;
DROP VIEW v_commande;

CREATE VIEW v_commande AS
WITH lignes AS (
    SELECT commande_numero,
           COUNT(*)                                         AS nb_lignes,
           TOTAL(qte_commandee * COALESCE(pu_ht_devis, 0))  AS montant_articles_ht
    FROM ligne_commande
    WHERE statut_ligne <> 'Annulee'
    GROUP BY commande_numero
),
frais AS (
    SELECT commande_numero, TOTAL(montant_ht) AS montant_frais_ht
    FROM frais_commande
    GROUP BY commande_numero
)
SELECT c.*,
       COALESCE(l.nb_lignes, 0)                        AS nb_lignes,
       COALESCE(l.montant_articles_ht, 0)              AS montant_articles_ht,
       COALESCE(f.montant_frais_ht, 0)                 AS montant_frais_ht,
       COALESCE(l.montant_articles_ht, 0) + COALESCE(f.montant_frais_ht, 0) AS total_ht,
       (COALESCE(l.montant_articles_ht, 0) + COALESCE(f.montant_frais_ht, 0)) * (1 + c.taux_tva)
                                                       AS total_ttc,
       CASE WHEN c.livraison_annoncee < (SELECT jour FROM v_aujourdhui)
             AND c.date_reception_reelle IS NULL
             AND c.statut NOT IN ('Livre', 'Refuse') THEN 1 ELSE 0 END AS en_retard,
       CASE WHEN c.type = 'Commande'
             AND c.statut IN ('Commande', 'Livre partiel', 'Livre') THEN 1 ELSE 0 END
                                                       AS engagee
FROM commande c
LEFT JOIN lignes l ON l.commande_numero = c.numero
LEFT JOIN frais f ON f.commande_numero = c.numero
WHERE c.archive = 0;

CREATE VIEW v_reception_attendue AS
SELECT c.numero,
       COUNT(l.id) AS nb_lignes_a_recevoir,
       CASE WHEN COUNT(l.id) > 0
                 AND (c.statut = 'Livre'
                      OR (c.statut IN ('Commande', 'Livre partiel')
                          AND c.date_reception_annoncee <= (SELECT jour FROM v_aujourdhui)))
            THEN 1 ELSE 0 END AS a_receptionner
FROM commande c
LEFT JOIN ligne_commande l
       ON l.commande_numero = c.numero
      AND l.statut_ligne <> 'Annulee'
      AND l.qte_recue < l.qte_commandee
WHERE c.type = 'Commande'
GROUP BY c.numero;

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
           COUNT(CASE WHEN livraison_annoncee < (SELECT jour FROM v_aujourdhui)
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
