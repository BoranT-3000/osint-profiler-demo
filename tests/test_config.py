import sys
from pathlib import Path

# Proje kökünü sys.path'e ekle
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.utils.config import Config

def test_config():
    """Test environment variables"""
    try:
        Config.validate()
        print(f"✅ GROQ_API_KEY: {Config.GROQ_API_KEY[:10]}...")
        print(f"✅ GEMINI_API_KEY: {Config.GEMINI_API_KEY[:10]}...")
        print(f"✅ Data directory: {Config.DATA_DIR}")
    except ValueError as e:
        print(f"❌ {e}")

if __name__ == "__main__":
    test_config()