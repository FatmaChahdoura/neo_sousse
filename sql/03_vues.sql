-- Q1 : zones les plus polluées sur 24 h
CREATE VIEW v_pollution AS
SELECT a.nom AS arrondissement, s.nom AS site, round(avg(m.valeur),1) AS pm25, max(m.valeur) AS pic
FROM mesure m JOIN capteur c USING(uuid) JOIN site s USING(id_site) JOIN arrondissement a USING(id_arr)
WHERE m.grandeur='PM2.5' AND m.horodatage>now()-interval '24 hours' AND m.horodatage<=now()
GROUP BY a.nom,s.nom ORDER BY pm25 DESC;
-- Q2 : disponibilité des capteurs par arrondissement
CREATE VIEW v_disponibilite AS
SELECT a.nom AS arrondissement, count(*) AS capteurs, round(100.0*count(*) FILTER(WHERE c.statut='actif')/count(*),1) AS taux
FROM capteur c JOIN site s USING(id_site) JOIN arrondissement a USING(id_arr) GROUP BY a.nom ORDER BY taux;
-- Q3 : citoyens les plus engagés
CREATE VIEW v_citoyens AS
SELECT c.nom, c.score, count(p.id_consult) AS consultations FROM citoyen c LEFT JOIN participation p USING(id_cit)
GROUP BY c.id_cit ORDER BY c.score DESC, consultations DESC, c.nom LIMIT 10;
-- Q4 : interventions prédictives du mois et économie générée
CREATE VIEW v_predictif AS
SELECT count(*) AS nb, COALESCE(sum(economie),0) AS economie, COALESCE(sum(cout),0) AS cout
FROM intervention WHERE nature='predictive' AND date_heure>=date_trunc('month',now()) AND date_heure<=now();
-- Q5 : trajets à la plus grande réduction de CO2
CREATE VIEW v_trajets AS
SELECT t.plaque, o.nom AS origine, d.nom AS destination, t.duree_min, t.eco_co2,
 o.latitude AS lat_o, o.longitude AS lon_o, d.latitude AS lat_d, d.longitude AS lon_d
FROM trajet t JOIN site o ON o.id_site=t.id_origine JOIN site d ON d.id_site=t.id_destination
ORDER BY t.eco_co2 DESC LIMIT 10;
-- Analyse 6 : capteurs à inspecter (plusieurs interventions non prédictives ou hors service)
CREATE VIEW v_a_inspecter AS
SELECT c.code, s.nom AS site, c.type, c.statut, count(i.id_interv) FILTER(WHERE i.nature<>'predictive') AS pannes
FROM capteur c JOIN site s USING(id_site) LEFT JOIN intervention i USING(uuid)
GROUP BY c.uuid,s.nom HAVING c.statut<>'actif' ORDER BY pannes DESC, c.code;
