import sys
from pathlib import Path

# Proje kökünü sys.path'e ekle
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.modules.visual_intel import GoogleScraper, download_images


# tests/test_visual_intel.py
from src.modules.visual_intel.google_scraper import GoogleScraper, download_images
import time

def test_google_images():
    """Test Google Images HD scraping"""
    scraper = GoogleScraper(headless=False)  # headless=False → browser'ı görmek için
    
    try:
        # Test: Ünlü bir kişi
        test_name = "Elon Musk"
        
        print(f"\n🔍 Testing image search for: {test_name}")
        image_urls = scraper.search_images(test_name, max_results=20)
        
        print(f"\n📊 Results:")
        print(f"  Found: {len(image_urls)} HD image URLs")
        print(f"\n  First 3 URLs:")
        for i, url in enumerate(image_urls[:3], 1):
            print(f"    {i}. {url[:80]}...")
        
        # İndirmeyi test et
        if image_urls:
            print(f"\n📥 Testing download (first 5 images)...")
            downloaded = download_images(image_urls, test_name, max_images=5)
            print(f"  Downloaded: {len(downloaded)} files")
        
    finally:
        scraper.close()

if __name__ == "__main__":
    test_google_images()