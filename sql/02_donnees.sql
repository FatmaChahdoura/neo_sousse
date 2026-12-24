BEGIN;
SELECT setseed(0.42);
INSERT INTO arrondissement(nom) VALUES('Sousse Médina'),('Sousse Jawhara'),('Sousse Riadh'),('Sousse Sidi Abdelhamid');
INSERT INTO site(nom,latitude,longitude,source_coord,id_arr) VALUES
('Ribat de Sousse',35.82765,10.63859,'https://www.openstreetmap.org/relation/8876363',1),
('Sahloul',35.83597,10.59953,'https://www.openstreetmap.org/relation/7106871',2),
('Jawhara',35.82786,10.61206,'https://www.openstreetmap.org/relation/7150107',2),
('Cité Riadh',35.80462,10.60508,'https://www.openstreetmap.org/node/1567848345',3),
('Cité Ezzohour',35.79381,10.58454,'https://www.openstreetmap.org/node/1567848386',3),
('ZI Sidi Abdelhamid (ouest)',35.78623,10.66559,'https://www.openstreetmap.org/way/556122422',4),
('ZI Sidi Abdelhamid (est)',35.78518,10.67420,'https://www.openstreetmap.org/way/454651720',4);
INSERT INTO proprietaire(nom,type_prop,adresse,telephone,email) VALUES('Municipalité de Sousse','municipalite','Sousse','73000000','contact@commune.example'),('GreenSense (fictif)','partenaire','Sahloul','73111111','info@greensense.example');
-- 10 capteurs fictifs par site, à moins de 100 m du lieu réel
INSERT INTO capteur(code,type,statut,latitude,longitude,date_installation,id_site,id_prop)
SELECT 'CAP-'||s.id_site||'-'||lpad(i::text,2,'0'), (ARRAY['air','trafic','energie','dechets','eclairage'])[1+i%5],
 CASE WHEN random()<0.82 THEN 'actif' WHEN random()<0.5 THEN 'maintenance' ELSE 'hors_service' END,
 s.latitude+(random()*0.0012-0.0006)::numeric, s.longitude+(random()*0.0012-0.0006)::numeric,
 current_date-(random()*700)::int, s.id_site, 1+i%2
FROM site s, generate_series(0,9) i ORDER BY s.id_site,i;
INSERT INTO technicien(nom,certification) VALUES('Technicien A','IoT niveau 2'),('Technicien B','IoT niveau 3'),('Technicien C','Électricité');
INSERT INTO intervention(date_heure,nature,duree_min,cout,reduction_co2,economie,validation_ia,uuid)
SELECT now()-(n%20)*interval '1 day'-interval '1 hour', (ARRAY['predictive','corrective','curative'])[1+n%3], 30+(random()*90)::int,
 (50+random()*200)::numeric, (random()*20)::numeric, CASE WHEN n%3=0 THEN (100+random()*300)::numeric ELSE 0 END, true, uuid
FROM (SELECT uuid,row_number() OVER(ORDER BY code)::int n FROM capteur) s WHERE n%2=0;
INSERT INTO participe SELECT id_interv,1+id_interv%3,'intervenant' FROM intervention;
INSERT INTO participe SELECT id_interv,1+(id_interv+1)%3,'validateur' FROM intervention;
INSERT INTO citoyen(nom,adresse,telephone,email,score) SELECT 'Citoyen '||i,'Sousse','2000'||lpad(i::text,4,'0'),'citoyen'||i||'@mail.example',(random()*100)::int FROM generate_series(1,50) i;
INSERT INTO mode_mobilite VALUES('vélo'),('bus'),('marche'),('covoiturage');
INSERT INTO preference SELECT id_cit,(ARRAY['vélo','bus','marche','covoiturage'])[1+id_cit%4] FROM citoyen;
INSERT INTO consultation(titre,date_consult) VALUES('Pistes cyclables',current_date-30),('Éclairage LED',current_date-10);
INSERT INTO participation SELECT id_cit,1+id_cit%2,current_date-(CASE WHEN id_cit%2=0 THEN 30 ELSE 10 END) FROM citoyen WHERE id_cit%3<>0;
INSERT INTO vehicule VALUES('230 TU 1001','navette','électrique'),('230 TU 1002','benne','hydrogène'),('230 TU 1003','balayeuse','électrique');
INSERT INTO trajet(plaque,date_depart,id_origine,id_destination,duree_min,eco_co2)
SELECT '230 TU 100'||(1+i%3), now()-i*interval '5 hours', 1+i%7, 1+(i+1+i%5)%7, 10+(random()*40)::int, (random()*8)::numeric FROM generate_series(1,40) i;
INSERT INTO position_vehicule SELECT DISTINCT ON(t.plaque) t.plaque,now(),s.latitude,s.longitude FROM trajet t JOIN site s ON s.id_site=t.id_destination ORDER BY t.plaque,t.date_depart DESC;
COMMIT;
