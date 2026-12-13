-- 045 : l'emplacement devient une propriété du composant (INT-08, décision du 2026-12-13).
-- Jusqu'ici il n'existait que sur les mouvements, et l'état du stock montrait celui du
-- dernier mouvement qui en portait un : le stock initial (qte_disponible) n'en avait jamais.
-- Désormais un composant a un seul emplacement, modifiable sans mouvement (« Ranger dans… »,
-- tracé au journal) ; un mouvement saisi avec un emplacement le met à jour.
-- Reprise : le dernier emplacement non vide des mouvements, dans l'ordre de l'ancienne vue
-- (date, puis id).

ALTER TABLE composant ADD COLUMN emplacement TEXT;

UPDATE composant SET emplacement = (
    SELECT TRIM(m.emplacement) FROM mouvement_stock m
    WHERE m.composant_id = composant.id AND TRIM(COALESCE(m.emplacement, '')) <> ''
    ORDER BY m.date DESC, m.id DESC LIMIT 1
);

DROP VIEW v_stock;

CREATE VIEW v_stock AS
SELECT v.id,
       v.designation,
       v.bloc_code,
       v.stock_actuel,
       v.pu_ht,
       v.stock_actuel * v.pu_ht AS valeur_ht,
       c.emplacement,
       (SELECT MAX(m.date) FROM mouvement_stock m
        WHERE m.composant_id = v.id)                      AS dernier_mouvement
FROM v_composant v
JOIN composant c ON c.id = v.id
-- Un composant rangé à stock nul reste listé : le comptage de son emplacement le propose.
WHERE v.stock_actuel <> 0 OR c.emplacement IS NOT NULL;
