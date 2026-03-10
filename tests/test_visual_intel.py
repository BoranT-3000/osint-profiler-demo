import sys
from pathlib import Path

# Proje kökünü sys.path'e ekle
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.modules.visual_intel import GoogleScraper, download_images

def test_google_scraper():
    """Test Google image and web search"""
    scraper = GoogleScraper()
    
    try:
        # Test image search
        print("\n🔍 Testing image search...")
        image_urls = scraper.search_images("Elon Musk", max_results=10)
        print(f"Found {len(image_urls)} images")
        
        # Test web search
        print("\n🔍 Testing web search...")
        web_urls = scraper.search_web("Elon Musk", max_results=5)
        print(f"Found {len(web_urls)} URLs")
        for url in web_urls[:3]:
            print(f"  - {url}")
        
        # Test download
        print("\n📥 Testing image download...")
        downloaded = download_images(image_urls[:5], "elon_musk")
        print(f"Downloaded {len(downloaded)} images")
        
    finally:
        scraper.close()

if __name__ == "__main__":
    test_google_scraper()