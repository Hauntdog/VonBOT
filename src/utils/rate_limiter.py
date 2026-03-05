"""
Rate limiting utilities to prevent abuse and manage API usage.
Implements token bucket and sliding window algorithms.
"""
import time
import asyncio
from typing import Dict, Optional
from functools import wraps
from collections import deque
from utils.logger import get_logger

logger = get_logger(__name__)


class RateLimitExceeded(Exception):
    """Raised when rate limit is exceeded."""
    pass


class RateLimiter:
    """
    Token bucket rate limiter for controlling request rates.
    
    Attributes:
        max_calls: Maximum number of calls allowed in the time window
        time_window: Time window in seconds
        user_buckets: Dictionary tracking calls per user
    """
    
    def __init__(self, max_calls: int = 10, time_window: int = 60):
        """
        Initialize rate limiter.
        
        Args:
            max_calls: Maximum calls allowed in time window
            time_window: Time window in seconds (default: 60s)
        """
        self.max_calls = max_calls
        self.time_window = time_window
        self.user_buckets: Dict[int, deque] = {}
        
    def _clean_old_calls(self, user_id: int) -> None:
        """Remove calls outside the time window."""
        if user_id not in self.user_buckets:
            return
            
        now = time.time()
        cutoff = now - self.time_window
        
        # Remove old timestamps
        while self.user_buckets[user_id] and self.user_buckets[user_id][0] < cutoff:
            self.user_buckets[user_id].popleft()
    
    def check_rate_limit(self, user_id: int) -> bool:
        """
        Check if user has exceeded rate limit.
        
        Args:
            user_id: User identifier
            
        Returns:
            True if within limit, False if exceeded
        """
        if user_id not in self.user_buckets:
            self.user_buckets[user_id] = deque()
        
        self._clean_old_calls(user_id)
        
        if len(self.user_buckets[user_id]) >= self.max_calls:
            return False
        
        return True
    
    def record_call(self, user_id: int) -> None:
        """Record a call for the user."""
        if user_id not in self.user_buckets:
            self.user_buckets[user_id] = deque()
        
        self.user_buckets[user_id].append(time.time())
    
    def get_wait_time(self, user_id: int) -> float:
        """
        Get time to wait before next call is allowed.
        
        Args:
            user_id: User identifier
            
        Returns:
            Seconds to wait (0 if can call now)
        """
        if user_id not in self.user_buckets or not self.user_buckets[user_id]:
            return 0.0
        
        self._clean_old_calls(user_id)
        
        if len(self.user_buckets[user_id]) < self.max_calls:
            return 0.0
        
        # Time until oldest call expires
        oldest_call = self.user_buckets[user_id][0]
        wait_time = (oldest_call + self.time_window) - time.time()
        return max(0.0, wait_time)
    
    def reset_user(self, user_id: int) -> None:
        """Reset rate limit for a specific user."""
        if user_id in self.user_buckets:
            self.user_buckets[user_id].clear()
            logger.info(f"Rate limit reset for user {user_id}")


def rate_limit(max_calls: int = 10, time_window: int = 60):
    """
    Decorator to add rate limiting to async functions.
    
    Args:
        max_calls: Maximum calls allowed in time window
        time_window: Time window in seconds
        
    Usage:
        @rate_limit(max_calls=5, time_window=60)
        async def my_function(user_id: int):
            # Function code
            pass
    
    Raises:
        RateLimitExceeded: If rate limit is exceeded
    """
    limiter = RateLimiter(max_calls, time_window)
    
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Try to extract user_id from args or kwargs
            user_id = None
            
            # Check kwargs first
            if 'user_id' in kwargs:
                user_id = kwargs['user_id']
            # Check if first arg looks like a user_id (int)
            elif args and isinstance(args[0], int):
                user_id = args[0]
            # Check if it's a method with 'update' parameter (Telegram)
            elif 'update' in kwargs and hasattr(kwargs['update'], 'effective_user'):
                user_id = kwargs['update'].effective_user.id
            elif len(args) > 1 and hasattr(args[1], 'effective_user'):
                user_id = args[1].effective_user.id
            
            if user_id is None:
                logger.warning(f"Could not extract user_id for rate limiting in {func.__name__}")
                return await func(*args, **kwargs)
            
            # Check rate limit
            if not limiter.check_rate_limit(user_id):
                wait_time = limiter.get_wait_time(user_id)
                logger.warning(
                    f"Rate limit exceeded for user {user_id} in {func.__name__}. "
                    f"Wait {wait_time:.1f}s"
                )
                raise RateLimitExceeded(
                    f"Rate limit exceeded. Please wait {wait_time:.1f} seconds."
                )
            
            # Record the call
            limiter.record_call(user_id)
            
            # Execute function
            return await func(*args, **kwargs)
        
        return wrapper
    return decorator


class GlobalRateLimiter:
    """
    Global rate limiter for system-wide limits.
    Useful for limiting external API calls regardless of user.
    """
    
    def __init__(self, max_calls: int = 100, time_window: int = 60):
        """
        Initialize global rate limiter.
        
        Args:
            max_calls: Maximum calls allowed globally in time window
            time_window: Time window in seconds
        """
        self.max_calls = max_calls
        self.time_window = time_window
        self.calls: deque = deque()
        self._lock = asyncio.Lock()
    
    async def acquire(self) -> None:
        """
        Acquire permission to make a call.
        Blocks until permission is granted.
        """
        async with self._lock:
            now = time.time()
            cutoff = now - self.time_window
            
            # Remove old calls
            while self.calls and self.calls[0] < cutoff:
                self.calls.popleft()
            
            # Wait if limit exceeded
            while len(self.calls) >= self.max_calls:
                wait_time = (self.calls[0] + self.time_window) - time.time()
                if wait_time > 0:
                    logger.debug(f"Global rate limit reached, waiting {wait_time:.1f}s")
                    await asyncio.sleep(wait_time)
                
                # Clean again after waiting
                now = time.time()
                cutoff = now - self.time_window
                while self.calls and self.calls[0] < cutoff:
                    self.calls.popleft()
            
            # Record this call
            self.calls.append(time.time())
