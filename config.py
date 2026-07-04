import os
from dotenv import load_dotenv

# Base directory
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load environment variables from .env file (does NOT override existing system environment variables)
load_dotenv(os.path.join(BASE_DIR, '.env'))

# Flask configuration
SECRET_KEY = os.environ.get('SECRET_KEY', 'spotify-review-discovery-engine-secret-key-1337')
DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 't')

# Database configuration
DATABASE = os.environ.get('DATABASE', os.path.join(BASE_DIR, 'database.db'))

# Gemini API Key Rotation Settings
raw_keys = [
    os.environ.get('GEMINI_API_KEY_1', ''),
    os.environ.get('GEMINI_API_KEY_2', ''),
    os.environ.get('GEMINI_API_KEY_3', ''),
    os.environ.get('GEMINI_API_KEY_4', ''),
    os.environ.get('GEMINI_API_KEY_5', '')
]

def is_placeholder(key_str):
    """Case-insensitively identifies standard template placeholders to skip them."""
    if not key_str:
        return True
    k = key_str.lower().strip()
    return (
        "your_gemini_api_key" in k or 
        "placeholder" in k or 
        "api_key_here" in k or
        "first_gemini" in k or
        "second_gemini" in k or
        k == ""
    )

# Filter keys: strip quotes, spaces, and remove placeholders
GEMINI_API_KEYS = []
for key in raw_keys:
    if key:
        cleaned_key = key.strip('\'" ')
        if not is_placeholder(cleaned_key):
            GEMINI_API_KEYS.append(cleaned_key)

# Rotating Gemini models to avoid single-model limit blocks
GEMINI_MODELS = [
    "gemini-1.5-flash",      # Standard stable flash model
    "gemini-2.0-flash",      # Latest fast flash model
    "gemini-2.5-flash",      # Experimental/next-gen flash
    "gemini-2.0-flash-lite", # Ultra lightweight
    "gemini-1.5-pro"         # Reasoning-focused pro model
]

# Robust Review Collection & Rate Limiting Settings
REDDIT_BATCH_SIZE = int(os.environ.get('REDDIT_BATCH_SIZE', 25))
REDDIT_DELAY = float(os.environ.get('REDDIT_DELAY', 2.0))
REDDIT_MAX_RETRIES = int(os.environ.get('REDDIT_MAX_RETRIES', 3))
REDDIT_TIMEOUT = int(os.environ.get('REDDIT_TIMEOUT', 10))

APPLE_BATCH_SIZE = int(os.environ.get('APPLE_BATCH_SIZE', 100))
APPLE_DELAY = float(os.environ.get('APPLE_DELAY', 1.0))
APPLE_MAX_RETRIES = int(os.environ.get('APPLE_MAX_RETRIES', 3))
APPLE_TIMEOUT = int(os.environ.get('APPLE_TIMEOUT', 10))
