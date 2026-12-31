from datetime import date

import pytest
import pyarrow.parquet as pq

from src.ingestion_focus.mock_telemetry_generator import (
    BUSINESS_UNITS,
    PREMIUM_TIER,
    USER_TIERS,
    generate_telemetry_records,
    main as telemetry_cli_main,
    validate_telemetry_records,
    write_telemetry_parquet,
)


def test_generation_is_deterministic_and_at_documented_grain():
    first = generate_telemetry_records(start_date="2026-12-01", days=3, seed=11)
    second = generate_telemetry_records(start_date="2026-12-01", days=3, seed=11)
    assert first == second
    assert len(first) == 3 * len(BUSINESS_UNITS) * len(USER_TIERS)
    assert {r["UsageDate"] for r in first} == {
        date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)
    }
    assert all(r["ActiveUsers"] >= 0 and r["ApiCalls"] >= 0 for r in first)


@pytest.mark.parametrize("kwargs", [
    {"days": 0}, {"days": -1}, {"days": True}, {"days": 1.5},
    {"seed": True}, {"seed": 1.5}, {"start_date": "not-a-date"},
])
def test_invalid_generation_inputs_are_rejected(kwargs):
    with pytest.raises(ValueError):
        generate_telemetry_records(**kwargs)


def test_premium_rows_are_explicit_and_cohorts_are_unique():
    rows = generate_telemetry_records(days=1, seed=2)
    for unit in BUSINESS_UNITS:
        unit_rows = [r for r in rows if r["BusinessUnit"] == unit]
        assert {r["UserTier"] for r in unit_rows} == set(USER_TIERS)
        assert sum(r["ActiveUsers"] for r in unit_rows if r["UserTier"] == PREMIUM_TIER) > 0
    validate_telemetry_records(rows)


def test_validation_rejects_negative_counts_and_duplicate_grain():
    row = {"UsageDate": date(2026, 12, 1), "BusinessUnit": "CoreApp",
           "UserTier": "Premium", "ActiveUsers": -1, "ApiCalls": 0}
    with pytest.raises(ValueError, match="ActiveUsers"):
        validate_telemetry_records([row])
    row["ActiveUsers"] = 1
    with pytest.raises(ValueError, match="duplicate"):
        validate_telemetry_records([row, row.copy()])


def test_parquet_writer_uses_contract_schema_in_temporary_directory(tmp_path):
    records = generate_telemetry_records(days=1, seed=5)
    output = write_telemetry_parquet(records, tmp_path / "telemetry.parquet")
    table = pq.read_table(output)
    assert table.column_names == ["UsageDate", "BusinessUnit", "UserTier", "ActiveUsers", "ApiCalls"]
    assert table.num_rows == len(records)


def test_cli_writes_deterministic_telemetry_parquet(tmp_path, capsys):
    out_path = tmp_path / "dau_cli.parquet"
    exit_code = telemetry_cli_main(
        ["--start-date", "2026-12-01", "--days", "2", "--seed", "77", "--output", str(out_path)]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "synthetic telemetry rows" in captured.out
    assert "seed=77" in captured.out

    table = pq.read_table(out_path)
    expected_rows = 2 * len(BUSINESS_UNITS) * len(USER_TIERS)
    assert table.num_rows == expected_rows
    assert table.to_pylist() == generate_telemetry_records(
        start_date="2026-12-01", days=2, seed=77
    )
