"""Filter parquet files to 2023-S1 semester and copy to canvas-simulator/data/.

Usage:
    python3 scripts/prepare_data.py --source ~/Plataforma-Educativa/DATA --output ./data

Reads ALL parquet files from DATA/page_views/ and DATA/page_views 2/,
filters to 2023-03-01 <= created_at <= 2023-07-31, and writes
zstd-compressed parquet to output/page_views/. No student is excluded.
"""

import argparse
import shutil
from pathlib import Path

import duckdb


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare Canvas simulator data")
    parser.add_argument("--source", type=Path, default=Path("../DATA"), help="Source DATA directory")
    parser.add_argument("--output", type=Path, default=Path("./data"), help="Output data directory")
    args = parser.parse_args()

    source: Path = args.source.resolve()
    output: Path = args.output.resolve()

    # Create output directories
    out_pv = output / "page_views"
    out_pv.mkdir(parents=True, exist_ok=True)

    # Copy grades.csv if it exists
    grades_path = source / "grades.csv"
    if grades_path.exists():
        shutil.copy2(grades_path, output / "grades.csv")
        print(f"Copied grades.csv to {output / 'grades.csv'}")
    else:
        print(f"WARNING: grades.csv not found at {grades_path}")

    conn = duckdb.connect(":memory:")

    # Collect ALL parquet files from both directories
    pv_dirs = [source / "page_views", source / "page_views 2"]
    all_parquet_files: list[Path] = []
    for pv_dir in pv_dirs:
        if not pv_dir.exists():
            print(f"Skipping {pv_dir} (not found)")
            continue
        files = sorted(pv_dir.glob("*.parquet"))
        print(f"Found {len(files)} parquet files in {pv_dir.name}/")
        all_parquet_files.extend(files)

    print(f"\nTotal parquet files to process: {len(all_parquet_files)}")

    total_files = 0
    skipped_empty = 0
    total_rows_in = 0
    total_rows_out = 0

    for i, pf in enumerate(all_parquet_files, 1):
        # Extract student_id from filename: all_page_views_{id}.parquet
        try:
            student_id = int(pf.stem.split("_")[-1])
        except ValueError:
            print(f"  [{i}/{len(all_parquet_files)}] Skipping {pf.name} (can't parse student_id)")
            continue

        out_file = out_pv / f"all_page_views_{student_id}.parquet"
        if out_file.exists():
            print(f"  [{i}/{len(all_parquet_files)}] {pf.name}: already exists, skipping")
            continue

        # Use parameterized path with quotes to handle spaces in directory names
        pf_str = str(pf).replace("'", "''")
        out_str = str(out_file).replace("'", "''")

        try:
            result = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{pf_str}')")
            rows_before = result.fetchone()[0]

            conn.execute(f"""
                COPY (
                    SELECT * FROM read_parquet('{pf_str}')
                    WHERE created_at >= '2023-03-01'
                      AND created_at <= '2023-07-31T23:59:59'
                    ORDER BY created_at DESC
                ) TO '{out_str}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """)

            result = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{out_str}')")
            rows_after = result.fetchone()[0]

            if rows_after == 0:
                out_file.unlink()
                skipped_empty += 1
                print(f"  [{i}/{len(all_parquet_files)}] {pf.name}: {rows_before:,} rows → 0 in 2023-S1 (removed)")
                continue

            total_files += 1
            total_rows_in += rows_before
            total_rows_out += rows_after
            print(f"  [{i}/{len(all_parquet_files)}] {pf.name}: {rows_before:,} → {rows_after:,} rows")
        except Exception as e:
            print(f"  [{i}/{len(all_parquet_files)}] ERROR {pf.name}: {e}")

    conn.close()

    # Final report
    print(f"\n{'='*60}")
    print(f"Source parquet files:  {len(all_parquet_files)}")
    print(f"Output parquet files: {total_files}")
    print(f"Empty (no 2023-S1):   {skipped_empty}")
    print(f"Rows: {total_rows_in:,} → {total_rows_out:,} ({total_rows_out/max(1,total_rows_in)*100:.1f}%)")

    output_files = sorted(out_pv.glob("*.parquet"))
    total_size = sum(f.stat().st_size for f in output_files)
    print(f"Output size: {total_size / 1024 / 1024:.1f} MB")
    print(f"Output directory: {output}")

    # Verify count matches
    if total_files + skipped_empty < len(all_parquet_files):
        missing = len(all_parquet_files) - total_files - skipped_empty
        print(f"\nWARNING: {missing} files unaccounted for!")
    else:
        print(f"\nAll {len(all_parquet_files)} source files accounted for.")


if __name__ == "__main__":
    main()
