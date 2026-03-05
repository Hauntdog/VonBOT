from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass
from typing import List

@dataclass
class ToolResult:
    success: bool
    output: str
    error: Optional[str] = None
    metadata: Dict[str, Any] = None

class BaseTool(ABC):
    def __init__(self):
        self.name = self.__class__.__name__
        self.description = self.get_description()
        
    @abstractmethod
    def get_description(self) -> str:
        """Return tool description for LLM"""
        pass
        
    @abstractmethod
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        """Execute tool and return result string"""
        pass
        
    def validate_params(self, required: List[str], provided: Dict[str, Any]) -> bool:
        """Validate required parameters"""
        return all(p in provided for p in required)
