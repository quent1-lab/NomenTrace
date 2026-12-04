-- 037 : statut d'appro calculé.
-- Le statut d'appro suit les devis, les commandes, les réceptions et le stock au lieu d'être
-- tenu à la main. Les valeurs de ce parcours deviennent des valeurs système, calculées :
-- Non lancé, Devis demandé, Devis reçu, À commander, Commandé, Reçu partiel, Reçu et Couvert
-- par le stock (nouvelle). Toute autre valeur de la liste (Hors périmètre, Abandonné, ou une
-- valeur propre au projet) reste un choix manuel et prime sur le calcul. Un composant qui
-- n'est pas en achat prend son mode d'appro comme statut.
-- La colonne composant.statut_appro garde la saisie : une valeur calculée y vaut
-- « automatique ». v_composant rend le statut affiché dans statut_appro et la saisie dans
-- statut_appro_saisi.

INSERT OR IGNORE INTO valeur_liste (liste, code, libelle, ordre) VALUES
    ('statut_appro', 'Non lance', 'Non lancé', 1),
    ('statut_appro', 'Devis demande', 'Devis demandé', 2),
    ('statut_appro', 'Devis recu', 'Devis reçu', 3),
    ('statut_appro', 'A commander', 'À commander', 4),
    ('statut_appro', 'Commande', 'Commandé', 5),
    ('statut_appro', 'Recu partiel', 'Reçu partiel', 6),
    ('statut_appro', 'Recu', 'Reçu', 7),
    ('statut_appro', 'Couvert stock', 'Couvert par le stock', 8);

UPDATE valeur_liste SET systeme = 1, actif = 1
WHERE liste = 'statut_appro'
  AND code IN ('Non lance', 'Devis demande', 'Devis recu', 'A commander', 'Commande',
               'Recu partiel', 'Recu', 'Couvert stock');

DROP VIEW v_composant;

-- Étape de devis la plus avancée du composant, sur toute commande non archivée (devis ou
-- commande encore au stade du devis), ligne non annulée : 3 validé, 2 reçu, 1 demandé.
CREATE VIEW v_composant AS
WITH
achats AS (
    SELECT composant_id,
           SUM(qte_commandee * qte_par_lot)                AS qte_commandee,
           SUM(qte_recue * qte_par_lot)                    AS qte_recue,
           TOTAL(qte_commandee * COALESCE(pu_ht_devis, 0)) AS montant_commande_ht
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
            ELSE 'A commander' END                  AS avancement
FROM base b;
