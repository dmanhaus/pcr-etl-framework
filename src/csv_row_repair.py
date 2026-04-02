import re


def repair_csv_row(
    row: list[str], expected_column_count: int, repair_strategy: str | None = None
) -> list[str] | None:
    repaired_row, _ = repair_csv_row_with_next(
        row=row,
        expected_column_count=expected_column_count,
        repair_strategy=repair_strategy,
        next_row=None,
    )
    return repaired_row


def repair_csv_row_with_next(
    row: list[str],
    expected_column_count: int,
    repair_strategy: str | None = None,
    next_row: list[str] | None = None,
) -> tuple[list[str] | None, bool]:
    if len(row) == expected_column_count:
        return row, False

    if repair_strategy == "pomessage_comment_merge":
        return _repair_pomessage_comment_row(row, expected_column_count), False
    if repair_strategy == "poitemven_item_desc_merge":
        return _repair_poitemven_item_desc_row(row, expected_column_count), False
    if repair_strategy == "poline_description_stitch":
        return _repair_poline_description_row(row, expected_column_count), False
    if repair_strategy == "poaocdtl_match_detail_merge":
        return _repair_poaocdtl_match_detail_row(row, expected_column_count), False
    if repair_strategy == "itemmast_description_split":
        return _repair_itemmast_description_row(row, expected_column_count), False
    if repair_strategy == "maaocdtl_detail_split":
        return _repair_maaocdtl_detail_row(row, expected_column_count), False
    if repair_strategy == "porecline_description_merge":
        return _repair_porecline_description_row(row, expected_column_count), False
    if repair_strategy == "poreturnln_description_merge":
        return _repair_poreturnln_description_row(row, expected_column_count), False
    if repair_strategy == "povagrmtln_quote_repair":
        return _repair_povagrmtln_quote_row(row, expected_column_count), False
    if repair_strategy == "pricing_not_cardinal_description_stitch":
        return _repair_pricing_not_cardinal_description_row(
            row, expected_column_count, next_row
        )
    if repair_strategy == "uom_counts_invoice_gap_drop":
        return _repair_uom_counts_invoice_gap_row(row, expected_column_count), False
    if repair_strategy == "mainvdtl_description_stitch":
        return _repair_mainvdtl_description_row(row, expected_column_count, next_row)
    if repair_strategy == "claims_free_text_merge":
        return _repair_claims_free_text_row(row, expected_column_count), False
    if repair_strategy == "distrib_line_description_stitch":
        lookahead_rows = [next_row] if next_row is not None else []
        return _repair_distrib_line_description_row(row, expected_column_count, lookahead_rows)

    return None, False


def iter_repaired_csv_rows(
    reader, expected_column_count: int, repair_strategy: str | None = None
):
    if repair_strategy == "distrib_line_description_stitch":
        yield from _iter_distrib_line_rows(reader, expected_column_count)
        return

    physical_row_number = 1
    pending_rows: list[tuple[list[str], int]] = []

    while True:
        if pending_rows:
            row, row_number = pending_rows.pop(0)
        else:
            try:
                row = next(reader)
            except StopIteration:
                break
            physical_row_number += 1
            row_number = physical_row_number

        if not any((value or "").strip() for value in row):
            continue

        try:
            next_row = next(reader)
        except StopIteration:
            next_row = None
            next_row_number = None
        else:
            physical_row_number += 1
            next_row_number = physical_row_number

        next_next_row = None
        next_next_row_number = None
        if (
            repair_strategy == "distrib_line_description_stitch"
            and next_row is not None
            and len(row) != expected_column_count
        ):
            lookahead_rows = [(next_row, next_row_number)]
            while len(lookahead_rows) < 4:
                if len(lookahead_rows[-1][0]) >= 200:
                    break
                try:
                    additional_row = next(reader)
                except StopIteration:
                    break
                physical_row_number += 1
                lookahead_rows.append((additional_row, physical_row_number))

            repaired_row, consumed_row_count = _repair_distrib_line_description_row(
                row,
                expected_column_count,
                [candidate_row for candidate_row, _ in lookahead_rows],
            )

            if consumed_row_count < len(lookahead_rows):
                pending_rows.extend(lookahead_rows[consumed_row_count:])

            was_repaired = repaired_row is not None and len(row) != expected_column_count
            yield row_number, repaired_row, was_repaired
            continue

        repaired_row, consumed_next_row = repair_csv_row_with_next(
            row=row,
            expected_column_count=expected_column_count,
            repair_strategy=repair_strategy,
            next_row=next_row,
        )

        if next_row is not None and not consumed_next_row:
            pending_rows.append((next_row, next_row_number))

        was_repaired = repaired_row is not None and len(row) != expected_column_count
        yield row_number, repaired_row, was_repaired


