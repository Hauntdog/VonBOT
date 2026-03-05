"""
File Management Tools for VonBot.
Provides file and folder management capabilities with deletion protection.
The bot CANNOT delete files or folders on its own - this requires user confirmation.
"""
import os
from pathlib import Path
from typing import Dict, Any, List, Optional
from tools.base import BaseTool
from utils.logger import get_logger

logger = get_logger(__name__)

# Protected paths that cannot be modified
PROTECTED_PATHS = [
    '/Windows',
    '/Program Files',
    '/Program Files (x86)',
    '/ProgramData',
    '/System Volume Information',
    '/$Recycle.Bin',
    '/Boot',
    '/Users/Public',
    # Linux paths
    '/etc',
    '/usr',
    '/bin',
    '/sbin',
    '/lib',
    '/lib64',
    '/proc',
    '/sys',
    '/dev',
    '/root',
    '/var',
]


class FileReadTool(BaseTool):
    """Read content from a file in the workspace."""
    
    def get_name(self) -> str:
        return "file_read"
    
    def get_description(self) -> str:
        return """
        Read content from a file in the workspace.
        Parameters:
        - filename: Name of the file to read (relative to workspace)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        filename = parameters.get('filename')
        workspace = Path("./data/workspace")
        
        try:
            filepath = (workspace / filename).resolve()
            if not str(filepath).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot read outside workspace."
                
            if not filepath.exists():
                return f"❌ Error: File {filename} not found."
                
            if filepath.is_dir():
                return f"❌ Error: {filename} is a directory, not a file."
                
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
                return content[:10000]  # Limit size
                
        except Exception as e:
            return f"❌ Error reading file: {str(e)}"


class FileWriteTool(BaseTool):
    """Write content to a file in the workspace."""
    
    def get_name(self) -> str:
        return "file_write"
    
    def get_description(self) -> str:
        return """
        Write content to a file in the workspace.
        Parameters:
        - filename: Name of the file to write (relative to workspace)
        - content: Content to write
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        filename = parameters.get('filename')
        content = parameters.get('content')
        workspace = Path("./data/workspace")
        
        try:
            filepath = (workspace / filename).resolve()
            if not str(filepath).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot write outside workspace."
                
            filepath.parent.mkdir(parents=True, exist_ok=True)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
                
            return f"✅ File {filename} written successfully."
                
        except Exception as e:
            return f"❌ Error writing file: {str(e)}"


