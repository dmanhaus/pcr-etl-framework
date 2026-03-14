from pathlib import Path
from typing import Optional

from src.db_connection import get_connection
from src.logger import get_logger

logger = get_logger()


def run_sql_file(file_path: str | Path, autocommit: bool = True) -> None:
    """
    Execute a .sql file against the configured SQL Server database.

    Parameters
    ----------
    file_path : str | Path
        Path to the SQL file.
    autocommit : bool
        If True, commit after execution.

    Notes
    -----
    - This version assumes the SQL file is a single executable batch.
    - Do not include 'GO' statements in files executed through pyodbc.
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"SQL file not found: {file_path}")

    sql_text = file_path.read_text(encoding="utf-8").strip()

    if not sql_text:
        raise ValueError(f"SQL file is empty: {file_path}")

    logger.info(f"Running SQL file: {file_path}")

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql_text)

        if autocommit:
            conn.commit()

        logger.info(f"Successfully executed SQL file: {file_path}")

    except Exception as e:
        conn.rollback()
        logger.exception(f"Failed executing SQL file: {file_path}")
        raise RuntimeError(f"Error executing SQL file {file_path}: {e}") from e

    finally:
        conn.close()


def run_sql_text(sql_text: str, autocommit: bool = True) -> None:
    """
    Execute a raw SQL string against the configured SQL Server database.
    """
    if not sql_text or not sql_text.strip():
        raise ValueError("SQL text is empty.")

    logger.info("Running SQL text block")

    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql_text)

        if autocommit:
            conn.commit()

        logger.info("Successfully executed SQL text block")

    except Exception as e:
        conn.rollback()
        logger.exception("Failed executing SQL text block")
        raise RuntimeError(f"Error executing SQL text: {e}") from e

    finally:
        conn.close()