def _repair_pomessage_comment_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if len(row) != expected_column_count + 1:
        return None

    comment_merge_index = 19
    repaired_comment = ",".join([row[comment_merge_index], row[comment_merge_index + 1]])
    repaired_row = (
        row[:comment_merge_index]
        + [repaired_comment]
        + row[comment_merge_index + 2 :]
    )

    if len(repaired_row) != expected_column_count:
        return None

    return repaired_row


def _repair_poitemven_item_desc_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    # Some exports collapse VEN-ITEM-DESC + VBUY-UOM + VPRI-UOM + MANUF-CODE into one ",,," blob.
    if len(row) == expected_column_count - 3 and ",,," in row[4]:
        left_value, right_value = row[4].split(",,,", 1)
        repaired_row = row[:4] + [left_value, "", "", right_value] + row[5:]
        return repaired_row if len(repaired_row) == expected_column_count else None

    # Variant where the ",,," continuation lands in the next physical column.
    if len(row) == expected_column_count - 2 and len(row) > 5 and row[5].startswith(",,,"):
        merged_value = f"{row[4]}{row[5]}"
        if ",,," in merged_value:
            left_value, right_value = merged_value.split(",,,", 1)
            repaired_row = row[:4] + [left_value, "", "", right_value] + row[6:]
            return repaired_row if len(repaired_row) == expected_column_count else None

    if len(row) == expected_column_count - 1:
        comma_positions = [index for index, value in enumerate(row) if "," in value]
        if len(comma_positions) != 1 or comma_positions[0] not in (3, 4):
            return None

        split_index = comma_positions[0]
        left_value, right_value = row[split_index].split(",", 1)
        repaired_row = row[:split_index] + [left_value, right_value] + row[split_index + 1 :]
        return repaired_row if len(repaired_row) == expected_column_count else None

    if len(row) > expected_column_count:
        tail_column_count = 12
        if len(row) < 4 + 1 + tail_column_count:
            return None

        desc_parts = row[4 : len(row) - tail_column_count]
        repaired_row = row[:4] + [",".join(desc_parts)] + row[len(row) - tail_column_count :]
        return repaired_row if len(repaired_row) == expected_column_count else None

    return None


