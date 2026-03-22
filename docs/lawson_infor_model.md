# Lawson/INFOR Model

This document defines the current ERP-specific model boundary in this repository.

## Purpose

The current pipeline family should be treated as the `Lawson/INFOR` source model.

That means:

- the orchestration framework is reusable
- the current pipeline definitions are not ERP-agnostic
- the current `raw`, `stg`, and `zen` entity set reflects Lawson/INFOR export structure and naming

## Current Scope

The active Lawson/INFOR model includes table families such as:

- `Apcompany`
- `Apvenmast`
- `Apvenloc`
- `Apvenaddr`
- `Apvenclass`
- `Apinvoice`
- `Apdistrib`
- `Appayment`
- `Maaocdtl`
- `Mainvdtl`
- `Povendor`
- `Poitemven`
- `Povagrmthd`
- `Povagrmtln`
- `Itemmast`
- `Itemloc`
- `Purchorder`
- `Poreceive`
- `Porecline`
- `Poaocdtl`
- `Poreturnhd`
- `Poreturnln`
- `Pomessage`
- `Cbcheck`
- `Cbtrans`

## What Is Reusable

The following parts of the repo are intended to remain ERP-neutral:

- pipeline orchestration in `src/run_customer_pipeline.py`
- audit and run logging in `src/audit_logger.py`
- raw CSV loading and profiling in `src/csv_loader.py` and `src/preload_profiler.py`
- file-driven SQL execution in `src/sql_runner.py`

## What Is Lawson/INFOR-Specific Today

The following assets currently describe the Lawson/INFOR model:

- `config/pipeline_config.json`
- `config/zen_dupout_keys.json`
- Lawson/INFOR-oriented `sql` transformation scripts and analysis helpers
- file paths and sample inputs tied to `UofM_Sparrow` Lawson/INFOR exports

## Recommended Next Step

When onboarding another ERP:

- keep the framework and audit behavior the same
- create a separate ERP-specific pipeline config and SQL mapping set
- avoid forcing the new ERP into the Lawson/INFOR entity names unless the source is truly equivalent

If cross-ERP reporting becomes a goal later, add a canonical business model above ERP-specific `zen` outputs rather than treating the Lawson/INFOR model as universal.
