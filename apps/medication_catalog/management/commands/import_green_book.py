import csv
import re
from datetime import datetime
from pathlib import Path

import xlrd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from xlrd.compdoc import CompDocError

from ...models import MedicationCatalog


APPLICATION_NUMBER = re.compile(r"[0-9]{3}-[0-9]{3}")


def report_rows(path):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as report:
            yield from csv.reader(report, strict=True)
    elif path.suffix.lower() == ".xls":
        workbook = xlrd.open_workbook(path, on_demand=True)
        try:
            if workbook.nsheets != 1:
                raise CommandError(f"{path.name}: expected one FDA report worksheet.")
            sheet = workbook.sheet_by_index(0)
            for row in range(sheet.nrows):
                yield sheet.row_values(row)
        finally:
            workbook.release_resources()
    else:
        raise CommandError(f"{path.name}: use the FDA .xls export or a UTF-8 .csv copy.")


def read_report(path, required_columns, parse_row):
    rows = report_rows(path)
    records = {}
    try:
        header = [str(cell).strip().casefold() for cell in next(rows, [])]
        if len(header) != len(set(header)) or not set(required_columns).issubset(header):
            expected = ", ".join(required_columns)
            raise CommandError(f"{path.name}: expected columns {expected}.")

        # Find columns by name in case they come in a different order.
        column_indices = [header.index(column) for column in required_columns]
        for line, row in enumerate(rows, start=2):
            if not any(str(cell).strip() for cell in row):
                continue
            if len(row) != len(header):
                raise CommandError(f"{path.name}, row {line}: wrong number of columns.")
            try:
                cells = [row[index] for index in column_indices]
                if not all(isinstance(cell, str) and cell.strip() for cell in cells):
                    raise ValueError("required report values must be nonempty text")
                application, *fields = (cell.strip() for cell in cells)
                if not APPLICATION_NUMBER.fullmatch(application):
                    raise ValueError("invalid FDA application number; expected XXX-XXX")
                data = parse_row(*fields)
                # The FDA report can list one application on several ingredient rows.
                if application in records and records[application] != data:
                    raise ValueError(f"conflicting rows for FDA application {application}")
            except ValueError as error:
                raise CommandError(f"{path.name}, row {line}: {error}.") from error
            records[application] = data
    except (OSError, UnicodeError, csv.Error, xlrd.XLRDError, CompDocError) as error:
        raise CommandError(f"Cannot read {path.name}: {error}") from error
    finally:
        rows.close()

    if not records:
        raise CommandError(f"{path.name}: no FDA application rows found.")
    return records


def product_data(name, ingredients):
    if len(name) > MedicationCatalog._meta.get_field("name").max_length:
        raise ValueError("trade name exceeds 255 characters")
    return name, ingredients


def withdrawal_date(value):
    return datetime.strptime(value, "%m/%d/%Y").date()


# Roll back the whole import if any database write fails.
@transaction.atomic
def synchronize(products, withdrawals):
    keys = {application: f"green-book:{application}" for application in products.keys() | withdrawals.keys()}
    existing = MedicationCatalog.objects.in_bulk(keys.values(), field_name="source_key")
    imported_at = timezone.now()
    added = []
    seen = []
    unavailable = []
    updated_count = 0
    unavailable_count = 0

    for application, (name, ingredients) in products.items():
        key = keys[application]
        medication = existing.get(key)
        if medication is None:
            added.append(MedicationCatalog(
                source_key=key,
                fda_application_number=application,
                name=name,
                active_ingredient=ingredients,
                last_seen_at=imported_at,
            ))
            continue
        if (medication.name, medication.active_ingredient) != (name, ingredients):
            updated_count += 1
        medication.name = name
        medication.active_ingredient = ingredients
        medication.last_seen_at = imported_at
        seen.append(medication)

    # An absent application is not evidence of withdrawal. Only Section 6 can retire it.
    for application, withdrawn_on in withdrawals.items():
        medication = existing.get(keys[application])
        if medication is None:
            continue
        if medication.available_in_catalog:
            unavailable_count += 1
        if medication.available_in_catalog or medication.fda_withdrawn_on != withdrawn_on:
            medication.available_in_catalog = False
            medication.fda_withdrawn_on = withdrawn_on
            unavailable.append(medication)

    MedicationCatalog.objects.bulk_create(added)
    # Update FDA details and leave any clinical review in place.
    MedicationCatalog.objects.bulk_update(seen, ("name", "active_ingredient", "last_seen_at"))
    MedicationCatalog.objects.bulk_update(unavailable, ("available_in_catalog", "fda_withdrawn_on"))
    return len(added), updated_count, len(seen) - updated_count, unavailable_count


class Command(BaseCommand):
    help = "Import the FDA Green Book Section 2 Active Ingredients export."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, required=True, help="FDA Section 2 .xls or UTF-8 CSV.")
        parser.add_argument(
            "--withdrawals",
            type=Path,
            help="Optional complete FDA Section 6 withdrawal export from the same publication.",
        )

    def handle(self, *args, **options):
        products = read_report(
            options["file"],
            ("application number", "trade name", "active ingredients"),
            product_data,
        )
        withdrawals = {}
        if options["withdrawals"]:
            withdrawals = read_report(
                options["withdrawals"],
                ("application number", "date withdrawn"),
                withdrawal_date,
            )
            overlap = products.keys() & withdrawals.keys()
            if overlap:
                application = min(overlap)
                raise CommandError(
                    f"Application {application} is in both exports. Use reports from the same publication."
                )

        added, updated, unchanged, unavailable = synchronize(products, withdrawals)
        self.stdout.write(
            f"Added: {added} | Updated: {updated} | Unchanged: {unchanged} | Unavailable: {unavailable}"
        )
