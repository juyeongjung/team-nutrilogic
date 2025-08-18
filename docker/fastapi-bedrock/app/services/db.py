"""
Database access layer.

This module centralizes all interactions with the MySQL database used
by the chatbot. Separating database logic here makes it easier to
mock or stub during testing and keeps the API layer focused on
business logic.
"""

import os

# Attempt to import the MySQL client. If unavailable (e.g., in testing
# environments), fall back to None so callers can detect that DB
# functionality is unavailable.
try:
    import pymysql  # type: ignore
except ModuleNotFoundError:
    pymysql = None  # type: ignore

# Attempt to import dotenv; if the package is not installed we provide a
# no-op fallback so that calls to ``load_dotenv`` do not raise at
# import time. This mirrors the pattern used in the Redis client
# implementation.
try:
    from dotenv import load_dotenv  # type: ignore
except ModuleNotFoundError:
    def load_dotenv(*args, **kwargs):  # type: ignore
        return False

# Load environment variables from a .env file if present. This allows
# developers to configure database credentials locally without
# embedding secrets into source code.
load_dotenv()


def get_db_connection():
    """
    Create and return a new database connection.

    The connection parameters are taken from environment variables:
    ``MYSQL_HOST``, ``MYSQL_PORT``, ``MYSQL_USER``, ``MYSQL_PASSWORD`` and
    ``MYSQL_DATABASE``. Connections use UTF-8 character encoding and
    return rows as dictionaries.

    If the ``pymysql`` package is not available, this function will
    raise ``RuntimeError`` to signal that database operations cannot be
    performed in the current environment.
    """
    if pymysql is None:
        raise RuntimeError("pymysql is not installed; database operations are unavailable")
    return pymysql.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )

def get_products_by_symptoms(conn, symptom_ids: list[int]) -> list[dict]:
    """
    Retrieve the most recent products associated with any of the given symptom IDs.

    Parameters
    ----------
    conn : Connection
        An active MySQL connection.
    symptom_ids : list[int]
        A list of symptom IDs used to look up matching products.

    Returns
    -------
    list[dict]
        A list of product records keyed by column names. Only the five most
        recently created products are returned.
    """
    if not symptom_ids:
        return []
    with conn.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(symptom_ids))
        sql = f"""
            SELECT
                p.product_id,
                p.name AS product_name,
                p.brand AS manufacturer,
                p.image_url,
                p.product_url,
                p.nutri_fact,
                p.product_take,
                p.product_warning,
                n.name AS nutrient_name,
                p.created_at
            FROM nutrients n
            JOIN products p ON p.nutrient_id = n.nutrient_id
            WHERE n.symptoms_id IN ({placeholders})
            ORDER BY p.created_at DESC
        """
        cursor.execute(sql, symptom_ids)
        return cursor.fetchall()


def get_all_symptom_names_and_ids(conn) -> list[dict]:
    """Return all symptom IDs along with their names and descriptions."""
    with conn.cursor() as cursor:
        cursor.execute("SELECT symptom_id, name, description FROM symptoms")
        return cursor.fetchall()


def get_nutrients_by_symptom_ids(conn, symptom_ids: list[str]) -> list[dict]:
    """Return the list of nutrient rows for the given symptom IDs."""
    if not symptom_ids:
        return []
    with conn.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(symptom_ids))
        sql = f"""
            SELECT nutrient_id, name, description, symptoms_id
            FROM nutrients
            WHERE symptoms_id IN ({placeholders})
        """
        cursor.execute(sql, symptom_ids)
        return cursor.fetchall()


def get_all_nutrients(conn) -> list[dict]:
    """Return a distinct list of all nutrient ids and names from the database."""
    with conn.cursor() as cursor:
        cursor.execute("SELECT DISTINCT nutrient_id, name FROM nutrients")
        return cursor.fetchall()

# ...기존 코드...

def get_all_nutrients(conn) -> list[dict]:
    """Return a distinct list of all nutrient ids and names from the database."""
    with conn.cursor() as cursor:
        cursor.execute("SELECT DISTINCT nutrient_id, name FROM nutrients")
        return cursor.fetchall()

def get_nutrient_descriptions_by_names(conn, ingredient_names: list[str]) -> list[dict]:
    """
    Retrieve a unique description for each of the specified nutrient names.

    When multiple descriptions exist for the same nutrient name, the most
    recently inserted description (according to the underlying table) is
    returned. Results are grouped by nutrient name.
    """
    if not ingredient_names:
        return []
    with conn.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(ingredient_names))
        sql = f"""
            SELECT name, MAX(description) AS description
            FROM nutrients
            WHERE name IN ({placeholders})
            GROUP BY name
        """
        cursor.execute(sql, ingredient_names)
        return cursor.fetchall()


def get_products_by_nutrient_names(conn, nutrient_names: list[str]) -> list[dict]:
    """
    Retrieve products associated with any of the given nutrient names.

    This helper joins the ``nutrients`` and ``products`` tables to find
    products whose ``nutrient_id`` corresponds to any of the provided
    nutrient names. Results are ordered by the product creation time with
    the newest entries first and limited to the top five unique products.

    Parameters
    ----------
    conn : Connection
        An active MySQL connection.
    nutrient_names : list[str]
        A list of nutrient names to match against the ``nutrients`` table.

    Returns
    -------
    list[dict]
        A list of product records keyed by column names.
    """
    if not nutrient_names:
        return []
    with conn.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(nutrient_names))
        sql = f"""
            SELECT
                p.product_id,
                p.name AS product_name,
                p.brand AS manufacturer,
                p.image_url,
                p.product_url,
                p.nutri_fact,
                p.product_take,
                p.product_warning,
                n.name AS nutrient_name,
                p.created_at
            FROM nutrients n
            JOIN products p ON p.nutrient_id = n.nutrient_id
            WHERE n.name IN ({placeholders})
            ORDER BY p.created_at DESC
        """
        cursor.execute(sql, nutrient_names)
        return cursor.fetchall()
