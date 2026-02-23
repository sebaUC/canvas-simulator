from datetime import datetime
from pathlib import Path

import duckdb

from .config import settings


class Database:
    """DuckDB query engine over parquet files. No persistent state."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or settings.data_dir
        self.conn = duckdb.connect(":memory:")
        self._setup_views()

    def _setup_views(self) -> None:
        pv_dir = self.data_dir / "page_views"
        grades_path = self.data_dir / "grades.csv"

        if pv_dir.exists():
            self.conn.execute(f"""
                CREATE VIEW IF NOT EXISTS page_views AS
                SELECT * FROM read_parquet('{pv_dir}/*.parquet', union_by_name=true)
            """)

        if grades_path.exists():
            self.conn.execute(f"""
                CREATE VIEW IF NOT EXISTS grades AS
                SELECT * FROM read_csv('{grades_path}', auto_detect=true)
            """)

    def close(self) -> None:
        self.conn.close()

    def get_student_page_views(
        self,
        user_id: int,
        *,
        before: datetime,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        limit: int = 100,
        after_created_at: str | None = None,
        after_id: str | None = None,
    ) -> list[dict]:
        """Fetch page views for a single student, newest first.

        Targets the per-student parquet file directly for efficiency.
        `before` is historical_now() — the time gate.
        """
        pv_file = self.data_dir / "page_views" / f"all_page_views_{user_id}.parquet"
        if not pv_file.exists():
            return []

        conditions = ["created_at <= $before"]
        params: dict = {"before": str(before)}

        if start_time:
            conditions.append("created_at >= $start_time")
            params["start_time"] = str(start_time)
        if end_time:
            conditions.append("created_at <= $end_time")
            params["end_time"] = str(end_time)
        if after_created_at and after_id:
            conditions.append(
                "(created_at < $after_created_at OR (created_at = $after_created_at AND id < $after_id))"
            )
            params["after_created_at"] = after_created_at
            params["after_id"] = after_id

        where = " AND ".join(conditions)
        query = f"""
            SELECT *
            FROM read_parquet('{pv_file}')
            WHERE {where}
            ORDER BY created_at DESC, id DESC
            LIMIT {int(limit)}
        """

        result = self.conn.execute(query, params)
        columns = [desc[0] for desc in result.description]
        rows = result.fetchall()
        return [dict(zip(columns, row)) for row in rows]

    def get_enrollments(
        self,
        course_id: int,
        *,
        page: int = 1,
        per_page: int = 50,
        enrollment_type: str | None = None,
    ) -> tuple[list[dict], int]:
        """Get enrollments (from grades.csv) for a course. Returns (rows, total_count)."""
        conditions = ["CAST(course_lms_id AS INTEGER) = $course_id"]
        params: dict = {"course_id": course_id}

        where = " AND ".join(conditions)
        count_query = f"SELECT COUNT(*) FROM grades WHERE {where}"
        total = self.conn.execute(count_query, params).fetchone()[0]

        offset = (page - 1) * per_page
        query = f"""
            SELECT * FROM grades
            WHERE {where}
            ORDER BY user_lms_id
            LIMIT {int(per_page)} OFFSET {int(offset)}
        """

        result = self.conn.execute(query, params)
        columns = [desc[0] for desc in result.description]
        rows = result.fetchall()
        return [dict(zip(columns, row)) for row in rows], total

    def get_courses(
        self,
        *,
        page: int = 1,
        per_page: int = 50,
    ) -> tuple[list[dict], int]:
        """Get distinct courses from grades.csv."""
        count_query = """
            SELECT COUNT(DISTINCT course_lms_id) FROM grades
            WHERE course_lms_id IS NOT NULL
        """
        total = self.conn.execute(count_query).fetchone()[0]

        offset = (page - 1) * per_page
        query = f"""
            SELECT
                CAST(course_lms_id AS INTEGER) as id,
                "Code" as course_code,
                "Sigla" as name,
                CAST(COALESCE("NumeroInscritos", 0) AS INTEGER) as total_students
            FROM grades
            WHERE course_lms_id IS NOT NULL
            GROUP BY course_lms_id, "Code", "Sigla", "NumeroInscritos"
            ORDER BY id
            LIMIT {int(per_page)} OFFSET {int(offset)}
        """

        result = self.conn.execute(query)
        columns = [desc[0] for desc in result.description]
        rows = result.fetchall()
        return [dict(zip(columns, row)) for row in rows], total

    def get_student_summaries(
        self,
        course_id: int,
        *,
        before: datetime,
    ) -> list[dict]:
        """Compute activity summaries per student in a course, up to historical_now."""
        # Get enrolled students
        enrollments_query = """
            SELECT CAST(user_lms_id AS INTEGER) as user_id
            FROM grades
            WHERE CAST(course_lms_id AS INTEGER) = $course_id
            ORDER BY user_id
        """
        result = self.conn.execute(enrollments_query, {"course_id": course_id})
        student_ids = [row[0] for row in result.fetchall()]

        summaries = []
        for uid in student_ids:
            pv_file = self.data_dir / "page_views" / f"all_page_views_{uid}.parquet"
            if not pv_file.exists():
                summaries.append({
                    "id": uid,
                    "page_views": 0,
                    "participations": 0,
                })
                continue

            query = f"""
                SELECT
                    COUNT(*) as page_views,
                    COUNT(*) FILTER (WHERE participated = true) as participations
                FROM read_parquet('{pv_file}')
                WHERE links.context = $course_id
                  AND created_at <= $before
            """
            row = self.conn.execute(query, {
                "course_id": course_id,
                "before": str(before),
            }).fetchone()

            summaries.append({
                "id": uid,
                "page_views": row[0] if row else 0,
                "participations": row[1] if row else 0,
            })

        return summaries

    def get_students_activity(
        self,
        *,
        before: datetime,
        page: int = 1,
        per_page: int = 20,
        search: str | None = None,
        sort_by: str = "user_id",
        sort_dir: str = "asc",
    ) -> tuple[list[dict], int]:
        """Get paginated student list with visible activity counts.

        For each student in grades.csv, counts page views up to historical_now
        by scanning their individual parquet file.
        """
        # Get all students from grades
        search_clause = ""
        params: dict = {}
        if search:
            search_clause = """
                AND (CAST(g.user_lms_id AS VARCHAR) LIKE $search
                     OR LOWER(g."Email") LIKE $search
                     OR LOWER(g."Sigla") LIKE $search)
            """
            params["search"] = f"%{search.lower()}%"

        count_query = f"""
            SELECT COUNT(DISTINCT CAST(g.user_lms_id AS INTEGER))
            FROM grades g
            WHERE g.user_lms_id IS NOT NULL {search_clause}
        """
        total = self.conn.execute(count_query, params).fetchone()[0]

        # Allowed sort columns
        sort_map = {
            "user_id": "uid",
            "course": "sigla",
            "grade": "grade",
            "page_views": "uid",  # will re-sort in python
            "participations": "uid",
        }
        order_col = sort_map.get(sort_by, "uid")
        order_dir = "DESC" if sort_dir.lower() == "desc" else "ASC"

        offset = (page - 1) * per_page
        query = f"""
            SELECT
                CAST(g.user_lms_id AS INTEGER) as uid,
                g."Email" as email,
                g."Sigla" as sigla,
                CAST(g.course_lms_id AS INTEGER) as course_id,
                g.grade as grade
            FROM grades g
            WHERE g.user_lms_id IS NOT NULL {search_clause}
            GROUP BY g.user_lms_id, g."Email", g."Sigla", g.course_lms_id, g.grade
            ORDER BY {order_col} {order_dir}
            LIMIT {int(per_page)} OFFSET {int(offset)}
        """
        result = self.conn.execute(query, params)
        columns = [desc[0] for desc in result.description]
        rows = [dict(zip(columns, row)) for row in result.fetchall()]

        # For each student, count visible page views from their parquet
        pv_dir = self.data_dir / "page_views"
        before_str = str(before)

        for row in rows:
            uid = row["uid"]
            pv_file = pv_dir / f"all_page_views_{uid}.parquet"
            if not pv_file.exists():
                row["page_views"] = 0
                row["participations"] = 0
                row["has_parquet"] = False
                row["latest_event"] = None
                continue

            try:
                r = self.conn.execute(f"""
                    SELECT
                        COUNT(*) as pv,
                        COUNT(*) FILTER (WHERE participated = true) as parts,
                        MAX(created_at) as latest
                    FROM read_parquet('{pv_file}')
                    WHERE created_at <= $before
                """, {"before": before_str}).fetchone()

                row["page_views"] = r[0] if r else 0
                row["participations"] = r[1] if r else 0
                row["has_parquet"] = True
                row["latest_event"] = str(r[2]) if r and r[2] else None
            except Exception:
                row["page_views"] = 0
                row["participations"] = 0
                row["has_parquet"] = False
                row["latest_event"] = None

        # If sorting by activity, re-sort in Python
        if sort_by in ("page_views", "participations"):
            reverse = sort_dir.lower() == "desc"
            rows.sort(key=lambda r: r.get(sort_by, 0), reverse=reverse)

        return rows, total

    def get_activity_by_student(self, before: datetime) -> list[dict]:
        """Get page view and participation counts per student, up to historical_now."""
        try:
            result = self.conn.execute("""
                SELECT
                    CAST(links.user AS INTEGER) as user_id,
                    COUNT(*) as page_views,
                    COUNT(*) FILTER (WHERE participated = true) as participations
                FROM page_views
                WHERE created_at <= $1
                GROUP BY links.user
                ORDER BY page_views DESC
            """, [str(before)])
            columns = [desc[0] for desc in result.description]
            return [dict(zip(columns, row)) for row in result.fetchall()]
        except Exception:
            return []

    def count_students(self) -> int:
        """Count distinct students in grades."""
        try:
            result = self.conn.execute(
                "SELECT COUNT(DISTINCT CAST(user_lms_id AS INTEGER)) FROM grades"
            )
            return result.fetchone()[0]
        except Exception:
            return 0

    def count_total_page_views(self) -> int:
        """Count total page views across all parquet files."""
        try:
            result = self.conn.execute("SELECT COUNT(*) FROM page_views")
            return result.fetchone()[0]
        except Exception:
            return 0

    def count_visible_page_views(self, before: datetime) -> int:
        """Count page views visible up to historical_now."""
        try:
            result = self.conn.execute(
                "SELECT COUNT(*) FROM page_views WHERE created_at <= $1",
                [str(before)],
            )
            return result.fetchone()[0]
        except Exception:
            return 0

    def count_courses(self) -> int:
        """Count distinct courses."""
        try:
            result = self.conn.execute(
                "SELECT COUNT(DISTINCT course_lms_id) FROM grades WHERE course_lms_id IS NOT NULL"
            )
            return result.fetchone()[0]
        except Exception:
            return 0

    def get_latest_visible_event(self, before: datetime) -> str | None:
        """Get the most recent visible event timestamp."""
        try:
            result = self.conn.execute(
                "SELECT MAX(created_at) FROM page_views WHERE created_at <= $1",
                [str(before)],
            )
            row = result.fetchone()
            return str(row[0]) if row and row[0] else None
        except Exception:
            return None
