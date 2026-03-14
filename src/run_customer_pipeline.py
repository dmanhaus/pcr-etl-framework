import sys

from src.project_paths import SQL_DIR
from src.sql_runner import run_sql_file
from src.validators import validate_row_match
from src.config_loader import load_pipeline_config
from src.logger import get_logger

logger = get_logger()


def run_pipeline(pipeline_name: str) -> None:
    try:
        config = load_pipeline_config()

        if pipeline_name not in config:
            raise ValueError(f"Pipeline '{pipeline_name}' not found in config.")

        pipeline = config[pipeline_name]

        stg_file = SQL_DIR / pipeline["staging_sql_file"]
        dbo_file = SQL_DIR / pipeline["target_sql_file"]

        source_table = pipeline["source_table"]
        staging_table = pipeline["staging_table"]

        logger.info(f"Starting pipeline: {pipeline_name}")

        logger.info(f"Loading staging table for {pipeline_name}")
        run_sql_file(stg_file)

        logger.info(f"Validating {source_table} -> {staging_table} row counts")
        if not validate_row_match(source_table, staging_table):
            raise ValueError(f"Validation failed for {pipeline_name}")

        logger.info(f"Loading target table for {pipeline_name}")
        run_sql_file(dbo_file)

        logger.info(f"Pipeline completed successfully: {pipeline_name}")

    except Exception as e:
        logger.exception(f"Pipeline failed: {pipeline_name}")
        raise


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise ValueError("Please provide a pipeline name. Example: python -m src.run_customer_pipeline Customer")

    pipeline_name = sys.argv[1]
    run_pipeline(pipeline_name)