def _repair_poline_description_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    description_index = 8
    created_by_index = 140
    created_by_value = "COVENANT"

    if len(row) == expected_column_count - 1 and "," in row[description_index]:
        left_value, right_value = row[description_index].rsplit(",", 1)
        repaired_row = row[:description_index] + [left_value, right_value] + row[description_index + 1 :]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) > expected_column_count:
        surplus = len(row) - expected_column_count
        repaired_row = (
            row[:description_index]
            + [",".join(row[description_index : description_index + surplus + 1])]
            + row[description_index + surplus + 1 :]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row

    # Some late-file rows collapse the tail section; right-align around CREATED-BY.
    if len(row) < expected_column_count and created_by_value in row:
        created_by_position = row.index(created_by_value)
        prefix = row[:created_by_position]
        tail = row[created_by_position:]

        if len(tail) == 2 and tail[1].count(",") >= 60:
            tail = [tail[0]] + tail[1].split(",", 8)

        if len(tail) == 11 and tail[-1] == "":
            tail = tail[:-1]

        if len(tail) == 10 and len(prefix) <= created_by_index:
            repaired_row = (
                prefix
                + ([""] * (created_by_index - len(prefix)))
                + tail
            )
            if len(repaired_row) == expected_column_count:
                return repaired_row

    # If the record simply drops trailing blank columns, pad them.
    if len(row) < expected_column_count and row and row[-1] == "":
        repaired_row = row + ([""] * (expected_column_count - len(row)))
        if len(repaired_row) == expected_column_count:
            return repaired_row

    return None


def _repair_poaocdtl_match_detail_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if len(row) != expected_column_count - 1:
        return None

    merged_field_index = 29
    if row[merged_field_index].count(",") != 1:
        return None

    left_value, right_value = row[merged_field_index].rsplit(",", 1)
    repaired_row = row[:merged_field_index] + [left_value, right_value] + row[merged_field_index + 1 :]
    return repaired_row if len(repaired_row) == expected_column_count else None


def _repair_itemmast_description_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    merged_field_index = 2
    merged_value = row[merged_field_index]

    if len(row) == expected_column_count - 1 and merged_value.count(",") == 1:
        left_value, right_value = merged_value.split(",", 1)
        repaired_row = row[:merged_field_index] + [left_value, right_value] + row[merged_field_index + 1 :]
        return repaired_row if len(repaired_row) == expected_column_count else None

    if len(row) == expected_column_count - 2 and merged_value.count(",") == 2:
        first_value, second_value, third_value = merged_value.split(",", 2)
        repaired_row = (
            row[:merged_field_index]
            + [first_value, second_value, third_value]
            + row[merged_field_index + 1 :]
        )
        return repaired_row if len(repaired_row) == expected_column_count else None

    return None


def _repair_maaocdtl_detail_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if len(row) != expected_column_count - 3:
        return None

    detail_index = 11
    tail_index = 59

    if row[detail_index].count(",") != 2 or row[tail_index].count(",") != 1:
        return None

    first_value, second_value, third_value = row[detail_index].split(",", 2)
    fourth_value, fifth_value = row[tail_index].split(",", 1)

    repaired_row = (
        row[:detail_index]
        + [first_value, second_value, third_value]
        + row[detail_index + 1 : tail_index]
        + [fourth_value, fifth_value]
        + row[tail_index + 1 :]
    )

    return repaired_row if len(repaired_row) == expected_column_count else None


def _repair_porecline_description_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if len(row) == expected_column_count - 1:
        if "," in row[10]:
            left_value, right_value = row[10].rsplit(",", 1)
            repaired_row = row[:10] + [left_value, right_value] + row[11:]
            if len(repaired_row) == expected_column_count:
                return repaired_row

        if "," in row[12]:
            left_value, right_value = row[12].rsplit(",", 1)
            repaired_row = row[:12] + [left_value, right_value] + row[13:]
            if len(repaired_row) == expected_column_count:
                return repaired_row

    if len(row) == expected_column_count + 1:
        repaired_row = row[:10] + [",".join(row[10:12])] + row[12:]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) == expected_column_count + 2:
        repaired_row = row[:10] + [",".join(row[10:13])] + row[13:]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) == expected_column_count + 3:
        repaired_row = row[:10] + [",".join(row[10:14])] + row[14:]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) == expected_column_count - 2 and "," in row[10] and "," in row[11]:
        description_value, item_type = row[10].rsplit(",", 1)
        ven_item, location = row[11].rsplit(",", 1)
        repaired_row = row[:10] + [description_value, item_type, ven_item, location] + row[12:]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) == expected_column_count - 6 and "," in row[9] and row[41].count(",") == 5:
        item_value, description_part = row[9].split(",", 1)
        tail_values = row[41].split(",")
        if len(tail_values) != 6:
            return None

        if "," in row[12]:
            ven_item, location = row[12].rsplit(",", 1)
            description_value = f"{description_part},{row[10]}"
            repaired_row = (
                row[:9]
                + [item_value, description_value, row[11], ven_item, location]
                + row[13:41]
                + tail_values
                + row[42:]
            )
            if len(repaired_row) == expected_column_count:
                return repaired_row

        repaired_row = (
            row[:9]
            + [item_value, description_part, row[10], row[11]]
            + row[12:41]
            + tail_values
            + row[42:]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) == expected_column_count - 7 and "," in row[9] and "," in row[11] and row[40].count(",") == 5:
        item_value, description_value = row[9].split(",", 1)
        ven_item, location = row[11].rsplit(",", 1)
        tail_values = row[40].split(",")
        if len(tail_values) != 6:
            return None

        repaired_row = (
            row[:9]
            + [item_value, description_value, row[10], ven_item, location]
            + row[12:40]
            + tail_values
            + row[41:]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row

    return None


def _repair_poreturnln_description_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    description_index = 13

    if len(row) == expected_column_count - 1 and "," in row[description_index]:
        left_value, right_value = row[description_index].rsplit(",", 1)
        repaired_row = row[:description_index] + [left_value, right_value] + row[description_index + 1 :]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) > expected_column_count:
        surplus = len(row) - expected_column_count
        repaired_row = (
            row[:description_index]
            + [",".join(row[description_index : description_index + surplus + 1])]
            + row[description_index + surplus + 1 :]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row

    return None


def _repair_povagrmtln_quote_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if len(row) == expected_column_count - 3:
        merged_ven_item = row[7]
        if ",,," in merged_ven_item:
            ven_item, description = merged_ven_item.split(",,,", 1)
            repaired_row = row[:7] + [ven_item.rstrip('"'), "", "", description.strip('"')] + row[8:]
            if len(repaired_row) == expected_column_count:
                return repaired_row

        merged_value = row[10]
        if merged_value.count(",") >= 3:
            description, description2, base_cost, cost_option = merged_value.rsplit(",", 3)
            repaired_row = (
                row[:10]
                + [description.rstrip('"'), description2, base_cost, cost_option.strip('"')]
                + row[11:]
            )
            if len(repaired_row) == expected_column_count:
                return repaired_row

    if len(row) == expected_column_count - 1:
        merged_value = row[10]
        if "," in merged_value:
            description, description2 = merged_value.rsplit(",", 1)
            repaired_row = row[:10] + [description.rstrip('"'), description2.strip('"')] + row[11:]
            if len(repaired_row) == expected_column_count:
                return repaired_row

    if len(row) == expected_column_count + 1:
        repaired_row = row[:10] + [",".join(row[10:12])] + row[12:]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    if len(row) == expected_column_count + 3:
        repaired_row = row[:10] + [",".join(row[10:14])] + row[14:]
        if len(repaired_row) == expected_column_count:
            return repaired_row

    return None


def _repair_pricing_not_cardinal_description_row(
    row: list[str], expected_column_count: int, next_row: list[str] | None = None
) -> tuple[list[str] | None, bool]:
    if next_row is None:
        return None, False

    description_index = 10

    if len(row) == description_index + 1 and len(next_row) == expected_column_count - description_index:
        repaired_row = (
            row[:description_index]
            + [f"{row[description_index]},{next_row[0]}"]
            + next_row[1:]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row, True

    return None, False


def _repair_uom_counts_invoice_gap_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if len(row) != expected_column_count + 1:
        return None

    if len(row) <= 3 or row[2] != "":
        return None

    invoice_date = row[3].strip()
    if len(invoice_date) != 10 or invoice_date[4] != "-" or invoice_date[7] != "-":
        return None

    repaired_row = row[:2] + row[3:]
    return repaired_row if len(repaired_row) == expected_column_count else None


def _repair_claims_free_text_row(
    row: list[str], expected_column_count: int
) -> list[str] | None:
    if expected_column_count != 19 or len(row) <= expected_column_count:
        return None

    note_added_index = None
    for index in range(len(row) - 1, -1, -1):
        if _is_claims_datetime(row[index]):
            note_added_index = index
            break

    if note_added_index is None:
        return None

    reimbursement_index = note_added_index - 5
    if reimbursement_index < 12:
        return None

    middle_segment = row[4:reimbursement_index]
    if len(middle_segment) < 8:
        return None

    description_parts = middle_segment[:-7]
    if not description_parts:
        return None

    repaired_row = (
        row[:4]
        + [",".join(description_parts)]
        + middle_segment[-7:]
        + row[reimbursement_index : note_added_index + 1]
        + [",".join(row[note_added_index + 1 :])]
    )

    return repaired_row if len(repaired_row) == expected_column_count else None


def _is_claims_datetime(value: str) -> bool:
    normalized = (value or "").strip()
    if not normalized:
        return False

    return bool(
        re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}(?: \d{1,2}:\d{2}(?::\d{2})?)?", normalized)
    )


def _repair_mainvdtl_description_row(
    row: list[str], expected_column_count: int, next_row: list[str] | None = None
) -> tuple[list[str] | None, bool]:
    if len(row) == expected_column_count - 3 and row[12].count(",") >= 3:
        item_desc, matched_qty, match_unit_cost, vpri_uom = row[12].rsplit(",", 3)
        repaired_row = (
            row[:12] + [item_desc, matched_qty, match_unit_cost, vpri_uom] + row[13:]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count - 3 and "," in row[10] and ",," in row[26]:
        item_value, ven_item = row[10].split(",", 1)
        match_detail_key, location = row[26].split(",,", 1)
        repaired_row = (
            row[:10]
            + [item_value, ven_item]
            + row[11:26]
            + [match_detail_key, "", location]
            + row[27:]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count - 6 and "," in row[10] and row[11].count(",") >= 3 and ",," in row[23]:
        item_value, ven_item = row[10].split(",", 1)
        item_desc, matched_qty, match_unit_cost, vpri_uom = row[11].rsplit(",", 3)
        match_detail_key, location = row[23].split(",,", 1)
        repaired_row = (
            row[:10]
            + [item_value, ven_item, item_desc, matched_qty, match_unit_cost, vpri_uom]
            + row[12:23]
            + [match_detail_key, "", location]
            + row[24:]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count - 1 and "," in row[11]:
        ven_item, item_desc = row[11].split(",", 1)
        repaired_row = row[:11] + [ven_item, item_desc] + row[12:]
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count - 2 and row[13].startswith(",") and row[13].count(",") == 3:
        _, matched_qty, match_unit_cost, vpri_uom = row[13].split(",", 3)
        repaired_row = row[:13] + [matched_qty, match_unit_cost, vpri_uom] + row[14:]
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count + 1:
        repaired_row = row[:12] + [",".join(row[12:14])] + row[14:]
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count + 2:
        repaired_row = row[:12] + [",".join(row[12:15])] + row[15:]
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == expected_column_count + 3:
        repaired_row = row[:12] + [",".join(row[12:16])] + row[16:]
        if len(repaired_row) == expected_column_count:
            return repaired_row, False

    if len(row) == 13 and next_row is not None and len(next_row) == 76:
        repaired_row = row[:12] + [f"{row[12]},{next_row[0]}"] + next_row[1:]
        if len(repaired_row) == expected_column_count:
            return repaired_row, True

    return None, False


def _repair_distrib_line_description_row(
    row: list[str],
    expected_column_count: int,
    lookahead_rows: list[list[str]] | None = None,
) -> tuple[list[str] | None, int]:
    description_index = 28
    if not row:
        return None, 0

    description_fragments = row[description_index:] if len(row) > description_index else [row[-1]]

    if len(row) > expected_column_count:
        surplus = len(row) - expected_column_count
        repaired_row = (
            row[:description_index]
            + [",".join(row[description_index : description_index + surplus + 1])]
            + row[description_index + surplus + 1 :]
        )
        if len(repaired_row) == expected_column_count:
            return repaired_row, 0

    if lookahead_rows and len(row) <= description_index + 5:
        description_parts = list(description_fragments)
        for index, candidate_row in enumerate(lookahead_rows, start=1):
            if len(candidate_row) >= 200:
                overflow = len(row[:description_index]) + 1 + len(candidate_row) - expected_column_count
                if overflow > 0:
                    repaired_row = (
                        row[:description_index]
                        + [",".join([*description_parts, *candidate_row[:overflow]])]
                        + candidate_row[overflow:]
                    )
                    if len(repaired_row) == expected_column_count:
                        return repaired_row, index
            else:
                description_parts.extend(candidate_row)

    return None, 0


def _iter_distrib_line_rows(reader, expected_column_count: int):
    physical_row_number = 1
    pending_rows: list[tuple[list[str], int]] = []

    def _next_row():
        nonlocal physical_row_number
        if pending_rows:
            return pending_rows.pop(0)
        try:
            row = next(reader)
        except StopIteration:
            return None, None
        physical_row_number += 1
        return row, physical_row_number

    while True:
        row, row_number = _next_row()
        if row is None:
            break

        if not any((value or "").strip() for value in row):
            continue

        if len(row) == expected_column_count:
            yield row_number, row, False
            continue

        repaired_row, _ = _repair_distrib_line_description_row(row, expected_column_count, [])
        if repaired_row is not None:
            was_repaired = len(row) != expected_column_count
            yield row_number, repaired_row, was_repaired
            continue

        description_index = 28
        description_parts = row[description_index:] if len(row) > description_index else [row[-1]]
        lookahead_rows: list[tuple[list[str], int]] = []
        repaired_row = None

        while len(lookahead_rows) < 4:
            next_row, next_row_number = _next_row()
            if next_row is None:
                break

            if not any((value or "").strip() for value in next_row):
                continue

            lookahead_rows.append((next_row, next_row_number))

            if len(next_row) >= 200:
                overflow = 29 + len(next_row) - expected_column_count
                if overflow > 0:
                    candidate = (
                        row[:description_index]
                        + [",".join([*description_parts, *next_row[:overflow]])]
                        + next_row[overflow:]
                    )
                    if len(candidate) == expected_column_count:
                        repaired_row = candidate
                        break
            else:
                description_parts.extend(next_row)

        if repaired_row is not None:
            yield row_number, repaired_row, True
            continue

        pending_rows = lookahead_rows + pending_rows
        yield row_number, None, False
