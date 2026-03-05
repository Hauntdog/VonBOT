import os
import asyncio
import io
import base64
import re
from typing import Optional
from telegram import Update
from telegram.ext import ContextTypes
from utils.logger import get_logger
from utils.security import restricted
from utils.editor import save_code_to_workspace

logger = get_logger(__name__)

class MessageHandlers:
    def __init__(self, bot, agent, on_code_detected=None):
        self.bot = bot
        self.agent = agent
        self.on_code_detected = on_code_detected
        
        # Command Registry for natural language matching
        # Maps primary keyword to handler
        self.intent_map = {
            "play": ["play", "listen to", "music", "youtube", "song"],
            "write": ["write code", "generate code", "python script", "write a script", "create code"],
            "task": ["perform task", "complex task", "analyze this"],
            "weather": ["weather", "temperature outside"],
            "screenshot": ["screenshot", "capture screen", "take a picture of my screen", "snapshot"],
            "status": ["status", "system health", "how is the system", "how are you doing system"],
            "clear": ["clear chat", "reset history", "clear memory", "forget everything"],
            "clip": ["clipboard", "copy to clip", "read clip"],
            "stop": ["stop music", "pause music", "stop video", "stop playing"],
            "save": ["save this", "store this file"],
            "search": ["search for", "google this", "find on the web"],
            "exec": ["terminal", "bash", "execute command"],
            "kali": ["kali", "pentest", "metasploit"],
            "pdf": ["pdf", "presentation", "gamma", "generate deck"],
            "activity": ["what are you doing", "current task", "are you busy"]
        }
        
        # Maps intent to actual method
        self.handler_map = {
            "play": self._handle_play_command,
            "write": self._handle_write_command,
            "task": self._handle_task_command,
            "weather": self._handle_weather_command,
            "screenshot": self._handle_screenshot_command,
            "status": self._handle_status_command,
            "clear": self._handle_clear_command,
            "clip": self._handle_clip_command,
            "stop": self._handle_stop_command,
            "save": self._handle_save_command,
            "search": self._handle_search_command,
            "exec": self._handle_exec_command,
            "kali": self._handle_kali_command,
            "pdf": self._handle_pdf_command,
            "activity": self._handle_activity_command
        }

    @restricted
    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Dispatches text messages to appropriate handlers based on state and content."""
        user_id = update.effective_user.id
        text = update.message.text
        
        # 1. State check (Active interactions like saving files)
        if await self._handle_active_state(user_id, text, update):
            return

        # 2. Natural Language Command Parsing
        if await self._handle_natural_command(text, update, context):
            return

        # 3. Code detection
        if "```" in text and self.on_code_detected:
            if await self.on_code_detected(update, context):
                return
        
        # 4. Standard Chat
        await self._handle_chat_fallback(text, user_id, update)

    async def _handle_active_state(self, user_id: int, text: str, update: Update) -> bool:
        """Handles active user states using persistent session data."""
        state = await self.agent.session_manager.get_context_data(user_id, "active_state")
        if not state:
            return False

        state_type = state.get("state")
        
        if state_type == "awaiting_filename":
            await self._process_filename_input(user_id, text, state, update)
            return True
            
        elif state_type == "awaiting_pdf_save":
            await self._process_pdf_save_input(user_id, text, state, update)
            return True
            
        return False

    async def _process_filename_input(self, user_id: int, text: str, state: dict, update: Update):
        """Processes filename input for saving code."""
        temp_path = state.get("temp_path")
        filename = text.strip()
        
        # Handle discard
        if filename.lower() == 'discard':
            if os.path.exists(temp_path):
                os.remove(temp_path)
            await update.message.reply_text("🗑️ Code file discarded.")
            await self.agent.session_manager.add_context_data(user_id, "active_state", None)
            return
        
        # Validate filename
        if not filename:
            await update.message.reply_text("Filename cannot be empty.")
            return
        
        # Handle default filename
        if filename.lower() == 'default':
            timestamp = asyncio.get_running_loop().time()
            _, ext = os.path.splitext(temp_path)
            filename = f"received_code_{int(timestamp)}{ext}"
        
        # Add extension if missing
        if "." not in filename:
            _, ext = os.path.splitext(temp_path)
            filename += ext
        
        try:
            target_path = save_code_to_workspace(temp_path, filename)
            await update.message.reply_text(f"✅ Saved to `{target_path}`", parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Failed to save file: {e}")
            await update.message.reply_text(f"❌ Failed to save: {e}")
        
        # Clear state
        await self.agent.session_manager.add_context_data(user_id, "active_state", None)

    async def _process_pdf_save_input(self, user_id: int, text: str, state: dict, update: Update):
        """Processes input for final PDF save/generation after Gamma opened or automation triggered."""
        import pyautogui
        import pyperclip
        
        input_text = text.strip()
        topic = state.get("topic", "document")
        suggested_title = state.get("suggested_title", "document")
        
        # Check if they provided a new title or just said "save"
        if input_text.lower() == 'save':
            title = suggested_title
        else:
            # Check if input starts with a title and maybe has a URL
            # but usually it's just the title or just the word 'save'
            title = "".join([c if c.isalnum() else "_" for c in input_text.split('http')[0].strip()])
            
        await update.message.reply_text(f"📝 Preparing to save PDF as: *{title}.pdf*...\n\n_Attempting to fetch current Gamma URL..._", parse_mode="Markdown")
        
        url = None
        
        # 1. Try to auto-capture URL if user said "save"
        if input_text.lower() == 'save' and pyautogui:
            try:
                # Give user 1s to click Chrome if they aren't on it (unlikely but good for safety)
                # Assuming browser is still open/active from cmd_pdf
                # Shortcut to focus URL bar and copy
                pyautogui.hotkey('ctrl', 'l')
                await asyncio.sleep(0.5)
                pyautogui.hotkey('ctrl', 'c')
                await asyncio.sleep(0.5)
                url = pyperclip.paste()
                
                if "gamma.app" not in url:
                    url = None
            except Exception as e:
                logger.warning(f"Could not auto-capture URL: {e}")

        # 2. Check if user provided a URL in the message
        if not url:
            url_match = re.search(r'https?://[^\s]+', input_text)
            url = url_match.group(0) if url_match else state.get("url")
        
        # 3. Handle manual input required
        if not url or url == "https://gamma.app/":
            await update.message.reply_text(
                "🔗 *URL Needed*\n\n"
                "I couldn't automatically grab the specific Gamma URL of your presentation. "
                "Please **copy and paste the link from your browser address bar** here so I can finish the conversion!",
                parse_mode="Markdown"
            )
            # Update state with the title, but keep state active
            state["suggested_title"] = title
            await self.agent.session_manager.add_context_data(user_id, "active_state", state)
            return

        # Success - Got URL
        await update.message.reply_text(f"⏳ *Processing presentation from:* `{url}`\n\n_Please wait while I convert this to a PDF..._", parse_mode="Markdown")
        
        try:
            # Optional: Capture final result screenshot first
            try:
                await self.bot.cmd_screenshot(update, context=None) # Fake context for simple call
            except: pass

            pdf_tool = self.agent.tools.get_tool("generate_pdf")
            if pdf_tool:
                result = await pdf_tool.execute(
                    {"url": url, "title": title},
                    {}
                )
                await update.message.reply_text(result, parse_mode="Markdown")
            else:
                await update.message.reply_text("❌ PDF Tool is not available.")
        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            await update.message.reply_text(f"❌ PDF generation failed: {e}")
            
        # Clear state
        await self.agent.session_manager.add_context_data(user_id, "active_state", None)

    async def _handle_natural_command(self, text: str, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """Dispatches natural language commands by detecting intent from keywords."""
        lower_text = text.lower().strip()
        
        # Iterate through intents and check for keyword matches
        for intent, keywords in self.intent_map.items():
            for keyword in keywords:
                # Check if keyword exists in text as a whole word or significant phrase
                if re.search(rf"\b{re.escape(keyword)}\b", lower_text):
                    # We found a potential match!
                    # For some generic keywords like "music", we only trigger if there's more context or specific intent
                    if keyword in ["music", "pdf", "status"] and len(lower_text.split()) < 2:
                        continue
                        
                    logger.info(f"Detected intent '{intent}' from keyword '{keyword}'")
                    return await self.handler_map[intent](text, update, context)
            
        return False

    # Command Handler Methods
    
    async def _handle_play_command(self, text, update, context):
        if text.lower().strip() == "play":
            await self.bot.cmd_media_control(update, context)
        else:
            song_query = text[5:].strip()
            if not song_query or len(song_query) < 2:
                await update.message.reply_text("🎵 Specify a song name. Example: `play Never Gonna Give You Up`", parse_mode="Markdown")
            else:
                context.args = [song_query]
                await self.bot.cmd_play(update, context)
        return True

    async def _handle_write_command(self, text, update, context):
        context.args = [text[6:].strip()]
        await self.bot.cmd_write(update, context)
        return True

    async def _handle_task_command(self, text, update, context):
        context.args = [text[5:].strip()]
        await self.bot.cmd_task(update, context)
        return True

    async def _handle_weather_command(self, text, update, context):
        context.args = [text[8:].strip()]
        await self.bot.cmd_weather(update, context)
        return True

    async def _handle_screenshot_command(self, text, update, context):
        await self.bot.cmd_screenshot(update, context)
        return True

    async def _handle_pdf_command(self, text, update, context):
        # Extract the topic by removing the command prefix
        lower_text = text.lower()
        if "generate pdf" in lower_text:
            topic = text[lower_text.find("generate pdf") + 12:].strip()
        elif "create pdf" in lower_text:
            topic = text[lower_text.find("create pdf") + 10:].strip()
        else:
            topic = text.strip()
            
        context.args = [topic] if topic else []
        await self.bot.cmd_pdf(update, context)
        return True

    async def _handle_status_command(self, text, update, context):
        await self.bot.cmd_status(update, context)
        return True

    async def _handle_clear_command(self, text, update, context):
        if "history" in text.lower() or "chat" in text.lower():
            await self.bot.cmd_clear(update, context)
            return True
        return False

    async def _handle_clip_command(self, text, update, context):
        await self.bot.cmd_clip(update, context)
        return True

    async def _handle_stop_command(self, text, update, context):
        if any(x in text.lower() for x in ["music", "video", "youtube"]):
            await self.bot.cmd_stop(update, context)
            return True
        return False

    async def _handle_save_command(self, text, update, context):
        await update.message.reply_text("Please share the code you want to save, or use the Save button when code is shown.")
        return True

    async def _handle_search_command(self, text, update, context):
        context.args = text[7:].strip().split()
        await self.bot.cmd_search(update, context)
        return True

    async def _handle_activity_command(self, text, update, context):
        activity = self.agent.get_current_activity()
        await update.message.reply_text(activity)
        return True

    async def _handle_exec_command(self, text, update, context):
        cmd_content = text[text.lower().find("exec")+4:].strip() if "exec" in text.lower() else text[text.lower().find("command")+7:].strip()
        context.args = [cmd_content]
        await self.bot.cmd_exec(update, context)
        return True

    async def _handle_kali_command(self, text, update, context):
        cmd_content = text[text.lower().find("kali")+4:].strip()
        context.args = [cmd_content]
        await self.bot.cmd_kali(update, context)
        return True

        return False

    async def _handle_chat_fallback(self, text: str, user_id: int, update: Update):
        """Fallback to AI chat if no commands or states were matched."""
        await update.message.chat.send_action(action="typing")
        
        try:
            response = await self.agent.chat(text, user_id)
            if not response or not response.strip():
                await update.message.reply_text("I couldn't generate a response.")
                return
            await update.message.reply_text(response, parse_mode="Markdown")
        except Exception as e:
            logger.error(f"Error handling text: {e}")
            await update.message.reply_text("I encountered a processing error.")

    @restricted
    async def handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle incoming documents"""
        file_name = update.message.document.file_name
        await update.message.reply_text(f"Received file: {file_name}. Use /task to analyze it.")

    async def handle_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle incoming photos with vision analysis"""
        await update.message.chat.send_action(action="typing")
        
        status_msg = await update.message.reply_text("Processing image...", parse_mode="Markdown")
        
        try:
            photo_file = await update.message.photo[-1].get_file()
            
            photo_bytes = await photo_file.download_as_bytearray()
            base64_image = base64.b64encode(photo_bytes).decode('utf-8')
            
            prompt = update.message.caption if update.message.caption else "Describe this image in detail."
            
            # Ensure we give context for vision model
            system_prompt = "You are a vision-capable AI. Analyze the provided image and answer the user's request based on the visual content."
            
            response = await self.agent.llm.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                images=[base64_image]
            )
            
            if not response:
                response = "I couldn't analyze the image. Make sure you have a vision-capable model (like llama3.2-vision) selected."

            await status_msg.edit_text(f"Image Analysis\n\n{response}", parse_mode="Markdown")
            
        except Exception as e:
            logger.error(f"Image analysis failed: {e}")
            await status_msg.edit_text(f"Analysis Failed\n\nError: {str(e)}")
