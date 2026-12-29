"""ETL des mesures de qualité de l'air. Extraction (CSV) -> nettoyage -> chargement."""
import pathlib
import numpy as np, pandas as pd
from sqlalchemy import text
from commun import moteur

ICI = pathlib.Path(__file__).parent
BRUT = ICI / "data" / "mesures_brutes.csv"

def simuler(codes):
    """Fabrique 48 h de mesures FICTIVES, avec quelques erreurs volontaires."""
    rng = np.random.default_rng(7)
    heures = pd.date_range(end=pd.Timestamp.now(tz="UTC").floor("h"), periods=48, freq="h")
    lignes = []
    for code in codes:
        base = {"1": 18, "2": 12, "3": 12, "4": 22, "5": 20, "6": 32, "7": 30}.get(code.split("-")[1], 18)
        for h in heures:
            v = max(1, base + 8 * np.sin((h.hour - 6) / 24 * 2 * np.pi) + rng.normal(0, 3))
            lignes.append((code, h.isoformat(), "PM2.5", f"{v:.1f}".replace(".", ",")))
    lignes += [lignes[0], (codes[0], heures[-2].isoformat(), "PM2.5", "-5"),
               ("CAP-INCONNU", heures[-2].isoformat(), "PM2.5", "10"), (codes[0], "date illisible", "PM2.5", "10")]
    BRUT.parent.mkdir(exist_ok=True)
    pd.DataFrame(lignes, columns=["code", "horodatage", "grandeur", "valeur"]).to_csv(BRUT, sep=";", index=False)

def transformer(brut, capteurs):
    df = brut.copy()
    df["valeur"] = pd.to_numeric(df.valeur.str.replace(",", "."), errors="coerce")
    df["horodatage"] = pd.to_datetime(df.horodatage, utc=True, errors="coerce", format="ISO8601")
    df = df.dropna()
    df = df[df.valeur.between(0, 1000)]
    df = df.merge(capteurs, on="code")  # écarte les capteurs inconnus
    return df.drop_duplicates(["uuid", "horodatage", "grandeur"])[["uuid", "horodatage", "grandeur", "valeur"]]

def main():
    engine = moteur()
    capteurs = pd.read_sql("SELECT code, uuid FROM capteur WHERE type='air' ORDER BY code", engine)
    simuler(list(capteurs.code))
    brut = pd.read_csv(BRUT, sep=";", dtype=str)
    propre = transformer(brut, capteurs)
    with engine.begin() as cx:
        cx.execute(text("""INSERT INTO mesure(uuid,horodatage,grandeur,valeur)
            VALUES(:uuid,:horodatage,:grandeur,:valeur)
            ON CONFLICT(uuid,horodatage,grandeur) DO UPDATE SET valeur=EXCLUDED.valeur"""),
            propre.to_dict("records"))
    print(f"ETL : {len(brut)} lignes lues, {len(propre)} chargées, {len(brut)-len(propre)} rejetées")

if __name__ == "__main__":
    main()
