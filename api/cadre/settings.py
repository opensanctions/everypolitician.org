"""Application settings, each read once from the environment with a `CADRE_` prefix."""

from rigour.env import env_bool, env_int, env_str

DATABASE_URL = env_str("CADRE_DATABASE_URL", "postgresql+asyncpg://localhost/cadre")
DEBUG = env_bool("CADRE_DEBUG", False)
LOG_JSON = env_bool("CADRE_LOG_JSON", False)
LOG_LEVEL = env_str("CADRE_LOG_LEVEL", "INFO")
HOST = env_str("CADRE_HOST", "0.0.0.0")
PORT = env_int("CADRE_PORT", 8000)
# Signs the bearer tokens; with none set, every token is rejected.
SECRET_KEY = env_str("CADRE_SECRET_KEY", "")

TITLE = "cadre"
DESCRIPTION = """An API for politically exposed person data: the positions that make a
person exposed, the bodies they sit in, the people who hold them, and the regimes that
say which positions count. Jobs write through this API; it enforces the integrity rules."""
