import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dbf_to_csv import _parse_args, convert_dbf_to_csv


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
    print(
        "Converted {row_count} rows and {column_count} columns from {source_file} to "
        "{output_file} using delimiter '{delimiter}'.".format(**result),
        flush=True,
    )
