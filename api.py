import os
import secrets
import sqlite3
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# Charge les variables du fichier .env (notamment API_TOKEN)
load_dotenv()

DB_PATH = Path(__file__).resolve().parent / "database" / "bookworld.db"
API_TOKEN = os.getenv("API_TOKEN")

app = FastAPI(title="BookWorld API")

# Déclare l'authentification par Bearer Token (ajoute le bouton "Authorize" dans /docs)
security = HTTPBearer(auto_error=False)


def verifier_token(credentials: HTTPAuthorizationCredentials | None = Depends(security)):
    """Vérifie que le token envoyé dans l'en-tête Authorization correspond à API_TOKEN."""
    if not API_TOKEN:
        raise HTTPException(
            status_code=500,
            detail="API_TOKEN non configuré dans le fichier .env.",
        )

    if credentials is None or not secrets.compare_digest(credentials.credentials, API_TOKEN):
        raise HTTPException(
            status_code=401,
            detail="Token manquant ou invalide.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
def health():
    """Vérifie si l'API et la base de données répondent réellement (route publique)."""
    if not DB_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Base de données introuvable. Lancez pipeline.py d'abord.",
        )

    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("SELECT 1;").fetchone()
    except sqlite3.Error:
        raise HTTPException(
            status_code=503,
            detail="Base de données inaccessible.",
        )
    finally:
        if conn is not None:
            conn.close()

    return {"status": "ok", "message": "API opérationnelle"}


def lire_donnees_pays(query_tous: str, query_filtre: str, country_code: str | None = None):
    """Exécute une lecture SQLite sécurisée avec gestion d'erreur 503 et filtre 404."""
    if not DB_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Base de données introuvable. Lancez pipeline.py d'abord.",
        )

    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

        if country_code:
            code = country_code.strip().upper()
            lignes = conn.execute(query_filtre, (code,)).fetchall()
            if not lignes:
                raise HTTPException(
                    status_code=404,
                    detail=f"Pays '{code}' introuvable.",
                )
        else:
            lignes = conn.execute(query_tous).fetchall()
    except sqlite3.Error:
        raise HTTPException(
            status_code=503,
            detail="Erreur lors de la lecture de la base de données.",
        )
    finally:
        if conn is not None:
            conn.close()

    return [dict(ligne) for ligne in lignes]


@app.get("/sales-by-country")
def get_sales_by_country(
    country_code: str | None = None,
    _token=Depends(verifier_token),
):
    """Retourne les ventes agrégées par pays (route protégée par Bearer Token)."""
    return lire_donnees_pays(
        query_tous="SELECT * FROM sales_by_country ORDER BY total_revenue_eur DESC;",
        query_filtre="SELECT * FROM sales_by_country WHERE country_code = ?;",
        country_code=country_code,
    )


@app.get("/average-basket-by-country")
def get_average_basket_by_country(
    country_code: str | None = None,
    _token=Depends(verifier_token),
):
    """Retourne le panier moyen TTC en EUR par pays (route protégée par Bearer Token)."""
    return lire_donnees_pays(
        query_tous="""
            SELECT
                country_code,
                country_name,
                total_orders,
                total_revenue_eur,
                average_basket_eur
            FROM sales_by_country
            ORDER BY average_basket_eur DESC;
        """,
        query_filtre="""
            SELECT
                country_code,
                country_name,
                total_orders,
                total_revenue_eur,
                average_basket_eur
            FROM sales_by_country
            WHERE country_code = ?;
        """,
        country_code=country_code,
    )
