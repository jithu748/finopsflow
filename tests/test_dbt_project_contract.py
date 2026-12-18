"""Dependency-free regression checks for the Day 6 dbt project contract."""

from pathlib import Path
import re

from src.focus_etl.normalization_utils import FOCUS_1_0_COLUMNS


ROOT = Path(__file__).resolve().parents[1]
DBT = ROOT / "dbt_finops"


def test_external_source_paths_are_repository_root_relative():
    sources = (DBT / "models" / "sources.yml").read_text(encoding="utf-8")
    assert "var('focus_parquet', 'data/processed/focus_normalized.parquet')" in sources
    assert "var('telemetry_parquet', 'data/raw/daily_active_users_mock.parquet')" in sources
    assert "../data/" not in sources
    for readme in (ROOT / "README.md", DBT / "README.md"):
        content = readme.read_text(encoding="utf-8")
        assert "data/processed/focus_normalized.parquet" in content
        assert "data/raw/daily_active_users_mock.parquet" in content
        assert "../data/" not in content


def test_schema_test_arguments_remain_compatible_with_dbt_1_8():
    schema = (DBT / "models" / "schema.yml").read_text(encoding="utf-8")
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "dbt-duckdb>=1.8.0" in requirements
    assert "arguments:" not in schema
    assert "combination_of_columns: [usage_date, business_unit, billing_currency]" in schema


def test_unit_economics_model_and_expected_rows_have_all_fourteen_columns():
    model = (DBT / "models" / "marts" / "daily_unit_economics.sql").read_text(encoding="utf-8")
    expected_columns = {
        "usage_date", "business_unit", "billing_currency", "positive_usage_cost",
        "credit_cost", "adjustment_cost", "source_record_count",
        "excluded_credit_adjustment_count", "total_active_users", "premium_active_users",
        "api_calls", "match_status", "cost_per_active_user", "cost_per_premium_user",
    }
    projection = model.split("from joined", 1)[0]
    assert all(re.search(rf"\b{column}\b", projection) for column in expected_columns)
    assert len(expected_columns) == 14

    unit_tests = (DBT / "models" / "unit_tests.yml").read_text(encoding="utf-8")
    mart_fixture = unit_tests.split("- name: mart_unit_costs_all_fourteen_columns", 1)[1]
    mart_fixture = mart_fixture.split("- name: data_quality_primary_outcomes", 1)[0]
    expected_rows = mart_fixture.split("    expect:", 1)[1]
    dictionaries = re.findall(r"- \{([^}]+)\}", expected_rows)
    assert len(dictionaries) == 4
    for dictionary in dictionaries:
        columns = {part.split(":", 1)[0].strip() for part in dictionary.split(", ")}
        assert columns == expected_columns


def test_usage_numerator_and_non_usage_category_amounts_are_separate():
    costs = (DBT / "models" / "intermediate" / "int_daily_cost_by_business_unit.sql").read_text(encoding="utf-8")
    assert "where charge_category = 'Usage' and effective_cost >= 0" in costs
    for category in ("Purchase", "Tax", "Credit", "Adjustment"):
        assert f"charge_category = '{category}'" in costs
    assert "charge_category_class = 'Other'" in costs
    quality = (DBT / "models" / "marts" / "daily_cost_data_quality.sql").read_text(encoding="utf-8")
    assert "sum(amount) as effective_cost_amount" in quality


