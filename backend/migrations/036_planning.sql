-- 036 : planning du projet. Pôles, lots, tâches et sous-tâches, périodes, jalons, membres.
--
-- Identifiants texte stables (POL-001, LOT-001, TAC-0001…), comme les composants : une copie
-- du planning (reprise d'une année sur l'autre, branches à venir) les garde tels quels.
-- Le responsable et les intervenants sont des membres du projet, propres à cette base : un
-- membre peut citer un compte de la base commune (compte_id, sans clé étrangère, les bases
-- sont distinctes) ou n'être qu'un nom (mode local, personne sans compte).
-- Une sous-tâche est une tâche dont parent_id cite une tâche de premier niveau : un seul
-- niveau. Les dates et l'avancement d'une tâche à sous-tâches sont déduits par les vues ;
-- ceux qu'elle porte elle-même ne comptent plus.
-- Les vues ne lisent pas la date du jour : retard, conflit et pièces attendues sont calculés
-- par le service, la date du jour en paramètre.

CREATE TABLE membre (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL CHECK (trim(nom) <> ''),
    compte_id   INTEGER UNIQUE,
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    cree_le     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_le  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE pole (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL CHECK (trim(nom) <> ''),
    code_bloc   TEXT REFERENCES bloc(code),
    ordre       INTEGER NOT NULL DEFAULT 0,
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    cree_le     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_le  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE lot_planning (
    id          TEXT PRIMARY KEY,
    pole_id     TEXT NOT NULL REFERENCES pole(id),
    nom         TEXT NOT NULL CHECK (trim(nom) <> ''),
    ordre       INTEGER NOT NULL DEFAULT 0,
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    cree_le     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_le  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);
CREATE INDEX idx_lot_planning_pole ON lot_planning(pole_id);

CREATE TABLE tache (
    id              TEXT PRIMARY KEY,
    lot_id          TEXT NOT NULL REFERENCES lot_planning(id),
    parent_id       TEXT REFERENCES tache(id),
    nom             TEXT NOT NULL CHECK (trim(nom) <> ''),
    debut           TEXT NOT NULL CHECK (date(debut) = debut),
    fin             TEXT NOT NULL CHECK (date(fin) = fin),
    avancement      INTEGER NOT NULL DEFAULT 0 CHECK (avancement BETWEEN 0 AND 100),
    responsable_id  TEXT REFERENCES membre(id),
    ordre           INTEGER NOT NULL DEFAULT 0,
    archive         INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    cree_le         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_le      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    CHECK (fin >= debut),
    CHECK (parent_id IS NULL OR parent_id <> id)
);
CREATE INDEX idx_tache_lot ON tache(lot_id);
CREATE INDEX idx_tache_parent ON tache(parent_id);

-- Un seul niveau de sous-tâches : le parent est une tâche de premier niveau, et une tâche
-- qui a des sous-tâches ne devient pas sous-tâche.
CREATE TRIGGER trg_tache_niveau_insert BEFORE INSERT ON tache
WHEN NEW.parent_id IS NOT NULL
 AND (SELECT parent_id FROM tache WHERE id = NEW.parent_id) IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Une sous-tâche ne peut pas avoir de sous-tâche.');
END;

CREATE TRIGGER trg_tache_niveau_update BEFORE UPDATE OF parent_id ON tache
WHEN NEW.parent_id IS NOT NULL
 AND ((SELECT parent_id FROM tache WHERE id = NEW.parent_id) IS NOT NULL
      OR EXISTS (SELECT 1 FROM tache WHERE parent_id = NEW.id))
BEGIN
    SELECT RAISE(ABORT, 'Une sous-tâche ne peut pas avoir de sous-tâche.');
END;

CREATE TABLE tache_intervenant (
    tache_id    TEXT NOT NULL REFERENCES tache(id),
    membre_id   TEXT NOT NULL REFERENCES membre(id),
    PRIMARY KEY (tache_id, membre_id)
);

-- « Commence après » : la tâche ne commence qu'une fois la précédente finie. Le service
-- refuse les cycles ; la base refuse un lien entre une tâche et sa propre sous-tâche.
CREATE TABLE tache_dependance (
    tache_id        TEXT NOT NULL REFERENCES tache(id),
    precedente_id   TEXT NOT NULL REFERENCES tache(id),
    PRIMARY KEY (tache_id, precedente_id),
    CHECK (tache_id <> precedente_id)
);
CREATE INDEX idx_tache_dependance_precedente ON tache_dependance(precedente_id);

CREATE TRIGGER trg_tache_dependance_parente BEFORE INSERT ON tache_dependance
WHEN (SELECT parent_id FROM tache WHERE id = NEW.tache_id) = NEW.precedente_id
  OR (SELECT parent_id FROM tache WHERE id = NEW.precedente_id) = NEW.tache_id
BEGIN
    SELECT RAISE(ABORT, 'Une tâche ne peut pas dépendre de sa propre sous-tâche, ni l''inverse.');
END;

-- Pièces attendues par une tâche : un composant, ou un ensemble (ses composants affectés et
-- ceux de ses sous-ensembles). Supprimer le composant retire le lien (journalisé par
-- services/suppressions.py) ; un ensemble cité ne se supprime pas.
CREATE TABLE tache_piece (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tache_id        TEXT NOT NULL REFERENCES tache(id),
    composant_id    TEXT REFERENCES composant(id),
    ensemble_code   TEXT REFERENCES ensemble(code),
    CHECK ((composant_id IS NULL) <> (ensemble_code IS NULL))
);
CREATE UNIQUE INDEX idx_tache_piece_composant ON tache_piece(tache_id, composant_id)
    WHERE composant_id IS NOT NULL;
CREATE UNIQUE INDEX idx_tache_piece_ensemble ON tache_piece(tache_id, ensemble_code)
    WHERE ensemble_code IS NOT NULL;
CREATE INDEX idx_tache_piece_comp ON tache_piece(composant_id);
CREATE INDEX idx_tache_piece_ens ON tache_piece(ensemble_code);

CREATE TABLE periode (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL CHECK (trim(nom) <> ''),
    debut       TEXT NOT NULL CHECK (date(debut) = debut),
    fin         TEXT NOT NULL CHECK (date(fin) = fin),
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    CHECK (fin >= debut)
);

-- Jalon du projet, pas seulement du planning : le pôle est facultatif.
CREATE TABLE jalon (
    id          TEXT PRIMARY KEY,
    nom         TEXT NOT NULL CHECK (trim(nom) <> ''),
    date        TEXT NOT NULL CHECK (date(date) = date),
    pole_id     TEXT REFERENCES pole(id),
    archive     INTEGER NOT NULL DEFAULT 0 CHECK (archive IN (0, 1)),
    cree_le     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    modifie_le  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

-- Feuilles : tâches non archivées sans sous-tâche non archivée (une tâche seule, ou une
-- sous-tâche). Poids = durée prévue en jours de calendrier, bornes comprises.
CREATE VIEW v_tache_feuille AS
SELECT t.id, t.lot_id, t.parent_id, t.debut, t.fin, t.avancement,
       julianday(t.fin) - julianday(t.debut) + 1 AS duree,
       (julianday(t.fin) - julianday(t.debut) + 1) * t.avancement / 100.0 AS duree_faite
FROM tache t
WHERE t.archive = 0
  AND NOT EXISTS (SELECT 1 FROM tache s WHERE s.parent_id = t.id AND s.archive = 0)
  AND (t.parent_id IS NULL
       OR EXISTS (SELECT 1 FROM tache p WHERE p.id = t.parent_id AND p.archive = 0));

-- Chaque tâche non archivée avec ses valeurs calculées : les siennes si c'est une feuille,
-- celles de ses sous-tâches sinon. Avancement = Σ(durée × avancement) / Σ(durée), sans arrondi.
CREATE VIEW v_tache AS
SELECT t.id, t.lot_id, t.parent_id, t.nom, t.responsable_id, t.ordre,
       t.debut AS debut_saisi, t.fin AS fin_saisie, t.avancement AS avancement_saisi,
       EXISTS (SELECT 1 FROM tache s WHERE s.parent_id = t.id AND s.archive = 0)
           AS a_sous_taches,
       MIN(f.debut) AS debut,
       MAX(f.fin) AS fin,
       SUM(f.duree) AS duree,
       SUM(f.duree_faite) * 100.0 / NULLIF(SUM(f.duree), 0) AS avancement
FROM tache t
JOIN v_tache_feuille f ON f.id = t.id OR f.parent_id = t.id
WHERE t.archive = 0
GROUP BY t.id;

CREATE VIEW v_lot_planning AS
SELECT l.id, l.pole_id, l.nom, l.ordre,
       MIN(f.debut) AS debut, MAX(f.fin) AS fin, SUM(f.duree) AS duree,
       SUM(f.duree_faite) * 100.0 / NULLIF(SUM(f.duree), 0) AS avancement
FROM lot_planning l
LEFT JOIN v_tache_feuille f ON f.lot_id = l.id
WHERE l.archive = 0
GROUP BY l.id;

CREATE VIEW v_pole AS
SELECT p.id, p.nom, p.code_bloc, p.ordre,
       MIN(f.debut) AS debut, MAX(f.fin) AS fin, SUM(f.duree) AS duree,
       SUM(f.duree_faite) * 100.0 / NULLIF(SUM(f.duree), 0) AS avancement
FROM pole p
LEFT JOIN lot_planning l ON l.pole_id = p.id AND l.archive = 0
LEFT JOIN v_tache_feuille f ON f.lot_id = l.id
WHERE p.archive = 0
GROUP BY p.id;

-- Avancement du projet : toutes les feuilles des lots et pôles non archivés.
CREATE VIEW v_planning AS
SELECT MIN(f.debut) AS debut, MAX(f.fin) AS fin, SUM(f.duree) AS duree,
       SUM(f.duree_faite) * 100.0 / NULLIF(SUM(f.duree), 0) AS avancement
FROM v_tache_feuille f
JOIN lot_planning l ON l.id = f.lot_id AND l.archive = 0
JOIN pole p ON p.id = l.pole_id AND p.archive = 0;
