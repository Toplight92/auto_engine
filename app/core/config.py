import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[2]

PROJECTS_DIR = BASE_DIR / "projects"
KNOWLEDGE_DIR = BASE_DIR / "knowledge"
LOGS_DIR = BASE_DIR / "logs"

for directory in (PROJECTS_DIR, KNOWLEDGE_DIR, LOGS_DIR):
    directory.mkdir(parents=True, exist_ok=True)


APP_NAME = os.getenv("APP_NAME", "Auto Engine")
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")
APP_ENV = os.getenv("APP_ENV", "development")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

MAX_AGENT_RETRIES = int(os.getenv("MAX_AGENT_RETRIES", "3"))
REQUIRE_HUMAN_APPROVAL = os.getenv(
    "REQUIRE_HUMAN_APPROVAL", "true"
).lower() == "true"

AUTO_UPGRADE_ENABLED = os.getenv(
    "AUTO_UPGRADE_ENABLED", "false"
).lower() == "true"


def get_config() -> dict:
    return {
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "app_env": APP_ENV,
        "projects_dir": str(PROJECTS_DIR),
        "knowledge_dir": str(KNOWLEDGE_DIR),
        "logs_dir": str(LOGS_DIR),
        "max_agent_retries": MAX_AGENT_RETRIES,
        "require_human_approval": REQUIRE_HUMAN_APPROVAL,
        "auto_upgrade_enabled": AUTO_UPGRADE_ENABLED,
    }
