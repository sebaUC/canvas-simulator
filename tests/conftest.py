import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pytest
from httpx import ASGITransport, AsyncClient

from src.config import Settings
from src.db import Database
from src.main import app
from src.stats import RequestStats
from src.time_machine import TimeMachine


@pytest.fixture
def tmp_data_dir():
    """Create a temporary data directory with minimal test data."""
    tmp = Path(tempfile.mkdtemp())
    pv_dir = tmp / "page_views"
    pv_dir.mkdir()

    # Create a small parquet file for student 100
    conn = duckdb.connect(":memory:")
    conn.execute(f"""
        COPY (
            SELECT
                'sess-1' as session_id,
                'https://canvas.example.com/courses/1/assignments' as url,
                'Course' as context_type,
                'assignments' as controller,
                'index' as action,
                '2023-04-15T10:30:00+00:00' as created_at,
                '2023-04-15T10:30:00+00:00' as updated_at,
                0.5 as render_time,
                'Mozilla/5.0' as user_agent,
                NULL as asset_user_access_id,
                false as participated,
                'get' as http_method,
                '192.168.1.1' as remote_ip,
                'pv-uuid-001' as id,
                false as contributed,
                {{'account': 1, 'asset': NULL, 'context': 200, 'real_user': NULL, 'user': 100}} as links,
                3.5 as interaction_seconds,
                NULL as developer_key_id,
                NULL as app_name,
                100 as student_id
            UNION ALL
            SELECT
                'sess-2', 'https://canvas.example.com/courses/1/files', 'Course',
                'files', 'show', '2023-04-16T14:00:00+00:00', '2023-04-16T14:00:00+00:00',
                0.3, 'Mozilla/5.0', NULL, true, 'get', '192.168.1.1',
                'pv-uuid-002', false,
                {{'account': 1, 'asset': NULL, 'context': 200, 'real_user': NULL, 'user': 100}},
                NULL, NULL, NULL, 100
            UNION ALL
            SELECT
                'sess-3', 'https://canvas.example.com/courses/1/pages/intro', 'Course',
                'wiki_pages', 'show', '2023-06-01T09:00:00+00:00', '2023-06-01T09:00:00+00:00',
                0.2, 'Mozilla/5.0', NULL, false, 'get', '10.0.0.1',
                'pv-uuid-003', false,
                {{'account': 1, 'asset': NULL, 'context': 200, 'real_user': NULL, 'user': 100}},
                1.2, NULL, 'Canvas for Android', 100
        ) TO '{pv_dir}/all_page_views_100.parquet' (FORMAT PARQUET)
    """)

    # Create grades.csv
    grades_path = tmp / "grades.csv"
    grades_path.write_text(
        "Code,Section,NumeroInscritos,grade,Email,course_lms_id,user_lms_id,Sigla\n"
        "ICS1513,1.0,53.0,5.5,student100@test.cl,200.0,100.0,ICS1513-1\n"
        "ICS1513,1.0,53.0,4.2,student101@test.cl,200.0,101.0,ICS1513-1\n"
    )

    conn.close()
    yield tmp
    shutil.rmtree(tmp)


@pytest.fixture
def time_machine():
    """TimeMachine set so historical_now is mid-semester."""
    return TimeMachine(
        historical_start=datetime(2023, 3, 1, tzinfo=timezone.utc),
        historical_end=datetime(2023, 7, 31, 23, 59, 59, tzinfo=timezone.utc),
        # Set simulation_start far enough back that all 2023-S1 data is visible
        simulation_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def db(tmp_data_dir):
    database = Database(tmp_data_dir)
    yield database
    database.close()


@pytest.fixture
async def client(tmp_data_dir, time_machine):
    """Async test client with app state configured."""
    app.state.time_machine = time_machine
    app.state.db = Database(tmp_data_dir)
    app.state.stats = RequestStats()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.state.db.close()
