from typing import Dict, Type
from tools.base import BaseTool
from utils.logger import get_logger
from tools.file_tools import (
    FileReadTool, 
    FileWriteTool, 
    FolderListTool, 
    FolderCreateTool,
    FileCopyTool, 
    FileMoveTool, 
    FileSearchTool, 
    FileInfoTool,
    FileDeleteTool,
    LaptopControlTool
)
from tools.code_tools import PythonExecuteTool, BashExecuteTool
from tools.web_tools import WebFetchTool, WebSearchTool, WebOpenTool
from tools.system_tools import SystemInfoTool, KaliExecuteTool, KaliAssistTool
from tools.screenshot_tools import ScreenshotTool
from tools.pdf_tools import PDFTool, PDFListTool
from tools.clipboard_tools import ClipboardTool
from tools.music_tools import MusicPlayerTool, QuickMusicTool

logger = get_logger(__name__)

class ToolRegistry:
    def __init__(self):
        self.tools: Dict[str, BaseTool] = {}
        
    async def initialize(self):
        """Load default toolset asynchronously"""
        logger.info("Initializing tools...")
        default_tools = [
            # File Management Tools (with deletion protection)
            FileReadTool(),
            FileWriteTool(),
            FolderListTool(),
            FolderCreateTool(),
            FileCopyTool(),
            FileMoveTool(),
            FileSearchTool(),
            FileInfoTool(),
            FileDeleteTool(),
            LaptopControlTool(),
            
            # Code Execution Tools
            PythonExecuteTool(),
            BashExecuteTool(),
            
            # Web Tools
            WebFetchTool(),
            WebSearchTool(),
            WebOpenTool(),
            
            # System Tools
            SystemInfoTool(),
            KaliExecuteTool(),
            KaliAssistTool(),
            ScreenshotTool(),
            
            # PDF Tools
            PDFTool(),
            PDFListTool(),
            
            # Utility Tools
            ClipboardTool(),
            
            # Music Tools
            MusicPlayerTool(),
            QuickMusicTool(),
        ]
        
        for tool in default_tools:
            self.register_tool(tool)
        
        logger.info(f"Loaded {len(self.tools)} tools")
            
    def register_tool(self, tool: BaseTool):
        """Register a tool"""
        self.tools[tool.name] = tool
        
    def get_tool(self, name: str) -> BaseTool:
        """Get tool by name"""
        return self.tools.get(name)
        
    def get_tool_descriptions(self) -> str:
        """Get formatted tool descriptions for LLM context"""
        descriptions = []
        for name, tool in self.tools.items():
            descriptions.append(f"Tool: {name}\n{tool.description}\n")
        return "\n".join(descriptions)
        
    async def cleanup(self):
        """Cleanup tools"""
        pass
