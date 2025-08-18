"""
Improved FastAPI application for product recommendations by symptom.

This module provides a simplified API endpoint to retrieve all products
for a given symptom ID.  It addresses several shortcomings in the
existing implementation:

1. **Duplicate products**: The original SQL queries used
   ``DISTINCT`` across multiple columns and then truncated the result
   with ``LIMIT 5``, which could lead to duplicate products (same
   ``product_id``) being returned multiple times when joined with
   different nutrients.  Here we remove the hard limit and deduplicate
   results in Python based solely on ``product_id``, preserving
   insertion order.

2. **Incomplete results**: By omitting ``LIMIT 5`` and grouping
   products by their nutrient association, all available products for a
   symptom are returned.  This ensures that nutrients with multiple
   products (e.g. 비타민B or 타우린) are fully represented.

3. **Name normalisation**: Nutrient names stored in the database may
   include or omit spaces (for example "비타민C" vs "비타민 C").  When
   matching against a user‑supplied list of names, we normalise the
   comparison by removing spaces and lower‑casing both the database
   values and the search terms.  This improves recall without
   requiring a rigid synonym map.

To run the API locally with Uvicorn:

    uvicorn fixed_api:app --reload

The API exposes one endpoint:

* ``GET /symptoms/{symptom_id}/products`` – returns a list of nutrients
  associated with the specified symptom ID, each including its
  description/benefit and a deduplicated list of products.

This module does not depend on the existing ``app.services`` module.
Instead it performs direct SQL queries using ``pymysql``.  If MySQL
is unavailable (for example during local development without a
running database) it will raise a ``RuntimeError``.
"""

import os
from typing import Any, Dict, Iterable, List, Set

from fastapi import FastAPI, HTTPException

try:
    import pymysql  # type: ignore
except ModuleNotFoundError:
    pymysql = None  # type: ignore


def get_db_connection():
    """Create and return a new MySQL connection using environment variables.

    Required environment variables:
    ``MYSQL_HOST``, ``MYSQL_PORT``, ``MYSQL_USER``, ``MYSQL_PASSWORD``,
    ``MYSQL_DATABASE``.  Connections use UTF‑8 encoding and return
    dictionaries for rows.

    Raises
    ------
    RuntimeError
        If ``pymysql`` is not installed or if any required environment
        variables are missing.
    """
    if pymysql is None:
        raise RuntimeError(
            "pymysql is not installed; install it to enable database access"
        )
    # Collect connection parameters from the environment.  Use a cast
    # for the port to ensure the type is correct.
    host = os.getenv("MYSQL_HOST")
    port = os.getenv("MYSQL_PORT")
    user = os.getenv("MYSQL_USER")
    password = os.getenv("MYSQL_PASSWORD")
    database = os.getenv("MYSQL_DATABASE")
    if not all([host, port, user, password, database]):
        raise RuntimeError(
            "Missing one or more of the required DB environment variables:"
            " MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE"
        )
    return pymysql.connect(
        host=host,
        port=int(port),
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def normalise_name(value: str | None) -> str:
    """Return a lower‑cased string with all whitespace removed.

    Normalising nutrient names by stripping spaces and lower‑casing
    allows us to match variants like "비타민C" and "비타민 C" or
    "Vitamin C" and "vitaminc".  ``None`` values return an empty
    string.
    """
    if not value:
        return ""
    return "".join(value.split()).lower()


def get_nutrients_by_symptom_ids(conn, symptom_ids: Iterable[int]) -> List[Dict[str, Any]]:
    """Fetch all nutrients for the supplied symptom IDs.

    Parameters
    ----------
    conn : Connection
        An active MySQL connection.
    symptom_ids : Iterable[int]
        A list or other iterable of symptom IDs.

    Returns
    -------
    list of dict
        Nutrient rows containing ``nutrient_id``, ``name``, ``description``
        and ``symptoms_id``.

    Notes
    -----
    If ``symptom_ids`` is empty, an empty list is returned.  No SQL is
    executed in that case.
    """
    ids = list(symptom_ids)
    if not ids:
        return []
    with conn.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(ids))
        sql = (
            "SELECT nutrient_id, name, description, symptoms_id "
            "FROM nutrients WHERE symptoms_id IN (" + placeholders + ")"
        )
        cursor.execute(sql, ids)
        return cursor.fetchall()


