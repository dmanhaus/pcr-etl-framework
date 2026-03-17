import os
from dotenv import load_dotenv


def get_connection_settings() -> dict[str, str | None]:
    load_dotenv(dotenv_path=".env", override=True)
    return {
        "server": os.getenv("SQL_SERVER"),
        "database": os.getenv("SQL_DATABASE"),
        "username": os.getenv("SQL_USERNAME"),
        "password": os.getenv("SQL_PASSWORD"),
    }


def get_connection(autocommit: bool = False):
    try:
        import pyodbc
    except ModuleNotFoundError as e:
        raise ModuleNotFoundError(
            "Database dependency missing: install 'pyodbc' in the active Python "
            "environment before running pipeline commands that write to or audit in SQL Server."
        ) from e

    settings = get_connection_settings()
    server = settings["server"]
    database = settings["database"]
    username = settings["username"]
    password = settings["password"]

    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={username};"
        f"PWD={password};"
        "Encrypt=no;"
        "TrustServerCertificate=yes;"
    )

    return pyodbc.connect(conn_str, autocommit=autocommit)
