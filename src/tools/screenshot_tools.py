from typing import Dict, Any
from tools.base import BaseTool
import pyautogui
import os
from datetime import datetime

class ScreenshotTool(BaseTool):
    def get_description(self) -> str:
        return "Take a screenshot of the current screen. Parameters: filename (optional)"
    
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        import platform
        import subprocess
        
        try:
            filename = parameters.get("filename", f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
            # Ensure path exists or use a default data directory
            output_dir = "data/screenshots"
            os.makedirs(output_dir, exist_ok=True)
            path = os.path.abspath(os.path.join(output_dir, filename))
            
            system = platform.system()
            success = False
            
            # Try Linux-specific tools first if on Linux for better reliability in some envs
            if system == "Linux":
                # Try scrot
                try:
                    subprocess.run(["scrot", path], check=True, capture_output=True)
                    success = True
                except (subprocess.CalledProcessError, FileNotFoundError):
                    # Try gnome-screenshot
                    try:
                        subprocess.run(["gnome-screenshot", "-f", path], check=True, capture_output=True)
                        success = True
                    except (subprocess.CalledProcessError, FileNotFoundError):
                        pass
            
            # Fallback to pyautogui
            if not success:
                try:
                    import pyautogui
                    pyautogui.screenshot(path)
                    success = True
                except Exception as e:
                    return f"❌ Error taking screenshot: {str(e)}. Note: On Linux, ensure 'scrot' or 'gnome-screenshot' is installed, or that X11 is available."
            
            if success:
                return f"📸 Screenshot saved to {path}"
            else:
                return "❌ Failed to take screenshot with all available methods."
                
        except Exception as e:
            return f"❌ Error taking screenshot: {str(e)}"
