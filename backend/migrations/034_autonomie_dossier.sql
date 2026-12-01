-- 034 : autonomie réglable des projets d'un dossier (ACH-11).
-- Chaque famille de réglages imposés peut être laissée libre par le dossier : blocs, listes
-- (mode_appro, criticite, type_mouvement, type_frais), attributs, établissement (paramètres
-- d'établissement et logo). Le drapeau vaut 1 quand la famille est libre ; la synchronisation
-- le tient à jour depuis la base commune. Les déclencheurs ne verrouillent plus une famille
-- libre. Le nom, le budget et le préfixe gardent leurs règles (029, 030).

ALTER TABLE reglages_imposes ADD COLUMN blocs_libres INTEGER NOT NULL DEFAULT 0
    CHECK (blocs_libres IN (0, 1));

ALTER TABLE reglages_imposes ADD COLUMN listes_libres INTEGER NOT NULL DEFAULT 0
    CHECK (listes_libres IN (0, 1));

ALTER TABLE reglages_imposes ADD COLUMN attributs_libres INTEGER NOT NULL DEFAULT 0
    CHECK (attributs_libres IN (0, 1));

ALTER TABLE reglages_imposes ADD COLUMN etablissement_libres INTEGER NOT NULL DEFAULT 0
    CHECK (etablissement_libres IN (0, 1));

-- Blocs.
DROP TRIGGER impose_bloc_insertion;
DROP TRIGGER impose_bloc_modification;
DROP TRIGGER impose_bloc_suppression;

CREATE TRIGGER impose_bloc_insertion BEFORE INSERT ON bloc
WHEN (SELECT actif = 1 AND propagation = 0 AND blocs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les blocs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_bloc_modification BEFORE UPDATE OF code, nom, ordre, description, archive ON bloc
WHEN (SELECT actif = 1 AND propagation = 0 AND blocs_libres = 0 FROM reglages_imposes)
     AND (NEW.code IS NOT OLD.code OR NEW.nom IS NOT OLD.nom OR NEW.ordre IS NOT OLD.ordre
          OR NEW.description IS NOT OLD.description OR NEW.archive IS NOT OLD.archive)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les blocs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_bloc_suppression BEFORE DELETE ON bloc
WHEN (SELECT actif = 1 AND propagation = 0 AND blocs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les blocs se règlent dans les paramètres communs');
END;

-- Listes imposées.
DROP TRIGGER impose_liste_insertion;
DROP TRIGGER impose_liste_modification;
DROP TRIGGER impose_liste_suppression;

CREATE TRIGGER impose_liste_insertion BEFORE INSERT ON valeur_liste
WHEN (SELECT actif = 1 AND propagation = 0 AND listes_libres = 0 FROM reglages_imposes)
     AND NEW.liste IN ('mode_appro', 'criticite', 'type_mouvement', 'type_frais')
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : cette liste se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_liste_modification BEFORE UPDATE ON valeur_liste
WHEN (SELECT actif = 1 AND propagation = 0 AND listes_libres = 0 FROM reglages_imposes)
     AND (OLD.liste IN ('mode_appro', 'criticite', 'type_mouvement', 'type_frais')
          OR NEW.liste IN ('mode_appro', 'criticite', 'type_mouvement', 'type_frais'))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : cette liste se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_liste_suppression BEFORE DELETE ON valeur_liste
WHEN (SELECT actif = 1 AND propagation = 0 AND listes_libres = 0 FROM reglages_imposes)
     AND OLD.liste IN ('mode_appro', 'criticite', 'type_mouvement', 'type_frais')
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : cette liste se règle dans les paramètres communs');
END;

-- Attributs et leurs valeurs.
DROP TRIGGER impose_attribut_insertion;
DROP TRIGGER impose_attribut_modification;
DROP TRIGGER impose_attribut_suppression;
DROP TRIGGER impose_attribut_valeur_insertion;
DROP TRIGGER impose_attribut_valeur_modification;
DROP TRIGGER impose_attribut_valeur_suppression;

CREATE TRIGGER impose_attribut_insertion BEFORE INSERT ON attribut
WHEN (SELECT actif = 1 AND propagation = 0 AND attributs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les attributs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_attribut_modification BEFORE UPDATE ON attribut
WHEN (SELECT actif = 1 AND propagation = 0 AND attributs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les attributs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_attribut_suppression BEFORE DELETE ON attribut
WHEN (SELECT actif = 1 AND propagation = 0 AND attributs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les attributs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_attribut_valeur_insertion BEFORE INSERT ON attribut_valeur
WHEN (SELECT actif = 1 AND propagation = 0 AND attributs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les attributs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_attribut_valeur_modification BEFORE UPDATE ON attribut_valeur
WHEN (SELECT actif = 1 AND propagation = 0 AND attributs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les attributs se règlent dans les paramètres communs');
END;

CREATE TRIGGER impose_attribut_valeur_suppression BEFORE DELETE ON attribut_valeur
WHEN (SELECT actif = 1 AND propagation = 0 AND attributs_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : les attributs se règlent dans les paramètres communs');
END;

-- Paramètres : l'établissement suit son drapeau ; nom, budget et préfixe gardent 030.
DROP TRIGGER impose_parametre_insertion;
DROP TRIGGER impose_parametre_modification;
DROP TRIGGER impose_parametre_suppression;

CREATE TRIGGER impose_parametre_insertion BEFORE INSERT ON parametre
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND (NEW.cle = 'prefixe_id'
          OR (NEW.cle IN ('taux_tva_defaut', 'champs_obligatoires',
                      'champs_obligatoires_portee', 'etablissement_nom', 'adresse_livraison',
                      'adresse_facturation', 'contact_achats_nom', 'contact_achats_mail',
                      'contact_achats_tel')
              AND (SELECT etablissement_libres FROM reglages_imposes) = 0)
          OR (NEW.cle = 'nom_projet' AND (SELECT nom_impose FROM reglages_imposes) = 1)
          OR (NEW.cle = 'budget_ht' AND (SELECT budget_impose FROM reglages_imposes) = 1))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : il se règle au niveau du dossier');
END;

CREATE TRIGGER impose_parametre_modification BEFORE UPDATE ON parametre
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND (OLD.cle = 'prefixe_id'
          OR (OLD.cle IN ('taux_tva_defaut', 'champs_obligatoires',
                      'champs_obligatoires_portee', 'etablissement_nom', 'adresse_livraison',
                      'adresse_facturation', 'contact_achats_nom', 'contact_achats_mail',
                      'contact_achats_tel')
              AND (SELECT etablissement_libres FROM reglages_imposes) = 0)
          OR (OLD.cle = 'nom_projet' AND (SELECT nom_impose FROM reglages_imposes) = 1)
          OR (OLD.cle = 'budget_ht' AND (SELECT budget_impose FROM reglages_imposes) = 1))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : il se règle au niveau du dossier');
END;

CREATE TRIGGER impose_parametre_suppression BEFORE DELETE ON parametre
WHEN (SELECT actif = 1 AND propagation = 0 FROM reglages_imposes)
     AND (OLD.cle = 'prefixe_id'
          OR (OLD.cle IN ('taux_tva_defaut', 'champs_obligatoires',
                      'champs_obligatoires_portee', 'etablissement_nom', 'adresse_livraison',
                      'adresse_facturation', 'contact_achats_nom', 'contact_achats_mail',
                      'contact_achats_tel')
              AND (SELECT etablissement_libres FROM reglages_imposes) = 0)
          OR (OLD.cle = 'nom_projet' AND (SELECT nom_impose FROM reglages_imposes) = 1)
          OR (OLD.cle = 'budget_ht' AND (SELECT budget_impose FROM reglages_imposes) = 1))
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : il se règle au niveau du dossier');
END;

-- Logo : suit l'établissement.
DROP TRIGGER impose_logo_insertion;
DROP TRIGGER impose_logo_modification;
DROP TRIGGER impose_logo_suppression;

CREATE TRIGGER impose_logo_insertion BEFORE INSERT ON logo
WHEN (SELECT actif = 1 AND propagation = 0 AND etablissement_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : le logo se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_logo_modification BEFORE UPDATE ON logo
WHEN (SELECT actif = 1 AND propagation = 0 AND etablissement_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : le logo se règle dans les paramètres communs');
END;

CREATE TRIGGER impose_logo_suppression BEFORE DELETE ON logo
WHEN (SELECT actif = 1 AND propagation = 0 AND etablissement_libres = 0 FROM reglages_imposes)
BEGIN
    SELECT RAISE(ABORT, 'réglage imposé par le dossier : le logo se règle dans les paramètres communs');
END;
