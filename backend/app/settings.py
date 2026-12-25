import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "cartonloop.sqlite3"


@dataclass(frozen=True)
class Settings:
    db_path: Path
    support_email: str | None = None
    support_phone: str | None = None

    @classmethod
    def from_environment(cls) -> "Settings":
        configured_path = os.environ.get("CARTONLOOP_DB_PATH")
        return cls(
            Path(configured_path).expanduser().resolve() if configured_path else DEFAULT_DB,
            os.environ.get("CARTONLOOP_SUPPORT_EMAIL", "").strip() or None,
            os.environ.get("CARTONLOOP_SUPPORT_PHONE", "").strip() or None,
        )
