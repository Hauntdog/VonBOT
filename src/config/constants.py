"""
Centralized constants and default configurations for VonBot.
"""
from pathlib import Path

# Project Structure
PROJECT_ROOT = Path(__file__).parent.parent.parent
SRC_DIR = PROJECT_ROOT / "src"
DATA_DIR = PROJECT_ROOT / "data"

# LLM Defaults
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "phi3:mini"
DEFAULT_VISION_MODEL = "llama3.2-vision"
DEFAULT_TEMPERATURE = 0.7

# Bot Configuration
DEFAULT_DATABASE_PATH = DATA_DIR / "vonbot.db"
DEFAULT_WEB_SERVER_PORT = 5000

# Security
ALLOWED_USER_IDS_ENV = "ALLOWED_USER_IDS"

# UI/UX Constants
BANNER_LOAD_DELAY = 0.5
MAX_HISTORY_MESSAGES = 10
SESSION_TIMEOUT_DAYS = 90
