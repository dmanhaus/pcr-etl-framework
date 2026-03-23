import argparse
import sys
import datetime as dt
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from src.logger import get_logger

logger = get_logger()
DEFAULT_DELIMITER = "|"
DEFAULT_ENCODING = "utf-8-sig"
PIPE_WARNING_SAMPLE_LIMIT = 5


class _TolerantFieldParser:
    def __init__(self, *args, **kwargs):
        from dbfread.field_parser import FieldParser

        self._delegate = FieldParser(*args, **kwargs)
        self.field_type_supported = self._delegate.field_type_supported

    def parse(self, field, data):
        if field.type == "N":
            return self.parseN(field, data)
        if field.type == "F":
            return self.parseF(field, data)
        if field.type == "D":
            return self.parseD(field, data)
        return self._delegate.parse(field, data)

    def parseN(self, field, data):
        cleaned = _clean_numeric_bytes(data)
        if not cleaned:
            return None

        try:
            return int(cleaned)
        except ValueError:
            normalized = _normalize_legacy_numeric_bytes(cleaned)
            if not normalized:
                return None
            try:
                return float(normalized)
            except ValueError as exc:
                raise ValueError(f"invalid numeric value {data!r}") from exc

    def parseF(self, field, data):
        cleaned = _clean_numeric_bytes(data)
        if not cleaned:
            return None
        normalized = _normalize_legacy_numeric_bytes(cleaned)
        if not normalized:
            return None
        try:
            return float(normalized)
        except ValueError as exc:
            raise ValueError(f"invalid float value {data!r}") from exc

    def parseD(self, field, data):
        cleaned = data.replace(b"\x00", b"").strip()
        if not cleaned or cleaned.strip(b" 0") == b"":
            return None

        cleaned = cleaned[:8]
        try:
            return dt.date(int(cleaned[:4]), int(cleaned[4:6]), int(cleaned[6:8]))
        except ValueError:
            if cleaned.strip(b" 0") == b"":
                return None
            raise ValueError(f"invalid date {data!r}")


def convert_dbf_to_csv(
    source_file: str | Path,
    output_file: str | Path | None = None,
    dbf_encoding: str | None = None,
    csv_encoding: str = DEFAULT_ENCODING,
    delimiter: str = DEFAULT_DELIMITER,
    lineterminator: str = "\n",
) -> dict[str, str | int]:
    try:
        from dbfread import DBF
    except ModuleNotFoundError as e:
        raise ModuleNotFoundError(
            "DBF dependency missing: install 'dbfread' in the active Python "
            "environment before running DBF conversion commands."
        ) from e

    source_path = Path(source_file)
    if not source_path.exists():
        raise FileNotFoundError(f"DBF conversion failed: source file not found: {source_path}")

    output_path = Path(output_file) if output_file else source_path.with_suffix(".csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if len(delimiter) != 1:
        raise ValueError("DBF conversion failed: delimiter must be a single character.")

    logger.info(f"Converting DBF file {source_path} to CSV {output_path}")
    dbf_table = DBF(
        str(source_path),
        load=False,
        encoding=dbf_encoding,
        char_decode_errors="ignore",
        parserclass=_TolerantFieldParser,
    )
    columns = [field.name for field in dbf_table.fields]
    _validate_dbf_columns(columns, source_path)

    row_count = 0
    delimiter_warning_count = 0
    delimiter_warning_examples: list[str] = []

    with open(output_path, "w", newline="", encoding=csv_encoding) as csv_file:
        # Delimiter behavior is controlled here. Rows are written as flat text
        # joined by the configured delimiter with no quoting or text qualifier.
        _write_flat_row(
            handle=csv_file,
            values=columns,
            delimiter=delimiter,
            lineterminator=lineterminator,
        )

        for row_number, record in enumerate(dbf_table, start=1):
            row_values = [_serialize_dbf_value(record.get(column)) for column in columns]
            warning_count, warning_examples = _collect_delimiter_warnings(
                values=row_values,
                delimiter=delimiter,
                row_number=row_number,
                columns=columns,
                sample_limit=max(
                    PIPE_WARNING_SAMPLE_LIMIT - len(delimiter_warning_examples),
                    0,
                ),
            )
            delimiter_warning_count += warning_count
            delimiter_warning_examples.extend(warning_examples)
            _write_flat_row(
                handle=csv_file,
                values=row_values,
                delimiter=delimiter,
                lineterminator=lineterminator,
            )
            row_count += 1

    if delimiter_warning_count:
        logger.warning(
            "Flat-file export warning: found %s field value(s) containing delimiter '%s'. "
            "Sample examples: %s",
            delimiter_warning_count,
            delimiter,
            delimiter_warning_examples,
        )

    logger.info(f"Wrote {row_count} rows from {source_path} to {output_path}")
    return {
        "source_file": str(source_path),
        "output_file": str(output_path),
        "row_count": row_count,
        "column_count": len(columns),
        "delimiter": delimiter,
        "csv_encoding": csv_encoding,
        "delimiter_warning_count": delimiter_warning_count,
    }


def _validate_dbf_columns(columns: list[str], source_path: Path) -> None:
    if not columns:
        raise ValueError(f"DBF conversion failed: source file has no columns: {source_path}")

    blank_columns = [column for column in columns if not str(column).strip()]
    if blank_columns:
        raise ValueError(
            f"DBF conversion failed: source file contains blank column names: {source_path}"
        )

    duplicate_columns = sorted({column for column in columns if columns.count(column) > 1})
    if duplicate_columns:
        raise ValueError(
            f"DBF conversion failed: duplicate column names found in {source_path}: "
            f"{duplicate_columns}"
        )


def _serialize_dbf_value(value: object) -> str:
    if value is None:
        return ""

    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, Decimal):
        return format(value, "f")

    return str(value)


