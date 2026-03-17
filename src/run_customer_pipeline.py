import sys
import uuid
from datetime import datetime

from src.project_paths import SQL_DIR
from src.sql_runner import run_sql_file
from src.validators import get_row_count, validate_row_match, get_row_counts
from src.config_loader import load_pipeline_config
from src.logger import get_logger
from src.audit_logger import (
    insert_column_profile_rows,
    insert_pipeline_run_start,
    insert_table_row_count,
    update_pipeline_run_end,
)
from src.preload_profiler import profile_csv_file
from src.csv_loader import load_csv_to_table
from src.stg_loader import load_raw_to_staging

logger = get_logger()


def _print_batch_progress(
    completed_pipelines: int,
    total_pipelines: int,
    pipeline_name: str,
    mode_label: str,
    batch_start_time: datetime,
    pipeline_start_time: datetime | None = None,
) -> None:
    bar_width = 24
    ratio = completed_pipelines / total_pipelines if total_pipelines else 0
    filled_width = int(ratio * bar_width)
    bar = "#" * filled_width + "-" * (bar_width - filled_width)
    percent = int(ratio * 100)
    batch_elapsed_seconds = max(int((datetime.now() - batch_start_time).total_seconds()), 0)
    batch_elapsed_label = _format_duration(batch_elapsed_seconds)
    batch_eta_label = "--:--"
    current_elapsed_label = "--:--"

    if completed_pipelines > 0:
        average_seconds_per_pipeline = batch_elapsed_seconds / completed_pipelines
        remaining_pipelines = max(total_pipelines - completed_pipelines, 0)
        eta_seconds = int(average_seconds_per_pipeline * remaining_pipelines)
        batch_eta_label = _format_duration(eta_seconds)

    if pipeline_start_time is not None:
        current_elapsed_seconds = max(
            int((datetime.now() - pipeline_start_time).total_seconds()), 0
        )
        current_elapsed_label = _format_duration(current_elapsed_seconds)

    print(
        f"[{bar}] {percent:>3}% ({completed_pipelines}/{total_pipelines}) "
        f"{mode_label} | {pipeline_name} | batch elapsed {batch_elapsed_label} | "
        f"batch eta {batch_eta_label} | current {current_elapsed_label}",
        flush=True,
    )


def _format_duration(total_seconds: int) -> str:
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    if hours > 0:
        return f"{hours:02}:{minutes:02}:{seconds:02}"

    return f"{minutes:02}:{seconds:02}"


