"""Rapport quotidien de qualité de l'air (dossier rapports/)."""
import datetime as dt, pathlib
import pandas as pd
from commun import moteur

SEUIL = 15  # µg/m³, ligne directrice OMS 2021 pour le PM2.5 sur 24 h

def main():
    df = pd.read_sql("SELECT * FROM v_pollution", moteur())
    jour = dt.date.today().isoformat()
    lignes = [f"# Qualité de l'air à Sousse, {jour}", "", "Données simulées. Moyennes PM2.5 sur 24 h.", ""]
    if df.empty:
        lignes.append("Aucune mesure sur les dernières 24 h : lancer etl.py.")
    else:
        lignes += ["| Arrondissement | Site | Moyenne | Pic | Au-dessus du seuil OMS |", "|---|---|---|---|---|"]
        lignes += [f"| {r.arrondissement} | {r.site} | {r.pm25} | {r.pic} | {'oui' if r.pm25 > SEUIL else 'non'} |"
                   for r in df.itertuples()]
    dossier = pathlib.Path(__file__).parent / "rapports"
    dossier.mkdir(exist_ok=True)
    (dossier / f"air_{jour}.md").write_text("\n".join(lignes), encoding="utf-8")
    print("Rapport écrit :", dossier / f"air_{jour}.md")

if __name__ == "__main__":
    main()
