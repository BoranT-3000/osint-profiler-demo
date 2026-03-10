import requests
from bs4 import BeautifulSoup
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

class ContentFetcher:
    """Fetch and extract text content from web URLs"""
    
    def __init__(self):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
        }
        logger.info("✅ Content Fetcher initialized")
    
    def fetch_all(self, urls: list[str]) -> list[dict]:
        """
        Fetch content from multiple URLs
        
        Args:
            urls: List of URLs to fetch
        
        Returns:
            List of dicts with url and extracted content
        """
        logger.info(f"🌐 Fetching content from {len(urls)} URLs...")
        
        results = []
        
        for url in urls:
            result = self.fetch_single(url)
            if result:
                results.append(result)
        
        logger.info(f"✅ Fetched {len(results)}/{len(urls)} URLs successfully")
        return results
    
    def fetch_single(self, url: str) -> dict | None:
        """
        Fetch and extract content from a single URL
        
        Args:
            url: URL to fetch
        
        Returns:
            Dict with url, title, and content
        """
        try:
            logger.debug(f"Fetching: {url}")
            response = requests.get(url, headers=self.headers, timeout=10)
            
            if response.status_code != 200:
                logger.warning(f"HTTP {response.status_code}: {url}")
                return None
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style", "nav", "footer", "header"]):
                script.decompose()
            
            # Extract title
            title = soup.find('title')
            title_text = title.get_text().strip() if title else "No title"
            
            # Extract text
            text = soup.get_text()
            
            # Clean up text
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            return {
                "url": url,
                "title": title_text,
                "content": text[:10000],  # Limit to 10k chars
                "status": "success"
            }
        
        except requests.exceptions.Timeout:
            logger.warning(f"⏱️ Timeout: {url}")
            return None
        except Exception as e:
            logger.warning(f"✗ Failed to fetch {url}: {e}")
            return None