-- 047 : somme d'un attribut nombre par ensemble et pour le projet (DON-05).
--
-- Par ensemble : Σ qte_affectee × valeur sur l'ensemble et tous ses descendants non archivés
-- (v_ensemble_descendant), comme le coût cumulé de v_ensemble_cumul. Un composant affecté à un
-- parent et à son enfant compte pour chacune de ses affectations. Une valeur manquante compte
-- zéro et ses pièces sont comptées à part ; un attribut sans objet ne compte nulle part.
--
-- Pour le projet : Σ qte_besoin × valeur sur les composants non archivés (comme la somme
-- pondérée de la page Attributs), et la part hors ensemble : les pièces du besoin qui ne sont
-- affectées à aucun ensemble non archivé, MAX(0, qte_besoin - pièces affectées) × valeur.
-- Un ensemble dont le parent est archivé reste dans l'arbre (remonté en racine par le service
-- des ensembles) : ses pièces sont dans un ensemble.
-- Aucun arrondi ici.

CREATE VIEW v_ensemble_attribut AS
SELECT d.ancetre_code                                             AS ensemble_code,
       va.attribut_code,
       TOTAL(a.qte * va.valeur_nombre)                            AS somme,
       TOTAL(CASE WHEN va.valeur_nombre IS NULL AND va.sans_objet = 0 THEN a.qte END)
                                                                  AS nb_pieces_sans_valeur,
       TOTAL(CASE WHEN va.sans_objet = 1 THEN a.qte END)          AS nb_pieces_sans_objet,
       TOTAL(a.qte)                                               AS nb_pieces
FROM v_ensemble_descendant d
JOIN affectation a           ON a.ensemble_code = d.code
JOIN v_attribut_composant va ON va.composant_id = a.composant_id
JOIN attribut t              ON t.code = va.attribut_code AND t.type = 'nombre'
GROUP BY d.ancetre_code, va.attribut_code;

CREATE VIEW v_attribut_projet AS
WITH affecte AS (
    SELECT a.composant_id, SUM(a.qte) AS qte
    FROM affectation a
    JOIN ensemble e ON e.code = a.ensemble_code AND e.archive = 0
    GROUP BY a.composant_id
)
SELECT va.attribut_code,
       TOTAL(va.qte_besoin * va.valeur_nombre)                    AS somme,
       TOTAL(CASE WHEN va.valeur_nombre IS NULL AND va.sans_objet = 0 THEN va.qte_besoin END)
                                                                  AS nb_pieces_sans_valeur,
       TOTAL(MAX(0, va.qte_besoin - COALESCE(f.qte, 0)) * va.valeur_nombre)
                                                                  AS somme_hors_ensemble,
       TOTAL(CASE WHEN va.valeur_nombre IS NULL AND va.sans_objet = 0
                  THEN MAX(0, va.qte_besoin - COALESCE(f.qte, 0)) END)
                                                                  AS nb_pieces_sans_valeur_hors_ensemble
FROM v_attribut_composant va
JOIN attribut t     ON t.code = va.attribut_code AND t.type = 'nombre'
LEFT JOIN affecte f ON f.composant_id = va.composant_id
GROUP BY va.attribut_code;
