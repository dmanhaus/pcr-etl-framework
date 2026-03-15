import os
import pyodbc
from dotenv import load_dotenv

# Load .env once at import time rather than on every connection call.
load_dotenv(dotenv_path=".env", override=True)


def get_connection():
    server = os.getenv("SQL_SERVER")
    database = os.getenv("SQL_DATABASE")
    username = os.getenv("SQL_USERNAME")
    password = os.getenv("SQL_PASSWORD")
    # Allow overriding certificate trust via .env (default "yes" for dev/self-signed certs).
    trust_cert = os.getenv("SQL_TRUST_SERVER_CERTIFICATE", "yes")

    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={username};"
        f"PWD={password};"
        f"TrustServerCertificate={trust_cert};"
    )

    return pyodbc.connect(conn_str)
