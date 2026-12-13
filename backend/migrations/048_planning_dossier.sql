-- 048 : cadre de planning posé par le dossier (PLA-04).
-- Périodes et jalons du dossier vivent dans la référence `ref-<dossier>` et sont recopiés dans
-- chaque projet du dossier, codes compris (`D-PER-n`, `D-JAL-n`). `dossier` porte le code du
-- dossier d'origine, NULL pour un élément du projet. Une ligne est verrouillée seulement si son
-- dossier est celui où le projet est rangé : sorti du dossier, le projet garde ces lignes et
-- les modifie à sa guise. Restent au projet : l'instantané pris (`instantane_le` et suivantes).

ALTER TABLE periode ADD COLUMN dossier TEXT;
ALTER TABLE jalon ADD COLUMN dossier TEXT;

CREATE TRIGGER impose_periode_insertion BEFORE INSERT ON periode
WHEN NEW.dossier IS NOT NULL
     AND (SELECT actif = 1 AND propagation = 0 AND dossier = NEW.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'période posée par le dossier : elle se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_periode_modification BEFORE UPDATE ON periode
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = OLD.dossier FROM reglages_imposes)
     AND (NEW.nom IS NOT OLD.nom OR NEW.debut IS NOT OLD.debut OR NEW.fin IS NOT OLD.fin
          OR NEW.archive IS NOT OLD.archive OR NEW.dossier IS NOT OLD.dossier
          OR NEW.id IS NOT OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'période posée par le dossier : elle se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_periode_suppression BEFORE DELETE ON periode
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = OLD.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'période posée par le dossier : elle se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_jalon_insertion BEFORE INSERT ON jalon
WHEN NEW.dossier IS NOT NULL
     AND (SELECT actif = 1 AND propagation = 0 AND dossier = NEW.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'jalon posé par le dossier : il se règle dans les paramètres communs');
END;

-- L'instantané pris reste écrivable : `prendre` réécrit `instantane` à l'identique.
CREATE TRIGGER impose_jalon_modification BEFORE UPDATE ON jalon
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = OLD.dossier FROM reglages_imposes)
     AND (NEW.nom IS NOT OLD.nom OR NEW.date IS NOT OLD.date OR NEW.pole_id IS NOT OLD.pole_id
          OR NEW.archive IS NOT OLD.archive OR NEW.instantane IS NOT OLD.instantane
          OR NEW.dossier IS NOT OLD.dossier OR NEW.id IS NOT OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'jalon posé par le dossier : il se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_jalon_suppression BEFORE DELETE ON jalon
WHEN (SELECT actif = 1 AND propagation = 0 AND dossier = OLD.dossier FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'jalon posé par le dossier : il se règle dans les paramètres communs');
END;
