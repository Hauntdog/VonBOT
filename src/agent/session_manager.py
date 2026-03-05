"""
Multi-user session management for VonBot.
Handles user sessions, preferences, and concurrent user support.
"""
import json
import asyncio
from typing import Dict, List, Optional, Any, Set
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict, field
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class UserPreferences:
    """User preferences and settings."""
    preferred_model: str = "phi3:mini"
    response_style: str = "professional"  # professional, casual, technical
    max_history_messages: int = 10
    enable_code_execution: bool = True
    notification_level: str = "important"  # all, important, none
    timezone: str = "UTC"
    language: str = "en"
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'UserPreferences':
        return cls(**data)


@dataclass
class UserSession:
    """Active user session data."""
    user_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    preferences: UserPreferences = field(default_factory=UserPreferences)
    active_tasks: List[str] = field(default_factory=list)
    last_activity: datetime = field(default_factory=datetime.now)
    context_data: Dict[str, Any] = field(default_factory=dict)
    message_count: int = 0
    session_start: datetime = field(default_factory=datetime.now)
    
    def update_activity(self):
        """Update last activity timestamp."""
        self.last_activity = datetime.now()
        self.message_count += 1
    
    def is_active(self, timeout_minutes: int = 30) -> bool:
        """Check if session is still active."""
        return datetime.now() - self.last_activity < timedelta(minutes=timeout_minutes)
    
    def add_task(self, task_id: str):
        """Add active task to session."""
        if task_id not in self.active_tasks:
            self.active_tasks.append(task_id)
    
    def remove_task(self, task_id: str):
        """Remove completed task from session."""
        if task_id in self.active_tasks:
            self.active_tasks.remove(task_id)
    
    def to_dict(self) -> Dict:
        """Convert session to dictionary for storage."""
        return {
            'user_id': self.user_id,
            'username': self.username,
            'first_name': self.first_name,
            'preferences': self.preferences.to_dict(),
            'active_tasks': self.active_tasks,
            'last_activity': self.last_activity.isoformat(),
            'context_data': self.context_data,
            'message_count': self.message_count,
            'session_start': self.session_start.isoformat()
        }


