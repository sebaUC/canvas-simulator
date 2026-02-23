"""Validate filtered data integrity for the Canvas simulator.

Usage:
    python scripts/validate_data.py --data ./data

Checks:
1. grades.csv exists and has expected columns
2. Parquet files exist for students in grades.csv
3. All page views fall within 2023-S1 date range
4. No null IDs or created_at values
5. Parquet schema matches expectations
"""

import argparse
import sys
from pathlib import Path

import duckdb


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Canvas simulator data")
    parser.add_argument("--data", type=Path, default=Path("./data"), help="Data directory")
    args = parser.parse_args()

    data_dir: Path = args.data.resolve()
    errors: list[str] = []
    warnings: list[str] = []

    print(f"Validating data in {data_dir}\n")

    # 1. Check grades.csv
    grades_path = data_dir / "grades.csv"
    if not grades_path.exists():
        errors.append("grades.csv not found")
        print("FAIL: grades.csv not found")
        _report(errors, warnings)
        return

    conn = duckdb.connect(":memory:")

    result = conn.execute(f"SELECT * FROM read_csv('{grades_path}', auto_detect=true) LIMIT 1")
    columns = {desc[0] for desc in result.description}
    required = {"Code", "grade", "course_lms_id", "user_lms_id", "Sigla"}
    missing = required - columns
    if missing:
        errors.append(f"grades.csv missing columns: {missing}")
    else:
        print(f"OK: grades.csv has all required columns: {sorted(required)}")

    result = conn.execute(f"SELECT COUNT(*) FROM read_csv('{grades_path}', auto_detect=true)")
    grade_count = result.fetchone()[0]
    print(f"OK: grades.csv has {grade_count} rows")

    # Get student IDs
    result = conn.execute(f"""
        SELECT DISTINCT CAST(user_lms_id AS INTEGER) as uid
        FROM read_csv('{grades_path}', auto_detect=true)
        WHERE user_lms_id IS NOT NULL
    """)
    student_ids = {row[0] for row in result.fetchall()}
    print(f"OK: {len(student_ids)} unique students in grades.csv")

    # 2. Check parquet files
    pv_dir = data_dir / "page_views"
    if not pv_dir.exists():
        errors.append("page_views/ directory not found")
        print("FAIL: page_views/ directory not found")
        _report(errors, warnings)
        return

    parquet_files = sorted(pv_dir.glob("*.parquet"))
    print(f"\nFound {len(parquet_files)} parquet files")

    # Check coverage
    pv_students = set()
    for pf in parquet_files:
        try:
            sid = int(pf.stem.split("_")[-1])
            pv_students.add(sid)
        except ValueError:
            warnings.append(f"Can't parse student_id from {pf.name}")

    missing_students = student_ids - pv_students
    extra_students = pv_students - student_ids
    if missing_students:
        warnings.append(f"{len(missing_students)} students in grades.csv without parquet files")
        print(f"WARN: {len(missing_students)} students without page view data")
    if extra_students:
        warnings.append(f"{len(extra_students)} parquet files for students not in grades.csv")

    matched = student_ids & pv_students
    print(f"OK: {len(matched)} students have both grades and page view data")

    # 3. Validate parquet contents
    print("\nValidating parquet contents...")
    total_rows = 0
    date_violations = 0
    null_ids = 0

    for pf in parquet_files:
        try:
            # Count rows
            result = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{pf}')")
            rows = result.fetchone()[0]
            total_rows += rows

            # Check date range
            result = conn.execute(f"""
                SELECT COUNT(*) FROM read_parquet('{pf}')
                WHERE created_at < '2023-03-01' OR created_at > '2023-07-31T23:59:59'
            """)
            out_of_range = result.fetchone()[0]
            date_violations += out_of_range

            # Check null IDs
            result = conn.execute(f"""
                SELECT COUNT(*) FROM read_parquet('{pf}')
                WHERE id IS NULL OR created_at IS NULL
            """)
            nulls = result.fetchone()[0]
            null_ids += nulls
        except Exception as e:
            errors.append(f"Error reading {pf.name}: {e}")

    print(f"OK: {total_rows:,} total page views across {len(parquet_files)} files")

    if date_violations > 0:
        errors.append(f"{date_violations} rows outside 2023-S1 date range")
        print(f"FAIL: {date_violations} rows outside date range")
    else:
        print("OK: All rows within 2023-03-01 to 2023-07-31")

    if null_ids > 0:
        warnings.append(f"{null_ids} rows with null id or created_at")
        print(f"WARN: {null_ids} rows with null id or created_at")
    else:
        print("OK: No null IDs or timestamps")

    # 4. Check schema
    if parquet_files:
        result = conn.execute(f"SELECT * FROM read_parquet('{parquet_files[0]}') LIMIT 0")
        schema_cols = {desc[0] for desc in result.description}
        expected = {"id", "url", "context_type", "controller", "action", "created_at",
                    "interaction_seconds", "render_time", "user_agent", "participated",
                    "http_method", "remote_ip", "links", "app_name"}
        missing_cols = expected - schema_cols
        if missing_cols:
            errors.append(f"Parquet missing expected columns: {missing_cols}")
            print(f"FAIL: Missing columns: {missing_cols}")
        else:
            print(f"OK: Parquet schema has all expected columns")

    # Total size
    total_size = sum(f.stat().st_size for f in parquet_files)
    grades_size = grades_path.stat().st_size
    print(f"\nTotal data size: {(total_size + grades_size) / 1024 / 1024:.1f} MB")

    conn.close()
    _report(errors, warnings)


def _report(errors: list[str], warnings: list[str]) -> None:
    print(f"\n{'='*50}")
    if errors:
        print(f"ERRORS ({len(errors)}):")
        for e in errors:
            print(f"  - {e}")
    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  - {w}")
    if not errors:
        print("VALIDATION PASSED" + (f" (with {len(warnings)} warnings)" if warnings else ""))
    else:
        print("VALIDATION FAILED")
        sys.exit(1)


if __name__ == "__main__":
    main()
