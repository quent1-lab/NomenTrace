-- 042 : instantané d'un jalon (PLA-02, étape 2).
-- Un jalon peut porter un instantané : une copie de la base du projet prise le jour venu (ou
-- tout de suite si sa date est passée), rangée à côté de la base dans jalons/<id>.db et
-- jamais modifiée ensuite. `instantane` = 1 quand l'instantané est demandé ; `instantane_le`
-- est l'horodatage réel de la prise, vide tant qu'il est seulement prévu ; `instantane_schema`
-- la version du schéma de la copie ; `instantane_synthese` les chiffres affichés le jour de la
-- prise (v_pilotage et v_planning en JSON, pleine précision).

ALTER TABLE jalon ADD COLUMN instantane INTEGER NOT NULL DEFAULT 0
    CHECK (instantane IN (0, 1));
ALTER TABLE jalon ADD COLUMN instantane_le TEXT;
ALTER TABLE jalon ADD COLUMN instantane_schema INTEGER;
ALTER TABLE jalon ADD COLUMN instantane_synthese TEXT;
