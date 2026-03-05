"""
Ollama LLM client with retry logic and comprehensive error handling.
Provides interface to local Ollama API for text generation and embeddings.
"""
import aiohttp
import asyncio
from typing import Dict, List, Optional, AsyncGenerator
import json

from utils.logger import get_logger
from utils.retry import with_retry

logger = get_logger(__name__)


class OllamaConnectionError(Exception):
    """Raised when connection to Ollama fails."""
    pass


class OllamaGenerationError(Exception):
    """Raised when text generation fails."""
    pass


class OllamaClient:
    """
    Client for interacting with Ollama API.
    
    Provides methods for:
    - Text generation
    - Chat completions
    - Embeddings
    - Model management
    
    Includes automatic retry logic and proper error handling.
    """
    
    def __init__(self, base_url: str = "http://localhost:11434", timeout: int = 120):
        """
        Initialize Ollama client.
        
        Args:
            base_url: Base URL for Ollama API
            timeout: Request timeout in seconds
        """
        self.base_url = base_url
        self.current_model = "llama3.2"
        self.session: Optional[aiohttp.ClientSession] = None
        self._available_models: List[str] = []
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        
    async def _get_session(self) -> aiohttp.ClientSession:
        """
        Get or create aiohttp session.
        
        Returns:
            Active aiohttp ClientSession
        """
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(timeout=self.timeout)
        return self.session
    
    @with_retry(max_attempts=3, initial_delay=1.0, exceptions=(aiohttp.ClientError, asyncio.TimeoutError))
    async def check_connection(self) -> bool:
        """
        Check if Ollama service is accessible.
        
        Automatically retries on connection failures.
        
        Returns:
            True if connection successful, False otherwise
            
        Raises:
            OllamaConnectionError: If connection fails after retries
        """
        try:
            session = await self._get_session()
            async with session.get(f"{self.base_url}/api/tags") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self._available_models = [m['name'] for m in data.get('models', [])]
                    logger.info(f"Ollama connected. Available models: {self._available_models}")
                    return True
                else:
                    raise OllamaConnectionError(f"Unexpected status code: {resp.status}")
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            logger.error(f"❌ Cannot connect to Ollama: {e}")
            raise OllamaConnectionError(f"Failed to connect to Ollama at {self.base_url}") from e
        except Exception as e:
            logger.error(f"❌ Unexpected error connecting to Ollama: {e}")
            return False
        
    async def list_models(self) -> List[Dict]:
        """List available models"""
        try:
            session = await self._get_session()
            async with session.get(f"{self.base_url}/api/tags") as resp:
                data = await resp.json()
                return data.get('models', [])
        except Exception as e:
            logger.error(f"Failed to list models: {e}")
            return []
            
    def switch_model(self, model_name: str):
        """Switch active model"""
        if model_name in self._available_models or True:  # Allow any model name
            self.current_model = model_name
            logger.info(f"Switched to model: {model_name}")
        else:
            raise ValueError(f"Model {model_name} not available")
            
    async def generate(
        self, 
        prompt: str, 
        system_prompt: Optional[str] = None,
        images: Optional[List[str]] = None,
        temperature: float = 0.7,
        max_tokens: int = None,
        stream: bool = False
    ) -> str:
        """Generate text using Ollama"""
        
        payload = {
            "model": self.current_model,
            "prompt": prompt,
            "stream": stream,
            "options": {
                "temperature": temperature
            }
        }
        
        if images:
            payload["images"] = images
        
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens
        
        if system_prompt:
            payload["system"] = system_prompt
            
        try:
            session = await self._get_session()
            async with session.post(
                f"{self.base_url}/api/generate",
                json=payload
            ) as resp:
                
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Ollama generate failed (Status {resp.status}): {error_text}")
                    return f"Error: Ollama returned status {resp.status}"

                if stream:
                    full_response = ""
                    async for line in resp.content:
                        if line:
                            data = json.loads(line)
                            if 'response' in data:
                                full_response += data['response']
                    return full_response
                else:
                    data = await resp.json()
                    return data.get('response', '')
        except Exception as e:
            logger.error(f"Failed to generate response: {e}")
            return f"Error: {str(e)}"

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        stream: bool = False
    ) -> str:
        """Chat API with message history"""
        payload = {
            "model": self.current_model,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": temperature
            }
        }
        
        try:
            session = await self._get_session()
            async with session.post(
                f"{self.base_url}/api/chat",
                json=payload
            ) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Ollama chat failed (Status {resp.status}): {error_text}")
                    raise OllamaGenerationError(f"Ollama chat failed: {resp.status}")

                if stream:
                    full_response = ""
                    async for line in resp.content:
                        if line:
                            data = json.loads(line)
                            if 'message' in data:
                                full_response += data['message']['content']
                    return full_response
                else:
                    data = await resp.json()
                    return data.get('message', {}).get('content', '')
        except Exception as e:
            logger.error(f"Chat failed: {e}")
            raise

    async def generate_async(
        self, 
        prompt: str,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """Stream generation results"""
        payload = {
            "model": self.current_model,
            "prompt": prompt,
            "stream": True,
            "options": kwargs
        }
        
        session = await self._get_session()
        async with session.post(
            f"{self.base_url}/api/generate",
            json=payload
        ) as resp:
            
            async for line in resp.content:
                if line:
                    try:
                        data = json.loads(line)
                        if 'response' in data:
                            yield data['response']
                    except json.JSONDecodeError:
                        continue
                        
    async def embed(self, text: str) -> List[float]:
        """Generate embeddings using Ollama"""
        payload = {
            "model": "nomic-embed-text",  # Default embedding model
            "prompt": text
        }
        
        try:
            session = await self._get_session()
            async with session.post(
                f"{self.base_url}/api/embeddings",
                json=payload
            ) as resp:
                data = await resp.json()
                return data.get('embedding', [])
        except Exception as e:
            logger.error(f"Embedding failed: {e}")
            return []
