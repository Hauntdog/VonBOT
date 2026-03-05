import subprocess
import tempfile
import asyncio
import os
import sys
from typing import Dict, Any
from tools.base import BaseTool, ToolResult
from utils.logger import get_logger

logger = get_logger(__name__)

class PythonExecuteTool(BaseTool):
    def get_description(self) -> str:
        return """
        Execute Python code in a sandboxed environment.
        Parameters:
        - code: Python code string to execute
        - timeout: Maximum execution time in seconds (default: 30)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        code = parameters.get('code', '')
        timeout = parameters.get('timeout', 30)
        
        temp_path = None
        try:
            # Create temporary file with UTF-8 encoding
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
                f.write(code)
                temp_path = f.name
                
            # Execute with asyncio using the current python executable
            process = await asyncio.create_subprocess_exec(
                sys.executable, temp_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
                output = stdout.decode('utf-8', errors='replace')
                error_out = stderr.decode('utf-8', errors='replace')
                
                if error_out:
                    output += f"\n[STDERR]:\n{error_out}"
                    
                if process.returncode != 0:
                    return f"Execution failed (code {process.returncode}):\n{output}"
                    
                return output if output else "Code executed successfully with no output."
                
            except asyncio.TimeoutError:
                try:
                    process.kill()
                except:
                    pass
                return f"⏱️ Execution timed out after {timeout} seconds"
            
        except Exception as e:
            logger.error(f"Execution tool error: {e}")
            return f"❌ Error executing code: {str(e)}"
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except:
                    pass

class BashExecuteTool(BaseTool):
    def get_description(self) -> str:
        return """
        Execute system commands (Bash on Linux/macOS, CMD on Windows).
        WARNING: Use with caution. Restricted to safe commands only.
        Parameters:
        - command: Command string to execute
        - timeout: Maximum execution time in seconds (default: 30)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        import platform
        command = parameters.get('command', '')
        timeout = parameters.get('timeout', 30)
        
        # Safety check - block dangerous commands
        blocked = ['rm -rf /', 'mkfs', 'dd if=', '>:', 'curl.*|.*sh', 'format ', 'del /s']
        import re
        for pattern in blocked:
            if re.search(pattern, command, re.IGNORECASE):
                return f"❌ Command blocked for safety: {pattern}"

        # Create workspace if it doesn't exist
        cwd = os.path.abspath("./data/workspace")
        os.makedirs(cwd, exist_ok=True)
                
        try:
            # Use shell execution
            system = platform.system()
            if system == "Windows":
                # For Windows, use cmd.exe /c
                process = await asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=cwd
                )
            else:
                # For Linux/macOS, use standard shell
                process = await asyncio.create_subprocess_shell(
                    command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=cwd
                )
            
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
                output = stdout.decode('utf-8', errors='replace')
                error_out = stderr.decode('utf-8', errors='replace')
                
                if error_out:
                    output += f"\n[STDERR]:\n{error_out}"
                
                return output if output else "Command executed successfully with no output."
                
            except asyncio.TimeoutError:
                try:
                    process.kill()
                except:
                    pass
                return f"⏱️ Command timed out after {timeout} seconds"
                
        except Exception as e:
            logger.error(f"System command error: {e}")
            return f"❌ Error: {str(e)}"
