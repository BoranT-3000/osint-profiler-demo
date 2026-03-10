import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

class Config:
    # API Keys
    GROQ_API_KEY = os.getenv('GROQ_API_KEY')
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
    
    # Paths
    BASE_DIR = Path(__file__).parent.parent.parent
    DATA_DIR = BASE_DIR / 'data'
    IMAGES_DIR = DATA_DIR / 'images'
    PROFILES_DIR = DATA_DIR / 'profiles'
    PSYCH_DOCS_DIR = DATA_DIR / 'psychology_docs'
    CHROMA_DB_PATH = str(DATA_DIR / 'chroma_db')
    
    # Create directories
    @classmethod
    def setup_directories(cls):
        cls.DATA_DIR.mkdir(exist_ok=True)
        cls.IMAGES_DIR.mkdir(exist_ok=True)
        cls.PROFILES_DIR.mkdir(exist_ok=True)
        cls.PSYCH_DOCS_DIR.mkdir(exist_ok=True)
    
    # Validate
    @classmethod
    def validate(cls):
        missing = []
        if not cls.GROQ_API_KEY:
            missing.append("GROQ_API_KEY")
        if not cls.GEMINI_API_KEY:
            missing.append("GEMINI_API_KEY")
        
        if missing:
            raise ValueError(f"Missing environment variables: {', '.join(missing)}")
        
        print("✅ Config validation passed")
        return True

# Auto-setup on import
Config.setup_directories()