def _write_flat_row(
    handle,
    values: list[str],
    delimiter: str,
    lineterminator: str,
) -> None:
    handle.write(delimiter.join(values))
    handle.write(lineterminator)


def _collect_delimiter_warnings(
    values: list[str],
    delimiter: str,
    row_number: int,
    columns: list[str],
    sample_limit: int,
) -> tuple[int, list[str]]:
    warning_count = 0
    examples: list[str] = []

    for column_name, value in zip(columns, values):
        if delimiter not in value:
            continue

        warning_count += 1
        if len(examples) < sample_limit:
            examples.append(
                f"row={row_number}, column={column_name}, value={value[:120]!r}"
            )

    return warning_count, examples


def _clean_numeric_bytes(data: bytes) -> bytes:
    return data.replace(b"\x00", b"").strip().strip(b"*")


def _normalize_legacy_numeric_bytes(data: bytes) -> bytes:
    normalized = data.replace(b",", b".").replace(b" ", b"")
    if not normalized:
        return normalized

    if normalized.count(b"-") > 1 or normalized.count(b"+") > 1:
        return normalized

    if b"-" in normalized[1:]:
        normalized = b"-" + normalized.replace(b"-", b"")
    elif b"+" in normalized[1:]:
        normalized = normalized.replace(b"+", b"")

    return normalized


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a DBF file to a flat CSV file for framework ingestion."
    )
    parser.add_argument("source_file", help="Path to the source .dbf file.")
    parser.add_argument(
        "--output-file",
        help="Optional target CSV path. Default is the same file name with .csv extension.",
    )
    parser.add_argument(
        "--dbf-encoding",
        help="Optional DBF character encoding override, for example cp1252.",
    )
    parser.add_argument(
        "--csv-encoding",
        default=DEFAULT_ENCODING,
        help=f"Output CSV encoding. Default is {DEFAULT_ENCODING}.",
    )
    parser.add_argument(
        "--delimiter",
        default=DEFAULT_DELIMITER,
        help=f"Output delimiter. Default is '{DEFAULT_DELIMITER}'.",
    )
    parser.add_argument(
        "--crlf",
        action="store_true",
        help="Write Windows CRLF row endings instead of LF.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    result = convert_dbf_to_csv(
        source_file=args.source_file,
        output_file=args.output_file,
        dbf_encoding=args.dbf_encoding,
        csv_encoding=args.csv_encoding,
        delimiter=args.delimiter,
        lineterminator="\r\n" if args.crlf else "\n",
    )
    sys.stdout.write(
        "Converted {row_count} rows and {column_count} columns from {source_file} to "
        "{output_file} using delimiter '{delimiter}'.\n".format(**result)
    )
