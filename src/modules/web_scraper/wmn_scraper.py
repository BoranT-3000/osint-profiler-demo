from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import requests
from bs4 import BeautifulSoup
import time
from pathlib import Path
from src.utils.logger import setup_logger
from src.utils.config import Config

logger = setup_logger(__name__)

class WhatsMyNameScraper:
    """
    WhatsMyName.me username search tool with content extraction
    """
    
    def __init__(self, headless: bool = True):
        chrome_options = Options()
        if headless:
            chrome_options.add_argument('--headless=new')
        
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_argument("window-size=1280,800")
        
        chrome_options.add_argument(
            'user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        )

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # Anti-detection
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => false});")
        
        logger.info("🤖 WhatsMyName Scraper initialized")

    def search_username(self, username: str, wait_time: int = 40) -> list[str]:
        """
        Search username on WhatsMyName.me and collect profile links
        
        Args:
            username: Username to search
            wait_time: Seconds to wait for scan completion (default: 40)
        
        Returns:
            List of found profile URLs
        """
        target_url = "https://whatsmyname.me/"
        logger.info(f"🌐 Searching '{username}' on WhatsMyName.me")
        
        try:
            self.driver.get(target_url)
            
            # 1. Enter username
            input_box = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.ID, "username-input"))
            )
            input_box.clear()
            input_box.send_keys(username)
            logger.info(f"⌨️  Username entered: {username}")

            # 2. Click search button
            search_btn = self.driver.find_element(By.ID, "search-button")
            search_btn.click()
            logger.info(f"🚀 Search started, waiting {wait_time} seconds...")

            # 3. Wait for results (progressive update)
            time.sleep(wait_time)

            # 4. Collect FOUND links
            found_elements = self.driver.find_elements(By.CSS_SELECTOR, "#results-container a")
            
            potential_links = set()
            for elem in found_elements:
                url = elem.get_attribute("href")
                
                # Filter valid URLs
                if url and url.startswith("http") and "whatsmyname" not in url:
                    potential_links.add(url)

            logger.info(f"🔍 Found {len(potential_links)} potential profile links")
            return list(potential_links)

        except Exception as e:
            logger.error(f"❌ WhatsMyName search failed: {e}")
            return []

    def verify_and_extract_content(self, links: list[str]) -> list[dict]:
        """
        Verify links and extract content from each page
        
        Args:
            links: List of URLs to verify and scrape
        
        Returns:
            List of dicts with url, status, title, and content
        """
        logger.info(f"🕵️  Verifying and extracting content from {len(links)} links...")
        
        results = []
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }

        for i, url in enumerate(links, 1):
            try:
                logger.debug(f"[{i}/{len(links)}] Checking: {url[:60]}...")
                
                response = requests.get(url, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    # Extract content
                    soup = BeautifulSoup(response.content, 'html.parser')
                    
                    # Remove unwanted elements
                    for tag in soup(["script", "style", "nav", "footer", "header"]):
                        tag.decompose()
                    
                    # Get title
                    title = soup.find('title')
                    title_text = title.get_text().strip() if title else "No title"
                    
                    # Get text content
                    text = soup.get_text()
                    
                    # Clean text
                    lines = (line.strip() for line in text.splitlines())
                    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                    content = '\n'.join(chunk for chunk in chunks if chunk)
                    
                    # Limit content size
                    content = content[:10000]  # Max 10k chars
                    
                    results.append({
                        "url": url,
                        "status": "active",
                        "status_code": 200,
                        "title": title_text,
                        "content": content,
                        "content_length": len(content)
                    })
                    
                    logger.info(f"  ✅ Active: {url[:60]} ({len(content)} chars)")
                
                elif response.status_code == 404:
                    logger.debug(f"  ❌ Dead: {url[:60]} (404)")
                
                else:
                    # Include non-200 responses too (might still be valid)
                    results.append({
                        "url": url,
                        "status": "restricted",
                        "status_code": response.status_code,
                        "title": "Access restricted",
                        "content": f"Status code: {response.status_code}",
                        "content_length": 0
                    })
                    logger.debug(f"  ⚠️  Status {response.status_code}: {url[:60]}")
            
            except requests.exceptions.Timeout:
                logger.warning(f"  ⏱️  Timeout: {url[:60]}")
            except Exception as e:
                logger.warning(f"  ⚠️  Error: {url[:60]} - {str(e)[:50]}")
        
        logger.info(f"✅ Verified {len(results)} links with content")
        return results

    def save_results(self, username: str, results: list[dict]) -> str:
        """
        Save results to TXT file
        
        Args:
            username: Target username
            results: List of result dicts
        
        Returns:
            Path to saved file
        """
        output_dir = Path("data/reports")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        filename = output_dir / f"{username}_wmn_report.txt"
        
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"=== WHATSMYNAME REPORT ===\n")
            f.write(f"Username: {username}\n")
            f.write(f"Date: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Total Links: {len(results)}\n")
            f.write("=" * 50 + "\n\n")
            
            for i, result in enumerate(results, 1):
                f.write(f"[{i}] {result['url']}\n")
                f.write(f"    Status: {result['status']} ({result['status_code']})\n")
                f.write(f"    Title: {result['title']}\n")
                f.write(f"    Content Length: {result['content_length']} chars\n")
                f.write(f"\n    Content Preview:\n")
                f.write(f"    {result['content'][:500]}\n")
                f.write("-" * 50 + "\n\n")
        
        logger.info(f"💾 Report saved: {filename}")
        return str(filename)

    def close(self):
        """Close browser"""
        if hasattr(self, 'driver'):
            self.driver.quit()
            logger.info("🔴 Browser closed")


# # ==================== STANDALONE TEST ====================

# if __name__ == "__main__":
#     TARGET_USERNAME = "elonmusk"
    
#     scraper = WhatsMyNameScraper(headless=False)  # False = see browser
    
#     try:
#         # 1. Search username
#         raw_links = scraper.search_username(TARGET_USERNAME, wait_time=30)
        
#         if raw_links:
#             # 2. Verify and extract content
#             results = scraper.verify_and_extract_content(raw_links)
            
#             # 3. Save report
#             if results:
#                 scraper.save_results(TARGET_USERNAME, results)
#             else:
#                 logger.warning("No valid links found")
#         else:
#             logger.warning("No links found in search")
            
#     finally:
#         scraper.close()