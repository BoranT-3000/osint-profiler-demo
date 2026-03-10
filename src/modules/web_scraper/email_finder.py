import re
import requests
from bs4 import BeautifulSoup
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

class EmailFinder:
    """Find email addresses using Google search"""
    
    def __init__(self):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        logger.info("✅ Email Finder initialized")
    
    def find_emails(self, name: str, limit: int = 5) -> list[str]:
        """
        Search for email addresses associated with a name
        
        Args:
            name: Person's full name
            limit: Maximum number of search result pages
        
        Returns:
            List of found email addresses
        """
        logger.info(f"🔍 Searching emails for: {name}")
        
        # Google search query
        queries = [
            f'"{name}" email',
            f'"{name}" @gmail.com',
            f'"{name}" @outlook.com',
            f'"{name}" contact'
        ]
        
        emails = set()
        
        for query in queries:
            found = self._search_google(query, limit=2)
            emails.update(found)
        
        emails_list = list(emails)
        logger.info(f"✅ Found {len(emails_list)} unique email addresses")
        
        return emails_list
    
    def _search_google(self, query: str, limit: int = 2) -> set:
        """Search Google and extract emails from results"""
        
        emails = set()
        
        try:
            # Google search URL
            search_url = f"https://www.google.com/search?q={requests.utils.quote(query)}"
            
            response = requests.get(search_url, headers=self.headers, timeout=10)
            
            if response.status_code != 200:
                logger.warning(f"Google search failed: HTTP {response.status_code}")
                return emails
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract all text
            text = soup.get_text()
            
            # Find emails using regex
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            found_emails = re.findall(email_pattern, text)
            
            # Filter out common false positives
            for email in found_emails:
                if self._is_valid_email(email):
                    emails.add(email)
            
            logger.debug(f"Found {len(emails)} emails from search")
        
        except Exception as e:
            logger.warning(f"Search failed: {e}")
        
        return emails
    
    def _is_valid_email(self, email: str) -> bool:
        """Filter out invalid or generic emails"""
        
        # Exclude common false positives
        exclude_domains = [
            'example.com',
            'test.com',
            'google.com',
            'facebook.com',
            'schema.org'
        ]
        
        email_lower = email.lower()
        
        for domain in exclude_domains:
            if domain in email_lower:
                return False
        
        # Must have reasonable length
        if len(email) < 5 or len(email) > 254:
            return False
        
        return True