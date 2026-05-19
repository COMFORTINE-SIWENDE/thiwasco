from dataclasses import dataclass
import os
from pathlib import Path


def _load_dotenv(path: str = ".env") -> None:
    candidates = [
        Path(path),
        Path(__file__).resolve().parents[2] / path,
    ]
    env_path = next((candidate for candidate in candidates if candidate.exists()), None)
    if env_path is None:
        return

    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on", "debug", "development"}


@dataclass(frozen=True)
class Settings:
    app_name: str
    environment: str
    debug: bool
    database_url: str
    host: str
    port: int
    jwt_secret: str
    sensor_api_key: str


def load_settings() -> Settings:
    _load_dotenv()
    return Settings(
        app_name=os.getenv("APP_NAME", "THIWASCO Smart Water Surveillance"),
        environment=os.getenv("ENVIRONMENT", "development"),
        debug=_bool_env("DEBUG", True),
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@localhost:5432/thiwasco",
        ),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        jwt_secret=os.getenv("JWT_SECRET", "change-this-secret"),
        sensor_api_key=os.getenv("SENSOR_API_KEY", "change-this-sensor-key"),
    )


settings = load_settings()