def test_quality_model_and_fixture_cover_exclusive_reconciling_outcomes():
    quality = (DBT / "models" / "marts" / "daily_cost_data_quality.sql").read_text(encoding="utf-8")
    for status in ("processed", "excluded", "unmatched_cost", "unmatched_telemetry"):
        assert f"'{status}'" in quality
    assert "count(*) as record_count" in quality
    for classification in (
        "invalid_charge_period_start", "invalid_billing_currency", "invalid_effective_cost",
        "invalid_attribution", "invalid_active_users", "invalid_api_calls",
        "invalid_usage_date", "duplicate_telemetry_grain",
    ):
        assert classification in (DBT / "models" / "staging" / "stg_focus_costs.sql").read_text(encoding="utf-8") \
            or classification in (DBT / "models" / "staging" / "stg_telemetry.sql").read_text(encoding="utf-8")
    fixtures = (DBT / "models" / "unit_tests.yml").read_text(encoding="utf-8")
    reconciliation = fixtures.split("- name: data_quality_primary_outcomes_reconcile_all_source_rows", 1)[1]
    assert "invalid_billing_currency" in reconciliation
    assert "invalid_effective_cost" in reconciliation
    assert "unmatched_cost" in reconciliation
    assert "unmatched_telemetry" in reconciliation


def test_tag_extraction_requires_object_with_nonempty_string_business_unit():
    focus = (DBT / "models" / "staging" / "stg_focus_costs.sql").read_text(encoding="utf-8")
    for classification in (
        "missing_tags", "malformed_tags", "non_object_tags", "missing_business_unit",
        "invalid_business_unit_type",
    ):
        assert classification in focus
    assert "json_type(tags_json, '$.BusinessUnit') <> 'VARCHAR'" in focus
    assert "nullif(trim(json_extract_string(tags_json, '$.BusinessUnit')), '')" in focus
    fixture = (DBT / "tests" / "fixtures" / "focus_tag_attribution_states_source.sql").read_text(encoding="utf-8")
    first_select = fixture.split("UNION ALL", 1)[0]
    fixture_columns = re.findall(r' AS "([^"]+)"', first_select)
    assert fixture_columns == list(FOCUS_1_0_COLUMNS)
    assert 'CAST(NULL AS VARCHAR) AS "Tags"' in fixture
    assert 'CAST(\'{"BusinessUnit":42}\' AS VARCHAR)' in fixture


def test_telemetry_rejects_integer_business_unit_as_null():
    telemetry = (DBT / "models" / "staging" / "stg_telemetry.sql").read_text(encoding="utf-8")
    assert "typeof(BusinessUnit) = 'VARCHAR'" in telemetry
    assert "nullif(trim(CAST(BusinessUnit AS VARCHAR)), '') end as business_unit" in telemetry

    fixture = (DBT / "tests" / "fixtures" / "telemetry_rejects_non_string_business_unit_source.sql").read_text(
        encoding="utf-8"
    )
    assert 'CAST(42 AS INTEGER) AS "BusinessUnit"' in fixture

    unit_tests = (DBT / "models" / "unit_tests.yml").read_text(encoding="utf-8")
    test_case = unit_tests.split("- name: telemetry_rejects_non_string_business_unit", 1)[1]
    test_case = test_case.split("- name:", 1)[0]
    assert "business_unit: null" in test_case
    assert "row_quality_status: invalid_business_unit" in test_case


def test_source_unit_fixtures_use_complete_explicit_sql_inputs():
    unit_tests = (DBT / "models" / "unit_tests.yml").read_text(encoding="utf-8")
    source_inputs = re.findall(
        r"input: source\('finops_inputs', '(focus_costs|daily_active_users)'\)\n"
        r"\s+format: sql\n\s+fixture: ([A-Za-z0-9_]+)",
        unit_tests,
    )
    assert len(source_inputs) == 7
    telemetry_columns = ["UsageDate", "BusinessUnit", "UserTier", "ActiveUsers", "ApiCalls"]
    for source_name, fixture_name in source_inputs:
        sql = (DBT / "tests" / "fixtures" / f"{fixture_name}.sql").read_text(encoding="utf-8")
        selects = re.split(r"(?m)^UNION ALL$", sql.strip())
        expected_columns = list(FOCUS_1_0_COLUMNS) if source_name == "focus_costs" else telemetry_columns
        for select in selects:
            aliases = re.findall(r' AS "([^"]+)"', select)
            assert aliases == expected_columns
