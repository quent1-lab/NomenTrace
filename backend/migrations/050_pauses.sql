-- 050 : pauses du planning posées par le dossier (PLA-05).
-- Une pause (vacances, fermeture) retire ses jours du planning : tout ce qui suit son premier
-- jour glisse de sa longueur. Les dates enregistrées d'une tâche sont des dates « sans pause »,
-- jamais réécrites par une pause : la vue v_tache_feuille seule les projette, et retirer la pause
-- rend les dates d'avant. Jalons et périodes ne bougent pas.
-- Saisies dans la référence du dossier et recopiées dans ses projets, comme les périodes (048).

CREATE TABLE pause (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL CHECK (trim(nom) <> ''),
    debut       TEXT NOT NULL CHECK (date(debut) = debut),
    -- Dernier jour de la pause, inclus : le travail reprend le lendemain.
    fin         TEXT NOT NULL CHECK (date(fin) = fin),
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    dossier     TEXT NOT NULL,
    CHECK (fin >= debut)
);

CREATE TRIGGER impose_pause_insertion BEFORE INSERT ON pause
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = NEW.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'pause posée par le dossier : elle se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_pause_modification BEFORE UPDATE ON pause
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = OLD.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'pause posée par le dossier : elle se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_pause_suppression BEFORE DELETE ON pause
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = OLD.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'pause posée par le dossier : elle se règle dans les paramètres communs');
END;

-- 1 : tâche déjà terminée quand une pause est arrivée ; ses dates enregistrées sont ses dates
-- réelles, aucune pause ne la déplace.
ALTER TABLE tache ADD COLUMN hors_pauses INTEGER NOT NULL DEFAULT 0
    CHECK (hors_pauses IN (0, 1));

-- Pauses actives, chevauchantes ou contiguës réunies, en numéros de jour entiers. `indice` :
-- premier jour de la pause compté sans les pauses d'avant ; une date enregistrée égale ou
-- postérieure est repoussée de `longueur`.
CREATE VIEW v_pause_reunie AS
WITH jours AS (
    SELECT CAST(julianday(debut) + 0.5 AS INTEGER) AS d, CAST(julianday(fin) + 0.5 AS INTEGER) AS f
    FROM pause WHERE archive = 0
),
suivis AS (
    SELECT d, f, MAX(f) OVER (ORDER BY d, f ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS avant
    FROM jours
),
groupes AS (
    SELECT d, f, SUM(avant IS NULL OR d > avant + 1) OVER (ORDER BY d, f ROWS UNBOUNDED PRECEDING)
           AS numero
    FROM suivis
),
reunies AS (SELECT MIN(d) AS d, MAX(f) AS f FROM groupes GROUP BY numero)
SELECT date(d - 0.5) AS debut, date(f - 0.5) AS fin, f - d + 1 AS longueur,
       d - COALESCE(SUM(f - d + 1) OVER (ORDER BY d ROWS BETWEEN UNBOUNDED PRECEDING
                                         AND 1 PRECEDING), 0) AS indice
FROM reunies;

DROP VIEW v_tache_feuille;
CREATE VIEW v_tache_feuille AS
WITH p AS MATERIALIZED (SELECT indice, longueur FROM v_pause_reunie),
feuilles AS (
    SELECT t.id, t.lot_id, t.parent_id, t.debut, t.fin, t.avancement, t.hors_pauses,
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
       julianday(x.fin) - julianday(x.debut) + 1 AS duree,
       (julianday(x.fin) - julianday(x.debut) + 1) * x.avancement / 100.0 AS duree_faite
FROM feuilles x;
