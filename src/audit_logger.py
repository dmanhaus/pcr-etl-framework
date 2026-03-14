from datetime import datetime

from src.db_connection import get_connection


def insert_pipeline_run_start(
    run_id: str,
    pipeline_name: str,
    start_time: datetime,
    source_table: str,
    target_table: str,
) -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO audit.PipelineRunLog
                (RunID, PipelineName, StartTime, Status, SourceTable, TargetTable)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            run_id,
            pipeline_name,
            start_time,
            "RUNNING",
            source_table,
            target_table,
        )
        conn.commit()
    finally:
        conn.close()


def update_pipeline_run_end(
    run_id: str,
    end_time: datetime,
    status: str,
    source_row_count: int | None = None,
    target_row_count: int | None = None,
    error_message: str | None = None,
) -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT StartTime
            FROM audit.PipelineRunLog
            WHERE RunID = ?
            """,
            run_id,
        )
        row = cursor.fetchone()

        duration_ms = None
        if row and row[0]:
            start_time = row[0]
            duration_ms = int((end_time - start_time).total_seconds() * 1000)

        cursor.execute(
            """
            UPDATE audit.PipelineRunLog
            SET
                EndTime = ?,
                Status = ?,
                SourceRowCount = ?,
                TargetRowCount = ?,
                ErrorMessage = ?,
                DurationMs = ?
            WHERE RunID = ?
            """,
            end_time,
            status,
            source_row_count,
            target_row_count,
            error_message,
            duration_ms,
            run_id,
        )
        conn.commit()
    finally:
        conn.close()