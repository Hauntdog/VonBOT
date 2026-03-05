import os
import subprocess
import sys
import shutil
import tempfile
from pathlib import Path
from utils.logger import get_logger

logger = get_logger(__name__)

async def create_temp_code_file(content: str, extension: str = "py") -> str:
    """Creates a temporary file with the given content."""
    try:
        if not extension.startswith('.'):
            extension = f".{extension}"
            
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix=extension, delete=False, encoding='utf-8')
        temp_file.write(content)
        temp_file.close()
        return temp_file.name
    except Exception as e:
        logger.error(f"Failed to create temp file: {e}")
        raise

async def open_in_vscode(file_path: str) -> dict:
    """
    Opens the file in VS Code.
    Returns dict with 'success' (bool) and 'message' (str).
    """
    result = {"success": False, "message": ""}
    
    try:
        code_path = shutil.which("code")
        
        if code_path:
            # Found VS Code, launch it
            if os.name == 'nt':
                # Windows
                subprocess.Popen([code_path, file_path], shell=True)
            else:
                subprocess.Popen([code_path, file_path])
                
            result["success"] = True
            result["message"] = "Code opened in VS Code"
            result["method"] = "vscode"
        else:
            # VS Code not found
            logger.warning("VS Code 'code' command not found in PATH")
            
            # Fallback
            try:
                if os.name == 'nt':
                    os.startfile(file_path)
                else:
                    opener = 'open' if sys.platform == 'darwin' else 'xdg-open'
                    # Use Popen instead of call to avoid blocking the bot
                    subprocess.Popen([opener, file_path], stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
                    
                result["success"] = True # Still "successful" opening, just not VS Code specifically
                result["message"] = "VS Code not found. Opened in default editor."
                result["method"] = "default"
            except Exception as e:
                logger.warning(f"Default editor fallback failed: {e}")
                result["success"] = False
                result["message"] = f"Failed to open editor: {e}"
            
        return result
        
    except Exception as e:
        logger.error(f"Failed to open editor: {e}")
        result["message"] = f"Failed to open editor: {e}"
        return result

def save_code_to_workspace(source_path: str, filename: str = None) -> str:
    """Moves a temp file to the workspace data directory."""
    try:
        # Determine workspace path
        # Use User's Documents folder
        user_home = Path.home()
        workspace_dir = user_home / "Documents" / "VonBot_Code"
        logger.info(f"Workspace directory: {workspace_dir}")
        workspace_dir.mkdir(parents=True, exist_ok=True)
        
        if not filename:
             filename = os.path.basename(source_path)
             
        logger.info(f"Source file: {source_path}, Target filename: {filename}")
        target_path = workspace_dir / filename
        logger.info(f"Target path: {target_path}")
        
        # Check if source file exists
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"Source file does not exist: {source_path}")
            
        shutil.move(source_path, target_path)
        logger.info(f"Successfully saved to: {target_path}")
        return str(target_path)
    except Exception as e:
        logger.error(f"Failed to save file: {e}")
        raise
