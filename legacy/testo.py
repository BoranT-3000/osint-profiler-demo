"""
═══════════════════════════════════════════════════════════════════════════════
OSINT PSYCHOLOGICAL PROFILER - COMPLETE UNIFIED VERSION
All scrapers + AI agents + Streamlit UI in one file
═══════════════════════════════════════════════════════════════════════════════
"""

import streamlit as st
import os
import json
import time
import base64
import re
import requests
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from urllib.parse import quote, urlparse, parse_qs
import logging
import sys

# Selenium
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# BeautifulSoup
from bs4 import BeautifulSoup

# LangChain
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage

# PDF Generation
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib import colors

# Database
import sqlite3

# Environment
from dotenv import load_dotenv

# ═══════════════════════════════════════════════════════════════════════════════
# LOGGING SETUP
# ═══════════════════════════════════════════════════════════════════════════════

def setup_logger(name: str, level=logging.INFO):
    """Setup logger"""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    if logger.handlers:
        return logger
    
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    
    formatter = logging.Formatter(
        '%(asctime)s | %(name)s | %(levelname)s | %(message)s',
        datefmt='%H:%M:%S'
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    
    return logger

logger = setup_logger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

load_dotenv()

class Config:
    """Application configuration"""
    GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')

    BASE_DIR = Path(__file__).parent
    DATA_DIR = BASE_DIR / 'data'
    IMAGES_DIR = DATA_DIR / 'images'
    PROFILES_DIR = DATA_DIR / 'profiles'
    REPORTS_DIR = DATA_DIR / 'reports'
    DB_PATH = str(DATA_DIR / 'osint_profiler.db')

    MAX_CONTENT_LENGTH = 1000  # Chars per web page
    MAX_ITEMS_PER_BATCH = 10   # Items per batch

    @classmethod
    def setup_directories(cls):
        """Create necessary directories"""
        cls.DATA_DIR.mkdir(exist_ok=True)
        cls.IMAGES_DIR.mkdir(exist_ok=True)
        cls.PROFILES_DIR.mkdir(exist_ok=True)
        cls.REPORTS_DIR.mkdir(exist_ok=True)

Config.setup_directories()

# ═══════════════════════════════════════════════════════════════════════════════
# DATABASE MANAGER
# ═══════════════════════════════════════════════════════════════════════════════

class DatabaseManager:
    """SQLite database manager"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or Config.DB_PATH
        self.init_database()
        logger.info(f"✅ Database initialized: {self.db_path}")

    def init_database(self):
        """Create tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_name TEXT NOT NULL,
                username TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                status TEXT,
                data_json TEXT,
                pdf_path TEXT
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service_name TEXT UNIQUE,
                api_key TEXT,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ai_models (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_id TEXT UNIQUE,
                model_name TEXT,
                model_type TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        conn.commit()
        conn.close()

    def save_profile(self, data: dict) -> int:
        """Save profile"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT INTO profiles (target_name, username, status, data_json, pdf_path)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            data.get('target_name'),
            data.get('username'),
            data.get('status'),
            json.dumps(data, default=str),
            data.get('pdf_path')
        ))

        profile_id = cursor.lastrowid
        conn.commit()
        conn.close()

        logger.info(f"💾 Saved profile: {data.get('target_name')} (ID: {profile_id})")
        return profile_id

    def get_all_profiles(self) -> list:
        """Get all profiles"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute('''
            SELECT id, target_name, username, timestamp, status, pdf_path
            FROM profiles
            ORDER BY timestamp DESC
        ''')

        profiles = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return profiles

    def get_profile_by_id(self, profile_id: int) -> dict:
        """Get profile by ID"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM profiles WHERE id = ?', (profile_id,))
        row = cursor.fetchone()

        if not row:
            conn.close()
            return None

        profile_data = json.loads(row['data_json'])
        conn.close()

        return profile_data

    def save_api_key(self, service: str, api_key: str):
        """Save API key"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO api_keys (service_name, api_key, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
        ''', (service, api_key))

        conn.commit()
        conn.close()
        logger.info(f"🔑 Saved API key: {service}")

    def get_api_key(self, service: str) -> str:
        """Get API key"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('SELECT api_key FROM api_keys WHERE service_name = ?', (service,))
        row = cursor.fetchone()

        conn.close()
        return row[0] if row else None

    def add_model(self, model_id: str, model_name: str, model_type: str = "groq"):
        """Add new AI model"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO ai_models (model_id, model_name, model_type)
            VALUES (?, ?, ?)
        ''', (model_id, model_name, model_type))

        conn.commit()
        conn.close()
        logger.info(f"✅ Added model: {model_name}")

    def get_all_models(self, model_type: str = "groq") -> list:
        """Get all models"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute('SELECT * FROM ai_models WHERE model_type = ?', (model_type,))
        models = [dict(row) for row in cursor.fetchall()]

        conn.close()
        return models

    def delete_model(self, model_id: str):
        """Delete model"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('DELETE FROM ai_models WHERE model_id = ?', (model_id,))

        conn.commit()
        conn.close()

db_manager = DatabaseManager()

# ═══════════════════════════════════════════════════════════════════════════════
# WHATSMYNAME SCRAPER
# ═══════════════════════════════════════════════════════════════════════════════

class WhatsMyNameScraper:
    """WhatsMyName.me username search"""
    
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
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => false});")
        
        logger.info("🤖 WhatsMyName Scraper initialized")

    def search_username(self, username: str, wait_time: int = 40) -> list[str]:
        """Search username"""
        target_url = "https://whatsmyname.me/"
        logger.info(f"🌐 Searching '{username}' on WhatsMyName.me")
        
        try:
            self.driver.get(target_url)
            
            input_box = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.ID, "username-input"))
            )
            input_box.clear()
            input_box.send_keys(username)
            logger.info(f"⌨️  Username entered: {username}")

            search_btn = self.driver.find_element(By.ID, "search-button")
            search_btn.click()
            logger.info(f"🚀 Search started, waiting {wait_time} seconds...")

            time.sleep(wait_time)

            found_elements = self.driver.find_elements(By.CSS_SELECTOR, "#results-container a")
            
            potential_links = set()
            for elem in found_elements:
                url = elem.get_attribute("href")
                if url and url.startswith("http") and "whatsmyname" not in url:
                    potential_links.add(url)

            logger.info(f"🔍 Found {len(potential_links)} potential profile links")
            return list(potential_links)

        except Exception as e:
            logger.error(f"❌ WhatsMyName search failed: {e}")
            return []

    def verify_and_extract_content(self, links: list[str]) -> list[dict]:
        """Verify links and extract content"""
        logger.info(f"🕵️  Verifying {len(links)} links...")
        
        results = []
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

        for i, url in enumerate(links, 1):
            try:
                logger.debug(f"[{i}/{len(links)}] Checking: {url[:60]}...")
                
                response = requests.get(url, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    soup = BeautifulSoup(response.content, 'html.parser')
                    
                    for tag in soup(["script", "style", "nav", "footer", "header"]):
                        tag.decompose()
                    
                    title = soup.find('title')
                    title_text = title.get_text().strip() if title else "No title"
                    
                    text = soup.get_text()
                    lines = (line.strip() for line in text.splitlines())
                    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                    content = '\n'.join(chunk for chunk in chunks if chunk)
                    
                    content = content[:Config.MAX_CONTENT_LENGTH]
                    
                    results.append({
                        "url": url,
                        "status": "active",
                        "status_code": 200,
                        "title": title_text,
                        "content": content,
                        "content_length": len(content)
                    })
                    
                    logger.info(f"  ✅ Active: {url[:60]}")
            
            except requests.exceptions.Timeout:
                logger.warning(f"  ⏱️  Timeout: {url[:60]}")
            except Exception as e:
                logger.warning(f"  ⚠️  Error: {url[:60]} - {str(e)[:50]}")
        
        logger.info(f"✅ Verified {len(results)} active links")
        return results

    def close(self):
        """Close browser"""
        if hasattr(self, 'driver'):
            self.driver.quit()
            logger.info("🔴 Browser closed")

# ═══════════════════════════════════════════════════════════════════════════════
# INSTANTUSERNAME SCRAPER
# ═══════════════════════════════════════════════════════════════════════════════

class InstantUsernameScraper:
    """InstantUsername.com username search"""
    
    def __init__(self, headless: bool = True):
        chrome_options = Options()
        if headless:
            chrome_options.add_argument('--headless=new')
        
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_argument("window-size=1280,800")
        chrome_options.add_argument(
            'user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        )

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => false});")
        
        logger.info("⚡ InstantUsername Scraper initialized")

    def search_username(self, username: str, wait_time: int = 15) -> list[dict]:
        """Search username"""
        target_url = "https://instantusername.com/"
        logger.info(f"🌐 Searching '{username}' on InstantUsername.com")
        
        try:
            self.driver.get(target_url)
            
            # Find input and submit
            input_box = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, "user-search-input"))
            )
            input_box.clear()
            input_box.send_keys(username)
            logger.info(f"⌨️  Username entered: {username}")

            # Submit form
            input_box.submit()
            logger.info(f"🚀 Search started, waiting {wait_time} seconds...")

            time.sleep(wait_time)

            results = []
            
            # Find categories
            categories = self.driver.find_elements(By.CSS_SELECTOR, "div[class*='_category']")
            logger.info(f"📂 Found {len(categories)} categories")

            for cat_elem in categories:
                try:
                    # Get category name
                    h2 = cat_elem.find_element(By.TAG_NAME, "h2")
                    category_name = h2.get_text().strip()
                    
                    # Get links (max 5 per category)
                    links = cat_elem.find_elements(By.TAG_NAME, "a")
                    
                    for link in links[:5]:
                        try:
                            url = link.get_attribute("href")
                            title = link.get_text().strip()
                            
                            # Check if available/taken
                            classes = link.get_attribute("class")
                            is_available = "available" in classes if classes else False
                            status = "available" if is_available else "taken"
                            
                            if url:
                                results.append({
                                    "platform": category_name,
                                    "url": url,
                                    "title": title,
                                    "status": status
                                })
                        except:
                            continue
                
                except Exception as e:
                    logger.warning(f"Category parsing failed: {e}")
                    continue

            logger.info(f"✅ Found {len(results)} platform results")
            return results

        except Exception as e:
            logger.error(f"❌ InstantUsername search failed: {e}")
            return []

    def close(self):
        """Close browser"""
        if hasattr(self, 'driver'):
            self.driver.quit()
            logger.info("🔴 Browser closed")

# ═══════════════════════════════════════════════════════════════════════════════
# DUCKDUCKGO SCRAPER
# ═══════════════════════════════════════════════════════════════════════════════

class DuckDuckGoScraper:
    """DuckDuckGo web search scraper"""
    
    def __init__(self):
        self.base_url = "https://duckduckgo.com/html/"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://duckduckgo.com/',
            'Accept': 'text/html,application/xhtml+xml'
        }
        logger.info("🦆 DuckDuckGo Scraper initialized")

    def search(self, query: str, num_results: int = 10) -> list[str]:
        """Search DuckDuckGo"""
        logger.info(f"🦆 Searching DuckDuckGo: '{query}'")
        
        urls = []
        
        try:
            data = {'q': query}
            response = requests.post(
                self.base_url,
                data=data,
                headers=self.headers,
                timeout=10
            )
            
            if response.status_code != 200:
                logger.warning(f"DuckDuckGo status: {response.status_code}")
                return urls
            
            soup = BeautifulSoup(response.content, 'html.parser')
            results = soup.find_all("a", class_="result__a")
            
            logger.info(f"📄 Found {len(results)} raw results")
            
            for result in results[:num_results]:
                try:
                    href = result.get('href')
                    
                    if href and href.startswith('http'):
                        # Sometimes DDG uses uddg parameter
                        if 'uddg=' in href:
                            try:
                                parsed = parse_qs(urlparse(href).query)
                                if 'uddg' in parsed:
                                    href = parsed['uddg'][0]
                            except:
                                pass
                        
                        if href not in urls and 'duckduckgo' not in href:
                            urls.append(href)
                            logger.debug(f"  ✅ {href[:60]}...")
                
                except Exception as e:
                    logger.warning(f"Parse failed: {e}")
                    continue
            
            logger.info(f"✅ Found {len(urls)} DuckDuckGo URLs")
            return urls
        
        except Exception as e:
            logger.error(f"❌ DuckDuckGo search failed: {e}")
            return urls

    def fetch_content(self, urls: list[str]) -> list[dict]:
        """Fetch content from URLs"""
        logger.info(f"📥 Fetching {len(urls)} URLs...")
        
        results = []
        
        for url in urls[:Config.MAX_ITEMS_PER_BATCH]:
            try:
                logger.debug(f"Fetching: {url[:60]}")
                response = requests.get(url, headers=self.headers, timeout=10)
                
                if response.status_code != 200:
                    continue
                
                soup = BeautifulSoup(response.content, 'html.parser')
                
                for script in soup(["script", "style", "nav", "footer", "header"]):
                    script.decompose()
                
                title = soup.find('title')
                title_text = title.get_text().strip() if title else "No title"
                
                text = soup.get_text()
                lines = (line.strip() for line in text.splitlines())
                chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                text = '\n'.join(chunk for chunk in chunks if chunk)
                
                text = text[:Config.MAX_CONTENT_LENGTH]
                
                results.append({
                    "url": url,
                    "title": title_text,
                    "content": text,
                    "status": "success"
                })
                
                logger.info(f"  ✅ {url[:60]}")
            
            except Exception as e:
                logger.warning(f"Failed {url}: {e}")
                continue
        
        logger.info(f"✅ Fetched {len(results)} URLs")
        return results

# ═══════════════════════════════════════════════════════════════════════════════
# GOOGLE SEARCH SCRAPER
# ═══════════════════════════════════════════════════════════════════════════════

class GoogleSearchScraper:
    """Google search scraper"""
    
    def __init__(self, headless: bool = True):
        chrome_options = Options()
        if headless:
            chrome_options.add_argument('--headless=new')
        
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_argument("window-size=1920,1080")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        
        chrome_options.add_argument(
            'user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        )

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => false});")
        
        logger.info("🔍 Google Search Scraper initialized")

    def search(self, query: str, max_results: int = 15) -> list[str]:
        """Search Google and extract URLs"""
        logger.info(f"🔍 Searching Google: '{query}'")
        
        try:
            encoded_query = quote(query)
            search_url = f"https://www.google.com/search?q={encoded_query}&num={max_results}"
            
            self.driver.get(search_url)
            time.sleep(2)
            
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div#search"))
            )
            
            urls = set()
            result_links = self.driver.find_elements(By.CSS_SELECTOR, "a[href]")
            
            for link in result_links:
                try:
                    href = link.get_attribute('href')
                    
                    if (href and 
                        href.startswith('http') and 
                        'google.com' not in href and
                        'youtube.com' not in href and
                        'facebook.com' not in href):
                        
                        urls.add(href)
                        
                        if len(urls) >= max_results:
                            break
                except:
                    continue
            
            urls_list = list(urls)
            logger.info(f"✅ Found {len(urls_list)} URLs")
            return urls_list
        
        except Exception as e:
            logger.error(f"❌ Google search failed: {e}")
            return []
    
    def close(self):
        """Close browser"""
        if hasattr(self, 'driver'):
            self.driver.quit()
            logger.info("🔴 Browser closed")

# ═══════════════════════════════════════════════════════════════════════════════
# EMAIL FINDER
# ═══════════════════════════════════════════════════════════════════════════════

class EmailFinder:
    """Find email addresses"""
    
    def __init__(self):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml',
            'Accept-Language': 'en-US,en;q=0.9'
        }
        logger.info("✅ Email Finder initialized")
    
    def find_emails(self, name: str, limit: int = 3) -> list[str]:
        """Search for email addresses"""
        logger.info(f"🔍 Searching emails for: {name}")
        
        queries = [
            f'"{name}" email',
            f'"{name}" contact email',
            f'"{name}" @gmail.com OR @outlook.com'
        ]
        
        emails = set()
        
        for i, query in enumerate(queries[:limit]):
            logger.debug(f"Query {i+1}/{limit}: {query}")
            found = self._search_google(query)
            emails.update(found)
            time.sleep(2)
        
        emails_list = sorted(list(emails))
        logger.info(f"✅ Found {len(emails_list)} unique emails")
        return emails_list
    
    def _search_google(self, query: str) -> set:
        """Perform Google search for emails"""
        emails = set()
        
        try:
            search_url = f"https://www.google.com/search?q={quote(query)}&num=10"
            response = requests.get(search_url, headers=self.headers, timeout=10)
            
            if response.status_code != 200:
                return emails
            
            soup = BeautifulSoup(response.content, 'html.parser')
            text = soup.get_text()
            
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            found_emails = re.findall(email_pattern, text)
            
            for email in found_emails:
                if self._is_valid_email(email):
                    emails.add(email.lower())
        
        except Exception as e:
            logger.warning(f"Search failed: {e}")
        
        return emails
    
    def _is_valid_email(self, email: str) -> bool:
        """Filter invalid emails"""
        exclude = ['example.com', 'test.com', 'google.com', 'facebook.com', 
                   'schema.org', 'w3.org', 'noreply', 'support@', 'info@', 'admin@']
        
        email_lower = email.lower()
        
        for pattern in exclude:
            if pattern in email_lower:
                return False
        
        if len(email) < 5 or len(email) > 254 or email.count('@') != 1:
            return False
        
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# OLASI E-POSTA ÜRETİCİ + HAVEIBEENPWNED KONTROLÜ
# ═══════════════════════════════════════════════════════════════════════════════
class EmailGuesserAndPwnedChecker:
    """İsim-soyisimden olası e-posta üretir ve HaveIBeenPwned'de kontrol eder"""
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
            "hibp-api-key": ""  # İstersen kendi API key'ini ekleyebilirsin (ücretsiz rate limit var)
        }
        self.pwned_url = "https://haveibeenpwned.com/api/v3/breachedaccount/"
        self.providers = ["gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yandex.com", "protonmail.com", "icloud.com"]
        logger.info("📧 Email Guesser & Pwned Checker başlatıldı")

    def generate_possible_emails(self, full_name: str) -> List[str]:
        """İsimden akla yatkın e-posta kombinasyonları üretir"""
        # Temizlik
        name = re.sub(r'\s+', ' ', full_name.strip()).lower()
        parts = name.split()
        if len(parts) < 2:
            first = parts[0] if parts else "user"
            last = "user"
        else:
            first, last = parts[0], parts[-1]

        patterns = [
            f"{first}{last}",           # borantoktay
            f"{first}.{last}",          # boran.toktay
            f"{first}_{last}",          # boran_toktay
            f"{first}{last[0]}",        # borant
            f"{first}.{last[0]}",       # boran.t
            f"{last}{first}",           # toktayboran
            f"{first[0]}{last}",        # btoktay
            f"{first[0]}.{last}",       # b.toktay
            f"{first}{last}official",   # borantoktayofficial
            f"{first}{last}tr",         # borantoktaytr
        ]

        emails = []
        seen = set()
        for pattern in patterns:
            for provider in self.providers:
                email = f"{pattern}@{provider}"
                if email not in seen:
                    emails.append(email)
                    seen.add(email)
        return emails[:40]  # Çok fazla olmasın diye sınırla

    def check_pwned(self, email: str) -> Dict:
        """HaveIBeenPwned API ile kontrol eder"""
        try:
            # Encode email ama + işaretini koru (HIBP hassas)
            encoded_email = quote(email, safe='')
            url = f"{self.pwned_url}{encoded_email}?truncateResponse=false"
            response = requests.get(url, headers=self.headers, timeout=10)
            
            if response.status_code == 200:
                breaches = response.json()
                breach_names = [b["Name"] for b in breaches]
                return {
                    "email": email,
                    "breached": True,
                    "breach_count": len(breaches),
                    "breaches": breach_names
                }
            elif response.status_code == 404:
                return {
                    "email": email,
                    "breached": False,
                    "breach_count": 0,
                    "breaches": []
                }
            else:
                return {
                    "email": email,
                    "breached": None,
                    "error": f"HTTP {response.status_code}"
                }
        except Exception as e:
            return {
                "email": email,
                "breached": None,
                "error": str(e)
            }

    def check_multiple(self, emails: List[str]) -> List[Dict]:
        """Birden fazla e-postayı sırayla kontrol eder (rate limit için gecikmeli)"""
        results = []
        for email in emails:
            logger.info(f"🔍 Pwned kontrol: {email}")
            result = self.check_pwned(email)
            results.append(result)
            time.sleep(1.6)  # HIBP ücretsiz kullanım için 1500ms bekleme önerisi
        return results

# ═══════════════════════════════════════════════════════════════════════════════
# GOOGLE IMAGES DOWNLOADER
# ═══════════════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════════════════════
# GELİŞMİŞ GOOGLE IMAGES DOWNLOADER (YENİ VERSİYON)
# ═══════════════════════════════════════════════════════════════════════════════
class GoogleImagesDownloader:
    """Gelişmiş Google Görsel İndirme Aracı - Yüksek kaliteli direkt linkler"""
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://www.google.com/"
        }
        self.cookies = {"CONSENT": "YES+cb.20210720-07-p0.en+FX+417"}
        logger.info("🖼️ Gelişmiş Google Images Downloader başlatıldı")

    def download_images(self, query: str, num_images: int = 20) -> List[str]:
        """Google'dan yüksek kaliteli resimleri indirir ve dosya yollarını döndürür"""
        logger.info(f"🖼️ '{query}' için {num_images} görsel indiriliyor...")
        search_url = f"https://www.google.com/search?q={quote(query)}&tbm=isch&hl=tr"
        
        try:
            response = requests.get(
                search_url,
                headers=self.headers,
                cookies=self.cookies,
                timeout=15
            )
            response.raise_for_status()
        except Exception as e:
            logger.error(f"Google Images sayfası alınamadı: {e}")
            return []

        image_data = self._extract_image_urls(response.text)
        logger.info(f"🔍 {len(image_data)} yüksek kaliteli görsel bağlantısı bulundu")

        if not image_data:
            return []

        save_dir = Config.IMAGES_DIR / "google" / query.replace(' ', '_').lower()
        save_dir.mkdir(parents=True, exist_ok=True)

        downloaded_paths = []
        count = 0

        for url, width, height in image_data:
            if count >= num_images:
                break
            try:
                img_resp = requests.get(url, headers=self.headers, timeout=15)
                if img_resp.status_code != 200:
                    continue

                # Uzantı belirleme
                content_type = img_resp.headers.get('Content-Type', '')
                ext = '.jpg'
                if 'png' in content_type: ext = '.png'
                elif 'webp' in content_type: ext = '.webp'
                elif 'gif' in content_type: ext = '.gif'

                filename = f"google_{count+1:03d}_{width}x{height}{ext}"
                filepath = save_dir / filename

                with open(filepath, 'wb') as f:
                    f.write(img_resp.content)

                downloaded_paths.append(str(filepath))
                logger.info(f"✅ İndirildi: {filename} ({width}x{height})")
                count += 1
                time.sleep(0.6)  # Rate limit
            except Exception as e:
                logger.warning(f"İndirme hatası: {url} → {e}")
                continue

        logger.info(f"🎉 Toplam {len(downloaded_paths)} görsel indirildi → {save_dir}")
        return downloaded_paths

    def _extract_image_urls(self, html: str) -> List[Tuple[str, str, str]]:
        """Yüksek çözünürlüklü direkt linkleri çıkarır"""
        results = []
        seen = set()
        pattern = r'\["(https?://[^"]+?)",(\d+),(\d+)\]'
        matches = re.findall(pattern, html)

        for url, height, width in matches:
            try:
                url = bytes(url, "utf-8").decode("unicode_escape")
            except:
                pass
            if "gstatic.com" in url or "google.com" in url or "googleusercontent.com" in url:
                if any(x in url for x in ["encrypted-tbn", "ggpht"]):
                    continue
            if url not in seen and url.startswith("http"):
                results.append((url, width, height))
                seen.add(url)

        return results


# ═══════════════════════════════════════════════════════════════════════════════
# VISUAL ANALYSIS AGENT (GEMINI VISION)
# ═══════════════════════════════════════════════════════════════════════════════

class VisualAnalysisAgent:
    """Gemini Vision for image analysis"""
    
    def __init__(self, model_name: str = "gemini-2.5-flash"):
        self.llm = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=Config.GEMINI_API_KEY,
            temperature=0.3
        )
        logger.info(f"✅ Visual Agent initialized ({model_name})")
    
    def analyze(self, image_paths: list[str], target_name: str) -> dict:
        """Analyze images"""
        
        if not image_paths:
            return {
                "status": "no_images",
                "analysis": "No images provided."
            }
        
        logger.info(f"🔍 Analyzing {len(image_paths)} images...")
        
        image_data = []
        # Take first image
        for img_path in image_paths[:1]:
            try:
                with open(img_path, "rb") as f:
                    image_bytes = f.read()
                    image_data.append({
                        "type": "image_url",
                        "image_url": f"data:image/jpeg;base64,{base64.b64encode(image_bytes).decode()}"
                    })
            except Exception as e:
                logger.warning(f"Failed to load {img_path}: {e}")
        
        if not image_data:
            return {"status": "no_valid_images", "analysis": "Failed to load images."}
        
        prompt = f"""You are a psychologist analyzing a photo of {target_name}.

Provide concise analysis of:
1. Facial expression and emotional state
2. Body language and posture
3. Environmental context
4. Personality indicators (Big Five traits if visible)
5. Key psychological insights

Keep response evidence-based and specific."""

        try:
            message = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    *image_data
                ]
            )
            
            response = self.llm.invoke([message])
            
            logger.info(f"✅ Visual analysis complete")
            
            return {
                "status": "success",
                "analysis": response.content,
                "images_analyzed": len(image_data)
            }
        
        except Exception as e:
            logger.error(f"Gemini Vision failed: {e}")
            return {"status": "error", "error": str(e)}

# ═══════════════════════════════════════════════════════════════════════════════
# PSYCHOLOGY PROFILER (GROQ)
# ═══════════════════════════════════════════════════════════════════════════════

class PsychologyProfiler:
    """Groq LLM for psychological profiling"""
    
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.llm = ChatGroq(
            api_key=Config.GROQ_API_KEY,
            model=model_name,
            temperature=0.7,
            max_retries=2
        )
        logger.info(f"✅ Psychology Profiler initialized ({model_name})")
    
    def analyze(self, web_content: list, visual_analysis: dict, target_name: str) -> dict:
        """Generate psychological profile"""
        logger.info(f"🧠 Generating profile for {target_name}...")
        
        # Combine web content
        if web_content:
            combined_text = "\n\n".join([
                f"Source: {item.get('title', 'Unknown')}\n{item.get('content', '')[:500]}"
                for item in web_content[:5]
            ])
        else:
            combined_text = "No web content available."
        
        visual_text = visual_analysis.get('analysis', 'No visual analysis.')
        
        prompt = f"""You are an expert psychologist. Create a comprehensive psychological profile for {target_name}.

**Visual Analysis:**
{visual_text}

**Web Content & Online Presence:**
{combined_text}

Provide:

1. **Big Five Personality Traits** (1-10 scale):
   - Openness:
   - Conscientiousness:
   - Extraversion:
   - Agreeableness:
   - Neuroticism:

2. **Behavioral Patterns**:
   - Communication style
   - Social behavior
   - Decision-making approach

3. **Key Psychological Insights**:
   - Strengths
   - Potential areas for growth
   - Behavioral indicators

Be specific and evidence-based in your analysis."""

        try:
            response = self.llm.invoke([HumanMessage(content=prompt)])
            
            logger.info("✅ Profile generated")
            
            return {
                "status": "success",
                "profile": response.content
            }
        
        except Exception as e:
            logger.error(f"Profile generation failed: {e}")
            return {"status": "error", "error": str(e)}

# ═══════════════════════════════════════════════════════════════════════════════
# PDF REPORT GENERATOR
# ═══════════════════════════════════════════════════════════════════════════════

class ReportGenerator:
    """Generate PDF reports"""
    
    def __init__(self):
        self.styles = getSampleStyleSheet()
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#1f77b4'),
            spaceAfter=30,
            alignment=1
        )
        logger.info("✅ Report Generator initialized")
    
    def create(self, data: dict) -> str:
        """Create PDF report"""
        logger.info(f"📄 Generating PDF for {data['target_name']}")
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{data['target_name'].replace(' ', '_')}_{timestamp}.pdf"
        filepath = Config.PROFILES_DIR / filename
        
        doc = SimpleDocTemplate(str(filepath), pagesize=A4)
        story = []
        
        # Title
        title = Paragraph(f"OSINT Report<br/>{data['target_name']}", self.title_style)
        story.append(title)
        story.append(Spacer(1, 0.3*inch))
        
        # Metadata
        meta_data = [
            ["Date", datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
            ["Target", data['target_name']],
            ["Username", data.get('username', 'N/A')],
            ["Emails Found", str(len(data.get('emails_found', [])))],
            ["Profiles Found", str(len(data.get('whatsmyname_profiles', [])))]
        ]
        
        meta_table = Table(meta_data, colWidths=[2.5*inch, 4*inch])
        meta_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.lightgrey),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(meta_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Psychology Profile
        if data.get('psychological_profile', {}).get('profile'):
            story.append(Paragraph("🧠 Psychological Profile", self.styles['Heading2']))
            story.append(Spacer(1, 0.2*inch))
            
            profile_text = data['psychological_profile']['profile']
            for para in profile_text.split('\n\n'):
                if para.strip():
                    story.append(Paragraph(para.strip(), self.styles['Normal']))
                    story.append(Spacer(1, 0.1*inch))
        
        doc.build(story)
        
        logger.info(f"✅ PDF: {filepath}")
        return str(filepath)

# ═══════════════════════════════════════════════════════════════════════════════
# MAIN ANALYSIS FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

def run_full_analysis(
    target_name: str,
    image_paths: list,
    username: str = None,
    search_emails: bool = True,
    google_search: bool = True,
    google_images: bool = True,
    whatsmyname: bool = True,
    instantusername: bool = True,
    duckduckgo: bool = True,
    num_images: int = 20,
    num_web: int = 10,
    wait_time: int = 40,
    groq_model: str = "llama-3.3-70b-versatile",
    gemini_model: str = "gemini-2.5-flash"
) -> dict:
    """Run complete analysis"""
    
    logger.info(f"🚀 Starting analysis for: {target_name}")
    
    result = {
        "target_name": target_name,
        "username": username,
        "image_paths": image_paths,
        "emails_found": [],
        "whatsmyname_profiles": [],
        "instantusername_profiles": [],
        "google_results": [],
        "duckduckgo_results": [],
        "google_images": [],
        "visual_analysis": {},
        "psychological_profile": {},
        "status": "in_progress"
    }
    
    # 1. EMAIL SEARCH
    if search_emails:
        try:
            logger.info("📧 Searching emails...")
            email_finder = EmailFinder()
            emails = email_finder.find_emails(target_name)
            result["emails_found"] = emails
            logger.info(f"✅ Found {len(emails)} emails")
        except Exception as e:
            logger.error(f"Email search failed: {e}")

        # 2.5. OLASI E-POSTA ÜRETİMİ + HAVEIBEENPWNED KONTROLÜ
        try:
            logger.info("📧 Olası e-posta adresleri üretiliyor ve Pwned kontrolü yapılıyor...")
            email_guesser = EmailGuesserAndPwnedChecker()
            possible_emails = email_guesser.generate_possible_emails(target_name)
            pwned_results = email_guesser.check_multiple(possible_emails)
            
            # Sadece breach olanları veya muhtemel olanları sakla
            relevant_results = [r for r in pwned_results if r["breached"] or "gmail.com" in r["email"] or "hotmail.com" in r["email"]]
            result["possible_emails_pwned"] = relevant_results[:20]  # En fazla 20 göster
            
            logger.info(f"✅ {len(relevant_results)} olası e-posta kontrol edildi")
        except Exception as e:
            logger.error(f"Pwned checker hatası: {e}")
            result["possible_emails_pwned"] = []

    # 2. GELİŞMİŞ GOOGLE IMAGES
    if google_images:
        try:
            logger.info(f"🖼️ Gelişmiş Google görsel indirme başlatılıyor...")
            img_downloader = GoogleImagesDownloader()
            google_images_paths = img_downloader.download_images(target_name, num_images=num_images)
            result["google_images"] = google_images_paths
            logger.info(f"✅ {len(google_images_paths)} yüksek kaliteli görsel indirildi")
        except Exception as e:
            logger.error(f"Google Images indirme hatası: {e}")
            result["google_images"] = []
    
    # 3. WHATSMYNAME SEARCH
    if whatsmyname and username:
        try:
            logger.info(f"🔍 WhatsMyName search...")
            wmn_scraper = WhatsMyNameScraper(headless=True)
            links = wmn_scraper.search_username(username, wait_time=wait_time)
            
            if links:
                profiles = wmn_scraper.verify_and_extract_content(links)
                result["whatsmyname_profiles"] = profiles
                logger.info(f"✅ Found {len(profiles)} active profiles")
            
            wmn_scraper.close()
        except Exception as e:
            logger.error(f"WhatsMyName search failed: {e}")
    
    # 4. INSTANTUSERNAME SEARCH
    if instantusername and username:
        try:
            logger.info(f"⚡ InstantUsername search...")
            iu_scraper = InstantUsernameScraper(headless=True)
            platforms = iu_scraper.search_username(username, wait_time=10)
            
            if platforms:
                result["instantusername_profiles"] = platforms
                logger.info(f"✅ Found {len(platforms)} platform matches")
            
            iu_scraper.close()
        except Exception as e:
            logger.error(f"InstantUsername search failed: {e}")
    
    # 5. GOOGLE SEARCH
    if google_search:
        try:
            logger.info(f"🔍 Google searching...")
            google_scraper = GoogleSearchScraper(headless=True)
            urls = google_scraper.search(target_name, max_results=num_web)
            
            if urls:
                # Fetch content from each URL
                for url in urls:
                    try:
                        response = requests.get(url, timeout=10)
                        if response.status_code == 200:
                            soup = BeautifulSoup(response.content, 'html.parser')
                            
                            for script in soup(["script", "style"]):
                                script.decompose()
                            
                            title = soup.find('title')
                            title_text = title.get_text().strip() if title else "No title"
                            
                            text = soup.get_text()
                            lines = (line.strip() for line in text.splitlines())
                            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                            content = '\n'.join(chunk for chunk in chunks if chunk)
                            content = content[:Config.MAX_CONTENT_LENGTH]
                            
                            result["google_results"].append({
                                "url": url,
                                "title": title_text,
                                "content": content
                            })
                    except:
                        continue
            
            google_scraper.close()
            logger.info(f"✅ Google fetched {len(result['google_results'])} pages")
        except Exception as e:
            logger.error(f"Google search failed: {e}")
    
    # 6. DUCKDUCKGO SEARCH
    if duckduckgo:
        try:
            logger.info(f"🦆 DuckDuckGo search...")
            ddg_scraper = DuckDuckGoScraper()
            urls = ddg_scraper.search(target_name, num_results=num_web)
            
            if urls:
                contents = ddg_scraper.fetch_content(urls)
                result["duckduckgo_results"] = contents
                logger.info(f"✅ DuckDuckGo fetched {len(contents)} pages")
        except Exception as e:
            logger.error(f"DuckDuckGo search failed: {e}")
    
    # ===================================================================
    # 7. VISUAL ANALYSIS - Kullanıcı seçimine göre resim analizi
    # ===================================================================
    all_available_images = image_paths + result.get("google_images", [])
    
    # Kullanıcı sonuç sayfasında seçim yaptıysa onu kullan
    if 'selected_analysis_images' in st.session_state:
        images_to_analyze = st.session_state.selected_analysis_images
        logger.info(f"👤 Kullanıcı seçimine göre {len(images_to_analyze)} resim analiz edilecek")
    else:
        # Eğer seçim yapılmadıysa (direkt analiz çalıştıysa) ilk 10'u al
        images_to_analyze = all_available_images[:10]
        logger.info(f"🤖 Otomatik seçim: {len(images_to_analyze)} resim analiz edilecek")

    if images_to_analyze:
        try:
            logger.info(f"🖼️ Gemini Vision ile görsel analiz başlatılıyor...")
            visual_agent = VisualAnalysisAgent(model_name=gemini_model)
            visual_analysis = visual_agent.analyze(images_to_analyze, target_name)
            result["visual_analysis"] = visual_analysis
            logger.info("✅ Görsel analiz tamamlandı")
        except Exception as e:
            logger.error(f"Görsel analiz hatası: {e}")
            result["visual_analysis"] = {
                "status": "error",
                "analysis": f"Hata oluştu: {str(e)}"
            }
    else:
        result["visual_analysis"] = {
            "status": "no_images",
            "analysis": "Analiz için geçerli görsel bulunamadı."
        }
    
    # 8. PSYCHOLOGICAL PROFILE
    try:
        logger.info(f"🧠 Psychology profile generation...")
        
        # Combine all web content
        all_content = []
        all_content.extend(result.get("whatsmyname_profiles", []))
        all_content.extend(result.get("google_results", []))
        all_content.extend(result.get("duckduckgo_results", []))
        
        profiler = PsychologyProfiler(model_name=groq_model)
        psych_profile = profiler.analyze(
            web_content=all_content,
            visual_analysis=result.get("visual_analysis", {}),
            target_name=target_name
        )
        result["psychological_profile"] = psych_profile
        logger.info(f"✅ Psychology profile: {psych_profile.get('status')}")
    except Exception as e:
        logger.error(f"Psychology profile failed: {e}")
    
    # 9. GENERATE PDF
    try:
        logger.info("📄 PDF generation...")
        generator = ReportGenerator()
        pdf_path = generator.create(result)
        result["pdf_path"] = pdf_path
        logger.info(f"✅ PDF: {pdf_path}")
    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
    
    result["status"] = "complete"
    logger.info("🎉 Analysis complete!")
    
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# STREAMLIT UI
# ═══════════════════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="OSINT Profiler",
    page_icon="🔍",
    layout="wide"
)

if 'analysis_complete' not in st.session_state:
    st.session_state.analysis_complete = False
if 'profile_data' not in st.session_state:
    st.session_state.profile_data = None

def main():
    st.markdown("""
    <h1 style='text-align: center; color: #1f77b4;'>🔍 OSINT Profiler</h1>
    """, unsafe_allow_html=True)
    
    with st.sidebar:
        st.header("⚙️ Settings")
        
        # API Keys
        with st.expander("🔑 API Keys"):
            groq_key = st.text_input("Groq API Key", type="password", value=db_manager.get_api_key('GROQ') or "")
            if st.button("💾 Save Groq Key"):
                db_manager.save_api_key('GROQ', groq_key)
                Config.GROQ_API_KEY = groq_key
                st.success("✅ Saved!")
            
            gemini_key = st.text_input("Gemini API Key", type="password", value=db_manager.get_api_key('GEMINI') or "")
            if st.button("💾 Save Gemini Key"):
                db_manager.save_api_key('GEMINI', gemini_key)
                Config.GEMINI_API_KEY = gemini_key
                st.success("✅ Saved!")
        
        # Model Management
        with st.expander("🤖 AI Models", expanded=False):
            tab_groq, tab_gemini = st.tabs(["Groq Modelleri", "Gemini Modelleri"])

            with tab_groq:
                st.markdown("#### ➕ Yeni Groq Modeli Ekle")
                col1, col2 = st.columns(2)
                with col1:
                    new_groq_id = st.text_input("Model ID", placeholder="llama-3.3-70b-versatile", key="groq_id")
                with col2:
                    new_groq_name = st.text_input("Model Adı", placeholder="Llama 3.3 70B Versatile", key="groq_name")
                
                if st.button("➕ Groq Modeli Ekle", use_container_width=True):
                    if new_groq_id and new_groq_name:
                        db_manager.add_model(new_groq_id, new_groq_name, "groq")
                        st.success(f"✅ Groq modeli eklendi: {new_groq_name}")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("Lütfen hem ID hem isim girin")

                st.markdown("#### 📋 Mevcut Groq Modelleri")
                groq_models = db_manager.get_all_models("groq")
                if groq_models:
                    for model in groq_models:
                        col_a, col_b = st.columns([4, 1])
                        with col_a:
                            st.write(f"**{model['model_name']}** (`{model['model_id']})")
                        with col_b:
                            if st.button("🗑️", key=f"del_groq_{model['model_id']}"):
                                db_manager.delete_model(model['model_id'])
                                st.success("Silindi!")
                                time.sleep(1)
                                st.rerun()
                else:
                    st.info("Henüz Groq modeli eklenmedi.")

            with tab_gemini:
                st.markdown("#### ➕ Yeni Gemini Modeli Ekle")
                col1, col2 = st.columns(2)
                with col1:
                    new_gemini_id = st.text_input("Model ID", placeholder="gemini-1.5-pro", key="gemini_id")
                with col2:
                    new_gemini_name = st.text_input("Model Adı", placeholder="Gemini 1.5 Pro", key="gemini_name")
                
                if st.button("➕ Gemini Modeli Ekle", use_container_width=True):
                    if new_gemini_id and new_gemini_name:
                        db_manager.add_model(new_gemini_id, new_gemini_name, "gemini")
                        st.success(f"✅ Gemini modeli eklendi: {new_gemini_name}")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("Lütfen hem ID hem isim girin")

                st.markdown("#### 📋 Mevcut Gemini Modelleri")
                gemini_models = db_manager.get_all_models("gemini")
                if gemini_models:
                    for model in gemini_models:
                        col_a, col_b = st.columns([4, 1])
                        with col_a:
                            st.write(f"**{model['model_name']}** (`{model['model_id']})")
                        with col_b:
                            if st.button("🗑️", key=f"del_gemini_{model['model_id']}"):
                                db_manager.delete_model(model['model_id'])
                                st.success("Silindi!")
                                time.sleep(1)
                                st.rerun()
                else:
                    st.info("Henüz Gemini modeli eklenmedi.")

                st.markdown("#### 💡 Önerilen Gemini Modelleri")
                st.caption("Hızlı eklemek için:")
                if st.button("Gemini 2.5 Flash Ekle"):
                    db_manager.add_model("gemini-2.5-flash", "Gemini 2.5 Flash", "gemini")
                    st.rerun()
                if st.button("Gemini 2.5 Pro Ekle"):
                    db_manager.add_model("gemini-2.5-pro", "Gemini 2.5 Pro", "gemini")
                    st.rerun()
                if st.button("Gemini 2.5 Flash Lite Ekle"):
                    db_manager.add_model("gemini-2.5-flash-lite", "Gemini 2.5 Flash Lite", "gemini")
                    st.rerun()
                
        st.markdown("---")
        with st.expander("ℹ️ About"):
            st.write("""
            **OSINT Profiler v2.0**
            
            **Scrapers:**
            - 🔍 WhatsMyName (500+ platforms)
            - ⚡ InstantUsername (real-time check)
            - 🦆 DuckDuckGo (privacy web search)
            - 🌐 Google Search
            - 📧 Email Discovery
            - 🖼️  Google Images
            
            **AI Analysis:**
            - 🖼️  Gemini Vision (image analysis)
            - 🧠 Groq LLM (psychology profiling)
            
            **Output:**
            - 📄 PDF Reports
            - 💾 Database Storage
            """)
    
    tab1, tab2, tab3 = st.tabs(["🎯 New Analysis", "📊 Results", "📚 History"])
    
    with tab1:
        analysis_tab()
    
    with tab2:
        results_tab()
    
    with tab3:
        history_tab()

def analysis_tab():
    st.header("🎯 Start New Analysis")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        target_name = st.text_input("Target Name *", placeholder="e.g., Boran Toktay")
        target_username = st.text_input("Username (optional)", placeholder="e.g., borantoktay")
        
        col_a, col_b, col_c = st.columns(3)
        with col_a:
            search_emails = st.checkbox("📧 Email Search", value=True)
        with col_b:
            google_search = st.checkbox("🔍 Google", value=True)
        with col_c:
            google_images = st.checkbox("🖼️  Images", value=True)
        
        col_d, col_e, col_f = st.columns(3)
        with col_d:
            whatsmyname = st.checkbox("🔍 WhatsMyName", value=True)
        with col_e:
            instantusername = st.checkbox("⚡ InstantUsername", value=True)
        with col_f:
            duckduckgo = st.checkbox("🦆 DuckDuckGo", value=True)
        
        col_s1, col_s2, col_s3 = st.columns(3)
        with col_s1:
            num_images = st.slider("Images", 5, 50, 20)
        with col_s2:
            num_web = st.slider("Web Results", 5, 20, 10)
        with col_s3:
            wait_time = st.slider("Wait Time (sec)", 20, 60, 40)
    
    with col2:
        st.subheader("📁 Upload Images")
        uploaded_files = st.file_uploader(
            "Upload photos (jpg/png/webp)",
            type=['jpg', 'jpeg', 'png', 'webp'],
            accept_multiple_files=True
        )
        
        if uploaded_files:
            st.success(f"✓ {len(uploaded_files)} images")
    
    st.markdown("---")
    
    # Model Selection
    st.subheader("🤖 AI Model Selection")
    
    col_m1, col_m2 = st.columns(2)
    
    with col_m1:
        st.markdown("**Groq Model**")
        groq_models = db_manager.get_all_models("groq")
        
        if groq_models:
            groq_model_options = {m['model_id']: m['model_name'] for m in groq_models}
        else:
            groq_model_options = {
                "llama-3.3-70b-versatile": "Llama 3.3 70B",
                "llama-3.1-70b-versatile": "Llama 3.1 70B",
                "mixtral-8x7b-32768": "Mixtral 8x7B"
            }
        
        selected_groq = st.selectbox(
            "Select Model",
            options=list(groq_model_options.keys()),
            format_func=lambda x: groq_model_options[x]
        )
    

    with col_m2:
        st.markdown("**Gemini Vision Model**")
        gemini_models_db = db_manager.get_all_models("gemini")
        
        if gemini_models_db:
            gemini_model_options = {m['model_id']: m['model_name'] for m in gemini_models_db}
        else:
            # Varsayılan modeller (ilk kullanım için)
            gemini_options = {
                "gemini-2.5-flash": "Gemini 2.5 Flash",
                "gemini-2.5-pro": "Gemini 2.5 Pro",
                "gemini-2.5-flash-lite": "Gemini 2.5 Flash Lite"
            }
            
        selected_gemini = st.selectbox(
            "Gemini Model Seç",
            options=list(gemini_model_options.keys()),
            format_func=lambda x: gemini_model_options[x],
            key="gemini_select"
        )
    
    st.markdown("---")
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("🚀 Start Analysis", use_container_width=True, type="primary"):
            if not target_name:
                st.error("❌ Enter target name")
            else:
                run_analysis(
                    target_name,
                    uploaded_files or [],
                    target_username,
                    search_emails,
                    google_search,
                    google_images,
                    whatsmyname,
                    instantusername,
                    duckduckgo,
                    num_images,
                    num_web,
                    wait_time,
                    selected_groq,
                    selected_gemini
                )

def run_analysis(name, images, username, search_emails, google_search, google_images,
                whatsmyname, instantusername, duckduckgo, num_images, num_web, wait_time,
                groq_model, gemini_model):
    # Save uploaded images
    image_paths = []
    if images:
        st.info("📥 Saving images...")
        save_dir = Config.IMAGES_DIR / name.replace(' ', '_').lower()
        save_dir.mkdir(parents=True, exist_ok=True)
        
        for i, uploaded_file in enumerate(images):
            ext = uploaded_file.name.split('.')[-1]
            file_path = save_dir / f"uploaded_{i:03d}.{ext}"
            with open(file_path, 'wb') as f:
                f.write(uploaded_file.getbuffer())
            image_paths.append(str(file_path))
        
        st.success(f"✓ Saved {len(image_paths)} images")
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    try:
        status_text.text("🤖 Running analysis...")
        progress_bar.progress(20)
        
        result = run_full_analysis(
            target_name=name,
            image_paths=image_paths,
            username=username,
            search_emails=search_emails,
            google_search=google_search,
            google_images=google_images,
            whatsmyname=whatsmyname,
            instantusername=instantusername,
            duckduckgo=duckduckgo,
            num_images=num_images,
            num_web=num_web,
            wait_time=wait_time,
            groq_model=groq_model,
            gemini_model=gemini_model
        )
        
        progress_bar.progress(100)
        status_text.text("✅ Complete!")
        
        st.session_state.profile_data = result
        st.session_state.analysis_complete = True
        
        # Save to database
        db_manager.save_profile(result)
        
        st.success("🎉 Analysis complete!")
        st.balloons()
        
        time.sleep(2)
        st.rerun()
        
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        st.error(f"❌ Failed: {e}")
        progress_bar.empty()
        status_text.empty()

def results_tab():
    
    if not st.session_state.analysis_complete:
        st.info("📭 No results yet. Start new analysis!")
        return
    
    data = st.session_state.profile_data
    image_paths = data.get('image_paths', [])  # run_full_analysis'te kaydediliyor mu kontrol et!
    
    st.header(f"📊 Results: {data['target_name']}")
    
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📧 Emails", len(data.get('emails_found', [])))
    col2.metric("🔍 WMN", len(data.get('whatsmyname_profiles', [])))
    col3.metric("⚡ IU", len(data.get('instantusername_profiles', [])))
    col4.metric("🖼️  Images", len(data.get('google_images', [])))
    

    # ===================================================================
    # GÖRSEL GALERİ - Kullanıcıya resimleri göster ve seçim yaptır
    # ===================================================================
    st.markdown("---")
    all_images = data.get('google_images', []) + image_paths  # google'dan indirilen + kullanıcı yüklediği
    
    if all_images:
        st.subheader("🖼️ Görseller (Hedef kişiye ait olanları seçin)")
        st.info("👤 Aşağıdaki resimlerden hangileri analiz edilen kişiye ait? "
                "Doğru seçim → daha isabetli psikolojik profil!")
        
        cols = st.columns(4)  # 4 sütunlu galeri
        selected_images = []
        
        for idx, img_path in enumerate(all_images[:24]):  # En fazla 24 resim göster
            with cols[idx % 4]:
                try:
                    st.image(img_path)
                    if st.checkbox("Bu kişi", key=f"select_img_{idx}_{data['target_name']}"):
                        selected_images.append(img_path)
                except Exception as e:
                    st.error("Resim yüklenemedi")

        # Seçim sonucunu session'a kaydet
        if selected_images:
            st.success(f"✅ {len(selected_images)} resim analiz için seçildi")
            st.session_state.selected_analysis_images = selected_images
        else:
            st.warning("⚠️ Hiç resim seçilmedi → Otomatik olarak ilk 10 resim kullanılacak")
            st.session_state.selected_analysis_images = all_images[:10]
    else:
        st.info("📭 Henüz indirilen veya yüklenen görsel yok.")
    
    st.markdown("---")
    
    # EMAILS
    if data.get('emails_found'):
        with st.expander("📧 Email Addresses", expanded=True):
            for email in data['emails_found']:
                st.code(email)
    
    # WHATSMYNAME
    if data.get('whatsmyname_profiles'):
        with st.expander(f"🔍 WhatsMyName ({len(data['whatsmyname_profiles'])})", expanded=False):
            for i, profile in enumerate(data['whatsmyname_profiles'], 1):
                st.markdown(f"**{i}. {profile['title']}**")
                st.markdown(f"🔗 [{profile['url']}]({profile['url']})")
                if profile.get('content'):
                    with st.expander("📄 Preview"):
                        st.text_area("", profile['content'][:300], height=80, disabled=True, key=f"wmn_{i}")
    
    # INSTANTUSERNAME
    if data.get('instantusername_profiles'):
        with st.expander(f"⚡ InstantUsername ({len(data['instantusername_profiles'])})", expanded=False):
            for i, p in enumerate(data['instantusername_profiles'], 1):
                status_icon = "✅" if p['status'] == 'available' else "❌"
                st.markdown(f"**{status_icon} {p['platform']}** - {p['title']}")
                st.markdown(f"🔗 [{p['url']}]({p['url']})")
    
    # GOOGLE RESULTS
    if data.get('google_results'):
        with st.expander(f"🔍 Google Search ({len(data['google_results'])})", expanded=False):
            for i, result in enumerate(data['google_results'], 1):
                st.markdown(f"**{i}. {result['title']}**")
                st.markdown(f"🔗 [{result['url']}]({result['url']})")
                if result.get('content'):
                    with st.expander("📄 Preview"):
                        st.text_area("", result['content'][:300], height=80, disabled=True, key=f"google_{i}")
    
    # DUCKDUCKGO
    if data.get('duckduckgo_results'):
        with st.expander(f"🦆 DuckDuckGo ({len(data['duckduckgo_results'])})", expanded=False):
            for i, result in enumerate(data['duckduckgo_results'], 1):
                st.markdown(f"**{i}. {result['title']}**")
                st.markdown(f"🔗 [{result['url']}]({result['url']})")
    
    st.markdown("---")

    
    # HAVEIBEENPWNED SONUÇLARI
    pwned_data = data.get("possible_emails_pwned", [])
    if pwned_data:
        st.subheader("🔒 Olası E-posta Adresleri & Veri Sızıntısı Kontrolü (HaveIBeenPwned)")
        
        breached = [item for item in pwned_data if item.get("breached") == True]
        not_breached = [item for item in pwned_data if item.get("breached") == False]
        errors = [item for item in pwned_data if item.get("breached") is None]

        col1, col2, col3 = st.columns(3)
        col1.metric("🔴 Sızıntıya Uğramış", len(breached))
        col2.metric("🟢 Temiz", len(not_breached))
        col3.metric("⚠️ Hata/Kontrol Edilemedi", len(errors))

        if breached:
            with st.expander(f"🔴 {len(breached)} Adres Veri Sızıntısında Çıktı", expanded=True):
                for item in breached:
                    st.error(f"**{item['email']}**")
                    st.caption(f"→ {item['breach_count']} sızıntıda bulundu: {', '.join(item['breaches'][:5])}")
        
        if not_breached:
            with st.expander(f"🟢 {len(not_breached)} Adres Temiz Görünüyor"):
                for item in not_breached:
                    st.success(f"**{item['email']}** → Veri sızıntısı bulunamadı")

        if errors:
            with st.expander("⚠️ Kontrol Edilemeyenler"):
                for item in errors:
                    st.warning(f"{item['email']} → {item.get('error', 'Bilinmeyen hata')}")
    else:
        st.info("📭 Olası e-posta kontrolü yapılmadı veya sonuç bulunamadı.")








    
    # VISUAL ANALYSIS
    if data.get('visual_analysis', {}).get('analysis'):
        with st.expander("🖼️  Visual Analysis (Gemini)", expanded=False):
            st.markdown(data['visual_analysis']['analysis'])
    
    # PSYCHOLOGICAL PROFILE
    if data.get('psychological_profile', {}).get('profile'):
        with st.expander("🧠 Psychological Profile (Groq)", expanded=True):
            st.markdown(data['psychological_profile']['profile'])
    
    st.markdown("---")
    
    # DOWNLOAD PDF
    if st.button("📥 Download PDF Report", type="primary", use_container_width=True):
        if data.get('pdf_path'):
            with open(data['pdf_path'], 'rb') as f:
                st.download_button(
                    "📥 Download PDF",
                    f,
                    file_name=f"{data['target_name']}_report.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )
        else:
            st.error("PDF not available")

def history_tab():
    st.header("📚 Analysis History")
    
    profiles = db_manager.get_all_profiles()
    
    if not profiles:
        st.info("📭 No history.")
        return
    
    st.subheader(f"📊 {len(profiles)} profiles")
    
    for profile in profiles[:20]:
        with st.expander(f"👤 {profile['target_name']} - {profile['timestamp'][:10]}"):
            col1, col2 = st.columns([3, 1])
            
            with col1:
                st.text(f"Username: {profile.get('username', 'N/A')}")
                st.text(f"Status: {profile.get('status', 'Unknown')}")
            
            with col2:
                if st.button("📂 Load", key=f"load_{profile['id']}"):
                    loaded_data = db_manager.get_profile_by_id(profile['id'])
                    if loaded_data:
                        st.session_state.profile_data = loaded_data
                        st.session_state.analysis_complete = True
                        st.success(f"✅ Loaded!")
                        time.sleep(1)
                        st.rerun()

if __name__ == "__main__":
    main()