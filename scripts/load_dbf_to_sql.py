import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dbf_loader import _parse_args, load_dbf_to_table


if __name__ == "__main__":
    args = _parse_args()
    result = load_dbf_to_table(
        table_name=args.table_name,
        source_file=args.source_file,
        run_id=args.run_id,
        encoding=args.encoding,
        batch_size=args.batch_size,
        normalize_loaded_columns=not args.skip_normalize,
        allow_metadata_backfill=not args.skip_metadata_backfill,
    )
    print(
        f"Loaded {result['inserted_row_count']} rows from {result['source_file']} into {args.table_name}",
        flush=True,
    )
