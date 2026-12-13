-- nomentrace: reconstruction
-- 046 : un attribut peut être « sans objet » pour un composant (une plaque d'acier n'a ni
-- puissance ni tension). Une ligne de composant_attribut porte soit une valeur (dans la
-- colonne de son type), soit sans_objet = 1 et aucune valeur, jamais les deux.
--
-- composant_attribut est recréée sous son propre nom depuis une copie temporaire ; la vue
-- v_attribut_composant, seule à la citer, est supprimée puis recréée avec la colonne
-- sans_objet. Les déclencheurs de typage ignorent une ligne sans objet. Aucun réglage imposé
-- n'est écrit ici : le verrou des réglages imposés ne couvre pas cette table.

DROP VIEW v_attribut_composant;

CREATE TEMP TABLE composant_attribut_copie AS SELECT * FROM composant_attribut;
DROP TABLE composant_attribut;
CREATE TABLE composant_attribut (
    composant_id  TEXT NOT NULL REFERENCES composant(id),
    attribut_code TEXT NOT NULL REFERENCES attribut(code),
    valeur_texte  TEXT,
    valeur_nombre REAL,
    sans_objet    INTEGER NOT NULL DEFAULT 0 CHECK (sans_objet IN (0, 1)),
    PRIMARY KEY (composant_id, attribut_code),
    CHECK ((sans_objet = 1 AND valeur_texte IS NULL AND valeur_nombre IS NULL)
        OR (sans_objet = 0 AND (valeur_texte IS NULL) <> (valeur_nombre IS NULL)))
);
INSERT INTO composant_attribut (composant_id, attribut_code, valeur_texte, valeur_nombre)
SELECT composant_id, attribut_code, valeur_texte, valeur_nombre FROM composant_attribut_copie;
DROP TABLE composant_attribut_copie;

CREATE INDEX idx_composant_attribut_attribut ON composant_attribut(attribut_code);

-- La valeur est rangée dans la colonne de son type ; une valeur de liste doit exister.
CREATE TRIGGER composant_attribut_insertion BEFORE INSERT ON composant_attribut
WHEN NEW.sans_objet = 0
BEGIN
    SELECT RAISE(ABORT, 'valeur rangée dans la mauvaise colonne pour ce type d''attribut')
    WHERE ((SELECT type FROM attribut WHERE code = NEW.attribut_code) = 'nombre')
          <> (NEW.valeur_nombre IS NOT NULL);
    SELECT RAISE(ABORT, 'valeur absente de la liste de l''attribut')
    WHERE (SELECT type FROM attribut WHERE code = NEW.attribut_code) = 'liste'
      AND NOT EXISTS (SELECT 1 FROM attribut_valeur
                      WHERE attribut_code = NEW.attribut_code AND code = NEW.valeur_texte);
    SELECT RAISE(ABORT, 'un booléen vaut 1 ou 0')
    WHERE (SELECT type FROM attribut WHERE code = NEW.attribut_code) = 'booleen'
      AND NEW.valeur_texte NOT IN ('1', '0');
END;

CREATE TRIGGER composant_attribut_modification BEFORE UPDATE ON composant_attribut
WHEN NEW.sans_objet = 0
BEGIN
    SELECT RAISE(ABORT, 'valeur rangée dans la mauvaise colonne pour ce type d''attribut')
    WHERE ((SELECT type FROM attribut WHERE code = NEW.attribut_code) = 'nombre')
          <> (NEW.valeur_nombre IS NOT NULL);
    SELECT RAISE(ABORT, 'valeur absente de la liste de l''attribut')
    WHERE (SELECT type FROM attribut WHERE code = NEW.attribut_code) = 'liste'
      AND NOT EXISTS (SELECT 1 FROM attribut_valeur
                      WHERE attribut_code = NEW.attribut_code AND code = NEW.valeur_texte);
    SELECT RAISE(ABORT, 'un booléen vaut 1 ou 0')
    WHERE (SELECT type FROM attribut WHERE code = NEW.attribut_code) = 'booleen'
      AND NEW.valeur_texte NOT IN ('1', '0');
END;

-- Chaque composant non archivé face à chaque attribut, avec sa valeur, sans objet, ou rien.
CREATE VIEW v_attribut_composant AS
SELECT a.code                        AS attribut_code,
       v.id                          AS composant_id,
       v.bloc_code,
       v.mode_appro,
       v.qte_besoin,
       v.total_ht,
       ca.valeur_texte,
       ca.valeur_nombre,
       COALESCE(ca.sans_objet, 0)    AS sans_objet
FROM attribut a
CROSS JOIN v_composant v
LEFT JOIN composant_attribut ca ON ca.composant_id = v.id AND ca.attribut_code = a.code;
