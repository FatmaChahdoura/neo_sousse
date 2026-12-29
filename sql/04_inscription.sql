-- Une consultation peut être proposée par un citoyen
ALTER TABLE consultation ADD COLUMN IF NOT EXISTS id_auteur int REFERENCES citoyen;

-- Comptes de connexion
ALTER TABLE citoyen ADD COLUMN IF NOT EXISTS mot_de_passe text;
ALTER TABLE technicien ADD COLUMN IF NOT EXISTS email text UNIQUE;
ALTER TABLE technicien ADD COLUMN IF NOT EXISTS mot_de_passe text;
UPDATE technicien SET email='tech'||id_tech||'@neosousse.example' WHERE email IS NULL;

-- Une intervention saisie attend la validation du second technicien
ALTER TABLE intervention ADD COLUMN IF NOT EXISTS validee boolean NOT NULL DEFAULT true;
CREATE OR REPLACE VIEW v_predictif AS
SELECT count(*) AS nb, COALESCE(sum(economie),0) AS economie, COALESCE(sum(cout),0) AS cout
FROM intervention WHERE validee AND nature='predictive' AND date_heure>=date_trunc('month',now()) AND date_heure<=now();

-- Administrateur
CREATE TABLE IF NOT EXISTS administrateur(id_admin serial PRIMARY KEY, email text NOT NULL UNIQUE, mot_de_passe text);
INSERT INTO administrateur(email) VALUES('admin@neosousse.example') ON CONFLICT DO NOTHING;

-- Points d'engagement : +5 par participation, +10 par consultation proposée (plafond 100)
CREATE OR REPLACE FUNCTION points_participation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  -- l'auteur a déjà ses 10 points de proposition : pas de cumul
  UPDATE citoyen SET score=LEAST(100,score+5) WHERE id_cit=NEW.id_cit
    AND NOT EXISTS (SELECT 1 FROM consultation k WHERE k.id_consult=NEW.id_consult AND k.id_auteur=NEW.id_cit);
  RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER t_points_participation AFTER INSERT ON participation FOR EACH ROW EXECUTE FUNCTION points_participation();
CREATE OR REPLACE FUNCTION points_consultation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE citoyen SET score=LEAST(100,score+10) WHERE id_cit=NEW.id_auteur;
  RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER t_points_consultation AFTER INSERT ON consultation FOR EACH ROW WHEN (NEW.id_auteur IS NOT NULL) EXECUTE FUNCTION points_consultation();

-- Une consultation proposée entre automatiquement dans l'historique de participation de son auteur
CREATE OR REPLACE FUNCTION inscrire_auteur() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO participation(id_consult,id_cit,date_participation)
  VALUES(NEW.id_consult,NEW.id_auteur,current_date) ON CONFLICT DO NOTHING;
  RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER t_inscrire_auteur AFTER INSERT ON consultation FOR EACH ROW WHEN (NEW.id_auteur IS NOT NULL) EXECUTE FUNCTION inscrire_auteur();
-- rattrapage des consultations déjà proposées
INSERT INTO participation(id_consult,id_cit,date_participation)
SELECT id_consult,id_auteur,LEAST(date_consult,current_date) FROM consultation WHERE id_auteur IS NOT NULL
ON CONFLICT DO NOTHING;

-- Analyse A : indice de risque de panne (règle explicite, pas un modèle appris)
CREATE OR REPLACE VIEW v_risque_panne AS
SELECT c.code, s.nom AS site, c.type, c.statut,
  count(i.id_interv) FILTER (WHERE i.nature<>'predictive') AS pannes,
  current_date - c.date_installation AS age_jours,
  LEAST(100, (CASE c.statut WHEN 'hors_service' THEN 50 WHEN 'maintenance' THEN 30 ELSE 0 END)
    + 20 * count(i.id_interv) FILTER (WHERE i.nature<>'predictive')
    + (current_date - c.date_installation) * 30 / 700) AS risque
FROM capteur c JOIN site s USING(id_site) LEFT JOIN intervention i USING(uuid)
GROUP BY c.uuid, s.nom ORDER BY risque DESC, c.code;

-- Analyse B : pollution des dernières 24 h comparée aux 24 h précédentes
CREATE OR REPLACE VIEW v_evolution AS
WITH p AS (
  SELECT s.nom AS site,
    avg(m.valeur) FILTER (WHERE m.horodatage > now()-interval '24 hours') AS actuel,
    avg(m.valeur) FILTER (WHERE m.horodatage <= now()-interval '24 hours') AS avant
  FROM mesure m JOIN capteur c USING(uuid) JOIN site s USING(id_site)
  WHERE m.grandeur='PM2.5' AND m.horodatage > now()-interval '48 hours' AND m.horodatage <= now()
  GROUP BY s.nom)
SELECT site, round(avant,1) AS veille, round(actuel,1) AS dernieres_24h,
  round(100*(actuel-avant)/NULLIF(avant,0),1) AS variation_pct
FROM p ORDER BY variation_pct DESC NULLS LAST;

-- Analyse C : rentabilité de la maintenance prédictive
CREATE OR REPLACE VIEW v_rentabilite AS
SELECT a.nom AS arrondissement, count(*) AS interventions, sum(i.cout) AS cout, sum(i.economie) AS economie,
  round(sum(i.economie)/NULLIF(sum(i.cout),0),2) AS dt_economise_par_dt
FROM intervention i JOIN capteur c USING(uuid) JOIN site s USING(id_site) JOIN arrondissement a USING(id_arr)
WHERE i.nature='predictive' AND i.validee
GROUP BY a.nom ORDER BY dt_economise_par_dt DESC NULLS LAST;

-- Emplacement d'une consultation (signalement), choisi sur la carte
ALTER TABLE consultation ADD COLUMN IF NOT EXISTS latitude numeric(8,5);
ALTER TABLE consultation ADD COLUMN IF NOT EXISTS longitude numeric(8,5);
ALTER TABLE consultation ADD COLUMN IF NOT EXISTS adresse text;

-- Rôles choisis par les techniciens : un seul réparateur et un seul vérificateur par capteur,
-- et un technicien ne peut pas tenir les deux rôles sur le même capteur
CREATE TABLE IF NOT EXISTS affectation(
  uuid uuid REFERENCES capteur ON DELETE CASCADE,
  role text CHECK(role IN ('intervenant','validateur')),
  id_tech int NOT NULL REFERENCES technicien,
  PRIMARY KEY(uuid,role),
  UNIQUE(uuid,id_tech));
