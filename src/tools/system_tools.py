import psutil
import platform
import os
import datetime
import asyncio
import re
from typing import Dict, Any
from tools.base import BaseTool
from utils.logger import get_logger

logger = get_logger(__name__)

class SystemInfoTool(BaseTool):
    def get_description(self) -> str:
        return """
        Get detailed information about the host system's hardware and performance.
        Includes CPU usage, RAM, Disk, and OS details.
        No parameters required.
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        try:
            # CPU
            cpu_usage = psutil.cpu_percent(interval=0.5)
            cpu_count = psutil.cpu_count()
            
            # RAM
            virtual_mem = psutil.virtual_memory()
            ram_usage = virtual_mem.percent
            ram_total = virtual_mem.total / (1024**3)
            ram_used = virtual_mem.used / (1024**3)
            
            # Disk
            disk = psutil.disk_usage('/')
            disk_usage = disk.percent
            disk_total = disk.total / (1024**3)
            
            # OS
            system = platform.system()
            release = platform.release()
            uptime = datetime.datetime.fromtimestamp(psutil.boot_time()).strftime("%Y-%m-%d %H:%M:%S")
            
            report = f"""
💻 *System Intelligence Report*
--------------------------------
🚀 *Performance*
• CPU Usage: {cpu_usage}% ({cpu_count} Cores)
• RAM Usage: {ram_usage}% ({ram_used:.1f}GB / {ram_total:.1f}GB)
• Disk Usage: {disk_usage}% ({disk_total:.1f}GB Total)

🛠️ *Environment*
• OS: {system} {release}
• Uptime Since: {uptime}
• Process ID: {os.getpid()}
--------------------------------
"""
            return report
            
        except Exception as e:
            return f"❌ Failed to retrieve system info: {str(e)}"

class KaliExecuteTool(BaseTool):
    def get_description(self) -> str:
        return """
        Execute Kali Linux system commands and security tools.
        Use this to run actual audits, network scans, or tool executions.
        Parameters:
        - command: The shell command to execute (e.g., 'nmap -sS -A localhost')
        - timeout: Maximum execution time in seconds (default: 60)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        command = parameters.get('command', '')
        timeout = parameters.get('timeout', 60)
        
        if not command:
            return "❌ No command provided."
            
        # Basic safety check for extremely dangerous commands
        blocked = ['rm -rf /', '> /dev/sda', 'mkfs', ':(){ :|:& };:']
        for pattern in blocked:
            if re.search(pattern, command):
                return f"❌ Command blocked for safety: {pattern}"

        try:
            # Execute the command
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
                output = stdout.decode('utf-8', errors='replace').strip()
                error_out = stderr.decode('utf-8', errors='replace').strip()
                
                result = ""
                if output:
                    result += output
                if error_out:
                    if result:
                        result += "\n\n[ERRORS/STDERR]:\n"
                    result += error_out
                    
                if not result:
                    result = f"Command executed successfully with no output (Exit Code: {process.returncode})"
                    
                return result
                
            except asyncio.TimeoutError:
                try:
                    process.kill()
                except:
                    pass
                return f"⏱️ Execution timed out after {timeout} seconds"
                
        except Exception as e:
            return f"❌ Error executing Kali command: {str(e)}"

class KaliAssistTool(BaseTool):
    def get_description(self) -> str:
        return """
        Generate or explain Kali Linux commands and security workflows.
        Use this when you need to "write" a command or understand how a tool works.
        Parameters:
        - query: What you want to do (e.g., 'How to use Metasploit for SMB scans?')
        - detail_level: 'basic' or 'advanced'
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        # This tool is intended to be called by the Agent to get help constructing commands
        # In this implementation, we'll return a helpful template that the LLM can use
        query = parameters.get('query', '')
        return f"Constructing an expert Kali command for: {query}. Please provide the exact syntax and options used in professional penetration testing."
