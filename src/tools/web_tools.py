from typing import Dict, Any
from tools.base import BaseTool
import requests
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
import webbrowser
import platform
import subprocess
import os

class WebSearchTool(BaseTool):
    def get_description(self) -> str:
        return "Search the web using DuckDuckGo. Parameters: query (str)"
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        query = parameters.get("query")
        if not query:
            return "❌ Error: No query provided"
        
        try:
            with DDGS() as ddgs:
                results = [r for r in ddgs.text(query, max_results=5)]
                if not results:
                    return "🔍 No results found."
                
                formatted_results = []
                for i, r in enumerate(results, 1):
                    formatted_results.append(f"{i}. {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}\n")
                
                return "\n".join(formatted_results)
        except Exception as e:
            return f"❌ Error performing web search: {e}"

class WebFetchTool(BaseTool):
    def get_description(self) -> str:
        return "Fetch content from a URL and extract text. Parameters: url (str)"
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        url = parameters.get("url")
        if not url:
            return "❌ Error: No URL provided"
        
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            }
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            # Remove scripts and styles
            for script in soup(["script", "style"]):
                script.decompose()
                
            text = soup.get_text(separator='\n')
            # Clean up whitespace
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            return text[:5000] # Limit to 5000 characters
        except Exception as e:
            return f"❌ Error fetching URL: {e}"

class WebOpenTool(BaseTool):
    """Tool to open a URL in the default system browser (Linux/Windows/macOS)."""
    
    def get_description(self) -> str:
        return "Open a URL in the host's default web browser. Parameters: url (str)"
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        url = parameters.get("url")
        if not url:
            return "❌ Error: No URL provided"
        
        try:
            # Clean URL
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url
                
            # Cross-platform browser opening
            webbrowser.open(url)
            
            # Additional Linux-specific check/fallback if needed (mostly redundant but confirms intent)
            system = platform.system()
            return f"🌐 URL opened in default {system} browser: {url}"
            
        except Exception as e:
            return f"❌ Error opening browser: {e}"
