import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any, Optional
from datetime import datetime
from utils.logger import get_logger

logger = get_logger(__name__)

class ConversationMemory:
    def __init__(self, persist_dir: str = "./data/memory", database_manager=None):
        self.persist_dir = persist_dir
        self.client = None
        self.collection = None
        self.database_manager = database_manager
        
    async def initialize(self):
        """Initialize ChromaDB"""
        self.client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=Settings(anonymized_telemetry=False)
        )
        
        # Get or create collection
        try:
            self.collection = self.client.get_collection("conversations")
        except (ValueError, Exception) as e:
            logger.debug(f"Collection doesn't exist, creating new one: {e}")
            self.collection = self.client.create_collection(
                name="conversations",
                metadata={"hnsw:space": "cosine"}
            )
            
    async def store_conversation(self, user_id: int, query: str, response: str):
        """Store conversation in vector DB and database"""
        doc_id = f"conv_{user_id}_{datetime.now().timestamp()}"
        document = f"User: {query}\nAssistant: {response}"
        
        # Store in ChromaDB for vector search
        self.collection.add(
            documents=[document],
            ids=[doc_id],
            metadatas=[{
                "user_id": user_id,
                "timestamp": datetime.now().isoformat(),
                "type": "conversation"
            }]
        )
        
        # Also store in database for persistent history
        if self.database_manager:
            await self.database_manager.store_conversation(
                user_id=user_id,
                message=query,
                response=response,
                message_type='chat',
                context_data={'doc_id': doc_id}
            )
        
    async def get_relevant_context(self, user_id: int, query: str, n_results: int = 3) -> str:
        """Retrieve relevant past conversations"""
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where={"user_id": user_id}
        )
        
        if results['documents']:
            return "\n\n".join(results['documents'][0])
        return ""
        
    async def get_conversation_history(self, user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent conversation history for a user"""
        results = self.collection.get(
            where={"user_id": user_id},
            limit=limit
        )
        
        messages = []
        # Sort by timestamp (newest first)
        sorted_items = sorted(
            zip(results.get('metadatas', []), results.get('documents', [])),
            key=lambda x: x[0].get('timestamp', ''),
            reverse=True
        )
        
        for metadata, document in sorted_items:
            # item['document'] is "User: ...\nAssistant: ..."
            # We should probably split it back or store them as separate roles.
            # For now, we'll just treat the whole block as 'user' followed by 'assistant'
            # or just one message. 
            parts = document.split('\nAssistant: ')
            if len(parts) == 2:
                user_text = parts[0].replace('User: ', '')
                assistant_text = parts[1]
                messages.append({"role": "user", "content": user_text})
                messages.append({"role": "assistant", "content": assistant_text})
            else:
                messages.append({"role": "user", "content": document})
                
        return messages

    async def get_recent_history(self, user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """Alias for get_conversation_history for backward compatibility"""
        return await self.get_conversation_history(user_id, limit)

    async def get_stats(self) -> Dict[str, Any]:
        """Get memory statistics"""
        chroma_count = self.collection.count()
        stats = {
            "conversations": chroma_count,
            "documents": chroma_count,
            "storage_type": "chromadb"
        }
        
        # Add database stats if available
        if self.database_manager:
            try:
                db_stats = await self.database_manager.get_database_stats()
                stats.update({
                    "database_conversations": db_stats.get('total_conversations', 0),
                    "database_users": db_stats.get('total_users', 0),
                    "database_size_mb": db_stats.get('database_size_mb', 0)
                })
            except Exception as e:
                logger.warning(f"Failed to get database stats: {e}")
        
        return stats
    
    async def clear_user_history(self, user_id: int):
        """Clear conversation history for a specific user"""
        try:
            # Clear from ChromaDB
            self.collection.delete(
                where={"user_id": user_id}
            )
            
            # Clear from database
            if self.database_manager:
                await self.database_manager.clear_user_history(user_id)
            
            logger.info(f"Cleared conversation history for user {user_id}")
            return True
        except Exception as e:
            logger.error(f"Error clearing history for user {user_id}: {e}")
            return False
        
    async def cleanup(self):
        """Cleanup resources"""
        pass