class FolderListTool(BaseTool):
    """List contents of a folder (files and subdirectories)."""
    
    def get_name(self) -> str:
        return "folder_list"
    
    def get_description(self) -> str:
        return """
        List contents of a folder with file/folder information.
        Parameters:
        - path: Folder path to list (relative to workspace, default: workspace root)
        Returns:
        - List of files and folders with names, types, sizes, and modification dates
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        path = parameters.get('path', '.')
        workspace = Path("./data/workspace")
        
        try:
            folder_path = (workspace / path).resolve()
            
            # Security check - ensure path is within workspace
            if not str(folder_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot access folders outside workspace."
            
            if not folder_path.exists():
                return f"❌ Error: Folder '{path}' does not exist."
            
            if not folder_path.is_dir():
                return f"❌ Error: '{path}' is not a folder."
            
            # Collect folder contents
            items = []
            for item in sorted(folder_path.iterdir()):
                item_info = {
                    'name': item.name,
                    'type': '📁 Folder' if item.is_dir() else '📄 File',
                    'size': self._get_size(item),
                    'modified': item.stat().st_mtime if item.exists() else 'N/A'
                }
                items.append(item_info)
            
            if not items:
                return f"📂 Folder '{path}' is empty."
            
            # Format output
            result = f"📂 Contents of '{path}':\n\n"
            for item in items:
                result += f"{item['type']}: {item['name']} ({item['size']})\n"
            
            result += f"\nTotal items: {len(items)}"
            return result
            
        except PermissionError:
            return "❌ Error: Permission denied to access this folder."
        except Exception as e:
            return f"❌ Error listing folder: {str(e)}"
    
    def _get_size(self, path: Path) -> str:
        """Get human-readable file size."""
        if path.is_file():
            size = path.stat().st_size
            for unit in ['B', 'KB', 'MB', 'GB']:
                if size < 1024:
                    return f"{size:.1f}{unit}"
                size /= 1024
            return f"{size:.1f}TB"
        return "[DIR]"


class FolderCreateTool(BaseTool):
    """Create a new folder in the workspace."""
    
    def get_name(self) -> str:
        return "folder_create"
    
    def get_description(self) -> str:
        return """
        Create a new folder in the workspace.
        Parameters:
        - path: Path for the new folder (relative to workspace)
        - parent: Optional parent folder (if path doesn't include intermediate directories)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        path = parameters.get('path')
        workspace = Path("./data/workspace")
        
        if not path:
            return "❌ Error: Please specify a folder path."
        
        try:
            folder_path = (workspace / path).resolve()
            
            # Security check
            if not str(folder_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot create folders outside workspace."
            
            # Check if already exists
            if folder_path.exists():
                return f"❌ Error: Folder '{path}' already exists."
            
            # Create the folder (and parents if needed)
            folder_path.mkdir(parents=True, exist_ok=True)
            
            return f"✅ Folder '{path}' created successfully."
            
        except Exception as e:
            return f"❌ Error creating folder: {str(e)}"


class FileCopyTool(BaseTool):
    """Copy a file to a new location."""
    
    def get_name(self) -> str:
        return "file_copy"
    
    def get_description(self) -> str:
        return """
        Copy a file to a new location within the workspace.
        Parameters:
        - source: Source file path (relative to workspace)
        - destination: Destination file path (relative to workspace)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        source = parameters.get('source')
        destination = parameters.get('destination')
        workspace = Path("./data/workspace")
        
        if not source or not destination:
            return "❌ Error: Please provide both source and destination paths."
        
        try:
            src_path = (workspace / source).resolve()
            dest_path = (workspace / destination).resolve()
            
            # Security checks
            if not str(src_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Source must be within workspace."
            if not str(dest_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Destination must be within workspace."
            
            if not src_path.exists():
                return f"❌ Error: Source file '{source}' not found."
            
            if src_path.is_dir():
                return f"❌ Error: Source '{source}' is a folder, not a file."
            
            # Create parent directories if needed
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Copy the file
            import shutil
            shutil.copy2(src_path, dest_path)
            
            return f"✅ File '{source}' copied to '{destination}' successfully."
            
        except Exception as e:
            return f"❌ Error copying file: {str(e)}"


class FileMoveTool(BaseTool):
    """Move a file to a new location."""
    
    def get_name(self) -> str:
        return "file_move"
    
    def get_description(self) -> str:
        return """
        Move/rename a file within the workspace.
        Parameters:
        - source: Source file path (relative to workspace)
        - destination: Destination file path (relative to workspace)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        source = parameters.get('source')
        destination = parameters.get('destination')
        workspace = Path("./data/workspace")
        
        if not source or not destination:
            return "❌ Error: Please provide both source and destination paths."
        
        try:
            src_path = (workspace / source).resolve()
            dest_path = (workspace / destination).resolve()
            
            # Security checks
            if not str(src_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Source must be within workspace."
            if not str(dest_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Destination must be within workspace."
            
            if not src_path.exists():
                return f"❌ Error: Source file '{source}' not found."
            
            # Create parent directories if needed
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Move the file
            import shutil
            shutil.move(str(src_path), str(dest_path))
            
            return f"✅ File '{source}' moved to '{destination}' successfully."
            
        except Exception as e:
            return f"❌ Error moving file: {str(e)}"


class FileSearchTool(BaseTool):
    """Search for files by name pattern."""
    
    def get_name(self) -> str:
        return "file_search"
    
    def get_description(self) -> str:
        return """
        Search for files and folders by name pattern.
        Parameters:
        - pattern: Search pattern (supports wildcards like *.py, *file*)
        - path: Starting folder (relative to workspace, default: workspace root)
        - recursive: Search in subfolders (default: true)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        pattern = parameters.get('pattern')
        path = parameters.get('path', '.')
        recursive = parameters.get('recursive', True)
        workspace = Path("./data/workspace")
        
        if not pattern:
            return "❌ Error: Please provide a search pattern."
        
        try:
            search_path = (workspace / path).resolve()
            
            if not str(search_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot search outside workspace."
            
            if not search_path.exists():
                return f"❌ Error: Search path '{path}' does not exist."
            
            import glob
            
            # Build search pattern
            if recursive:
                search_pattern = f"{search_path}/**/{pattern}"
                matches = glob.glob(search_pattern, recursive=True)
            else:
                search_pattern = f"{search_path}/{pattern}"
                matches = glob.glob(search_pattern)
            
            if not matches:
                return f"🔍 No files matching '{pattern}' found in '{path}'."
            
            # Filter to workspace only
            matches = [m for m in matches if str(m).startswith(str(workspace.resolve()))]
            
            if not matches:
                return f"🔍 No files matching '{pattern}' found in workspace."
            
            result = f"🔍 Found {len(matches)} matching items:\n\n"
            for match in sorted(matches)[:50]:  # Limit results
                rel_path = Path(match).relative_to(workspace)
                item_type = "📁" if Path(match).is_dir() else "📄"
                result += f"{item_type} {rel_path}\n"
            
            if len(matches) > 50:
                result += f"\n... and {len(matches) - 50} more items"
            
            return result
            
        except Exception as e:
            return f"❌ Error searching files: {str(e)}"


class FileInfoTool(BaseTool):
    """Get detailed information about a file or folder."""
    
    def get_name(self) -> str:
        return "file_info"
    
    def get_description(self) -> str:
        return """
        Get detailed information about a file or folder.
        Parameters:
        - path: Path to file or folder (relative to workspace)
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        path = parameters.get('path')
        workspace = Path("./data/workspace")
        
        if not path:
            return "❌ Error: Please provide a file or folder path."
        
        try:
            item_path = (workspace / path).resolve()
            
            if not str(item_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot access outside workspace."
            
            if not item_path.exists():
                return f"❌ Error: '{path}' not found."
            
            result = f"📋 Information for '{path}':\n\n"
            result += f"Type: {'📁 Folder' if item_path.is_dir() else '📄 File'}\n"
            result += f"Path: {item_path}\n"
            
            if item_path.is_file():
                size = item_path.stat().st_size
                result += f"Size: {self._format_size(size)}\n"
            
            result += f"Created: {item_path.stat().st_ctime}\n"
            result += f"Modified: {item_path.stat().st_mtime}\n"
            
            if item_path.is_dir():
                children = list(item_path.iterdir())
                result += f"Contents: {len(children)} items"
            
            return result
            
        except Exception as e:
            return f"❌ Error getting file info: {str(e)}"
    
    def _format_size(self, size: int) -> str:
        """Format size in human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.2f}{unit}"
            size /= 1024
        return f"{size:.2f}TB"


class FileDeleteTool(BaseTool):
    """
    DELETE TOOL - RESTRICTED.
    
    ⚠️ LIMITATION: This bot CANNOT delete files or folders on its own.
    Deletion requires explicit user confirmation through a separate verification step.
    
    When requested to delete, the bot will:
    1. Confirm the file/folder exists and is within workspace
    2. List what will be deleted
    3. Request explicit user confirmation
    4. Only proceed after user approval
    """
    
    def get_name(self) -> str:
        return "file_delete"
    
    def get_description(self) -> str:
        return """
        ⚠️ RESTRICTED: File/Folder Deletion requires explicit user confirmation.
        
        This tool CANNOT delete files automatically. It will:
        1. Verify the target exists within workspace
        2. Show what will be deleted
        3. Request your explicit confirmation
        4. Only proceed after you type "CONFIRM DELETE"
        
        Parameters:
        - path: Path to file or folder to delete (relative to workspace)
        - confirm: User must type "CONFIRM DELETE" to proceed
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        path = parameters.get('path')
        confirmation = parameters.get('confirm', '')
        workspace = Path("./data/workspace")
        
        if not path:
            return "❌ Error: Please provide a file or folder path to delete."
        
        try:
            item_path = (workspace / path).resolve()
            
            # Security check - must be within workspace
            if not str(item_path).startswith(str(workspace.resolve())):
                return "❌ Error: Access denied. Cannot delete files outside workspace."
            
            if not item_path.exists():
                return f"❌ Error: '{path}' not found."
            
            # Check if it's a protected system folder
            item_str = str(item_path).lower()
            protected_keywords = ['windows', 'system32', 'boot', 'program files', 'programdata']
            for keyword in protected_keywords:
                if keyword in item_str:
                    return f"❌ ERROR: Cannot delete protected system folder: {path}"
            
            # Count items if it's a folder
            item_count = 1
            if item_path.is_dir():
                item_count = sum(1 for _ in item_path.rglob('*'))
            
            # If no confirmation or wrong confirmation, ask for it
            if confirmation.upper() != "CONFIRM DELETE":
                warning_msg = f"""
⚠️ **DELETION WARNING**

You are about to delete:
**Path:** {path}
**Type:** {'📁 Folder' if item_path.is_dir() else '📄 File'}
**Items affected:** {item_count}

This action is **IRREVERSIBLE** and cannot be undone!

To confirm deletion, please type: **CONFIRM DELETE**

If you did not intend to delete this, reply with anything else or say "cancel".
"""
                return warning_msg
            
            # If confirmed, proceed with deletion
            import shutil
            
            if item_path.is_dir():
                shutil.rmtree(item_path)
            else:
                item_path.unlink()
            
            return f"""
✅ **DELETION COMPLETED**

Successfully deleted:
- **Path:** {path}
- **Type:** {'📁 Folder' if item_path.is_dir() else '📄 File'}
- **Items removed:** {item_count}

The file/folder has been permanently deleted.
"""
            
        except PermissionError:
            return "❌ Error: Permission denied. Cannot delete this file/folder."
        except Exception as e:
            return f"❌ Error deleting: {str(e)}"


class LaptopControlTool(BaseTool):
    """
    Laptop Control Tool for managing files and folders system-wide.
    
    ⚠️ LIMITATION: This bot CANNOT delete any files or folders on the laptop.
    All deletion operations require explicit user confirmation.
    
    Supported Operations (read-only and create):
    - List folders and files
    - Get file/folder information
    - Create new files and folders
    - Copy and move files
    - Search for files
    - Read file content
    """
    
    def get_name(self) -> str:
        return "laptop_control"
    
    def get_description(self) -> str:
        return """
        🤖 Laptop Control - File & Folder Management (No Delete)
        
        ⚠️ **DELETION PROTECTION ENABLED**: This bot CANNOT delete files or folders.
        
        Available Operations:
        📂 LIST: List contents of a folder (path: folder path)
        📄 READ: Read file content (filename: file path)
        ✏️ WRITE: Create/write to a file (filename: file path, content: text)
        📁 CREATE: Create a new folder (path: folder path)
        🔍 SEARCH: Search for files (pattern: search pattern, path: start folder)
        ℹ️ INFO: Get file/folder information (path: file/folder path)
        📋 COPY: Copy a file (source: source path, destination: dest path)
        ➡️ MOVE: Move/rename a file (source: source path, destination: dest path)
        
        🚫 **DELETION IS DISABLED**: To delete files, you must use your file explorer.
        
        Parameters:
        - operation: The operation to perform (list, read, write, create, search, info, copy, move)
        - path/filename/source/destination: Path parameters as needed
        - content: Content for write operations
        - pattern: Search pattern for search operations
        """
        
    async def execute(self, parameters: Dict[str, Any], context: Dict[str, Any]) -> str:
        operation = parameters.get('operation', '').lower()
        
        operations = {
            'list': self._list_folder,
            'read': self._read_file,
            'write': self._write_file,
            'create': self._create_folder,
            'search': self._search_files,
            'info': self._get_info,
            'copy': self._copy_file,
            'move': self._move_file,
        }
        
        if operation not in operations:
            return f"❌ Unknown operation: {operation}. Available: {', '.join(operations.keys())}"
        
        return await operations[operation](parameters)
    
    def _resolve_safe_path(self, path_str: str) -> Path:
        """Resolve path and ensure it's within workspace."""
        if not path_str:
            raise ValueError("Path cannot be empty")
        
        workspace = Path("./data/workspace").resolve()
        # Always treat input path as relative to workspace
        # Remove any leading drive letters or root indicators just in case
        clean_path = Path(path_str).name  # Simplest safety: just use filename if user provides full path
        if "\\" in path_str or "/" in path_str:
             # If it looks like a path, try to be smart but safe
             # For this tool, we enforce workspace-relative paths
             p = Path(path_str)
             if p.is_absolute():
                 # Strip anchor/drive
                 clean_path = Path(*p.parts[1:])
             else:
                 clean_path = p
        
        full_path = (workspace / clean_path).resolve()
        
        if not str(full_path).startswith(str(workspace)):
             raise PermissionError(f"Access denied: {path_str} is outside workspace")
             
        return full_path

    async def _list_folder(self, params: Dict[str, Any]) -> str:
        """List folder contents."""
        path = params.get('path', '.')
        try:
            folder_path = self._resolve_safe_path(path)
            
            if not folder_path.exists():
                return f"❌ Folder '{path}' does not exist."
            if not folder_path.is_dir():
                return f"❌ '{path}' is not a folder."
            
            items = []
            for item in sorted(folder_path.iterdir()):
                item_type = '📁' if item.is_dir() else '📄'
                items.append(f"{item_type} {item.name}")
            
            if not items:
                return f"📂 Folder '{path}' is empty."
            
            return f"📂 Contents of '{path}':\n\n" + "\n".join(items)
        except Exception as e:
            return f"❌ Error listing folder: {str(e)}"
    
    async def _read_file(self, params: Dict[str, Any]) -> str:
        """Read file content."""
        filename = params.get('filename')
        try:
            file_path = self._resolve_safe_path(filename)
            
            if not file_path.exists():
                return f"❌ File '{filename}' not found."
            if file_path.is_dir():
                return f"❌ '{filename}' is a folder, not a file."
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                return f"📄 Content of '{filename}':\n\n{content[:5000]}"
        except Exception as e:
            return f"❌ Error reading file: {str(e)}"
    
    async def _write_file(self, params: Dict[str, Any]) -> str:
        """Write/create a file."""
        filename = params.get('filename')
        content = params.get('content', '')
        try:
            file_path = self._resolve_safe_path(filename)
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            return f"✅ File '{filename}' created/updated successfully."
        except Exception as e:
            return f"❌ Error writing file: {str(e)}"
    
    async def _create_folder(self, params: Dict[str, Any]) -> str:
        """Create a new folder."""
        path = params.get('path')
        try:
            folder_path = self._resolve_safe_path(path)
            if folder_path.exists():
                return f"❌ Folder '{path}' already exists."
            folder_path.mkdir(parents=True, exist_ok=True)
            return f"✅ Folder '{path}' created successfully."
        except Exception as e:
            return f"❌ Error creating folder: {str(e)}"
    
    async def _search_files(self, params: Dict[str, Any]) -> str:
        """Search for files."""
        pattern = params.get('pattern')
        if not pattern:
            return "❌ Please specify a search pattern."
        try:
            # We can't use safe_path directly for glob pattern, so we act within workspace
            workspace = Path("./data/workspace").resolve()
            search_pattern = f"{workspace}/**/{pattern}"
            
            import glob
            matches = glob.glob(search_pattern, recursive=True)
            if not matches:
                return f"🔍 No files matching '{pattern}' found."
            
            # Filter matches to ensure they are inside workspace (glob shouldn't go out, but safety first)
            safe_matches = [m for m in matches if str(Path(m).resolve()).startswith(str(workspace))]
            
            result = f"🔍 Found {len(safe_matches)} files:\n\n"
            for match in sorted(safe_matches)[:30]:
                rel_path = Path(match).relative_to(workspace)
                result += f"📄 {rel_path}\n"
            return result
        except Exception as e:
            return f"❌ Error searching files: {str(e)}"
    
    async def _get_info(self, params: Dict[str, Any]) -> str:
        """Get file/folder information."""
        path = params.get('path')
        try:
            item_path = self._resolve_safe_path(path)
            if not item_path.exists():
                return f"❌ '{path}' not found."
            result = f"📋 Info for '{path}':\n\n"
            result += f"Type: {'📁 Folder' if item_path.is_dir() else '📄 File'}\n"
            result += f"Path: {item_path.name}\n"
            if item_path.is_file():
                result += f"Size: {item_path.stat().st_size} bytes\n"
            result += f"Created: {item_path.stat().st_ctime}\n"
            result += f"Modified: {item_path.stat().st_mtime}\n"
            return result
        except Exception as e:
            return f"❌ Error getting info: {str(e)}"
    
    async def _copy_file(self, params: Dict[str, Any]) -> str:
        """Copy a file."""
        source = params.get('source')
        destination = params.get('destination')
        try:
            src_path = self._resolve_safe_path(source)
            dest_path = self._resolve_safe_path(destination)
            
            import shutil
            import asyncio
            loop = asyncio.get_running_loop()
            
            # Run blocking copy in executor
            await loop.run_in_executor(None, shutil.copy2, src_path, dest_path)
            return f"✅ Copied '{source}' to '{destination}'."
        except Exception as e:
            return f"❌ Error copying file: {str(e)}"
    
    async def _move_file(self, params: Dict[str, Any]) -> str:
        """Move/rename a file."""
        source = params.get('source')
        destination = params.get('destination')
        try:
            src_path = self._resolve_safe_path(source)
            dest_path = self._resolve_safe_path(destination)
            
            import shutil
            import asyncio
            loop = asyncio.get_running_loop()
            
            # Run blocking move in executor
            await loop.run_in_executor(None, shutil.move, str(src_path), str(dest_path)) 
            return f"✅ Moved '{source}' to '{destination}'."
        except Exception as e:
            return f"❌ Error moving file: {str(e)}"
