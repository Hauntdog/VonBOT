import pyperclip
from typing import Dict, Any
from tools.base import BaseTool
from utils.logger import get_logger

logger = get_logger(__name__)

class ClipboardTool(BaseTool):
    def get_description(self) -> str:
        return """
        Read from or write to the system clipboard.
        Parameters:
        - action: 'read' or 'write'
        - text: (Required for write) The text to copy to clipboard
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        action = parameters.get('action', 'read')
        
        try:
            if action == 'write':
                text = parameters.get('text')
                if not text:
                    return "❌ No text provided to write to clipboard."
                pyperclip.copy(text)
                return f"📋 *Text Copied to Clipboard*\n\n`{text[:100]}...`"
            else:
                text = pyperclip.paste()
                if not text:
                    return "📋 Clipboard is currently empty."
                return f"📋 *Clipboard Content:*\n\n{text}"
                
        except Exception as e:
            return f"❌ Clipboard operation failed: {str(e)}"
