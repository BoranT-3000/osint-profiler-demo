"""
═══════════════════════════════════════════════════════════════════════════════
OSINT PSYCHOLOGICAL PROFILER - FIXED VERSION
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
from typing import List, Dict, TypedDict, Annotated
import operator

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

# LangChain & LangGraph
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_core.prompts import ChatPromptTemplate

# ChromaDB
import chromadb
from chromadb.config import Settings

# PDF Generation
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib import colors

# Plotting
import plotly.express as px
import plotly.graph_objects as go

# Database
import sqlite3

# CSV export
import csv

# Environment
from dotenv import load_dotenv

# Logging
import logging
import sys

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

load_dotenv()

class Config:
    """Application configuration"""
    GROQ_API_KEY = os.getenv('GROQ_API_KEY')
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')

    BASE_DIR = Path(__file__).parent
    DATA_DIR = BASE_DIR / 'data'
    IMAGES_DIR = DATA_DIR / 'images'
    PROFILES_DIR = DATA_DIR / 'profiles'
    REPORTS_DIR = DATA_DIR / 'reports'
    PSYCH_DOCS_DIR = DATA_DIR / 'psychology_docs'
    CHROMA_DB_PATH = str(DATA_DIR / 'chroma_db')
    DB_PATH = str(DATA_DIR / 'osint_profiler.db')
    LOGS_DIR = DATA_DIR / 'logs'

    # Token limits
    MAX_CONTENT_LENGTH = 1000  # Her web sitesi için max karakter
    MAX_ITEMS_PER_BATCH = 10   # Batch başına max item
    
    @classmethod
    def setup_directories(cls):
        """Create necessary directories"""
        cls.DATA_DIR.mkdir(exist_ok=True)
        cls.IMAGES_DIR.mkdir(exist_ok=True)
        cls.PROFILES_DIR.mkdir(exist_ok=True)
        cls.REPORTS_DIR.mkdir(exist_ok=True)
        cls.PSYCH_DOCS_DIR.mkdir(exist_ok=True)
        cls.LOGS_DIR.mkdir(exist_ok=True)
    
    @classmethod
    def validate(cls):
        """Validate API keys"""
        missing = []
        if not cls.GROQ_API_KEY:
            missing.append("GROQ_API_KEY")
        if not cls.GEMINI_API_KEY:
            missing.append("GEMINI_API_KEY")
        
        if missing:
            raise ValueError(f"Missing API keys: {', '.join(missing)}")
        
        return True

Config.setup_directories()

# ═══════════════════════════════════════════════════════════════════════════════
# LOGGING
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
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Model management table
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

    def save_setting(self, key: str, value: str):
        """Save setting"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO settings (key, value, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
        ''', (key, value))

        conn.commit()
        conn.close()

    def get_setting(self, key: str, default=None):
        """Get setting"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('SELECT value FROM settings WHERE key = ?', (key,))
        row = cursor.fetchone()

        conn.close()
        return row[0] if row else default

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
                    
                    # Truncate content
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
                
                elif response.status_code == 404:
                    logger.debug(f"  ❌ Dead: {url[:60]} (404)")
            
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
            encoded_query = requests.utils.quote(query)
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
        """Perform Google search"""
        emails = set()
        
        try:
            search_url = f"https://www.google.com/search?q={requests.utils.quote(query)}&num=10"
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
# CONTENT FETCHER
# ═══════════════════════════════════════════════════════════════════════════════

class ContentFetcher:
    """Fetch and extract text from URLs"""
    
    def __init__(self):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml'
        }
        logger.info("✅ Content Fetcher initialized")
    
    def fetch_all(self, urls: list[str]) -> list[dict]:
        """Fetch content from multiple URLs"""
        logger.info(f"🌐 Fetching {len(urls)} URLs...")
        
        results = []
        for url in urls[:Config.MAX_ITEMS_PER_BATCH]:  # Limit batch size
            result = self.fetch_single(url)
            if result:
                results.append(result)
        
        logger.info(f"✅ Fetched {len(results)} URLs")
        return results
    
    def fetch_single(self, url: str) -> dict | None:
        """Fetch single URL"""
        try:
            logger.debug(f"Fetching: {url}")
            response = requests.get(url, headers=self.headers, timeout=10)
            
            if response.status_code != 200:
                return None
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            for script in soup(["script", "style", "nav", "footer", "header"]):
                script.decompose()
            
            title = soup.find('title')
            title_text = title.get_text().strip() if title else "No title"
            
            text = soup.get_text()
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            # Truncate content
            text = text[:Config.MAX_CONTENT_LENGTH]
            
            return {
                "url": url,
                "title": title_text,
                "content": text,
                "status": "success"
            }
        
        except Exception as e:
            logger.warning(f"Failed {url}: {e}")
            return None

# ═══════════════════════════════════════════════════════════════════════════════
# VISUAL ANALYSIS AGENT (GEMINI)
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
        # Tek resim bile olabilir
        for img_path in image_paths[:1]:  # Sadece ilk resmi al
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
        
        prompt = f"""You are a psychologist. Analyze this image of {target_name}.

Provide:
1. Facial expression analysis
2. Body language observations
3. Environmental context
4. Personality indicators (Big Five traits if possible)
5. Key psychological insights

Keep it concise and evidence-based."""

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
                for item in web_content[:5]  # Max 5 sources
            ])
        else:
            combined_text = "No web content available."
        
        visual_text = visual_analysis.get('analysis', 'No visual analysis.')
        
        prompt = f"""You are an expert psychologist. Analyze {target_name} based on the following data.

**Visual Analysis:**
{visual_text}

**Web Content:**
{combined_text}

Provide a comprehensive psychological profile including:

1. **Big Five Personality Traits** (rate 1-10):
   - Openness: 
   - Conscientiousness: 
   - Extraversion: 
   - Agreeableness: 
   - Neuroticism: 

2. **Behavioral Patterns**:
   - Communication style
   - Social behavior
   - Decision-making patterns

3. **Key Insights**:
   - Strengths
   - Potential vulnerabilities
   - Recommendations

Be specific and evidence-based."""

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
            ["Emails", str(len(data.get('emails_found', [])))],
            ["Profiles", str(len(data.get('username_profiles', [])))]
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
        "username_profiles": [],
        "google_results": [],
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
    
    # 2. USERNAME SEARCH
    if username:
        try:
            logger.info(f"🔍 Searching username: {username}")
            scraper = WhatsMyNameScraper(headless=True)
            links = scraper.search_username(username, wait_time=wait_time)
            
            if links:
                profiles = scraper.verify_and_extract_content(links)
                result["username_profiles"] = profiles
                logger.info(f"✅ Found {len(profiles)} active profiles")
            
            scraper.close()
        except Exception as e:
            logger.error(f"Username search failed: {e}")
    
    # 3. GOOGLE SEARCH
    if google_search:
        try:
            logger.info(f"🔍 Google searching: {target_name}")
            google_scraper = GoogleSearchScraper(headless=True)
            urls = google_scraper.search(target_name, max_results=10)
            google_scraper.close()
            
            if urls:
                logger.info(f"📥 Fetching {len(urls)} Google results...")
                fetcher = ContentFetcher()
                contents = fetcher.fetch_all(urls)
                result["google_results"] = contents
                logger.info(f"✅ Fetched {len(contents)} pages")
        except Exception as e:
            logger.error(f"Google search failed: {e}")
    
    # 4. VISUAL ANALYSIS
    if image_paths:
        try:
            logger.info(f"🖼️  Analyzing images with Gemini...")
            visual_agent = VisualAnalysisAgent(model_name=gemini_model)
            visual_analysis = visual_agent.analyze(image_paths, target_name)
            result["visual_analysis"] = visual_analysis
            logger.info(f"✅ Visual analysis: {visual_analysis.get('status')}")
        except Exception as e:
            logger.error(f"Visual analysis failed: {e}")
    
    # 5. PSYCHOLOGICAL PROFILE
    try:
        logger.info(f"🧠 Generating psychological profile with Groq...")
        
        # Combine all web content
        all_content = []
        if result.get("username_profiles"):
            all_content.extend(result["username_profiles"])
        if result.get("google_results"):
            all_content.extend(result["google_results"])
        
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
    
    # 6. GENERATE PDF
    try:
        logger.info("📄 Generating PDF report...")
        generator = ReportGenerator()
        pdf_path = generator.create(result)
        result["pdf_path"] = pdf_path
        logger.info(f"✅ PDF generated: {pdf_path}")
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

st.markdown("""
<style>
    .main-header {
        font-size: 3rem;
        font-weight: bold;
        text-align: center;
        color: #1f77b4;
        margin-bottom: 2rem;
    }
</style>
""", unsafe_allow_html=True)

if 'analysis_complete' not in st.session_state:
    st.session_state.analysis_complete = False
if 'profile_data' not in st.session_state:
    st.session_state.profile_data = None

def main():
    st.markdown('<h1 class="main-header">🔍 OSINT Profiler</h1>', unsafe_allow_html=True)
    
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
        with st.expander("🤖 AI Models"):
            st.markdown("**Add New Groq Model**")
            new_model_id = st.text_input("Model ID", placeholder="llama-3.1-70b-versatile")
            new_model_name = st.text_input("Model Name", placeholder="Llama 3.1 70B")
            
            if st.button("➕ Add Model"):
                if new_model_id and new_model_name:
                    db_manager.add_model(new_model_id, new_model_name, "groq")
                    st.success(f"✅ Added: {new_model_name}")
                    time.sleep(1)
                    st.rerun()
            
            st.markdown("---")
            st.markdown("**Installed Models**")
            
            models = db_manager.get_all_models("groq")
            if models:
                for model in models:
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.text(f"{model['model_name']}")
                        st.caption(model['model_id'])
                    with col2:
                        if st.button("🗑️", key=f"del_{model['id']}"):
                            db_manager.delete_model(model['model_id'])
                            st.rerun()
        
        st.markdown("---")
        with st.expander("ℹ️ About"):
            st.write("""
            **OSINT Profiler**
            
            - 🔍 Username Search (500+ platforms)
            - 📧 Email Discovery
            - 🌐 Google Search
            - 🖼️  Visual Analysis (Gemini)
            - 🧠 Psychology Profile (Groq)
            - 📄 PDF Reports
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
        
        col_a, col_b = st.columns(2)
        with col_a:
            search_emails = st.checkbox("📧 Search emails", value=True)
        with col_b:
            google_search = st.checkbox("🌐 Google search", value=True)
        
        if target_username:
            wait_time = st.slider("Username search wait time (sec)", 20, 60, 40, 5)
        else:
            wait_time = 40
    
    with col2:
        st.subheader("📁 Images")
        uploaded_files = st.file_uploader(
            "Upload images (1+ photos)",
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
        st.markdown("**Groq Model (Psychology)**")
        groq_models = db_manager.get_all_models("groq")
        
        if groq_models:
            groq_model_options = {m['model_id']: m['model_name'] for m in groq_models}
        else:
            # Default models
            groq_model_options = {
                "llama-3.3-70b-versatile": "Llama 3.3 70B",
                "llama-3.1-70b-versatile": "Llama 3.1 70B",
                "mixtral-8x7b-32768": "Mixtral 8x7B"
            }
        
        selected_groq = st.selectbox(
            "Select Groq Model",
            options=list(groq_model_options.keys()),
            format_func=lambda x: groq_model_options[x]
        )
    
    with col_m2:
        st.markdown("**Gemini Model (Vision)**")
        gemini_options = {
            "gemini-2.5-flash": "Gemini 2.5 Flash",
            "gemini-2.5-pro": "Gemini 2.5 Pro",
            "gemini-2.5-flash-lite": "Gemini 2.5 Flash Lite"
        }
        
        selected_gemini = st.selectbox(
            "Select Gemini Model",
            options=list(gemini_options.keys()),
            format_func=lambda x: gemini_options[x]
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
                    wait_time,
                    selected_groq,
                    selected_gemini
                )

def run_analysis(name, images, username, search_emails, google_search, wait_time, groq_model, gemini_model):
    # Save uploaded images
    image_paths = []
    if images:
        st.info("📥 Saving images...")
        save_dir = Config.IMAGES_DIR / name.replace(' ', '_').lower()
        save_dir.mkdir(parents=True, exist_ok=True)
        
        for i, uploaded_file in enumerate(images):
            file_path = save_dir / f"uploaded_{i:03d}.{uploaded_file.name.split('.')[-1]}"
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
    
    st.header(f"📊 Results: {data['target_name']}")
    
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📧 Emails", len(data.get('emails_found', [])))
    col2.metric("🔍 Profiles", len(data.get('username_profiles', [])))
    col3.metric("🌐 Google", len(data.get('google_results', [])))
    col4.metric("🖼️  Images", len(data.get('image_paths', [])))
    
    st.markdown("---")
    
    # EMAILS
    if data.get('emails_found'):
        with st.expander("📧 Email Addresses", expanded=True):
            for email in data['emails_found']:
                st.code(email)
    
    # USERNAME PROFILES
    if data.get('username_profiles'):
        with st.expander(f"🔍 Username Profiles ({len(data['username_profiles'])})", expanded=True):
            for i, profile in enumerate(data['username_profiles'], 1):
                st.markdown(f"**{i}. {profile['title']}**")
                st.markdown(f"🔗 [{profile['url']}]({profile['url']})")
                
                if profile.get('content'):
                    with st.expander("📄 Content Preview"):
                        st.text_area("", profile['content'][:500], height=100, key=f"prof_{i}")
                
                st.markdown("---")
    
    # GOOGLE RESULTS
    if data.get('google_results'):
        with st.expander(f"🌐 Google Search Results ({len(data['google_results'])})", expanded=True):
            for i, result in enumerate(data['google_results'], 1):
                st.markdown(f"**{i}. {result['title']}**")
                st.markdown(f"🔗 [{result['url']}]({result['url']})")
                
                if result.get('content'):
                    with st.expander("📄 Content Preview"):
                        st.text_area("", result['content'][:500], height=100, key=f"google_{i}")
                
                st.markdown("---")
    
    # VISUAL ANALYSIS
    if data.get('visual_analysis', {}).get('analysis'):
        with st.expander("🖼️  Visual Analysis (Gemini)", expanded=True):
            st.markdown(data['visual_analysis']['analysis'])
    
    # PSYCHOLOGICAL PROFILE - ÖNEMLİ!
    if data.get('psychological_profile', {}).get('profile'):
        with st.expander("🧠 Psychological Profile (Groq)", expanded=True):
            st.markdown(data['psychological_profile']['profile'])
    
    st.markdown("---")
    
    # DOWNLOAD PDF
    if st.button("📥 Download PDF Report", type="primary", use_container_width=True):
        if data.get('pdf_path'):
            with open(data['pdf_path'], 'rb') as f:
                st.download_button(
                    "📥 Download",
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
    try:
        Config.validate()
        main()
    except Exception as e:
        st.error(f"❌ Init failed: {e}")
        logger.error(f"App failed: {e}")