"""
CLI Interface for VonBot.
Allows direct interaction with the AgentCore from the terminal.
"""
import asyncio
import sys
import os
from pathlib import Path
from typing import Optional
import colorama
from colorama import Fore, Style

# Ensure the src directory is in the path for imports
_src_dir = Path(__file__).parent
if str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))

from agent.core import AgentCore
from llm.ollama_client import OllamaClient
from storage.database import DatabaseManager
from utils.logger import get_logger
from utils.banner import display_interface
from config.constants import DEFAULT_OLLAMA_URL, DEFAULT_MODEL, DEFAULT_DATABASE_PATH

# Initialize colorama
colorama.init()

logger = get_logger(__name__)

class VonBotCLI:
    def __init__(self, model_name: str = DEFAULT_MODEL):
        self.agent = None
        self.model_name = model_name
        self.user_id = 1001  # Default local user ID
        
    async def initialize(self):
        """Initialize core components for CLI mode."""
        display_interface()
        print(f"{Fore.CYAN}[SYSTEM]{Style.RESET_ALL} Initializing VonBot CLI Mode...")
        
        # Initialize Database
        db_manager = DatabaseManager(db_path=DEFAULT_DATABASE_PATH)
        await db_manager.initialize()
        
        # Initialize LLM
        ollama = OllamaClient(base_url=DEFAULT_OLLAMA_URL)
        if not await ollama.check_connection():
            print(f"{Fore.RED}[ERROR]{Style.RESET_ALL} Could not connect to Ollama. Please ensure 'ollama serve' is running.")
            return False
            
        try:
            ollama.switch_model(self.model_name)
        except Exception:
            print(f"{Fore.YELLOW}[WARNING]{Style.RESET_ALL} Model '{self.model_name}' not found. Using current Ollama model.")
            
        # Initialize Agent
        self.agent = AgentCore(llm_client=ollama, database_manager=db_manager)
        await self.agent.initialize()
        
        print(f"{Fore.GREEN}[READY]{Style.RESET_ALL} VonBot is ready to chat! Type 'exit' or 'quit' to close.")
        print("-" * 50)
        return True

    async def run(self):
        """Run the interactive CLI loop."""
        if not await self.initialize():
            return

        while True:
            try:
                # Get user input
                user_input = input(f"{Fore.BLUE}You > {Style.RESET_ALL}").strip()
                
                if not user_input:
                    continue
                    
                if user_input.lower() in ['exit', 'quit', 'bye']:
                    print(f"{Fore.MAGENTA}VonBot > {Style.RESET_ALL}Goodbye! Have a great day! ✨")
                    break
                
                # Show thinking indicator
                print(f"{Fore.MAGENTA}VonBot > {Style.RESET_ALL}", end="", flush=True)
                
                # Handle special CLI commands (direct execution)
                if user_input.startswith("!"):
                    command = user_input[1:].strip()
                    # Execute as system command
                    from tools.code_tools import BashExecuteTool
                    tool = BashExecuteTool()
                    result = await tool.execute({"command": command}, {})
                    print(f"\n{Fore.YELLOW}[SHELL OUTPUT]:\n{result}{Style.RESET_ALL}")
                    continue

                # Process through agent
                response = await self.agent.chat(user_input, self.user_id)
                
                # Print response
                print(response)
                print() # New line for better spacing
                
            except KeyboardInterrupt:
                print(f"\n{Fore.MAGENTA}VonBot > {Style.RESET_ALL}Interrupt received. Type 'exit' to close properly.")
            except Exception as e:
                print(f"\n{Fore.RED}[INTERNAL ERROR]{Style.RESET_ALL} Something went wrong: {e}")
                logger.error(f"CLI Error: {e}")

async def start_cli(model: str = DEFAULT_MODEL):
    cli = VonBotCLI(model)
    await cli.run()

if __name__ == "__main__":
    asyncio.run(start_cli())
