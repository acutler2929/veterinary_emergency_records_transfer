import csv
import json
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.core.management import call_command, CommandError
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.vert_core.models import Medication, Pet

from .models import MedicationCatalog
from .views import resolve_selection


PRODUCT_COLUMNS = ("Application Number", "Active Ingredients", "Trade Name", "Ingredient")
WITHDRAWAL_COLUMNS = ("Application Number", "Date Withdrawn", "Ingredients", "Sponsor When Withdrawn")


def write_report(directory, filename, columns, rows):
    path = Path(directory, filename)
    with path.open("w", encoding="utf-8", newline="") as report:
        csv.writer(report).writerows([columns, *rows])
    return path


def product(application, name, ingredients="Test ingredient"):
    return (application, ingredients, name, ingredients)


class ImportTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def import_products(self, *rows, **kwargs):
        file = write_report(self.directory, "products.csv", PRODUCT_COLUMNS, rows)
        output = StringIO()
        call_command("import_green_book", file=file, stdout=output, **kwargs)
        return output.getvalue()

    def test_repeated_ingredient_rows_and_shared_trade_names_use_application_identity(self):
        rows = (
            ("101-001", "Test A, Test B", "Shared name", "Test A"),
            ("101-001", "Test A, Test B", "Shared name", "Test B"),
            product("101-002", "Shared name"),
        )
        self.assertIn("Added: 2", self.import_products(*rows))
        self.assertIn("Added: 0 | Updated: 0 | Unchanged: 2", self.import_products(*rows))
        entries = MedicationCatalog.objects.order_by("fda_application_number")
        self.assertEqual(list(entries.values_list("source_key", flat=True)), [
            "green-book:101-001", "green-book:101-002",
        ])
        self.assertEqual(entries[0].active_ingredient, "Test A, Test B")
        self.assertTrue(all(row.clinical_attention == "NOT_REVIEWED" for row in entries))

    def test_updates_metadata_without_resetting_review_or_retiring_missing_rows(self):
        self.import_products(product("101-001", "Old title"), product("101-002", "Absent later"))
        row = MedicationCatalog.objects.get(fda_application_number="101-001")
        reviewer = get_user_model().objects.create_user(username="test-reviewer")
        row.attention_changed_by = reviewer
        row.attention_changed_at = row.last_seen_at
        row.clinical_attention = "HIGH_ATTENTION"
        row.save()
        reviewed_at = row.attention_changed_at

        result = self.import_products(
            product("101-001", "New title", "New ingredient"), product("101-003", "New product"),
        )
        self.assertIn("Added: 1 | Updated: 1 | Unchanged: 0 | Unavailable: 0", result)
        row.refresh_from_db()
        self.assertEqual((row.name, row.active_ingredient), ("New title", "New ingredient"))
        self.assertEqual(row.clinical_attention, "HIGH_ATTENTION")
        self.assertEqual(row.attention_changed_by, reviewer)
        self.assertEqual(row.attention_changed_at, reviewed_at)
        self.assertTrue(MedicationCatalog.objects.get(fda_application_number="101-002").available_in_catalog)

    def test_rejects_empty_invalid_and_conflicting_reports_before_any_write(self):
        self.import_products(product("101-001", "Original"))
        invalid_sets = [
            (),
            (product("101-001", "Changed"), product("12345", "Invalid application")),
            (product("101-001", "Changed"), product("101-001", "Conflict")),
            (product("101-002", ""),),
        ]
        for rows in invalid_sets:
            with self.subTest(rows=rows), self.assertRaises(CommandError):
                self.import_products(*rows)
        wrong_headers = write_report(self.directory, "wrong.csv", ("Drug",), [("Wrong",)])
        with self.assertRaisesRegex(CommandError, "expected columns"):
            call_command("import_green_book", file=wrong_headers)
        invalid_xls = Path(self.directory, "wrong.xls")
        invalid_xls.write_text("<html>Unavailable</html>", encoding="utf-8")
        with self.assertRaisesRegex(CommandError, "Cannot read"):
            call_command("import_green_book", file=invalid_xls)
        self.assertEqual(list(MedicationCatalog.objects.values_list("name", flat=True)), ["Original"])

    def test_write_failure_rolls_back_insertions_and_updates(self):
        self.import_products(product("101-001", "Original"))
        update = MedicationCatalog.objects.bulk_update

        # Fail after the update runs so we can check that the changes roll back.
        def fail_after_update(rows, fields):
            update(rows, fields)
            raise IntegrityError("test write failure")

        with patch.object(MedicationCatalog.objects, "bulk_update", side_effect=fail_after_update):
            with self.assertRaises(IntegrityError):
                self.import_products(product("101-001", "Changed"), product("101-002", "New"))
        self.assertEqual(list(MedicationCatalog.objects.values_list("name", flat=True)), ["Original"])

    def test_verified_withdrawal_hides_but_keeps_catalog_history(self):
        self.import_products(product("101-001", "Withdrawn"), product("101-002", "Current"))
        row = MedicationCatalog.objects.get(fda_application_number="101-001")
        row.clinical_attention = "ADDITIONAL_REVIEW"
        row.save(update_fields=["clinical_attention"])
        withdrawals = write_report(self.directory, "withdrawals.csv", WITHDRAWAL_COLUMNS, [
            ("101-001", "01/15/2025", "Test ingredient", "Test sponsor"),
        ])
        with self.assertRaisesRegex(CommandError, "in both exports"):
            self.import_products(product("101-001", "Conflicting publication"), withdrawals=withdrawals)
        self.assertIn("Unavailable: 1", self.import_products(
            product("101-002", "Current"), withdrawals=withdrawals,
        ))
        row.refresh_from_db()
        self.assertFalse(row.available_in_catalog)
        self.assertEqual(row.fda_withdrawn_on, date(2025, 1, 15))
        self.assertEqual(row.clinical_attention, "ADDITIONAL_REVIEW")


class CatalogAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.search_url = reverse("medication_catalog_search")
        self.row = MedicationCatalog.objects.create(
            name="Example Prescription",
            source_key="green-book:101-001",
            fda_application_number="101-001",
            active_ingredient="Example Ingredient",
            clinical_attention="ROUTINE",
        )

    def login(self, **attributes):
        user = get_user_model().objects.create_user(username="catalog-test", **attributes)
        self.client.force_login(user)
        return user

    def test_search_requires_authentication_and_rejects_writes(self):
        self.assertEqual(self.client.get(self.search_url).status_code, 401)
        self.login()
        self.assertEqual(self.client.post(self.search_url, {"clinical_attention": "HIGH_ATTENTION"}).status_code, 405)
        self.row.refresh_from_db()
        self.assertEqual(self.row.clinical_attention, "ROUTINE")

    @patch("apps.medication_catalog.openfda.urlopen", side_effect=HTTPError("", 404, "", None, None))
    def test_search_by_name_and_ingredient_returns_public_fields_only(self, upstream):
        self.login()
        expected = {
            "name": self.row.name,
            "active_ingredient": self.row.active_ingredient,
            "clinical_attention": "NOT_REVIEWED",
            "fda_application_number": self.row.fda_application_number,
            "catalog_source": "green_book",
        }
        for term, exact in (("PRESCRIPTION", "0"), ("InGrEdIeNt", "0"), ("example prescription", "1")):
            with self.subTest(term=term):
                result, = self.client.get(self.search_url, {"q": term, "exact": exact}).json()["results"]
                selection = resolve_selection(result.pop("id"))
                self.assertEqual(result, expected)
                self.assertEqual(selection["catalog_reference"], self.row.source_key)
        self.assertEqual(self.client.get(self.search_url, {"q": "missing"}).json()["results"], [])
        self.assertEqual(self.client.get(self.search_url, {"q": "x" * 256}).status_code, 400)
        self.assertEqual(self.client.get(self.search_url, {"q": ["a", "b"]}).status_code, 400)
        self.assertEqual(upstream.call_count, 4)

    @patch("apps.medication_catalog.openfda.search", return_value=[])
    def test_search_excludes_withdrawals_and_caps_sorted_results(self, _upstream):
        self.login()
        MedicationCatalog.objects.bulk_create([
            MedicationCatalog(
                name=f"Test {index:02d}", source_key=f"green-book:102-{index:03d}",
                fda_application_number=f"102-{index:03d}", available_in_catalog=index != 0,
            )
            for index in reversed(range(30))
        ])
        response = self.client.get(self.search_url, {"q": "test"}).json()
        self.assertEqual([row["name"] for row in response["results"]], [
            f"Test {index:02d}" for index in range(1, 26)
        ])

    @patch("apps.medication_catalog.openfda.urlopen")
    def test_empty_dropdown_loads_signed_fda_suggestions_without_an_import(self, upstream):
        self.login()
        self.row.available_in_catalog = False
        self.row.save(update_fields=["available_in_catalog"])
        upstream.return_value = BytesIO(json.dumps({"results": [
            {"term": "Zeta ingredient", "count": 10},
            {"term": "MSK", "count": 6},
            {"term": "Alpha ingredient", "count": 3},
            {"term": "alpha ingredient", "count": 1},
        ]}).encode())

        for _ in range(2):
            response = self.client.get(self.search_url, {"q": ""})
            self.assertEqual(response.status_code, 200)
            results = response.json()["results"]
            self.assertEqual([row["name"] for row in results], ["Alpha ingredient", "Zeta ingredient"])
            for result in results:
                self.assertNotIn("count", result)
                self.assertEqual(result["clinical_attention"], "NOT_REVIEWED")
                selection = resolve_selection(result["id"])
                self.assertEqual(selection["active_ingredient"], result["name"])
                self.assertEqual(selection["catalog_source"], "openfda")

        upstream.assert_called_once()
        query = parse_qs(urlparse(upstream.call_args.args[0]).query)
        self.assertEqual(query["count"], ["drug.active_ingredients.name.exact"])
        self.assertEqual(self.client.get(self.search_url, {"q": "a"}).json()["results"], [])
        upstream.assert_called_once()

    def test_admin_preserves_existing_labels_until_a_review_policy_exists(self):
        user = self.login(is_staff=True)
        url = reverse("admin:medication_catalog_medicationcatalog_change", args=[self.row.pk])
        form = {"clinical_attention": "HIGH_ATTENTION", "name": "Invalid metadata edit"}
        self.assertEqual(self.client.post(url, form).status_code, 403)
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="medication_catalog", codename="change_medicationcatalog",
        ))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, form).status_code, 403)
        self.row.refresh_from_db()
        self.assertEqual(self.row.name, "Example Prescription")
        self.assertEqual(self.row.clinical_attention, "ROUTINE")
        self.assertIsNone(self.row.attention_changed_by)

    @patch("apps.medication_catalog.openfda.urlopen")
    def test_live_lookup_filters_related_drugs_caches_and_signs_selection(self, upstream):
        self.login()
        upstream.return_value = BytesIO(json.dumps({"results": [
            None,
            {"drug": None},
            {"drug": [
                None,
                {"brand_name": "Test brand", "active_ingredients": [None, {"name": "Fictionalin", "dose": {"numerator": "1"}}]},
                {"brand_name": "Unrelated", "active_ingredients": [{"name": "Other ingredient"}]},
            ]},
        ]}).encode())
        for query in ("fictional", "Fictional"):
            result, = self.client.get(self.search_url, {"q": query}).json()["results"]
            self.assertEqual(result["name"], "Test brand")
            self.assertEqual(result["clinical_attention"], "NOT_REVIEWED")
            self.assertEqual(result["active_ingredient"], "Fictionalin")
            selection = resolve_selection(result["id"])
            self.assertEqual(selection["catalog_source"], "openfda")
            self.assertEqual(selection["fda_application_number"], "")
            with self.assertRaises(ValueError):
                resolve_selection(result["id"] + "bad-signature")
        upstream.assert_called_once()

    @patch("apps.medication_catalog.openfda.urlopen", side_effect=TimeoutError)
    def test_live_failure_preserves_imported_results(self, _upstream):
        self.login()
        response = self.client.get(self.search_url, {"q": "missing"})
        self.assertEqual(response.status_code, 503)
        local_response = self.client.get(self.search_url, {"q": "example"})
        self.assertEqual(local_response.status_code, 200)
        self.assertIn("warning", local_response.json())
        self.assertEqual(local_response.json()["results"][0]["name"], self.row.name)
        default_response = self.client.get(self.search_url)
        self.assertEqual(default_response.status_code, 200)
        self.assertIn("warning", default_response.json())
        self.assertEqual(default_response.json()["results"][0]["name"], self.row.name)

    @patch("apps.medication_catalog.openfda.urlopen")
    def test_an_ingredient_can_match_when_the_report_masks_its_brand(self, upstream):
        self.login()
        upstream.return_value = BytesIO(json.dumps({"results": [{"drug": [
            {"brand_name": "MSK", "active_ingredients": [{"name": "Fictionalin"}, {"name": "Other"}]},
        ]}]}).encode())
        result, = self.client.get(self.search_url, {"q": "fictionalin", "exact": "1"}).json()["results"]
        self.assertEqual(result["name"], "Fictionalin")
        self.assertEqual(result["active_ingredient"], "Fictionalin")


class PrescriptionIsolationTests(TestCase):
    def test_import_leaves_existing_prescriptions_intact(self):
        patient = Pet.objects.create(name="Test patient", species="dog")
        prescription = Medication.objects.create(pet=patient, name="Old trade name", directions="Recorded by provider")
        with TemporaryDirectory() as directory:
            file = write_report(directory, "products.csv", PRODUCT_COLUMNS, [
                product("101-001", "New trade name"),
            ])
            call_command("import_green_book", file=file, stdout=StringIO())
        prescription.refresh_from_db()
        self.assertEqual(prescription.name, "Old trade name")
        self.assertEqual(prescription.pet_id, patient.pk)
