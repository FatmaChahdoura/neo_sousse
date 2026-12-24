BEGIN;
CREATE TABLE arrondissement(id_arr serial PRIMARY KEY, nom text NOT NULL UNIQUE);
CREATE TABLE site(id_site serial PRIMARY KEY, nom text NOT NULL UNIQUE, latitude numeric(8,5) NOT NULL CHECK(latitude BETWEEN 35.7 AND 35.95), longitude numeric(8,5) NOT NULL CHECK(longitude BETWEEN 10.5 AND 10.75), source_coord text NOT NULL, id_arr int NOT NULL REFERENCES arrondissement);
CREATE TABLE proprietaire(id_prop serial PRIMARY KEY, nom text NOT NULL, type_prop text NOT NULL CHECK(type_prop IN('municipalite','partenaire')), adresse text, telephone text, email text NOT NULL UNIQUE);
CREATE TABLE capteur(uuid uuid PRIMARY KEY DEFAULT gen_random_uuid(), code text NOT NULL UNIQUE, type text NOT NULL CHECK(type IN('air','trafic','energie','dechets','eclairage')), statut text NOT NULL CHECK(statut IN('actif','maintenance','hors_service')), latitude numeric(8,5) NOT NULL, longitude numeric(8,5) NOT NULL, date_installation date NOT NULL, id_site int NOT NULL REFERENCES site, id_prop int NOT NULL REFERENCES proprietaire);
CREATE TABLE mesure(uuid uuid REFERENCES capteur ON DELETE CASCADE, horodatage timestamptz, grandeur text, valeur numeric NOT NULL CHECK(valeur>=0), PRIMARY KEY(uuid,horodatage,grandeur));
CREATE TABLE intervention(id_interv serial PRIMARY KEY, date_heure timestamptz NOT NULL, nature text NOT NULL CHECK(nature IN('predictive','corrective','curative')), duree_min int NOT NULL CHECK(duree_min>0), cout numeric(10,2) NOT NULL CHECK(cout>=0), reduction_co2 numeric(10,2) NOT NULL DEFAULT 0, economie numeric(10,2) NOT NULL DEFAULT 0, validation_ia boolean NOT NULL DEFAULT false, uuid uuid NOT NULL REFERENCES capteur);
CREATE TABLE technicien(id_tech serial PRIMARY KEY, nom text NOT NULL, certification text NOT NULL);
CREATE TABLE participe(id_interv int REFERENCES intervention ON DELETE CASCADE, id_tech int REFERENCES technicien, role text NOT NULL CHECK(role IN('intervenant','validateur')), PRIMARY KEY(id_interv,id_tech));
CREATE TABLE citoyen(id_cit serial PRIMARY KEY, nom text NOT NULL, adresse text, telephone text, email text NOT NULL UNIQUE, score int NOT NULL CHECK(score BETWEEN 0 AND 100));
CREATE TABLE mode_mobilite(mode text PRIMARY KEY);
CREATE TABLE preference(id_cit int REFERENCES citoyen, mode text REFERENCES mode_mobilite, PRIMARY KEY(id_cit,mode));
CREATE TABLE consultation(id_consult serial PRIMARY KEY, titre text NOT NULL, date_consult date NOT NULL);
CREATE TABLE participation(id_cit int REFERENCES citoyen, id_consult int REFERENCES consultation, date_participation date NOT NULL, PRIMARY KEY(id_cit,id_consult));
CREATE TABLE vehicule(plaque text PRIMARY KEY, type text NOT NULL, energie text NOT NULL);
CREATE TABLE position_vehicule(plaque text REFERENCES vehicule, horodatage timestamptz, latitude numeric(8,5) NOT NULL, longitude numeric(8,5) NOT NULL, PRIMARY KEY(plaque,horodatage));
CREATE TABLE trajet(id_trajet serial PRIMARY KEY, plaque text NOT NULL REFERENCES vehicule, date_depart timestamptz NOT NULL, id_origine int NOT NULL REFERENCES site, id_destination int NOT NULL REFERENCES site, duree_min int NOT NULL CHECK(duree_min>0), eco_co2 numeric(8,2) NOT NULL CHECK(eco_co2>=0), CHECK(id_origine<>id_destination));

CREATE INDEX ON mesure(grandeur,horodatage);
CREATE INDEX ON intervention(nature,date_heure);
CREATE INDEX ON capteur(id_site);
CREATE INDEX ON trajet(eco_co2 DESC);

CREATE FUNCTION check_equipe() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r record; i int;
BEGIN
  IF TG_TABLE_NAME='intervention' THEN i := NEW.id_interv; ELSE i := OLD.id_interv; END IF;
  IF EXISTS(SELECT 1 FROM intervention WHERE id_interv=i)
     AND (SELECT count(DISTINCT role) FROM participe WHERE id_interv=i)<2
  THEN RAISE EXCEPTION 'Intervention % : un intervenant et un validateur sont requis', i; END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER t_interv AFTER INSERT ON intervention DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_equipe();
CREATE CONSTRAINT TRIGGER t_part AFTER UPDATE OR DELETE ON participe DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_equipe();
COMMIT;
