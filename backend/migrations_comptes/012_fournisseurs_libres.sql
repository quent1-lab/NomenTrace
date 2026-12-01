-- 012 : fournisseurs libres dans un organisme (ACH-11b).
-- 0 = liste de l'organisme recopiée entière dans chaque projet (comportement d'avant) ;
-- 1 = chaque projet a sa liste, puisée dans la base de l'organisme qu'il alimente.

ALTER TABLE organisme ADD COLUMN fournisseurs_libres INTEGER NOT NULL DEFAULT 0
    CHECK (fournisseurs_libres IN (0, 1));
