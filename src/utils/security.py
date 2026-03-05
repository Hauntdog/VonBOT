import os
from functools import wraps
from telegram import Update
from telegram.ext import ContextTypes
from utils.logger import get_logger

logger = get_logger(__name__)

def restricted(func):
    """
    Decorator to restrict usage of bot commands/handlers to specific user IDs
    defined in the ALLOWED_USER_IDS environment variable.
    """
    @wraps(func)
    async def wrapped(self, update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        # Safety check: if update is None (internal calls), just proceed
        if not update or not update.effective_user:
            return await func(self, update, context, *args, **kwargs)
            
        user_id = update.effective_user.id
        allowed_ids_str = os.getenv("ALLOWED_USER_IDS", "")
        
        # Filter empty strings and convert to int
        try:
            allowed_ids = [int(x.strip()) for x in allowed_ids_str.split(",") if x.strip()]
        except ValueError:
            logger.error("Invalid ALLOWED_USER_IDS format in .env")
            allowed_ids = []
        
        # If no allowed IDs are set, warn and block by default for security
        if not allowed_ids:
             logger.warning(f"No ALLOWED_USER_IDS set! Blocking access from {user_id}.")
             if update.message:
                 await update.message.reply_text("🔒 *SYSTEM LOCKED*: Authorization configuration missing.")
             return
            
        if user_id not in allowed_ids:
            logger.warning(f"Unauthorized access attempt from user_id: {user_id}")
            # Identify who they are trying to access
            user = update.effective_user
            username = f"@{user.username}" if user.username else user.first_name
            
            logger.info(f"Blocked User: {username} ({user_id})")
            
            # Silent block or Reply?
            # Reply is better for UX so they know why it ignores them, 
            # but creates noise. Let's send a polite refusal.
            if update.message:
                await update.message.reply_text("⛔ *ACCESS DENIED*\n\nYour biometric signature is not recognized by VON-SYSTEMS.")
            elif update.callback_query:
                await update.callback_query.answer("⛔ Access Denied", show_alert=True)
                
            return
            
        return await func(self, update, context, *args, **kwargs)
    return wrapped
