"""
Telegram Bot for VonBot - Handles Telegram integration and command processing.
"""
import os
import asyncio
import re
import webbrowser
import time
from typing import Optional, Callable, Dict, Any
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import Conflict, TelegramError
from pathlib import Path
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

from utils.security import restricted
from utils.logger import get_logger
from utils.youtube import get_first_video_url
from utils.editor import create_temp_code_file, open_in_vscode, save_code_to_workspace
from utils.rate_limiter import rate_limit
from bot.handlers import MessageHandlers

logger = get_logger(__name__)

# Optional import for media controls
try:
    import pyautogui
except ImportError:
    pyautogui = None

# Configuration constants
# Constants
TELEGRAM_TOKEN_ENV = "TELEGRAM_BOT_TOKEN"
GAMMA_URL = "https://gamma.app" # Public URL
DEFAULT_MODEL_PLACEHOLDER = "your_bot_token_here"

# Code processing constants
CODE_BLOCK_PATTERN = r"```(?:\w+)?\s*\n?(.*?)```"
MIN_CODE_LENGTH = 10

# Retry configuration for Conflict errors
MAX_RETRY_ATTEMPTS = 3
RETRY_DELAY_BASE = 5  # seconds


class TelegramBot:
    """
    Telegram Bot for VonBot integration.
    
    Handles command processing, code detection, and media controls.
    """
    
    def __init__(self, agent):
        """
        Initialize the Telegram bot.
        
        Args:
            agent: The VonBot agent instance
        """
        self.agent = agent
        self.token = os.getenv(TELEGRAM_TOKEN_ENV)
        self.application: Optional[Application] = None
        self.current_media_url: Optional[str] = None  # Track current media URL
        self.handlers = MessageHandlers(self, agent, self.process_detected_code)
        
    async def process_detected_code(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """
        Handle code detected in text messages.
        
        Args:
            update: Telegram update object containing the message
            context: Telegram context object
            
        Returns:
            True if code was detected and processed, False otherwise
        """
        if not update.message or not update.message.text:
            return False
            
        # Extract code block using compiled pattern
        code_blocks = re.findall(CODE_BLOCK_PATTERN, update.message.text, re.DOTALL)
        
        if not code_blocks:
            return False

        # Process the first block
        code_content = code_blocks[0].strip()
        
        if len(code_content) < MIN_CODE_LENGTH:
            return False
            
        await update.message.reply_text("📥 *Code Fragment Detected*", parse_mode="Markdown")
        
        # Detect code extension
        extension = self._detect_code_extension(code_content)
        
        await self._open_and_ask_save(update, code_content, extension)
        return True

    def _detect_code_extension(self, code_content: str) -> str:
        """
        Detect the file extension based on code content patterns.
        
        Args:
            code_content: The code content to analyze
            
        Returns:
            Detected file extension (without dot prefix)
        """
        if "def " in code_content or "import " in code_content:
            return "py"
        elif "function " in code_content or "console.log" in code_content:
            return "js"
        elif "<html" in code_content.lower():
            return "html"
        return "py"  # Default to Python

    async def _open_and_ask_save(self, update: Update, code_content: str, extension: str = "py", suggested_filename: Optional[str] = None) -> None:
        """
        Helper to save temp file, open in editor, and ask for filename.
        
        Args:
            update: Telegram update object
            code_content: The code content to save
            extension: File extension to use
            suggested_filename: Optional pre-determined filename
        """
        try:
            temp_path = await create_temp_code_file(code_content, extension)
            
            # Suggest a filename if not provided
            suggested_name = suggested_filename or self._suggest_filename(code_content, extension)
            
            # Open in VS Code
            result = await open_in_vscode(temp_path)
            
            status_text = f"👨‍💻 {result['message']}"
            await update.message.reply_text(status_text)
            
            # Immediately ask for filename and show code snippet
            user_id = update.effective_user.id
            
            keyboard = [
                [
                    InlineKeyboardButton(f"✅ Save as {suggested_name}", callback_data=f"save_code:keep:{temp_path}:{suggested_name}"),
                    InlineKeyboardButton("✏️ Rename", callback_data=f"save_code:prompt_name:{temp_path}")
                ],
                [
                    InlineKeyboardButton("▶️ Run Code", callback_data=f"run_code:{temp_path}"),
                    InlineKeyboardButton("🗑️ Discard", callback_data=f"save_code:discard:{temp_path}")
                ]
            ]
            
            # Show a snippet of the code (max 3000 chars to avoid telegram limits)
            display_code = code_content
            if len(display_code) > 3000:
                display_code = display_code[:3000] + "\n\n... (truncated)"
            
            await update.message.reply_text(
                "📝 *Code Generated*\n\n"
                f"Suggested filename: `{suggested_name}`\n\n"
                f"```\n{display_code}\n```\n\n"
                "What would you like to do?",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            
        except OSError as e:
            logger.error(f"File I/O error handling code file: {e}")
            await update.message.reply_text(f"❌ File I/O Error: {e}")
        except Exception as e:
            logger.error(f"Error handling code file: {e}")
            await update.message.reply_text(f"❌ Error handling code: {e}")

    def _suggest_filename(self, code_content: str, extension: str) -> str:
        """Suggest a filename based on code content."""
        # Try to find class name
        class_match = re.search(r"class\s+(\w+)", code_content)
        if class_match:
            name = class_match.group(1).lower()
            return f"{name}.{extension}"
            
        # Try to find main function
        def_match = re.search(r"def\s+(\w+)", code_content)
        if def_match:
            name = def_match.group(1).lower()
            if name != "main":
                return f"{name}.{extension}"
        
        # Fallback to timestamp
        timestamp = int(time.time())
        return f"von_script_{timestamp}.{extension}"

    async def start(self, max_retries: int = MAX_RETRY_ATTEMPTS) -> bool:
        """
        Start the bot with retry logic for Conflict errors.
        
        Args:
            max_retries: Maximum number of retry attempts for Conflict errors
            
        Returns:
            True if bot started successfully, False otherwise
        """
        if not self.token or self.token == DEFAULT_MODEL_PLACEHOLDER:
            logger.error("❌ Telegram token not set! Check .env file.")
            return False
        
        retry_count = 0
        
        while retry_count <= max_retries:
            try:
                self.application = Application.builder().token(self.token).build()
                
                # Register command handlers
                self.application.add_handler(CommandHandler("start", self.cmd_start))
                self.application.add_handler(CommandHandler("help", self.cmd_help))
                self.application.add_handler(CommandHandler("task", self.cmd_task))
                self.application.add_handler(CommandHandler("status", self.cmd_status))
                self.application.add_handler(CommandHandler("models", self.cmd_models))
                self.application.add_handler(CommandHandler("memory", self.cmd_memory))
                self.application.add_handler(CommandHandler("clear", self.cmd_clear))
                self.application.add_handler(CommandHandler("play", self.cmd_play))
                self.application.add_handler(CommandHandler("pause", self.cmd_media_control))
                self.application.add_handler(CommandHandler("resume", self.cmd_media_control))
                self.application.add_handler(CommandHandler("forward", self.cmd_media_control))
                self.application.add_handler(CommandHandler("next", self.cmd_media_control))
                self.application.add_handler(CommandHandler("write", self.cmd_write))
                self.application.add_handler(CommandHandler("weather", self.cmd_weather))
                self.application.add_handler(CommandHandler("screenshot", self.cmd_screenshot))
                self.application.add_handler(CommandHandler("pdf", self.cmd_pdf))
                self.application.add_handler(CommandHandler("clip", self.cmd_clip))
                self.application.add_handler(CommandHandler("search", self.cmd_search))
                self.application.add_handler(CommandHandler("stop", self.cmd_stop))
                self.application.add_handler(CommandHandler("preferences", self.cmd_preferences))
                self.application.add_handler(CommandHandler("stats", self.cmd_user_stats))
                self.application.add_handler(CommandHandler("exec", self.cmd_exec))
                self.application.add_handler(CommandHandler("cmd", self.cmd_exec))
                self.application.add_handler(CommandHandler("kali", self.cmd_kali))
                
                # Callback handlers
                self.application.add_handler(CallbackQueryHandler(self.handle_callback, pattern="^(preset_|music:)"))
                self.application.add_handler(CallbackQueryHandler(self.handle_model_switch, pattern="^model:"))
                self.application.add_handler(CallbackQueryHandler(self.handle_save_code, pattern="^save_code:"))
                self.application.add_handler(CallbackQueryHandler(self.handle_run_code, pattern="^run_code:"))
                
                # Message handlers
                self.application.add_handler(
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.handlers.handle_text)
                )
                self.application.add_handler(
                    MessageHandler(filters.Document.ALL, self.handlers.handle_document)
                )
                self.application.add_handler(
                    MessageHandler(filters.PHOTO, self.handlers.handle_photo)
                )
                
                # Error handler
                self.application.add_error_handler(self.error_handler)
                
                logger.info("Telegram Bot starting...")
                await self.application.initialize()
                
                # Verify connection
                try:
                    bot_info = await self.application.bot.get_me()
                    logger.info(f"Successfully connected as @{bot_info.username}")
                except Exception as e:
                    logger.error(f"Failed to connect to Telegram: {e}")
                    return False
                
                await self.application.start()
                await self.application.updater.start_polling(allowed_updates=Update.ALL_TYPES)
                logger.info("Polling started...")
                return True
                
            except Conflict as e:
                retry_count += 1
                if retry_count <= max_retries:
                    wait_time = RETRY_DELAY_BASE * (2 ** (retry_count - 1))  # Exponential backoff
                    logger.warning(
                        f"Conflict error detected (attempt {retry_count}/{max_retries}): {e}. "
                        f"Waiting {wait_time} seconds before retry..."
                    )
                    
                    # Try to stop any lingering connection
                    try:
                        if self.application:
                            await self.application.stop()
                            await self.application.shutdown()
                    except Exception:
                        pass
                    
                    # Wait before retrying
                    await asyncio.sleep(wait_time)
                else:
                    logger.error(
                        f"Failed to start bot after {max_retries} attempts due to Conflict error. "
                        "Please ensure no other bot instances are running."
                    )
                    return False
                    
            except TelegramError as e:
                logger.error(f"Telegram API error: {e}")
                return False
                
            except Exception as e:
                logger.error(f"Unexpected error starting bot: {e}")
                return False

    async def stop(self) -> None:
        """Stop the bot gracefully with proper cleanup."""
        if self.application:
            try:
                logger.info("Stopping Telegram bot...")
                await self.application.updater.stop()
                await self.application.stop()
                await self.application.shutdown()
                logger.info("Telegram bot stopped successfully")
            except Exception as e:
                logger.error(f"Error stopping bot: {e}")
                
    async def error_handler(self, update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle errors from the Telegram bot with special handling for Conflict errors."""
        error = context.error
        
        # Special handling for Conflict errors
        if isinstance(error, Conflict):
            logger.error(
                f"Telegram Conflict error: {error}. "
                "Another bot instance may be running. "
                "Please stop all other instances and restart."
            )
            return
            
        logger.error(f"Telegram error: {error}")
    # Duplicate handle_callback removed

    async def handle_model_switch(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle model switch callback from inline keyboard."""
        query = update.callback_query
        await query.answer()
        
        model_name = query.data.split(":", 1)[1]
        user_id = update.effective_user.id
        
        try:
            # Switch model
            self.agent.llm.switch_model(model_name)
            
            # Persist preference
            await self.agent.update_user_preferences(
                user_id, 
                {"preferred_model": model_name}
            )
            
            await query.edit_message_text(
                f"✅ **Model Switched**\n\nActive model is now: `{model_name}`",
                parse_mode="Markdown"
            )
            
        except Exception as e:
            logger.error(f"Error switching model via callback: {e}")
            await query.message.reply_text(f"❌ Failed to switch model: {e}")

    # handle_save_code and handle_music_control placeholders removed

    @restricted
    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        welcome_msg = f"""
*VON-SYSTEMS NEURAL INTERFACE v4.0*
━━━━━━━━━━━━━━━━━━━━━━━━━━
[---] OPERATOR : {update.effective_user.first_name}
[---] MODEL    : `{self.agent.llm.current_model}`
[---] STATUS   : OPTIMIZED FOR CONVERSATION

Greetings, Operator. I am **VON**, your integrated intelligence system.

I have been upgraded with **Natural Command Sync**. You no longer need to use slashes for core functions. Simply talk to me normally:

*VON SYNC COMMANDS:*
> 🎵 "play [song]" - Stream music on YouTube
> 📝 "write [code desc]" - Generate and open code
> 🔍 "search [query]" - Search the web
> 🔍 "search [query] save" - Search and save to docs
> 🌦️ "weather [city]" - Get weather updates
> 📸 "screenshot" - Capture system screen
> 📄 "generate a pdf" - Generate PDF from web content
> 💀 "kali [command]" - Execute Kali tools
> 📊 "status" - System diagnostics

_Awaiting your directive..._
        """
        
        keyboard = [
            [
                InlineKeyboardButton("📝 Write Code", callback_data="preset_code"),
                InlineKeyboardButton("🔍 Analyze Data", callback_data="preset_analyze")
            ],
            [
                InlineKeyboardButton("💬 Neural Chat", callback_data="preset_chat"),
                InlineKeyboardButton("⚙️ System Status", callback_data="preset_status")
            ]
        ]
        
        # Check for von.jpg in project root or parent directory
        project_root = Path(__file__).parent.parent.parent
        image_path = project_root / "von.jpg"
        if not image_path.exists():
            image_path = project_root.parent / "von.jpg"
        
        if image_path.exists():
            await update.message.reply_photo(
                photo=open(image_path, 'rb'),
                caption=welcome_msg,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                welcome_msg,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )

    @restricted
    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help command with available commands."""
        help_text = """
*Available Commands*

/core Commands/
/start - Start the bot
/help - Show this help message

/ai Commands/
/task <description> - Execute a complex task
/chat <message> - Natural language chat
/models - Switch LLM models
/memory - Show memory usage

/tools Commands/
/search <query> - Search the web
/search <query> save - Search and save results to docs
/search <query> save <filename> - Search, save with custom filename
/write <desc> - Write code and open in VS Code
/kali <command> - Execute Kali Linux system commands
/weather <city> - Get current weather
/screenshot - Take a system screenshot
/pdf - Generate a PDF from web content
/clip - Read system clipboard
/qr <text> - Generate QR code

/media Commands/
/play <query> - Play music on YouTube
/pause - Pause playing media
/resume - Resume playing media
/forward - Forward 10 seconds
/stop - Stop music/video

/admin Commands/
/status - Show system status
/clear - Clear chat history
/stats - Show your usage statistics
/preferences - Manage your preferences
        """
        await update.message.reply_text(help_text, parse_mode="Markdown")

    @restricted
    async def cmd_task(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /task command - Execute complex multi-step tasks."""
        if not context.args:
            await update.message.reply_text(
                "⚠️ Please provide a task description.\n"
                "Example: `/task Research quantum computing and save a summary to a file`",
                parse_mode="Markdown"
            )
            return

        task_description = " ".join(context.args)
        user_id = update.effective_user.id
        
        status_msg = await update.message.reply_text(f"🧠 **Analyzing Task:** {task_description}", parse_mode="Markdown")
        
        async def progress_callback(msg: str):
            """Callback to update user on task progress."""
            try:
                # Edit message or send new update periodically (to avoid rate limits, maybe log or send chat action)
                # For now, just send a chat action, or occasional updates if critical.
                # A full log might be too spammy. Let's send key updates as new messages.
                await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
                if "Step" in msg or "Analyzing" in msg:
                     await update.message.reply_text(f"🤖 {msg}")
            except Exception:
                pass

        try:
            # Execute the task using the agent core
            result = await self.agent.execute_task(
                task=task_description,
                user_id=user_id,
                progress_callback=progress_callback
            )
            
            # Send final result
            # Split if too long
            if len(result) > 4000:
                for i in range(0, len(result), 4000):
                    await update.message.reply_text(result[i:i+4000], parse_mode="Markdown")
            else:
                await update.message.reply_text(
                    f"✅ **Task Completed**\n\n{result}", 
                    parse_mode="Markdown"
                )
                
        except Exception as e:
            logger.error(f"Task execution failed: {e}")
            await update.message.reply_text(f"❌ Task failed: {str(e)}")

    @restricted
    async def cmd_models(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /models command - List and switch LLM models."""
        
        # If no args, list models
        if not context.args:
            try:
                available_models = await self.agent.llm.list_models()
                if not available_models:
                    await update.message.reply_text("❌ No models found or Ollama is not running.")
                    return

                current_model = self.agent.llm.current_model
                
                # Format model list
                model_list_text = "🤖 **Available Models**\n\n"
                keyboard = []
                
                for model in available_models:
                    name = model.get('name', 'unknown')
                    is_current = "✅" if name == current_model else "  "
                    model_list_text += f"{is_current} `{name}`\n"
                    
                    # Add button for switching
                    keyboard.append([InlineKeyboardButton(f"Switch to {name}", callback_data=f"model:{name}")])
                
                model_list_text += "\n👇 Click to switch or use `/models <name>`"
                
                await update.message.reply_text(
                    model_list_text, 
                    reply_markup=InlineKeyboardMarkup(keyboard),
                    parse_mode="Markdown"
                )
            except Exception as e:
                logger.error(f"Error listing models: {e}")
                await update.message.reply_text("❌ Failed to retrieve model list.")
            return

        # Handle direct switch via command argument
        target_model = context.args[0]
        try:
            self.agent.llm.switch_model(target_model)
            
            # Update user preference persistence
            await self.agent.update_user_preferences(
                update.effective_user.id, 
                {"preferred_model": target_model}
            )
            
            await update.message.reply_text(f"🔄 Switched to model: `{target_model}`", parse_mode="Markdown")
        except ValueError as e:
            await update.message.reply_text(f"❌ {str(e)}")
        except Exception as e:
            logger.error(f"Error switching model: {e}")
            await update.message.reply_text("❌ Failed to switch model.")

    @restricted
    async def cmd_weather(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /weather command - Placeholder for weather info."""
        await update.message.reply_text("🌤️ Weather feature coming soon!")

    @restricted
    async def cmd_screenshot(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /screenshot command - Capture system screen."""
        await update.message.reply_text("📸 Capturing screenshot...")
        
        try:
            # First try getting tool from agent registry
            tool = None
            if hasattr(self.agent, 'tools'):
                 tool = self.agent.tools.get_tool("ScreenshotTool")
            
            # Fallback to direct instantiation
            if not tool:
                 from tools.screenshot_tools import ScreenshotTool
                 tool = ScreenshotTool()
            
            # Execute with default parameters
            result = await tool.execute({}, {})
            
            if "saved to" in result.lower():
                # Extract path
                path = result.split("saved to ")[1].strip()
                if os.path.exists(path):
                    await update.message.reply_photo(
                        photo=open(path, 'rb'),
                        caption=f"✅ {result}"
                    )
                else:
                    await update.message.reply_text(f"✅ {result} (but file not found for upload)")
            else:
                await update.message.reply_text(result)
                
        except Exception as e:
            logger.error(f"Screenshot error: {e}")
            await update.message.reply_text(f"❌ Failed to take screenshot: {e}")

    @restricted
    async def cmd_clip(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /clip command - Read or write to clipboard."""
        import pyperclip
        
        if not context.args:
            try:
                content = pyperclip.paste()
                if not content:
                    await update.message.reply_text("📋 Clipboard is empty.")
                else:
                    # Truncate
                    display_text = content[:3000] + ("..." if len(content) > 3000 else "")
                    await update.message.reply_text(f"📋 *Clipboard Content:*\n```\n{display_text}\n```", parse_mode="Markdown")
            except Exception as e:
                logger.error(f"Clipboard read error: {e}")
                await update.message.reply_text("❌ Failed to read clipboard.")
            return

        # Write mode
        text = " ".join(context.args)
        try:
            pyperclip.copy(text)
            await update.message.reply_text("✅ *Copied to Clipboard*", parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Clipboard write error: {e}")
            await update.message.reply_text("❌ Failed to write to clipboard.")

    @restricted
    async def cmd_search(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /search command - Web search using DuckDuckGo."""
        from duckduckgo_search import DDGS
        
        if not context.args:
            await update.message.reply_text("Usage: /search <query>")
            return
            
        query = " ".join(context.args)
        await update.message.reply_text(f"🔍 Searching for: {query}...")
        
        try:
            # Run in executor to avoid blocking
            loop = asyncio.get_running_loop()
            results = await loop.run_in_executor(None, lambda: list(DDGS().text(query, max_results=3)))
            
            if not results:
                await update.message.reply_text("❌ No results found.")
                return
                
            response = "🔍 *Search Results:*\n\n"
            for r in results:
                response += f"• [{r['title']}]({r['href']})\n"
            
            await update.message.reply_text(response, parse_mode="Markdown", disable_web_page_preview=True)
            
        except Exception as e:
            logger.error(f"Search error: {e}")
            await update.message.reply_text(f"❌ Search failed: {e}")
    
    @restricted
    async def cmd_preferences(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /preferences command - Manage user preferences."""
        user_id = update.effective_user.id
        
        if not context.args:
            # Show current preferences
            prefs = await self.agent.get_user_preferences(user_id)
            if prefs:
                pref_text = f"""
⚙️ *Your Preferences*

🤖 **Model**: {prefs.preferred_model}
🎨 **Style**: {prefs.response_style}
📚 **History**: {prefs.max_history_messages} messages
🔧 **Code Execution**: {'✅ Enabled' if prefs.enable_code_execution else '❌ Disabled'}
🔔 **Notifications**: {prefs.notification_level}
🌍 **Timezone**: {prefs.timezone}
🗣️ **Language**: {prefs.language}

*Use `/preferences set <key> <value>` to change:*
• `model` - LLM model name
• `style` - professional/casual/technical  
• `history` - Number of messages to remember
• `code` - on/off for code execution
• `notifications` - all/important/none
• `timezone` - Your timezone
• `language` - Response language
                """
            else:
                pref_text = "⚙️ *Preferences*\n\nNo preferences set. Use `/preferences set <key> <value>` to configure."
            
            await update.message.reply_text(pref_text, parse_mode="Markdown")
            return
        
        # Handle preference setting
        if context.args[0].lower() == 'set' and len(context.args) >= 3:
            key = context.args[1].lower()
            value = " ".join(context.args[2:])
            
            # Map preferences
            pref_map = {
                'model': 'preferred_model',
                'style': 'response_style', 
                'history': 'max_history_messages',
                'code': 'enable_code_execution',
                'notifications': 'notification_level',
                'timezone': 'timezone',
                'language': 'language'
            }
            
            if key not in pref_map:
                await update.message.reply_text(f"❌ Unknown preference: {key}")
                return
            
            # Convert value types
            if key in ['history']:
                try:
                    value = int(value)
                except ValueError:
                    await update.message.reply_text("❌ History must be a number")
                    return
            elif key == 'code':
                value = value.lower() in ['on', 'true', 'yes', 'enabled']
            
            # Update preference
            success = await self.agent.update_user_preferences(user_id, {pref_map[key]: value})
            
            if success:
                await update.message.reply_text(f"✅ Updated {key} to: {value}")
            else:
                await update.message.reply_text("❌ Failed to update preference")
        else:
            await update.message.reply_text(
                "Usage: `/preferences set <key> <value>`\n"
                "Use `/preferences` to see current settings.",
                parse_mode="Markdown"
            )
    
    @restricted
    async def cmd_user_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /stats command - Show user statistics."""
        user_id = update.effective_user.id
        
        try:
            stats = await self.agent.get_user_stats(user_id)
            
            if "error" in stats:
                await update.message.reply_text("❌ Could not retrieve your statistics")
                return
            
            stats_text = f"""
📊 *Your Statistics*

👤 **User**: {stats.get('username', 'Unknown')}
💬 **Messages**: {stats.get('message_count', 0)}
⏱️ **Session**: {stats.get('session_duration_minutes', 0)} minutes
🔧 **Active Tasks**: {len(stats.get('active_tasks', []))}

🛠️ **Tool Usage**:
"""
            
            tool_usage = stats.get('tool_usage', {})
            if tool_usage:
                for tool, data in list(tool_usage.items())[:5]:  # Show top 5
                    stats_text += f"• {tool}: {data.get('usage_count', 0)} times\n"
            else:
                stats_text += "No tools used yet\n"
            
            await update.message.reply_text(stats_text, parse_mode="Markdown")
            
        except Exception as e:
            logger.error(f"Error getting user stats: {e}")
            await update.message.reply_text("❌ Error retrieving statistics")

    @restricted
    async def cmd_exec(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /exec command to run shell commands."""
        command = " ".join(context.args)
        if not command:
            await update.message.reply_text("⚠️ Usage: `/exec <command>`", parse_mode="Markdown")
            return
            
        await update.message.reply_text(f"💻 *Executing:* `{command}`...", parse_mode="Markdown")
        
        try:
            # First try getting tool from agent registry
            tool = None
            if hasattr(self.agent, 'tools'):
                 tool = self.agent.tools.get_tool("BashExecuteTool")
            
            # Fallback to direct instantiation if not found or agent structure differs
            if not tool:
                 from tools.code_tools import BashExecuteTool
                 tool = BashExecuteTool()
            
            result = await tool.execute({"command": command}, {})
            
            # Truncate output if too long
            if len(result) > 4000:
                result = result[:4000] + "\n...(truncated)"
                
            await update.message.reply_text(f"```\n{result}\n```", parse_mode="Markdown")
            
        except Exception as e:
            logger.error(f"Command execution error: {e}")
            await update.message.reply_text(f"❌ Error: {e}")

    @restricted
    async def cmd_kali(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /kali command to run Kali Linux tools."""
        command = " ".join(context.args)
        if not command:
            await update.message.reply_text("⚠️ Usage: `/kali <command>`", parse_mode="Markdown")
            return
            
        await update.message.reply_text(f"💀 *Kali Exec:* `{command}`...", parse_mode="Markdown")
        
        try:
            # First try getting tool from agent registry
            tool = None
            if hasattr(self.agent, 'tools'):
                 tool = self.agent.tools.get_tool("KaliExecuteTool")
            
            # Fallback to direct instantiation
            if not tool:
                 from tools.system_tools import KaliExecuteTool
                 tool = KaliExecuteTool()
            
            result = await tool.execute({"command": command}, {})
            
            # Truncate output if too long
            if len(result) > 4000:
                result = result[:4000] + "\n...(truncated)"
                
            await update.message.reply_text(f"```\n{result}\n```", parse_mode="Markdown")
            
        except Exception as e:
            logger.error(f"Kali execution error: {e}")
            await update.message.reply_text(f"❌ Error: {e}")

    @restricted
    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /status command - Show system health."""
        import psutil
        import platform
        from datetime import datetime
        
        try:
            # CPU & Memory
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            # System Info
            uname = platform.uname()
            boot_time = datetime.fromtimestamp(psutil.boot_time()).strftime("%Y-%m-%d %H:%M:%S")
            
            msg = f"""
📊 *System Status*

🖥️ *OS*: {uname.system} {uname.release}
⚡ *CPU*: {cpu}%
🧠 *RAM*: {mem.percent}% ({mem.used // (1024**3)}GB used)
💾 *Disk*: {disk.percent}% ({disk.free // (1024**3)}GB free)
🕒 *Boot*: {boot_time}
            """
            if update.effective_message:
                await update.effective_message.reply_text(msg, parse_mode="Markdown")
            
        except Exception as e:
            logger.error(f"Status check failed: {e}")
            if update.effective_message:
                await update.effective_message.reply_text(f"❌ Status check failed: {e}")

    @restricted
    async def cmd_memory(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /memory command - Show memory statistics."""
        try:
            stats = await self.agent.memory.get_stats()
            await update.message.reply_text(f"🧠 Memory Stats:\n{stats}", parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Memory stats error: {e}")
            await update.message.reply_text("❌ Error retrieving memory stats.")

    @restricted
    async def cmd_clear(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /clear command to wipe user history."""
        user_id = update.effective_user.id
        try:
            success = await self.agent.memory.clear_user_history(user_id)
            
            if success:
                await update.message.reply_text(
                    "🧹 *History Cleared*\n\n"
                    "I've forgotten our previous conversations. We can start fresh!",
                    parse_mode="Markdown"
                )
            else:
                await update.message.reply_text(
                    "❌ *Failed to Clear History*\n\n"
                    "Something went wrong while trying to clear your history.",
                    parse_mode="Markdown"
                )
        except Exception as e:
            logger.error(f"Clear history error: {e}")
            await update.message.reply_text("❌ Error clearing history.")

    @restricted
    async def cmd_play(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /play command to open YouTube video."""
        if not context.args:
            await update.message.reply_text(
                "⚠️ Please provide a song or video name.\n"
                "Example: `/play Never Gonna Give You Up`",
                parse_mode="Markdown"
            )
            return
            
        query = " ".join(context.args)
        
        # Validate query is meaningful
        if len(query.strip()) < 2:
            await update.message.reply_text(
                "⚠️ Please provide a more specific song or video name.\n"
                "Example: `/play Never Gonna Give You Up`",
                parse_mode="Markdown"
            )
            return
        
        await update.message.reply_text(f"🔍 Searching for: {query}...")
        
        # Run synchronous search in executor to avoid blocking
        loop = asyncio.get_running_loop()
        url = await loop.run_in_executor(None, get_first_video_url, query)
        
        if url:
            # Store the URL for tracking
            self.current_media_url = url
            
            # Create control keyboard
            keyboard = [
                [
                    InlineKeyboardButton("⏯️ Pause/Resume", callback_data="music:toggle"),
                    InlineKeyboardButton("⏹️ Stop", callback_data="music:stop")
                ],
                [
                    InlineKeyboardButton("🔉 Vol -", callback_data="music:vol_down"),
                    InlineKeyboardButton("🔊 Vol +", callback_data="music:vol_up"),
                     InlineKeyboardButton("⏭️ Next", callback_data="music:next")
                ]
            ]
            
            await update.message.reply_text(
                f"▶️ *Now Playing*\n"
                f"[{query}]({url})\n\n"
                f"*Controls:*\n"
                f"• Use buttons below or commands:\n"
                f"• `/pause`, `/resume` - Toggle playback\n"
                f"• `/stop` - Close player\n"
                f"• `/next` - Next track",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
            webbrowser.open(url)
            
            # Attempt to force play if autoplay is blocked
            if pyautogui:
                try:
                    # Wait for page to load
                    await asyncio.sleep(4)
                    # Press space to start/toggle playback
                    pyautogui.press('space')
                except Exception as e:
                    logger.error(f"Error auto-playing: {e}")
        else:
            self.current_media_url = None
            await update.message.reply_text("❌ Could not find a video for that query.")

    def _open_in_chrome(self, url: str) -> None:
        """Open URL in Google Chrome if available, else default browser."""
        chrome_paths = [
            # Windows
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe"),
            # Linux (Kali/Generic)
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/usr/bin/brave-browser",
        ]
        
        chrome_path = None
        for path in chrome_paths:
            if os.path.exists(path):
                chrome_path = path
                break
        
        if chrome_path:
            # Register chrome
            try:
                # webboxer.get needs "path %s" on windows
                webbrowser.register('chrome', None, webbrowser.BackgroundBrowser(chrome_path))
                webbrowser.get('chrome').open(url)
                return
            except Exception as e:
                logger.error(f"Failed to open specific chrome instance: {e}")
        
        # Fallback
        webbrowser.open(url)

    @restricted
    async def cmd_pdf(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /pdf command to generate PDF from gamma site."""
        if not context.args:
            await update.message.reply_text("⚠️ Please provide a topic.\nExample: `/pdf Machine Learning`", parse_mode="Markdown")
            return
            
        topic = " ".join(context.args)
        await update.message.reply_text(f"🚀 Opening Gamma to generate a presentation for: *{topic}*...\n\n_Please note: This uses desktop automation. Do not use your mouse/keyboard for a moment._", parse_mode="Markdown")
        
        try:
            # 1. Open Gamma explicitly to the presentation creation path
            # Alternatively, since Gamma is a dynamic web app, we can just open the base URL
            # and use PyAutoGUI to navigate. We'll open the workspace directly if possible.
            gamma_new_url = "https://gamma.app/"
            self._open_in_chrome(gamma_new_url)
            
            # Wait for browser to open and load
            await asyncio.sleep(6)
            
            if not pyautogui:
                 await update.message.reply_text("❌ Automation requires PyAutoGUI to be installed.")
                 return
                 
            # 2. Automate Gamma Creation Process (Best effort UI automation)
            # This is highly dependent on screen resolution and gamma's current UI.
            # We'll use keyboard shortcuts assuming they are logged in.
            
            # Assuming user is on the Gamma dashboard:
            # Shift + N usually opens "New with AI" or similar if they have hotkeys, 
            # or hit Tab/Search manually. We'll just type the topic for now and press Enter
            # if we can tab to the Generate button.
            
            # For a more robust approach, we'll try to visually click or just use tab navigation.
            # We'll use a sequence of Taps and type the text
            
            # Simple Tab navigation flow (may need adjustment based on real Gamma UI)
            for _ in range(5):
                pyautogui.press('tab')
                await asyncio.sleep(0.2)
            
            # This is a generic automation. For real stability, specific mouse coordinates or image recognition is better.
            pyautogui.write(topic, interval=0.05)
            await asyncio.sleep(1)
            pyautogui.press('enter')
            
            # Set state to await PDF title/save
            safe_title = "".join([c if c.isalnum() else "_" for c in topic])
            await self.agent.session_manager.add_context_data(update.effective_user.id, "active_state", {
                "state": "awaiting_pdf_save",
                "topic": topic,
                "suggested_title": safe_title
            })
            
            await update.message.reply_text(
                f"✅ Automation triggered for **{topic}**.\n\n"
                "Once the Gamma presentation finishes generating, please export it to PDF manually or let me know to try to fetch it.\n\n"
                "Type `save` or provide a `filename` when you are ready to save the result.",
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.error(f"PDF command error: {e}")
            await update.message.reply_text(f"Error: {str(e)}")

    async def _change_volume(self, increase: bool = True) -> bool:
        """Change system volume. Uses pactl on Linux for reliability."""
        import platform
        import subprocess
        
        system = platform.system()
        if system == "Linux":
            try:
                # Use pactl to change volume by 5%
                change = "+5%" if increase else "-5%"
                subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", change], check=True, capture_output=True)
                return True
            except Exception as e:
                logger.warning(f"pactl volume control failed: {e}")
                # Try amixer as secondary Linux fallback
                try:
                    change = "5%+" if increase else "5%-"
                    subprocess.run(["amixer", "set", "Master", change], check=True, capture_output=True)
                    return True
                except Exception as ae:
                    logger.warning(f"amixer volume control failed: {ae}")
                # Fall back to pyautogui
        
        # Fallback for Windows/macOS or if Linux commands fail
        if not pyautogui:
            return False
            
        key = 'volumeup' if increase else 'volumedown'
        try:
            pyautogui.press(key)
            return True
        except Exception:
            return False

    async def _send_media_key(self, key: str) -> bool:
        """Helper to send media keys cross-platform using pyautogui or xdotool on Linux."""
        import platform
        import subprocess

        # Special handling for volume
        if key == 'volumeup':
            return await self._change_volume(True)
        elif key == 'volumedown':
            return await self._change_volume(False)

        system = platform.system()
        if system == "Linux":
            # Map standard keys to X11 action keys
            x11_key_map = {
                'playpause': 'XF86AudioPlay',
                'nexttrack': 'XF86AudioNext',
                'prevtrack': 'XF86AudioPrev',
                'stop': 'XF86AudioStop'
            }
            try:
                x11_key = x11_key_map.get(key, key)
                subprocess.run(["xdotool", "key", x11_key], check=True, capture_output=True)
                return True
            except Exception as e:
                logger.warning(f"xdotool control failed for {key}: {e}")
                # Fall back to pyautogui below

        if not pyautogui:
            logger.warning(f"Cannot send '{key}' key: pyautogui not installed")
            return False
        try:
            pyautogui.press(key)
            return True
        except Exception as e:
            logger.error(f"Error sending media key {key}: {e}")
            return False

    @restricted
    async def cmd_media_control(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle media control commands (pause, resume, forward, next)."""
        command = update.message.text.strip('/').lower()
        
        try:
            if command in ['pause', 'resume', 'play']:
                success = await self._send_media_key('playpause')
                if success:
                    await update.message.reply_text("⏯️ Toggling playback")
                else:
                    await update.message.reply_text("❌ Failed to control playback (pyautogui missing?)")
                return

            elif command == 'next':
                success = await self._send_media_key('nexttrack')
                if success:
                    await update.message.reply_text("⏭️ Next track")
                else:
                    await update.message.reply_text("❌ Failed to skip track")
                return

            # Commands requiring specific key presses
            if not pyautogui:
                await update.message.reply_text("❌ Media commands require `pyautogui` which is not installed.")
                return

            if command == 'forward':
                pyautogui.press('right')
                pyautogui.press('right')
                await update.message.reply_text("⏩ Forwarding...")
            
        except Exception as e:
            logger.error(f"Media control error: {e}")
            await update.message.reply_text(f"❌ Error: {e}")

    @restricted
    async def cmd_stop(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /stop command to stop music/close YouTube."""
        # Try to stop media using Media Key
        try:
            await self._send_media_key('stop')
        except Exception as e:
            logger.error(f"Error sending Stop key: {e}")

        # If pyautogui is available, try to close the tab
        if pyautogui:
            try:
                # Simply try to close active tab without re-opening URL
                pyautogui.hotkey('ctrl', 'w')
            except Exception as e:
                logger.error(f"Error closing tab: {e}")
        
        # Clear the current media URL
        self.current_media_url = None
        
        await update.message.reply_text("⏹️ Playback stopped.")


    @restricted
    @rate_limit(max_calls=3, time_window=60)
    async def cmd_write(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /write command to generate and open code in VS Code."""
        if not context.args:
            await update.message.reply_text(
                "⚠️ Please describe what code to write.\n"
                "Example: `/write a python script to calculate fibonacci`",
                parse_mode="Markdown"
            )
            return
            
        # Generate Code using LLM with explicit filename request
        description = " ".join(context.args)
        prompt = (
            f"Write a complete, runnable code file for: {description}.\n\n"
            "Format your response exactly as follows:\n"
            "FILENAME: [suggested_filename.ext]\n"
            "CODE:\n"
            "```[language]\n"
            "[code content]\n"
            "```"
        )
        response = await self.agent.llm.generate(prompt)
        
        # Extract filename and code
        filename = "script.py"
        code_content = ""
        
        filename_match = re.search(r"FILENAME:\s*(\S+)", response)
        if filename_match:
            filename = filename_match.group(1)
            
        # Try specific CODE: format first
        code_match = re.search(r"CODE:\s*```(?:\w+)?\s*\n?(.*?)```", response, re.DOTALL)
        if code_match:
            code_content = code_match.group(1).strip()
        else:
            # Fallback 1: Try finding any code block
            code_block_match = re.search(r"```(?:\w+)?\s*\n?(.*?)```", response, re.DOTALL)
            if code_block_match:
                code_content = code_block_match.group(1).strip()
            else:
                # Fallback 2: Take everything after CODE: tag or just everything
                if "CODE:" in response:
                    code_content = response.split("CODE:")[1].strip()
                else:
                    code_content = response.strip()
            
            # Try to extract filename from response if FILENAME tag failed
            if "FILENAME:" in response:
                 filename = response.split("FILENAME:")[1].split("\n")[0].strip()

        # Determine extension from filename
        extension = filename.split(".")[-1] if "." in filename else "py"
        
        await self._open_and_ask_save(update, code_content, extension, suggested_filename=filename)

    async def handle_save_code(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle code save/discard decision from callback."""
        query = update.callback_query
        await query.answer()
        
        data = query.data.split(':')
        action = data[1]
        temp_path = data[2]
        
        if action == "discard":
            if os.path.exists(temp_path):
                os.remove(temp_path)
            await query.edit_message_text("🗑️ Code discarded.")
            
        elif action == "prompt_name":
            await self.agent.session_manager.add_context_data(update.effective_user.id, "active_state", {
                "state": "awaiting_filename",
                "temp_path": temp_path
            })
            await query.edit_message_text(
                "📝 *Enter Filename*\n\n"
                "Please type the name you want to save this file as (e.g. `calculator.py`).\n"
                "Type `default` to auto-generate a name.",
                parse_mode="Markdown"
            )

        elif action == "keep":
            suggested_name = data[3] if len(data) > 3 else None
            await self._save_file_final(query, temp_path, suggested_name)

    async def _save_file_final(self, query, temp_path: str, custom_name: Optional[str] = None) -> None:
        """Save file to workspace with optional custom name."""
        try:
            if custom_name and custom_name.lower() != 'default':
                new_filename = custom_name
            else:
                # Generate timestamp-based filename
                timestamp = asyncio.get_running_loop().time()
                _, ext = os.path.splitext(temp_path)
                new_filename = f"received_code_{int(timestamp)}{ext}"
            
            target_path = save_code_to_workspace(temp_path, new_filename)
            
            if hasattr(query, 'reply_text'):
                await query.reply_text(f"✅ Saved to `{target_path}`", parse_mode="Markdown")
            else:
                await query.edit_message_text(f"✅ Saved to `{target_path}`", parse_mode="Markdown")
        except OSError as e:
            logger.error(f"File save error: {e}")
            msg = f"❌ Failed to save file: {e}"
            if hasattr(query, 'reply_text'):
                await query.reply_text(msg)
            else:
                await query.edit_message_text(msg)
        except Exception as e:
            logger.error(f"Unexpected error saving file: {e}")
            msg = f"❌ Failed to save: {e}"
            if hasattr(query, 'reply_text'):
                await query.reply_text(msg)
            else:
                await query.edit_message_text(msg)

    async def handle_run_code(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle run code callback."""
        query = update.callback_query
        await query.answer("Running code...")
        
        try:
            temp_path = query.data.split(":", 1)[1]
            
            if not os.path.exists(temp_path):
                await query.message.reply_text("❌ Code file not found (it may have been deleted).")
                return

            # Read code content
            with open(temp_path, "r", encoding="utf-8") as f:
                code_content = f.read()
            
            await query.message.reply_text("🏃‍♂️ Executing code...")
            
            # Execute using PythonExecuteTool
            # We instantiate it directly or fetch from registry if available
            # For simplicity & directness, we use the tool class directly here or via agent
            
            # Use the agent's tool registry if possible, or direct import fallback
            from tools.code_tools import PythonExecuteTool
            tool = PythonExecuteTool()
            
            # Execute with timeout
            result = await tool.execute({"code": code_content, "timeout": 30}, {})
            
            # Format output
            permission_note = "\n\n_(Note: Execution is sandboxed and may have limited access)_"
            
            if len(result) > 3000:
                result = result[:3000] + "... (truncated)"
                
            await query.message.reply_text(
                f"💻 *Execution Output:*\n```\n{result}\n```" + permission_note,
                parse_mode="Markdown"
            )
            
        except Exception as e:
            logger.error(f"Code execution error: {e}")
            await query.message.reply_text(f"❌ Execution failed: {e}")

    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle generic callback queries."""
        query = update.callback_query
        
        data = query.data
        
        if data.startswith("music:"):
            # Always answer to stop the loading animation
            if not pyautogui:
                await query.answer("❌ Media controls unavailable. pyautogui not installed.", show_alert=True)
                return

            action = data.split(":")[1]
            logger.info(f"Music control action: {action}")
            
            try:
                if action == "toggle":
                    await self._send_media_key('playpause')
                    await query.answer("⏯️ Toggled Playback")
                
                elif action == "stop":
                    await self._send_media_key('stop')
                    
                    # Force close browser tab
                    if pyautogui:
                        try:
                            # Simply try to close active tab without re-opening URL
                            pyautogui.hotkey('ctrl', 'w')
                        except Exception:
                            pass
                        
                    self.current_media_url = None
                    await query.edit_message_text(f"⏹️ Playback stopped.", reply_markup=None)
                
                elif action == "vol_up":
                    for _ in range(5):
                        await self._send_media_key('volumeup')
                    await query.answer("🔊 Volume Up") 
                    
                elif action == "vol_down":
                    for _ in range(5):
                        await self._send_media_key('volumedown')
                    await query.answer("🔉 Volume Down")
                
                elif action == "next":
                    await self._send_media_key('nexttrack')
                    await query.answer("⏭️ Next Track")

            except Exception as e:
                logger.error(f"Callback error: {e}")
                await query.answer(f"❌ Error: {str(e)}", show_alert=True)
        
        else:
            await query.answer()
            if data == "preset_code":
                await query.message.reply_text("To generate code, type:\n`/write <description>`\n\nExample:\n`/write a python script to resize images`")
            elif data == "preset_analyze":
                await query.message.reply_text("To analyze data, you can ask natural language questions or use `/task` for complex analysis.")
            elif data == "preset_chat":
                 await query.message.reply_text("I'm listening! You can just start talking to me.")
            elif data == "preset_status":
                 await self.cmd_status(update, context)
