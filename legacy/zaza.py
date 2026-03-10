import os
import time
import logging
import requests
import re
from typing import List, Optional, Tuple, Dict
from urllib.parse import quote, urlparse
from bs4 import BeautifulSoup  # HTML parsing için gerekli

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | [%(levelname)s]: %(message)s',
    datefmt='%H:%M:%S'
)

class GoogleSearchTool:
    """
    Google üzerinden hem Görsel İndirme hem de Web Araması (URL ve İçerik toplama) yapan araç.
    """
    def __init__(self):
        self.base_url = "https://www.google.com/search"
        # Daha güncel bir User-Agent
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        self.download_folder = "indirlen_gorseller"

    # -------------------------------------------------------------------------
    # GÖRSEL ARAMA VE İNDİRME BÖLÜMÜ
    # -------------------------------------------------------------------------
    def search_and_download_images(self, query: str, num_images: int = 5):
        """
        Belirtilen sorgu için görsel arar ve indirir.
        """
        logging.info(f"GÖRSEL MODU: '{query}' için görsel aranıyor (Yüksek + Düşük Kalite)...")
        
        html_content = self._get_page_content(query, is_image_mode=True)
        if not html_content:
            return

        image_data_list = self._extract_image_urls(html_content)
        logging.info(f"Toplam {len(image_data_list)} potansiyel görsel bulundu.")

        self._prepare_download_folder(query)

        count = 0
        for url, width, height in image_data_list:
            if count >= num_images:
                break
            
            res_info = f"[{width}x{height}]" if width and height else "[Boyut Bilinmiyor]"
            
            if self._download_image(url, query, count + 1, res_info):
                count += 1
            time.sleep(0.5)

        logging.info(f"Görsel işlemi tamamlandı. Toplam {count} görsel indirildi.")

    def _extract_image_urls(self, html: str) -> List[Tuple[str, str, str]]:
        """
        Hem yüksek çözünürlüklü (JSON formatlı) hem de düşük çözünürlüklü (thumbnail)
        linkleri toplar ve birleştirir.
        """
        results = []
        seen_urls = set()

        # 1. Yüksek Çözünürlüklü Desen (JSON içinde)
        pattern_high_res = r'\["(https?://[^"]+?)",(\d+),(\d+)\]'
        matches_high = re.findall(pattern_high_res, html)

        logging.info(f"Yüksek çözünürlüklü aday sayısı: {len(matches_high)}")

        for url, height, width in matches_high:
            try:
                # Unicode escape karakterlerini düzelt
                url = bytes(url, "utf-8").decode("unicode_escape")
            except:
                pass

            if "gstatic.com" in url or "google.com" in url:
                continue
            
            if url not in seen_urls:
                results.append((url, width, height))
                seen_urls.add(url)

        # 2. Düşük Çözünürlüklü / Thumbnail Desen
        # Yüksek kalite bulunsa bile bunları da ekliyoruz (fallback değil, merge)
        simple_pattern = r'"(https?://encrypted-tbn0\.gstatic\.com/[^"]+)"'
        matches_low = re.findall(simple_pattern, html)
        
        logging.info(f"Thumbnail aday sayısı: {len(matches_low)}")

        for url in matches_low:
            if url not in seen_urls:
                results.append((url, "Thumbnail", "Thumbnail"))
                seen_urls.add(url)

        return results

    def _prepare_download_folder(self, query: str):
        safe_query = "".join([c for c in query if c.isalnum() or c in (' ', '-', '_')]).strip()
        folder_path = os.path.join(self.download_folder, safe_query)
        if not os.path.exists(folder_path):
            os.makedirs(folder_path)
        self.current_download_path = folder_path

    def _download_image(self, url: str, prefix: str, index: int, res_info: str) -> bool:
        try:
            logging.info(f"İndiriliyor {res_info}: {url}")
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            img_data = response.content
            
            parsed_url = urlparse(url)
            ext = os.path.splitext(parsed_url.path)[1]
            if not ext or len(ext) > 5:
                content_type = response.headers.get('Content-Type', '')
                if 'jpeg' in content_type: ext = '.jpg'
                elif 'png' in content_type: ext = '.png'
                elif 'webp' in content_type: ext = '.webp'
                else: ext = ".jpg"
                
            filename = f"{prefix}_{index}{ext}"
            file_path = os.path.join(self.current_download_path, filename)

            with open(file_path, 'wb') as f:
                f.write(img_data)
            return True
        except Exception as e:
            logging.warning(f"Hata ({url}): {e}")
            return False

    # -------------------------------------------------------------------------
    # WEB ARAMA VE İÇERİK ÇEKME BÖLÜMÜ
    # -------------------------------------------------------------------------
    def search_web_urls(self, query: str, num_results: int = 10) -> List[str]:
        """
        Google web aramasında çıkan sonuçların URL'lerini toplar.
        id="rso" bloğunu baz alır.
        """
        logging.info(f"WEB MODU: '{query}' için web siteleri aranıyor...")
        
        html_content = self._get_page_content(query, is_image_mode=False, num=num_results)
        
        if not html_content:
            return []

        soup = BeautifulSoup(html_content, "html.parser")
        urls = []
        seen_domains = set()

        # ÖNERİLEN YÖNTEM: id="rso" (Results Section Object)
        # Google arama sonuçlarının ana kapsayıcısı genellikle bu ID'ye sahiptir.
        rso_div = soup.find(id="rso")

        if rso_div:
            logging.info("Ana sonuç bloğu (id='rso') bulundu, ayrıştırılıyor...")
            # rso içindeki tüm bağlantıları tarıyoruz, ancak sadece 'h3' başlığı içerenleri alıyoruz.
            # Bu sayede "Benzer sorular", "Navigasyon" vb. linkleri eliyoruz.
            all_links = rso_div.find_all('a')
            
            for anchor in all_links:
                # Linkin içinde bir başlık (h3) var mı? Genelde arama sonuçları h3 ile sunulur.
                has_heading = anchor.find('h3') or anchor.find('div', role='heading')
                
                if has_heading:
                    href = anchor.get('href')
                    if self._is_valid_url(href, seen_domains):
                        urls.append(href)
                        seen_domains.add(self._get_domain(href))
        else:
            logging.warning("id='rso' bulunamadı. Alternatif 'div.g' taraması yapılıyor...")
            # Fallback: Eski yöntem (div.g)
            results = soup.select('div.g')
            for result in results:
                link_tag = result.select_one('a')
                if link_tag:
                    href = link_tag.get('href')
                    if self._is_valid_url(href, seen_domains):
                        urls.append(href)
                        seen_domains.add(self._get_domain(href))

        # Listeyi istenen sayıya kırp
        final_urls = urls[:num_results]
        logging.info(f"Web Araması Tamamlandı: {len(final_urls)} adet URL bulundu.")
        return final_urls

    def _get_domain(self, url: str) -> str:
        try:
            return urlparse(url).netloc
        except:
            return ""

    def _is_valid_url(self, href: Optional[str], seen_domains: set) -> bool:
        if not href:
            return False
        if not href.startswith('http'):
            return False
        if 'google.com' in href:
            return False
        
        # Aynı domainden tekrar tekrar link alma (çeşitlilik için)
        domain = self._get_domain(href)
        if domain in seen_domains:
            return False
            
        return True

    def extract_site_content(self, url: str) -> Dict:
        """
        Verilen URL'ye gider ve başlık (h1) ile paragrafları (p) çeker.
        """
        try:
            # Sitelere bot olarak yakalanmamak için header kullanıyoruz
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, "html.parser")
            
            # Sayfa Başlığı (Title Tag)
            page_title = soup.title.string.strip() if soup.title else "Başlık Yok"
            
            # H1 Etiketleri (Ana Başlıklar)
            h1_tags = [h1.get_text(strip=True) for h1 in soup.find_all('h1')]
            
            # Paragraflar (İçerik) - Boş olmayanları al
            paragraphs = [p.get_text(strip=True) for p in soup.find_all('p') if p.get_text(strip=True)]
            
            return {
                "status": "success",
                "url": url,
                "title": page_title,
                "h1": h1_tags,
                "paragraphs": paragraphs
            }
            
        except Exception as e:
            return {
                "status": "error",
                "url": url,
                "error": str(e)
            }

    def _get_page_content(self, query: str, is_image_mode: bool = False, num: int = 10) -> Optional[str]:
        """Ortak istek fonksiyonu."""
        params = {
            "q": query,
            "hl": "tr",
            "gl": "tr"
        }
        
        if is_image_mode:
            params["tbm"] = "isch"
        else:
            params["num"] = num + 5

        try:
            response = requests.get(self.base_url, params=params, headers=self.headers, timeout=10)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            logging.error(f"İstek hatası: {e}")
            return None

if __name__ == "__main__":
    tool = GoogleSearchTool()
    
    # --- AYARLAR ---
    arama_sorgusu = "Boran Toktay"
    resim_sayisi = 200
    web_sonuc_sayisi = 3  # Demo için sayıyı az tuttum
    
    # 1. ADIM: Resimleri İndir
    print(f"\n--- {arama_sorgusu} için GÖRSEL Arama Başlıyor ---")
    tool.search_and_download_images(arama_sorgusu, num_images=resim_sayisi)
    
   