def run_pipeline(pipeline_name: str, profile_only: bool = False) -> None:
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
            profile_result = profile_csv_file(
                pipeline["preload_profile"],
                run_id=run_id,
                enforce_malformed_threshold=not profile_only,
            )
            logger.info(
                f"[run_id={run_id}] Pre-load profile complete: "
                f"rows={profile_result['row_count']}, "
                f"malformed_rows={profile_result['malformed_row_count']}"
            )
            if profile_result["malformed_threshold_exceeded"]:
                logger.warning(
                    f"[run_id={run_id}] Pre-load profile exceeded malformed row threshold "
                    f"for {pipeline_name}: malformed_rows="
                    f"{profile_result['malformed_row_count']}, allowed="
                    f"{profile_result['max_malformed_rows']}"
                )
            insert_table_row_count(
                run_id=run_id,
                pipeline_name=pipeline_name,
                table_name=source_table,
                source_file=profile_result["source_file"],
                source_folder_path=profile_result["source_folder_path"],
                count_stage="PRELOAD_CSV",
                row_count=profile_result["row_count"],
                malformed_row_count=profile_result["malformed_row_count"],
                captured_at=datetime.now(),
            )
            insert_column_profile_rows(
                run_id=run_id,
                pipeline_name=pipeline_name,
                table_name=source_table,
                source_file=profile_result["source_file"],
                source_folder_path=profile_result["source_folder_path"],
                count_stage="PRELOAD_CSV",
                column_length_profile=profile_result["column_length_profile"],
                captured_at=datetime.now(),
            )
            logger.info(
                f"[run_id={run_id}] Saved pre-load CSV counts for {source_table}: "
                f"proper_rows={profile_result['row_count']}, "
                f"malformed_rows={profile_result['malformed_row_count']}"
            )
            if profile_only:
                profile_status = (
                    "PROFILED_WARN"
                    if profile_result["malformed_threshold_exceeded"]
                    else "PROFILED"
                )
                update_pipeline_run_end(
                    run_id=run_id,
                    end_time=datetime.now(),
                    status=profile_status,
                    source_row_count=None,
                    target_row_count=None,
                    error_message=(
                        "Malformed row threshold exceeded during profile-only run."
                        if profile_result["malformed_threshold_exceeded"]
                        else None
                    ),
                )
                logger.info(
                    f"[run_id={run_id}] Profile-only mode complete for pipeline: "
                    f"{pipeline_name}"
                )
                return
            logger.info(f"[run_id={run_id}] Loading inbound CSV into {source_table}")
            load_csv_to_table(
                table_name=source_table,
                profile_config=pipeline["preload_profile"],
                run_id=run_id,
            )

        if staging_table and not staging_sql_file:
            logger.info(f"[run_id={run_id}] Loading staging table for {pipeline_name}")
            load_raw_to_staging(
                source_table=source_table,
                staging_table=staging_table,
                run_id=run_id,
            )

            logger.info(f"[run_id={run_id}] Validating {source_table} -> {staging_table} row counts")
            if not validate_row_match(source_table, staging_table, run_id=run_id):
                source_count, target_count = get_row_counts(source_table, staging_table, run_id=run_id)
                raise ValueError(f"Validation failed for {pipeline_name}")

            source_count, target_count = get_row_counts(source_table, staging_table, run_id=run_id)

            update_pipeline_run_end(
                run_id=run_id,
                end_time=datetime.now(),
                status="SUCCESS",
                source_row_count=source_count,
                target_row_count=target_count,
                error_message=None,
            )
            logger.info(
                f"[run_id={run_id}] Raw-to-staging load completed successfully for pipeline: "
                f"{pipeline_name}"
            )
            return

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


def run_all_pipelines(profile_only: bool = False) -> None:
    config = load_pipeline_config()
    pipeline_names = list(config.keys())
    total_pipelines = len(pipeline_names)
    failed_pipelines: list[str] = []
    mode_label = "profile-only" if profile_only else "full-load"
    batch_start_time = datetime.now()

    for index, pipeline_name in enumerate(pipeline_names, start=1):
        pipeline_start_time = datetime.now()
        _print_batch_progress(
            index - 1,
            total_pipelines,
            pipeline_name,
            mode_label,
            batch_start_time,
            pipeline_start_time,
        )
        logger.info(
            f"Batch progress: {index} of {total_pipelines} pipelines "
            f"({mode_label}) - {pipeline_name}"
        )
        try:
            run_pipeline(pipeline_name, profile_only=profile_only)
            _print_batch_progress(
                index,
                total_pipelines,
                pipeline_name,
                mode_label,
                batch_start_time,
                pipeline_start_time,
            )
        except Exception:
            failed_pipelines.append(pipeline_name)
            _print_batch_progress(
                index,
                total_pipelines,
                pipeline_name,
                mode_label,
                batch_start_time,
                pipeline_start_time,
            )
            logger.exception(f"Batch pipeline failed: {pipeline_name}")
            if not profile_only:
                raise

    if failed_pipelines:
        raise RuntimeError(
            "Batch completed with failures for pipelines: "
            + ", ".join(failed_pipelines)
        )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise ValueError(
            "Please provide a pipeline name. Example: python -m src.run_customer_pipeline "
            "<PipelineName> [--profile-only] or python -m src.run_customer_pipeline "
            "--all [--profile-only]"
        )

    pipeline_name = sys.argv[1]
    profile_only = "--profile-only" in sys.argv[2:]
    try:
        if pipeline_name == "--all":
            run_all_pipelines(profile_only=profile_only)
        else:
            run_pipeline(pipeline_name, profile_only=profile_only)
    except Exception as e:
        raise SystemExit(str(e))
