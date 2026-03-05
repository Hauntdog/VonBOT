"""
Main entry point for VonBot application.
"""
import asyncio
import signal
import sys
import threading
from pathlib import Path
from typing import Optional

# Ensure the src directory is in the path for imports
_src_dir = Path(__file__).parent
if str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))

# Load .env variables
from dotenv import load_dotenv
load_dotenv()

import yaml

from bot.telegram_bot import TelegramBot
from utils.logger import get_logger
from agent.core import AgentCore
from llm.ollama_client import OllamaClient
from storage.database import DatabaseManager
from web_server import start_web_server_thread

from config.constants import (
    DEFAULT_OLLAMA_URL, 
    DEFAULT_MODEL, 
    DEFAULT_DATABASE_PATH,
    DEFAULT_WEB_SERVER_PORT
)

logger = get_logger(__name__)


class VonBotApplication:
    """
    Main application class for VonBot.
    Handles initialization, running, and graceful shutdown of all components.
    """
    
    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize the application.
        
        Args:
            config_path: Optional path to config file.
        """
        self.agent: Optional[AgentCore] = None
        self.bot: Optional[TelegramBot] = None
        self.database_manager: Optional[DatabaseManager] = None
        self.shutdown_event = asyncio.Event()
        self.config_path = config_path

    async def initialize(self) -> None:
        """Initialize all components including agent and bot."""
        # Show Banner
        from utils.banner import display_interface
        display_interface()
        
        logger.info("Initializing VonBot...")
        
        # Load settings
        settings: dict = {}
        if self.config_path and self.config_path.exists():
            try:
                with open(self.config_path, "r") as f:
                    settings = yaml.safe_load(f) or {}
                logger.info(f"Loaded config from {self.config_path}")
            except OSError as e:
                logger.error(f"Failed to load settings from {self.config_path}: {e}")
        else:
            # Try default location
            project_root = Path(__file__).parent.parent
            default_config = project_root / "config" / "settings.yaml"
            if default_config.exists():
                try:
                    with open(default_config, "r") as f:
                        settings = yaml.safe_load(f) or {}
                except OSError as e:
                    logger.error(f"Failed to load default settings: {e}")

        # Initialize Database Manager
        db_path = Path(settings.get("paths", {}).get("database", DEFAULT_DATABASE_PATH))
        self.database_manager = DatabaseManager(db_path=db_path)
        await self.database_manager.initialize()
        logger.info("Database initialized")

        # Initialize Ollama client
        ollama_url = settings.get("llm", {}).get("ollama_base_url", DEFAULT_OLLAMA_URL)
        ollama = OllamaClient(base_url=ollama_url)
        
        connection = await ollama.check_connection()
        if not connection:
            logger.warning("Could not connect to Ollama. Ensure it is running.")
            
        # Set default model
        default_model = settings.get("llm", {}).get("default_model", DEFAULT_MODEL)
        try:
            ollama.switch_model(default_model)
            logger.info(f"Using model: {default_model}")
        except ValueError as e:
            logger.warning(f"Default model {default_model} not available. Using fallback.")
        
        # Initialize Agent Core with database support
        self.agent = AgentCore(llm_client=ollama, database_manager=self.database_manager)
        await self.agent.initialize()
        
        # Initialize Telegram Bot
        self.bot = TelegramBot(agent=self.agent)
        
        logger.info("All components initialized successfully")
        
    async def run(self) -> None:
        """Run the application with graceful shutdown handling."""
        await self.initialize()
        
        # Setup graceful shutdown
        loop = asyncio.get_running_loop()
        
        # Register signal handlers for graceful shutdown (Windows compatible)
        try:
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(
                    sig, 
                    lambda s=sig: asyncio.create_task(self.shutdown(sig))
                )
        except (NotImplementedError, AttributeError):
            # Windows doesn't support add_signal_handler, use callback directly
            pass
        
        # Also handle Windows console events
        if sys.platform == 'win32':
            import win32api
            def handle_win_signal(sig):
                asyncio.create_task(self.shutdown(sig))
            win32api.SetConsoleCtrlHandler(handle_win_signal, True)
        try:
            # Start Web Server for Music Interface early
            logger.info("Starting Music Control Web Interface...")
            start_web_server_thread(port=5000)
            logger.info("Music interface available at http://localhost:5000")

            # Start bot with retry logic
            bot_started = await self.bot.start()
            if not bot_started:
                logger.error("Failed to start bot (check your TELEGRAM_BOT_TOKEN).")
                logger.info("Keeping web interface running. Press Ctrl+C to stop.")
                # Keep loop alive even if bot fails so web server stays up
                while not self.shutdown_event.is_set():
                    await asyncio.sleep(1)
                return
            
            logger.info("VonBot is running. Press Ctrl+C to stop.")
            
            # Keep the main loop alive and handle shutdown
            while not self.shutdown_event.is_set():
                await asyncio.sleep(1)
                
        except asyncio.CancelledError:
            logger.info("Main loop cancelled")
            await self.shutdown()
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            await self.shutdown()
        except Exception as e:
            logger.error(f"Application error: {e}")
            await self.shutdown()
            
    async def shutdown(self, sig: Optional[int] = None) -> None:
        """
        Graceful shutdown of all components.
        
        Args:
            sig: Signal number that triggered shutdown (optional)
        """
        sig_name = signal.Signals(sig).name if sig else "Unknown"
        logger.info(f"Shutting down VonBot (signal: {sig_name})...")
        
        if self.bot:
            try:
                await self.bot.stop()
            except Exception as e:
                logger.error(f"Error stopping bot: {e}")
        
        if self.agent:
            try:
                await self.agent.cleanup()
            except Exception as e:
                logger.error(f"Error cleaning up agent: {e}")
        
        if self.database_manager:
            try:
                # Cleanup old data and close connections
                await self.database_manager.cleanup_old_data(days=90)
                logger.info("Database cleanup completed")
            except Exception as e:
                logger.error(f"Error during database cleanup: {e}")
        
        self.shutdown_event.set()
        logger.info("VonBot shutdown complete")


def main(config_path: Optional[Path] = None) -> None:
    """
    Main entry point for VonBot.
    
    Args:
        config_path: Optional path to configuration file.
    """
    # Check for CLI mode
    if "--cli" in sys.argv:
        from cli import start_cli
        try:
            if sys.platform == 'win32':
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            asyncio.run(start_cli())
            return
        except KeyboardInterrupt:
            print("\nExiting CLI...")
            sys.exit(0)
        except Exception as e:
            print(f"CLI Error: {e}")
            sys.exit(1)

    app = VonBotApplication(config_path=config_path)
    
    try:
        if sys.platform == 'win32':
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        asyncio.run(app.run())
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except asyncio.CancelledError:
        logger.info("Asyncio cancelled")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
