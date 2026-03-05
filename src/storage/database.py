"""
Database manager for VonBot persistent storage.
Handles SQLite database operations for conversations, user data, and files.
"""
import sqlite3
import aiosqlite
import json
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import asdict

from utils.logger import get_logger

logger = get_logger(__name__)


class DatabaseManager:
    """
    Async database manager for VonBot using SQLite.
    
    Provides persistent storage for:
    - Conversation history
    - User preferences and sessions
    - File metadata and locations
    - Tool execution logs
    """
    
    def __init__(self, db_path: Optional[Path] = None):
        """
        Initialize database manager.
        
        Args:
            db_path: Path to SQLite database file
        """
        if db_path is None:
            db_path = Path("data/vonbot.db")
        
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
    async def initialize(self) -> None:
        """Create database tables if they don't exist."""
        async with aiosqlite.connect(self.db_path) as db:
            # Users table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    preferences TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Conversations table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    message TEXT,
                    response TEXT,
                    message_type TEXT DEFAULT 'chat',
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    context_data TEXT,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            """)
            
            # Files table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    filename TEXT,
                    file_path TEXT,
                    file_size INTEGER,
                    file_type TEXT,
                    metadata TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            """)
            
            # Tool executions table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tool_executions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    tool_name TEXT,
                    parameters TEXT,
                    result TEXT,
                    execution_time REAL,
                    success BOOLEAN,
                    error_message TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            """)
            
            # User sessions table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS user_sessions (
                    user_id INTEGER PRIMARY KEY,
                    session_data TEXT,
                    active_tasks TEXT,
                    last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            """)
            
            # Create indexes for better performance
            await db.execute("CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_conversations_timestamp ON conversations(timestamp)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_files_user_id ON files(user_id)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_tool_executions_user_id ON tool_executions(user_id)")
            
            await db.commit()
            logger.info("Database initialized successfully")
    
    async def upsert_user(self, user_id: int, username: Optional[str] = None, 
                         first_name: Optional[str] = None, 
                         preferences: Optional[Dict] = None) -> None:
        """Insert or update user information."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR REPLACE INTO users (user_id, username, first_name, preferences, last_active)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (user_id, username, first_name, json.dumps(preferences or {})))
            await db.commit()
    
    async def store_conversation(self, user_id: int, message: str, response: str, 
                                message_type: str = 'chat', context_data: Optional[Dict] = None) -> int:
        """Store a conversation entry."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO conversations (user_id, message, response, message_type, context_data)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, message, response, message_type, json.dumps(context_data or {})))
            
            conversation_id = cursor.lastrowid
            await db.commit()
            return conversation_id
    
    async def get_conversation_history(self, user_id: int, limit: int = 10, 
                                     offset: int = 0) -> List[Dict]:
        """Retrieve conversation history for a user."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT message, response, message_type, timestamp, context_data
                FROM conversations
                WHERE user_id = ?
                ORDER BY timestamp DESC
                LIMIT ? OFFSET ?
            """, (user_id, limit, offset))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
    
    async def store_file(self, user_id: int, filename: str, file_path: str, 
                        file_size: int, file_type: str, metadata: Optional[Dict] = None) -> int:
        """Store file metadata."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO files (user_id, filename, file_path, file_size, file_type, metadata)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (user_id, filename, file_path, file_size, file_type, json.dumps(metadata or {})))
            
            file_id = cursor.lastrowid
            await db.commit()
            return file_id
    
    async def get_user_files(self, user_id: int, limit: int = 50) -> List[Dict]:
        """Retrieve files for a user."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT filename, file_path, file_size, file_type, created_at, metadata
                FROM files
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (user_id, limit))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
    
    async def log_tool_execution(self, user_id: int, tool_name: str, parameters: Dict,
                                result: str, execution_time: float, success: bool,
                                error_message: Optional[str] = None) -> int:
        """Log tool execution for analytics and debugging."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO tool_executions 
                (user_id, tool_name, parameters, result, execution_time, success, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, tool_name, json.dumps(parameters), result, 
                  execution_time, success, error_message))
            
            execution_id = cursor.lastrowid
            await db.commit()
            return execution_id
    
    async def get_tool_usage_stats(self, user_id: Optional[int] = None, 
                                  days: int = 30) -> Dict[str, Any]:
        """Get tool usage statistics."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            where_clause = "WHERE timestamp >= datetime('now', '-{} days')".format(days)
            if user_id:
                where_clause += f" AND user_id = {user_id}"
            
            cursor = await db.execute(f"""
                SELECT 
                    tool_name,
                    COUNT(*) as usage_count,
                    AVG(execution_time) as avg_time,
                    SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as success_count,
                    COUNT(*) as total_count
                FROM tool_executions
                {where_clause}
                GROUP BY tool_name
                ORDER BY usage_count DESC
            """)
            
            rows = await cursor.fetchall()
            return {row['tool_name']: dict(row) for row in rows}
    
    async def update_user_session(self, user_id: int, session_data: Dict, 
                                  active_tasks: Optional[List[Dict]] = None) -> None:
        """Update user session data."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR REPLACE INTO user_sessions (user_id, session_data, active_tasks, last_activity)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """, (user_id, json.dumps(session_data), json.dumps(active_tasks or [])))
            await db.commit()
    
    async def get_user_session(self, user_id: int) -> Optional[Dict]:
        """Retrieve user session data."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT session_data, active_tasks, last_activity
                FROM user_sessions
                WHERE user_id = ?
            """, (user_id,))
            
            row = await cursor.fetchone()
            if row:
                return {
                    'session_data': json.loads(row['session_data']),
                    'active_tasks': json.loads(row['active_tasks']),
                    'last_activity': row['last_activity']
                }
            return None
    
    async def clear_user_history(self, user_id: int, clear_files: bool = False) -> bool:
        """Clear all user data."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Clear conversations
                await db.execute("DELETE FROM conversations WHERE user_id = ?", (user_id,))
                
                # Clear tool executions
                await db.execute("DELETE FROM tool_executions WHERE user_id = ?", (user_id,))
                
                # Clear session
                await db.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))
                
                # Optionally clear files
                if clear_files:
                    # Get file paths first for cleanup
                    cursor = await db.execute("SELECT file_path FROM files WHERE user_id = ?", (user_id,))
                    file_rows = await cursor.fetchall()
                    
                    # Delete physical files
                    for row in file_rows:
                        file_path = Path(row['file_path'])
                        if file_path.exists():
                            file_path.unlink()
                    
                    # Clear file records
                    await db.execute("DELETE FROM files WHERE user_id = ?", (user_id,))
                
                await db.commit()
                logger.info(f"Cleared history for user {user_id}")
                return True
                
        except Exception as e:
            logger.error(f"Failed to clear user history: {e}")
            return False
    
    async def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics for monitoring."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            stats = {}
            
            # Count users
            cursor = await db.execute("SELECT COUNT(*) as count FROM users")
            stats['total_users'] = (await cursor.fetchone())['count']
            
            # Count conversations
            cursor = await db.execute("SELECT COUNT(*) as count FROM conversations")
            stats['total_conversations'] = (await cursor.fetchone())['count']
            
            # Count files
            cursor = await db.execute("SELECT COUNT(*) as count FROM files")
            stats['total_files'] = (await cursor.fetchone())['count']
            
            # Database size
            db_size = self.db_path.stat().st_size if self.db_path.exists() else 0
            stats['database_size_mb'] = round(db_size / (1024 * 1024), 2)
            
            return stats
    
    async def cleanup_old_data(self, days: int = 90) -> Dict[str, int]:
        """Clean up old data to manage database size."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cutoff_date = f"datetime('now', '-{days} days')"
                
                # Clean old conversations
                cursor = await db.execute(f"""
                    DELETE FROM conversations WHERE timestamp < {cutoff_date}
                """)
                conversations_deleted = cursor.rowcount
                
                # Clean old tool executions
                cursor = await db.execute(f"""
                    DELETE FROM tool_executions WHERE timestamp < {cutoff_date}
                """)
                executions_deleted = cursor.rowcount
                
                await db.commit()
                
                logger.info(f"Cleaned up {conversations_deleted} conversations and {executions_deleted} tool executions")
                
                return {
                    'conversations_deleted': conversations_deleted,
                    'executions_deleted': executions_deleted
                }
                
        except Exception as e:
            logger.error(f"Failed to cleanup old data: {e}")
            return {'conversations_deleted': 0, 'executions_deleted': 0}