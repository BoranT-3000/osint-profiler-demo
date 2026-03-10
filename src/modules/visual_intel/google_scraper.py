from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import requests
import time
from pathlib import Path
from urllib.parse import unquote
from src.utils.logger import setup_logger
from src.utils.config import Config

logger = setup_logger(__name__)

class GoogleScraper:
    def __init__(self, headless: bool = True):
        chrome_options = Options()
        if headless:
            chrome_options.add_argument('--headless=new')
        
        # Anti-detection
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--window-size=1920,1080')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        chrome_options.add_argument(
            'user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        )

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # WebDriver izini gizle
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => false});")
        
        logger.info("🚀 Chrome WebDriver initialized with anti-detection")

    def search_images(self, query: str, max_results: int = 100) -> list[str]:
        """
        Google Images'dan yüksek çözünürlüklü resim URL'lerini çek
        
        Mantık:
        1. Thumbnail'lere tıkla
        2. Sağ paneldeki büyük resmi yakala (ID: osuid_X veya class: sFlh5c)
        3. Gerçek URL'yi al (base64 ve thumbnail değil)
        """
        logger.info(f"🔍 Searching HD images for: '{query}'")
        
        encoded_query = requests.utils.quote(query)
        search_url = f"https://www.google.com/search?q={encoded_query}&tbm=isch&tbs=isz:l"
        self.driver.get(search_url)
        
        # İlk yüklenmeyi bekle
        try:
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div[data-id]"))
            )
            logger.info("✓ Page loaded, thumbnails detected")
        except:
            logger.error("❌ Timeout: No thumbnails found")
            return []

        collected_urls = set()
        processed_ids = set()  # Aynı thumbnail'e tekrar tıklamayı önle
        scroll_count = 0
        max_scrolls = 10
        
        while len(collected_urls) < max_results and scroll_count < max_scrolls:
            # 1. Thumbnail konteynerlerini bul (data-id attribute'u var)
            thumbnails = self.driver.find_elements(By.CSS_SELECTOR, "div[data-id]")
            
            if not thumbnails:
                logger.warning("⚠️ No more thumbnails found")
                break

            logger.info(f"📌 Found {len(thumbnails)} thumbnails on screen...")

            for thumb_container in thumbnails:
                if len(collected_urls) >= max_results:
                    break
                
                try:
                    # ID'yi al (tekrar işlemeyi önle)
                    thumb_id = thumb_container.get_attribute('data-id')
                    if thumb_id in processed_ids:
                        continue
                    processed_ids.add(thumb_id)
                    
                    # Thumbnail'e tıkla (container içindeki img'ye değil, container'a tıkla)
                    self.driver.execute_script("arguments[0].click();", thumb_container)
                    time.sleep(0.8)  # Sağ panelin açılması için
                    
                    # 2. Sağ paneldeki büyük resmi yakala
                    # Stratejiler (öncelik sırasına göre):
                    
                    # A) ID bazlı (osuid_0, osuid_1, ...)
                    for osuid_num in range(10):  # 0-9 arası dene
                        try:
                            big_img = self.driver.find_element(By.ID, f"osuid_{osuid_num}")
                            src = big_img.get_attribute('src')
                            
                            if self._is_valid_url(src):
                                decoded_url = unquote(src)
                                if decoded_url not in collected_urls:
                                    collected_urls.add(decoded_url)
                                    logger.debug(f"✓ Found via ID (osuid_{osuid_num}): {decoded_url[:70]}...")
                                    break
                        except:
                            continue
                    
                    # B) Class bazlı (fallback)
                    if len(collected_urls) == len(processed_ids) - 1:  # Hala bulamadıysak
                        selectors = [
                            "img.sFlh5c.pT0Scc",  # Google'ın güncel sınıfı
                            "img.iPVvYb",
                            "img[jsname='kn3ccd']"
                        ]
                        
                        for selector in selectors:
                            try:
                                big_imgs = self.driver.find_elements(By.CSS_SELECTOR, selector)
                                for img in big_imgs:
                                    src = img.get_attribute('src')
                                    if self._is_valid_url(src):
                                        decoded_url = unquote(src)
                                        if decoded_url not in collected_urls:
                                            collected_urls.add(decoded_url)
                                            logger.debug(f"✓ Found via class: {decoded_url[:70]}...")
                                            break
                                if decoded_url in collected_urls:
                                    break
                            except:
                                continue
                    
                except Exception as e:
                    logger.debug(f"⚠️ Thumbnail click failed: {e}")
                    continue

            # 3. Scroll ve "Daha fazla sonuç" kontrolü
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1.5)
            scroll_count += 1
            
            # "Daha fazla sonuç" butonu
            try:
                load_more = self.driver.find_elements(By.CSS_SELECTOR, ".mye4qd")
                if load_more and load_more[0].is_displayed():
                    self.driver.execute_script("arguments[0].click();", load_more[0])
                    time.sleep(2)
                    logger.info("🔄 'Load more' clicked")
            except:
                pass

        final_urls = list(collected_urls)[:max_results]
        logger.info(f"✅ Collected {len(final_urls)} HD image URLs")
        return final_urls
    
    def _is_valid_url(self, url: str) -> bool:
        """URL geçerli mi kontrol et (base64 ve thumbnail değil)"""
        if not url:
            return False
        if not url.startswith('http'):
            return False
        if 'encrypted-tbn' in url:  # Google thumbnail
            return False
        if 'data:image' in url:  # Base64
            return False
        return True

    def search_web(self, query: str, max_results: int = 15) -> list[str]:
        """Google Web Search'ten URL'leri çek"""
        logger.info(f"🔍 Searching web for: '{query}'")
        
        encoded_query = requests.utils.quote(query)
        search_url = f"https://www.google.com/search?q={encoded_query}&num={max_results}"
        self.driver.get(search_url)
        time.sleep(2)
        
        # Arama sonuçlarını bekle
        try:
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div#search"))
            )
        except:
            logger.warning("⚠️ Search results not loaded")
            return []
        
        # URL'leri topla
        urls = set()
        links = self.driver.find_elements(By.CSS_SELECTOR, "a[href]")
        
        for link in links:
            try:
                href = link.get_attribute('href')
                if href and href.startswith('http') and 'google.com' not in href:
                    urls.add(href)
                    if len(urls) >= max_results:
                        break
            except:
                continue
        
        final_urls = list(urls)
        logger.info(f"✅ Collected {len(final_urls)} web URLs")
        return final_urls

    def close(self):
        """Browser'ı kapat"""
        if hasattr(self, 'driver'):
            self.driver.quit()
            logger.info("🔴 Browser closed")


