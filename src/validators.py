from src.db_connection import get_connection
from src.logger import get_logger

logger = get_logger()


def get_row_count(table_name: str) -> int:
    """
    Return row count for a given table.
    """
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        result = cursor.fetchone()
        return result[0]
    finally:
        conn.close()


def validate_row_match(source_table: str, target_table: str) -> bool:
    """
    Compare row counts between source and target tables.
    """
    source_count = get_row_count(source_table)
    target_count = get_row_count(target_table)

    logger.info(f"Source ({source_table}): {source_count}")
    logger.info(f"Target ({target_table}): {target_count}")

    return source_count == target_count
