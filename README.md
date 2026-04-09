# PCR ETL Framework

Local-first Python + SQL Server ETL framework with layered `raw`, `stg`, `zen`, and `audit` schemas.

## Active ERP Model

The current production-shaped pipeline set in this repo represents the `INFOR` ERP model.

- Client example: `UofM_Sparrow`
- Active runtime config: `config/pipeline_config.json`
- Current table family: `Apcompany`, `Apinvoice`, `Apvenmast`, `Povendor`, `Purchorder`, `Itemmast`, and related INFOR entities

This means the orchestration code is generic, but the current pipeline definitions, source files, and zen table family are intentionally modeled around INFOR exports.

## Modeling Direction

- Treat `INFOR` as one ERP-specific source model.
- Add future ERPs beside it instead of forcing them into the Lawson/INFOR table set.
- Keep client-specific deployment concerns separate from ERP-model concerns where possible.

See [docs/lawson_infor_model.md](/c:/PCR/repos/pcr-etl-framework/docs/lawson_infor_model.md) for the current model boundary and design intent.

## Operating Doctrine

- Datatype recommendation is a `CITL` workflow: machine recommends, human approves.
- Business context outranks physical datatype appearance.
- `RecommendedSqlType` is advisory; `DefinedSqlType` is authoritative.

See [docs/data_typing_doctrine.md](/c:/PCR/repos/pcr-etl-framework/docs/data_typing_doctrine.md) for the standing datatype doctrine.
