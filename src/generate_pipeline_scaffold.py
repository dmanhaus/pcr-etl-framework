import argparse
import csv
import json
import re
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate starter pipeline scaffold artifacts from a sample CSV file."
    )
    parser.add_argument("pipeline_name", help="Pipeline and entity name, for example Vendor or Invoice")
    parser.add_argument("source_file", help="Path to the sample inbound CSV file")
    parser.add_argument("--delimiter", default=",", help="CSV delimiter. Default is ','")
    parser.add_argument(
        "--has-header",
        action="store_true",
        default=True,
        help="Treat the first CSV row as a header row. Default is true.",
    )
    args = parser.parse_args()

    source_file = Path(args.source_file)
    columns = read_columns(source_file, args.delimiter, args.has_header)

    pipeline_name = normalize_entity_name(args.pipeline_name)
    config_block = build_config_block(pipeline_name, source_file, columns, args.delimiter, args.has_header)
    stg_sql = build_staging_sql(pipeline_name, columns)
    zen_sql = build_zen_sql(pipeline_name, columns)
    onboarding_markdown = build_onboarding_markdown(pipeline_name, source_file, columns, args.delimiter, args.has_header)

    print("=== PIPELINE CONFIG BLOCK ===")
    print(json.dumps(config_block, indent=2))
    print()
    print("=== STAGING SQL ===")
    print(stg_sql)
    print()
    print("=== ZEN SQL ===")
    print(zen_sql)
    print()
    print("=== ONBOARDING MARKDOWN ===")
    print(onboarding_markdown)


def read_columns(source_file: Path, delimiter: str, has_header: bool) -> list[str]:
    if not source_file.exists():
        raise FileNotFoundError(f"Sample CSV file not found: {source_file}")

    if not has_header:
        raise ValueError("This scaffold generator currently requires --has-header input.")

    with open(source_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter=delimiter)
        try:
            first_row = next(reader)
        except StopIteration as e:
            raise ValueError(f"Sample CSV file is empty: {source_file}") from e

    columns = [column.strip() for column in first_row if column.strip()]
    if not columns:
        raise ValueError(f"Sample CSV file has no usable header columns: {source_file}")

    return columns


def normalize_entity_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", " ", name).title().replace(" ", "")
    if not cleaned:
        raise ValueError("Pipeline name must contain at least one letter or number.")
    return cleaned


def build_config_block(
    pipeline_name: str,
    source_file: Path,
    columns: list[str],
    delimiter: str,
    has_header: bool,
) -> dict:
    return {
        pipeline_name: {
            "source_table": f"raw.{pipeline_name}",
            "staging_table": f"stg.{pipeline_name}",
            "target_table": f"zen.{pipeline_name}",
            "staging_sql_file": f"__set_staging_sql_file_for_{pipeline_name.lower()}.sql",
            "target_sql_file": f"__set_target_sql_file_for_{pipeline_name.lower()}.sql",
            "preload_profile": {
                "source_file": str(source_file),
                "column_mappings": {column: column for column in columns},
                "max_malformed_rows": 0,
                "has_header": has_header,
                "delimiter": delimiter,
            },
        }
    }


def build_staging_sql(pipeline_name: str, columns: list[str]) -> str:
    column_definitions = ",\n".join(f"    [{column}] NVARCHAR(4000) NULL" for column in columns)
    insert_columns = ", ".join(f"[{column}]" for column in columns)
    select_columns = ",\n".join(f"    [{column}]" for column in columns)

    return (
        f"IF OBJECT_ID('stg.{pipeline_name}', 'U') IS NOT NULL\n"
        f"    DROP TABLE stg.{pipeline_name};\n\n"
        f"CREATE TABLE stg.{pipeline_name} (\n"
        f"{column_definitions}\n"
        f");\n\n"
        f"INSERT INTO stg.{pipeline_name} ({insert_columns})\n"
        f"SELECT\n"
        f"{select_columns}\n"
        f"FROM raw.{pipeline_name};"
    )


def build_zen_sql(pipeline_name: str, columns: list[str]) -> str:
    column_definitions = ",\n".join(f"    [{column}] NVARCHAR(4000) NULL" for column in columns)
    insert_columns = ", ".join(f"[{column}]" for column in columns)
    select_columns = ",\n".join(f"    [{column}]" for column in columns)

    return (
        f"IF OBJECT_ID('zen.{pipeline_name}', 'U') IS NOT NULL\n"
        f"    DROP TABLE zen.{pipeline_name};\n\n"
        f"CREATE TABLE zen.{pipeline_name} (\n"
        f"{column_definitions},\n"
        f"    [AutoId] INT IDENTITY(1,1) NOT NULL PRIMARY KEY\n"
        f");\n\n"
        f"INSERT INTO zen.{pipeline_name} ({insert_columns})\n"
        f"SELECT\n"
        f"{select_columns}\n"
        f"FROM stg.{pipeline_name};"
    )


def build_onboarding_markdown(
    pipeline_name: str,
    source_file: Path,
    columns: list[str],
    delimiter: str,
    has_header: bool,
) -> str:
    mappings_json = json.dumps({column: column for column in columns}, indent=2)

    return (
        f"## Example: {pipeline_name}\n\n"
        f"### Source Overview\n"
        f"- Source file name: `{source_file.name}`\n"
        f"- Business purpose: \n"
        f"- Grain of the file: \n"
        f"- Inbound path: `{source_file}`\n"
        f"- Delimiter: `{delimiter}`\n"
        f"- Has header: `{str(has_header).lower()}`\n\n"
        f"### File Dependency\n"
        f"- Upstream dependency: \n"
        f"- Downstream dependency: \n"
        f"- Can onboard independently: \n\n"
        f"### Target Layers\n"
        f"- Raw table: `raw.{pipeline_name}`\n"
        f"- Staging table: `stg.{pipeline_name}`\n"
        f"- Zen table: `zen.{pipeline_name}`\n\n"
        f"### Load Strategy\n"
        f"- Full replace or append: \n"
        f"- Expected frequency: \n"
        f"- Historical or current-state: \n"
        f"- Natural business key: \n\n"
        f"### Profiling Rules\n"
        f"- Column mappings:\n\n"
        f"```json\n{mappings_json}\n```\n\n"
        f"### Data Quality Expectations\n"
        f"- Likely data type issues: \n"
        f"- Likely malformed row risks: \n"
        f"- Likely join keys: \n\n"
        f"### Notes\n"
        f"- Notes / unknowns: \n"
        f"- Onboarding status: draft\n\n"
        f"### Business Risk\n"
        f"- What breaks if wrong: \n"
        f"- Validation priority: \n"
    )


if __name__ == "__main__":
    main()
