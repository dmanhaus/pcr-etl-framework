from src.project_paths import SQL_DIR
from src.sql_runner import run_sql_file
from src.validators import validate_row_match


def run_customer_pipeline() -> None:
    stg_file = SQL_DIR / "02_load_stg_customer.sql"
    dbo_file = SQL_DIR / "03_load_dbo_customer.sql"

    print("Loading staging table...")
    run_sql_file(stg_file)

    print("Validating raw -> stg row counts...")
    if not validate_row_match("raw.CustomerRaw", "stg.Customer"):
        raise ValueError("Validation failed: raw.CustomerRaw and stg.Customer row counts do not match.")

    print("Loading final dbo table...")
    run_sql_file(dbo_file)

    print("Customer pipeline completed successfully.")


if __name__ == "__main__":
    run_customer_pipeline()