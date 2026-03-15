import sys
import uuid
from datetime import datetime

from src.project_paths import SQL_DIR
from src.sql_runner import run_sql_file
from src.validators import get_row_count, validate_row_match, get_row_counts
from src.config_loader import load_pipeline_config
from src.logger import get_logger
from src.audit_logger import insert_pipeline_run_start, update_pipeline_run_end
from src.preload_profiler import profile_csv_file
from src.csv_loader import load_csv_to_table

logger = get_logger()


def run_pipeline(pipeline_name: str) -> None:
    run_id = str(uuid.uuid4())[:8]
    start_time = datetime.now()

    source_count = None
    target_count = None

    try:
        config = load_pipeline_config()

        if pipeline_name not in config:
            raise ValueError(f"Pipeline '{pipeline_name}' not found in config.")

        pipeline = config[pipeline_name]
        source_table = pipeline["source_table"]
        staging_table = pipeline.get("staging_table")
        target_table = pipeline.get("target_table")
        staging_sql_file = pipeline.get("staging_sql_file")
        target_sql_name = pipeline.get("target_sql_file")

        insert_pipeline_run_start(
            run_id=run_id,
            pipeline_name=pipeline_name,
            start_time=start_time,
            source_table=source_table,
            target_table=target_table,
        )

        logger.info(f"[run_id={run_id}] Starting pipeline: {pipeline_name}")

        # Run inbound CSV pre-load checks before any staging SQL executes
        if "preload_profile" in pipeline:
            logger.info(f"[run_id={run_id}] Running pre-load profile for {pipeline_name}")
            profile_result = profile_csv_file(pipeline["preload_profile"], run_id=run_id)
            logger.info(
                f"[run_id={run_id}] Pre-load profile complete: "
                f"rows={profile_result['row_count']}, "
                f"malformed_rows={profile_result['malformed_row_count']}"
            )
            logger.info(f"[run_id={run_id}] Loading inbound CSV into {source_table}")
            load_csv_to_table(
                table_name=source_table,
                profile_config=pipeline["preload_profile"],
                run_id=run_id,
            )

        if not staging_sql_file:
            source_count = get_row_count(source_table)
            update_pipeline_run_end(
                run_id=run_id,
                end_time=datetime.now(),
                status="SUCCESS",
                source_row_count=source_count,
                target_row_count=None,
                error_message=None,
            )
            logger.info(
                f"[run_id={run_id}] Raw load completed successfully for pipeline: {pipeline_name}"
            )
            return

        stg_file = SQL_DIR / staging_sql_file
        target_sql_file = SQL_DIR / target_sql_name if target_sql_name else None

        logger.info(f"[run_id={run_id}] Loading staging table for {pipeline_name}")
        run_sql_file(stg_file, run_id=run_id)

        logger.info(f"[run_id={run_id}] Validating {source_table} -> {staging_table} row counts")
        if not validate_row_match(source_table, staging_table, run_id=run_id):
            source_count, target_count = get_row_counts(source_table, staging_table, run_id=run_id)
            raise ValueError(f"Validation failed for {pipeline_name}")

        source_count, target_count = get_row_counts(source_table, staging_table, run_id=run_id)

        if target_sql_file is not None:
            logger.info(f"[run_id={run_id}] Loading target table for {pipeline_name}")
            run_sql_file(target_sql_file, run_id=run_id)

        update_pipeline_run_end(
            run_id=run_id,
            end_time=datetime.now(),
            status="SUCCESS",
            source_row_count=source_count,
            target_row_count=target_count,
            error_message=None,
        )

        logger.info(f"[run_id={run_id}] Pipeline completed successfully: {pipeline_name}")

    except Exception as e:
        update_pipeline_run_end(
            run_id=run_id,
            end_time=datetime.now(),
            status="FAILED",
            source_row_count=source_count,
            target_row_count=target_count,
            error_message=str(e),
        )
        logger.exception(f"[run_id={run_id}] Pipeline failed: {pipeline_name}")
        raise


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise ValueError(
            "Please provide a pipeline name. Example: python -m src.run_customer_pipeline <PipelineName>"
        )

    pipeline_name = sys.argv[1]
    try:
        run_pipeline(pipeline_name)
    except Exception as e:
        raise SystemExit(str(e))