def download_images(urls: list[str], target_name: str, max_images: int = None) -> list[str]:
    """
    Yüksek çözünürlüklü resimleri indir
    
    Args:
        urls: İndirilecek URL listesi
        target_name: Hedef kişinin adı
        max_images: Maksimum indirme sayısı (None = hepsi)
    
    Returns:
        İndirilen dosya yolları
    """
    if max_images:
        urls = urls[:max_images]
        
    save_dir = Config.IMAGES_DIR / target_name.replace(' ', '_').lower()
    save_dir.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"📥 Downloading {len(urls)} images to {save_dir}")
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.google.com/'
    }
    
    downloaded = []
    
    for i, url in enumerate(urls):
        try:
            response = requests.get(url, headers=headers, timeout=15, stream=True)
            
            if response.status_code == 200:
                content_length = len(response.content)
                
                # Minimum boyut kontrolü (10KB)
                if content_length < 10000:
                    logger.debug(f"⚠️ Skipped small image: {content_length/1024:.1f}KB")
                    continue
                
                # Dosya uzantısını belirle
                content_type = response.headers.get('content-type', '').lower()
                if 'jpeg' in content_type or 'jpg' in content_type:
                    ext = 'jpg'
                elif 'png' in content_type:
                    ext = 'png'
                elif 'webp' in content_type:
                    ext = 'webp'
                else:
                    ext = 'jpg'  # Default
                
                file_path = save_dir / f"image_{i:03d}.{ext}"
                with open(file_path, 'wb') as f:
                    f.write(response.content)
                
                downloaded.append(str(file_path))
                logger.debug(f"✓ {file_path.name} ({content_length/1024:.1f}KB)")
            else:
                logger.warning(f"✗ HTTP {response.status_code}: {url[:60]}")
                
        except requests.exceptions.Timeout:
            logger.warning(f"⏱️ Timeout: {url[:60]}")
        except Exception as e:
            logger.warning(f"✗ Failed: {url[:60]} | {e}")
    
    logger.info(f"✅ Downloaded {len(downloaded)}/{len(urls)} images ({sum([Path(p).stat().st_size for p in downloaded])/1024/1024:.1f}MB)")
    return downloaded