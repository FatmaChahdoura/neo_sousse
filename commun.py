import os
from sqlalchemy import create_engine

def moteur():
    # Le mot de passe vient de la variable PGPASSWORD ou du fichier pgpass.conf
    url = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/neosousse")
    return create_engine(url)
