import sys
import uuid
from datetime import datetime, timezone

from src.project_paths import SQL_DIR
from src.sql_runner import run_sql_file
from src.validators import validate_row_match
from src.config_loader import load_pipeline_config
from src.logger import get_logger
from src.audit_logger import insert_pipeline_run_start, update_pipeline_run_end

logger = get_logger()

_REQUIRED_PIPELINE_KEYS = (
    "source_table",
    "staging_table",
    "target_table",
    "staging_sql_file",
    "target_sql_file",
)


def run_pipeline(pipeline_name: str) -> None:
    run_id = str(uuid.uuid4())[:8]
    start_time = datetime.now(timezone.utc)

    source_count = None
    target_count = None

    try:
        config = load_pipeline_config()

        if pipeline_name not in config:
            raise ValueError(f"Pipeline '{pipeline_name}' not found in config.")

        pipeline = config[pipeline_name]

        missing = [k for k in _REQUIRED_PIPELINE_KEYS if k not in pipeline]
        if missing:
            raise ValueError(f"Pipeline '{pipeline_name}' config is missing keys: {missing}")

        stg_file = SQL_DIR / pipeline["staging_sql_file"]
        dbo_file = SQL_DIR / pipeline["target_sql_file"]

        source_table = pipeline["source_table"]
        staging_table = pipeline["staging_table"]
        target_table = pipeline["target_table"]

        insert_pipeline_run_start(
            run_id=run_id,
            pipeline_name=pipeline_name,
            start_time=start_time,
            source_table=source_table,
            target_table=target_table,
        )

        logger.info(f"[run_id={run_id}] Starting pipeline: {pipeline_name}")

        logger.info(f"[run_id={run_id}] Loading staging table for {pipeline_name}")
        run_sql_file(stg_file, run_id=run_id)

        logger.info(f"[run_id={run_id}] Validating {source_table} -> {staging_table} row counts")
        match, source_count, target_count = validate_row_match(source_table, staging_table, run_id=run_id)
        if not match:
            raise ValueError(
                f"Validation failed for {pipeline_name}: "
                f"source={source_count}, staging={target_count}"
            )

        logger.info(f"[run_id={run_id}] Loading target table for {pipeline_name}")
        run_sql_file(dbo_file, run_id=run_id)

        update_pipeline_run_end(
            run_id=run_id,
            end_time=datetime.now(timezone.utc),
            status="SUCCESS",
            source_row_count=source_count,
            target_row_count=target_count,
            error_message=None,
        )

        logger.info(f"[run_id={run_id}] Pipeline completed successfully: {pipeline_name}")

    except Exception as e:
        update_pipeline_run_end(
            run_id=run_id,
            end_time=datetime.now(timezone.utc),
            status="FAILED",
            source_row_count=source_count,
            target_row_count=target_count,
            error_message=str(e),
        )
        logger.exception(f"[run_id={run_id}] Pipeline failed: {pipeline_name}")
        raise


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise ValueError("Please provide a pipeline name. Example: python -m src.run_customer_pipeline Customer")

    pipeline_name = sys.argv[1]
    run_pipeline(pipeline_name)
