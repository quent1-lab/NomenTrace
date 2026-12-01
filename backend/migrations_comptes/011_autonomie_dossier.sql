-- 011 : autonomie des projets d'un dossier (ACH-11), famille par famille.
-- 0 = imposé par le dossier (comportement d'avant), 1 = libre par projet. L'état s'écrit
-- toujours explicitement ; le retour à « imposé » ne passe que par la page du dossier, qui
-- le refuse quand il changerait quoi que ce soit dans un projet.

ALTER TABLE dossier ADD COLUMN blocs_libres INTEGER NOT NULL DEFAULT 0
    CHECK (blocs_libres IN (0, 1));
ALTER TABLE dossier ADD COLUMN listes_libres INTEGER NOT NULL DEFAULT 0
    CHECK (listes_libres IN (0, 1));
ALTER TABLE dossier ADD COLUMN attributs_libres INTEGER NOT NULL DEFAULT 0
    CHECK (attributs_libres IN (0, 1));
ALTER TABLE dossier ADD COLUMN etablissement_libres INTEGER NOT NULL DEFAULT 0
    CHECK (etablissement_libres IN (0, 1));
