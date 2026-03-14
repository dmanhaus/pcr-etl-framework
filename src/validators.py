from src.db_connection import get_connection


def get_row_count(table_name: str) -> int:
    """
    Return row count for a given table.
    Example: raw.CustomerRaw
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

    print(f"Source ({source_table}): {source_count}")
    print(f"Target ({target_table}): {target_count}")

    return source_count == target_count