class SessionManager:
    """
    Manages multi-user sessions with concurrent support.
    
    Features:
    - User session tracking
    - Preference management
    - Concurrent user handling
    - Session persistence
    - Activity monitoring
    """
    
    def __init__(self, database_manager=None, session_timeout_minutes: int = 30):
        """
        Initialize session manager.
        
        Args:
            database_manager: Database manager for persistence
            session_timeout_minutes: Minutes before session expires
        """
        self.database_manager = database_manager
        self.session_timeout_minutes = session_timeout_minutes
        self.active_sessions: Dict[int, UserSession] = {}
        self.session_lock = asyncio.Lock()
        
    async def initialize(self) -> None:
        """Initialize session manager and load existing sessions."""
        if self.database_manager:
            await self._load_active_sessions()
        logger.info("Session manager initialized")
    
    async def get_or_create_session(self, user_id: int, username: Optional[str] = None,
                                   first_name: Optional[str] = None) -> UserSession:
        """
        Get existing session or create new one.
        
        Args:
            user_id: Telegram user ID
            username: Telegram username
            first_name: User's first name
            
        Returns:
            UserSession object
        """
        async with self.session_lock:
            # Check if session exists and is active
            if user_id in self.active_sessions:
                session = self.active_sessions[user_id]
                if session.is_active(self.session_timeout_minutes):
                    session.update_activity()
                    await self._save_session(session)
                    return session
                else:
                    # Session expired, remove it
                    del self.active_sessions[user_id]
            
            # Create new session
            session = UserSession(
                user_id=user_id,
                username=username,
                first_name=first_name
            )
            
            # Try to load saved preferences
            if self.database_manager:
                await self._load_user_preferences(session)
            
            self.active_sessions[user_id] = session
            await self._save_session(session)
            
            logger.info(f"Created new session for user {user_id}")
            return session
    
    async def get_session(self, user_id: int) -> Optional[UserSession]:
        """Get user session if exists and active."""
        async with self.session_lock:
            if user_id in self.active_sessions:
                session = self.active_sessions[user_id]
                if session.is_active(self.session_timeout_minutes):
                    return session
                else:
                    # Remove expired session
                    del self.active_sessions[user_id]
            return None
    
    async def update_preferences(self, user_id: int, preferences: Dict[str, Any]) -> bool:
        """
        Update user preferences.
        
        Args:
            user_id: User ID
            preferences: New preferences dictionary
            
        Returns:
            True if successful
        """
        session = await self.get_or_create_session(user_id)
        if not session:
            return False
        
        # Update preferences
        current_prefs = session.preferences.to_dict()
        current_prefs.update(preferences)
        session.preferences = UserPreferences.from_dict(current_prefs)
        
        await self._save_session(session)
        logger.info(f"Updated preferences for user {user_id}")
        return True
    
    async def get_preferences(self, user_id: int) -> Optional[UserPreferences]:
        """Get user preferences."""
        session = await self.get_session(user_id)
        return session.preferences if session else None
    
    async def add_context_data(self, user_id: int, key: str, value: Any) -> None:
        """Add context data to user session."""
        session = await self.get_or_create_session(user_id)
        if session:
            session.context_data[key] = value
            await self._save_session(session)
    
    async def get_context_data(self, user_id: int, key: str) -> Optional[Any]:
        """Get context data from user session."""
        session = await self.get_session(user_id)
        return session.context_data.get(key) if session else None
    
    async def add_active_task(self, user_id: int, task_id: str) -> None:
        """Add active task to user session."""
        session = await self.get_or_create_session(user_id)
        if session:
            session.add_task(task_id)
            await self._save_session(session)
    
    async def remove_active_task(self, user_id: int, task_id: str) -> None:
        """Remove completed task from user session."""
        session = await self.get_session(user_id)
        if session:
            session.remove_task(task_id)
            await self._save_session(session)
    
    async def get_active_tasks(self, user_id: int) -> List[str]:
        """Get active tasks for user."""
        session = await self.get_session(user_id)
        return session.active_tasks if session else []
    
    async def get_active_users(self) -> List[int]:
        """Get list of currently active user IDs."""
        async with self.session_lock:
            return [
                user_id for user_id, session in self.active_sessions.items()
                if session.is_active(self.session_timeout_minutes)
            ]
    
    async def cleanup_expired_sessions(self) -> int:
        """Clean up expired sessions and return count of cleaned sessions."""
        async with self.session_lock:
            expired_users = [
                user_id for user_id, session in self.active_sessions.items()
                if not session.is_active(self.session_timeout_minutes)
            ]
            
            for user_id in expired_users:
                del self.active_sessions[user_id]
            
            if expired_users:
                logger.info(f"Cleaned up {len(expired_users)} expired sessions")
            
            return len(expired_users)
    
    async def get_session_stats(self) -> Dict[str, Any]:
        """Get session statistics."""
        async with self.session_lock:
            active_count = len([
                s for s in self.active_sessions.values()
                if s.is_active(self.session_timeout_minutes)
            ])
            
            total_messages = sum(s.message_count for s in self.active_sessions.values())
            
            # Calculate average session duration
            now = datetime.now()
            avg_duration = 0
            if self.active_sessions:
                durations = [
                    (now - s.session_start).total_seconds() / 60
                    for s in self.active_sessions.values()
                ]
                avg_duration = sum(durations) / len(durations)
            
            return {
                'active_sessions': active_count,
                'total_sessions': len(self.active_sessions),
                'total_messages': total_messages,
                'average_session_duration_minutes': round(avg_duration, 2),
                'session_timeout_minutes': self.session_timeout_minutes
            }
    
    async def end_session(self, user_id: int) -> bool:
        """End user session immediately."""
        async with self.session_lock:
            if user_id in self.active_sessions:
                del self.active_sessions[user_id]
                
                # Clear from database
                if self.database_manager:
                    try:
                        await self.database_manager.update_user_session(
                            user_id=user_id,
                            session_data={},
                            active_tasks=[]
                        )
                    except Exception as e:
                        logger.warning(f"Failed to clear session from database: {e}")
                
                logger.info(f"Ended session for user {user_id}")
                return True
            return False
    
    async def _load_active_sessions(self) -> None:
        """Load active sessions from database."""
        if not self.database_manager:
            return
        
        try:
            # This would require a method to get all active sessions
            # For now, sessions are loaded on-demand
            pass
        except Exception as e:
            logger.error(f"Failed to load active sessions: {e}")
    
    async def _load_user_preferences(self, session: UserSession) -> None:
        """Load user preferences from database."""
        if not self.database_manager:
            return
        
        try:
            user_data = await self.database_manager.get_user_session(session.user_id)
            if user_data and 'session_data' in user_data:
                prefs_data = user_data['session_data'].get('preferences', {})
                if prefs_data:
                    session.preferences = UserPreferences.from_dict(prefs_data)
        except Exception as e:
            logger.warning(f"Failed to load preferences for user {session.user_id}: {e}")
    
    async def _save_session(self, session: UserSession) -> None:
        """Save session to database."""
        if not self.database_manager:
            return
        
        try:
            await self.database_manager.update_user_session(
                user_id=session.user_id,
                session_data=session.to_dict(),
                active_tasks=session.active_tasks
            )
        except Exception as e:
            logger.warning(f"Failed to save session for user {session.user_id}: {e}")
    
    async def cleanup(self) -> None:
        """Cleanup session manager."""
        async with self.session_lock:
            self.active_sessions.clear()
        logger.info("Session manager cleaned up")