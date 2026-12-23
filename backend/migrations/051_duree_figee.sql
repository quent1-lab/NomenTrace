-- 051 : une tâche terminée, figée à l'arrivée d'une pause, garde ses jours travaillés (PLA-05).
-- Ses dates enregistrées deviennent ses dates réelles (hors_pauses, migration 050) : si elles
-- traversaient déjà une pause, leur écart compte aussi les jours de pause et la tâche pesait trop
-- dans l'avancement. Vide sur une tâche figée avant cette migration : l'écart des dates, comme avant.
ALTER TABLE tache ADD COLUMN duree_figee INTEGER CHECK (duree_figee > 0);

DROP VIEW v_tache_feuille;
CREATE VIEW v_tache_feuille AS
WITH p AS MATERIALIZED (SELECT indice, longueur FROM v_pause_reunie),
feuilles AS (
    SELECT t.id, t.lot_id, t.parent_id, t.debut, t.fin, t.avancement, t.hors_pauses,
           t.duree_figee,
           CAST(julianday(t.debut) + 0.5 AS INTEGER) AS d,
           CAST(julianday(t.fin) + 0.5 AS INTEGER) AS f
    FROM tache t
    WHERE t.archive = 0
      AND NOT EXISTS (SELECT 1 FROM tache s WHERE s.parent_id = t.id AND s.archive = 0)
      AND (t.parent_id IS NULL
           OR EXISTS (SELECT 1 FROM tache m WHERE m.id = t.parent_id AND m.archive = 0))
)
SELECT x.id, x.lot_id, x.parent_id,
       CASE WHEN x.hors_pauses = 1 THEN x.debut ELSE
           date(x.d + COALESCE((SELECT SUM(longueur) FROM p WHERE indice <= x.d), 0) - 0.5)
       END AS debut,
       CASE WHEN x.hors_pauses = 1 THEN x.fin ELSE
           date(x.f + COALESCE((SELECT SUM(longueur) FROM p WHERE indice <= x.f), 0) - 0.5)
       END AS fin,
       x.avancement,
       x.jours AS duree,
       x.jours * x.avancement / 100.0 AS duree_faite
FROM (SELECT f.*, CASE WHEN f.hors_pauses = 1 AND f.duree_figee IS NOT NULL THEN f.duree_figee
                       ELSE julianday(f.fin) - julianday(f.debut) + 1 END AS jours
      FROM feuilles f) x;
