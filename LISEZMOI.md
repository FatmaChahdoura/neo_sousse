# Neo-Sousse 2030

## Lancer (PowerShell, dans ce dossier)
    powershell -ExecutionPolicy Bypass -File .\lancer.ps1

## Contenu
- sql/ : tables, données, vues (5 questions métiers + 1 analyse)
- etl.py : extraction, nettoyage, chargement
- rapport_air.py : rapport quotidien ; planifier_rapport.ps1 l'automatise
- app.py : tableau de bord Streamlit
- docs/partie_theorique.pdf : questions 1 à 8

## Données
Les lieux sont réels (source de chaque coordonnée dans la table `site`), mais à vérifier sur une carte.
Les capteurs, mesures, personnes, véhicules et trajets sont simulés.
Les mesures sont régénérées à chaque lancement pour couvrir les dernières 48 h.

## Comptes de démonstration (mot de passe : demo1234)
- Citoyen : citoyen1@mail.example (jusqu a citoyen50)
- Techniciens : tech1@, tech2@, tech3@neosousse.example
- Administrateur : admin@neosousse.example
