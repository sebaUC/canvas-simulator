from datetime import datetime, timezone
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    canvas_api_token: str = "dev-token"
    data_dir: Path = Path("./data")
    simulation_start: datetime = datetime(2026, 3, 1, tzinfo=timezone.utc)
    historical_start: datetime = datetime(2023, 3, 1, tzinfo=timezone.utc)
    historical_end: datetime = datetime(2023, 7, 31, 23, 59, 59, tzinfo=timezone.utc)
    host: str = "0.0.0.0"
    port: int = 8080
    dashboard_token: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