def get_products_by_symptoms(conn, symptom_ids: Iterable[int]) -> List[Dict[str, Any]]:
    """Retrieve all unique products associated with the given symptom IDs.

    This function removes the ``LIMIT 5`` restriction from the original
    implementation and deduplicates products by ``product_id``.  If
    ``symptom_ids`` is empty, an empty list is returned.
    """
    ids = list(symptom_ids)
    if not ids:
        return []
    with conn.cursor() as cursor:
        placeholders = ",".join(["%s"] * len(ids))
        # We intentionally do not use DISTINCT here because DISTINCT
        # across multiple columns can still yield duplicates when a
        # product is linked to multiple nutrients.  Instead we fetch
        # everything and deduplicate in Python.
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
        cursor.execute(sql, ids)
        rows = cursor.fetchall()
    # Deduplicate by product_id while preserving order
    seen: Set[str] = set()
    deduped: List[Dict[str, Any]] = []
    for row in rows:
        pid = row.get("product_id")
        if pid not in seen:
            seen.add(pid)
            deduped.append(row)
    return deduped


def get_products_by_nutrient_names(conn, nutrient_names: Iterable[str]) -> List[Dict[str, Any]]:
    """Retrieve all unique products associated with any of the given nutrient names.

    Nutrient names are normalised by removing spaces and lower‑casing
    both the database values and the search terms.  This allows
    matching of names with or without spaces (e.g. "비타민C" vs
    "비타민 C").  Returned products are deduplicated by
    ``product_id``.
    """
    names = [normalise_name(n) for n in nutrient_names if n]
    if not names:
        return []
    # Build a tuple of names for the IN clause.  We deliberately allow
    # duplicates here; MySQL will handle it fine.
    placeholders = ",".join(["%s"] * len(names))
    with conn.cursor() as cursor:
        # Use REPLACE to remove spaces from the nutrient name in the DB,
        # then lower‑case it for comparison.  Note that MySQL's
        # ``LOWER`` function respects UTF‑8 locales when the collation
        # is set appropriately (utf8mb4).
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
            WHERE LOWER(REPLACE(n.name, ' ', '')) IN ({placeholders})
            ORDER BY p.created_at DESC
        """
        cursor.execute(sql, names)
        rows = cursor.fetchall()
    # Deduplicate by product_id while preserving order
    seen: Set[str] = set()
    deduped: List[Dict[str, Any]] = []
    for row in rows:
        pid = row.get("product_id")
        if pid not in seen:
            seen.add(pid)
            deduped.append(row)
    return deduped


app = FastAPI()


@app.get("/symptoms/{symptom_id}/products")
async def get_products_for_symptom(symptom_id: int) -> List[Dict[str, Any]]:
    """Return all nutrients and associated products for the given symptom ID.

    Each returned object contains the nutrient's ID, name, a
    description/benefit, and a list of products.  Products are
    deduplicated by ``product_id``.

    Parameters
    ----------
    symptom_id : int
        The ID of the symptom to query.

    Returns
    -------
    list of dict
        A list of nutrient objects.  If no nutrients exist for the
        symptom, an empty list is returned.
    """
    try:
        conn = get_db_connection()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    try:
        nutrient_rows = get_nutrients_by_symptom_ids(conn, [symptom_id])
        if not nutrient_rows:
            # Return 404 when the symptom ID is unknown.  The front end
            # can interpret this as "no data" and display an
            # appropriate message.
            raise HTTPException(status_code=404, detail="No nutrients found for the given symptom")
        results: List[Dict[str, Any]] = []
        for nutrient in nutrient_rows:
            n_id: str = nutrient.get("nutrient_id")
            n_name: str = nutrient.get("name") or ""
            n_desc: str = nutrient.get("description") or ""
            # Fetch all products associated with this nutrient by name.
            # We supply both the original name and its space‑stripped
            # variant to maximise matches.
            search_names = [n_name, normalise_name(n_name)]
            products = get_products_by_nutrient_names(conn, search_names)
            results.append(
                {
                    "nutrient_id": n_id,
                    "nutrient_name": n_name,
                    "description": n_desc,
                    "benefit": n_desc,
                    "products": products,
                }
            )
        return results
    finally:
        try:
            conn.close()
        except Exception:
            pass