"""
Input validation utilities for security and data integrity.
Prevents common security vulnerabilities like path traversal, injection attacks, etc.
"""
from pathlib import Path
from typing import Optional
import re


class ValidationError(Exception):
    """Raised when input validation fails."""
    pass


class InputValidator:
    """Validates user inputs to prevent security vulnerabilities."""
    
    @staticmethod
    def validate_file_path(path: str, workspace_root: Optional[Path] = None) -> Path:
        """
        Validate and sanitize file path to prevent path traversal attacks.
        
        Args:
            path: User-provided file path
            workspace_root: Optional root directory to restrict access
            
        Returns:
            Validated Path object
            
        Raises:
            ValidationError: If path is invalid or outside workspace
        """
        if not path or not path.strip():
            raise ValidationError("File path cannot be empty")
        
        try:
            # Resolve to absolute path
            resolved_path = Path(path).resolve()
            
            # Check if path exists
            if not resolved_path.exists():
                raise ValidationError(f"Path does not exist: {path}")
            
            # If workspace_root is specified, ensure path is within it
            if workspace_root:
                workspace_root = workspace_root.resolve()
                if not resolved_path.is_relative_to(workspace_root):
                    raise ValidationError(
                        f"Access denied: Path is outside workspace. "
                        f"Path: {resolved_path}, Workspace: {workspace_root}"
                    )
            
            return resolved_path
            
        except (ValueError, OSError) as e:
            raise ValidationError(f"Invalid file path: {e}")
    
    @staticmethod
    def validate_file_extension(filename: str, allowed_extensions: list[str]) -> bool:
        """
        Check if file extension is in allowed list.
        
        Args:
            filename: Name of the file
            allowed_extensions: List of allowed extensions (e.g., ['.py', '.txt'])
            
        Returns:
            True if extension is allowed
            
        Raises:
            ValidationError: If extension is not allowed
        """
        ext = Path(filename).suffix.lower()
        if ext not in allowed_extensions:
            raise ValidationError(
                f"File extension '{ext}' not allowed. "
                f"Allowed: {', '.join(allowed_extensions)}"
            )
        return True
    
    @staticmethod
    def validate_file_size(file_path: Path, max_size_mb: int = 10) -> bool:
        """
        Validate file size is within limits.
        
        Args:
            file_path: Path to file
            max_size_mb: Maximum allowed size in megabytes
            
        Returns:
            True if size is acceptable
            
        Raises:
            ValidationError: If file is too large
        """
        size_mb = file_path.stat().st_size / (1024 * 1024)
        if size_mb > max_size_mb:
            raise ValidationError(
                f"File too large: {size_mb:.2f}MB (max: {max_size_mb}MB)"
            )
        return True
    
    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """
        Sanitize filename to remove dangerous characters.
        
        Args:
            filename: Original filename
            
        Returns:
            Sanitized filename safe for filesystem
        """
        # Remove path separators and dangerous characters
        filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', filename)
        
        # Remove leading/trailing dots and spaces
        filename = filename.strip('. ')
        
        # Ensure filename is not empty
        if not filename:
            filename = "unnamed_file"
        
        # Limit length
        if len(filename) > 255:
            name, ext = filename.rsplit('.', 1) if '.' in filename else (filename, '')
            filename = name[:250] + ('.' + ext if ext else '')
        
        return filename
    
    @staticmethod
    def validate_command_input(command: str, max_length: int = 1000) -> str:
        """
        Validate command input to prevent injection attacks.
        
        Args:
            command: User command input
            max_length: Maximum allowed length
            
        Returns:
            Validated command string
            
        Raises:
            ValidationError: If command is invalid
        """
        if not command or not command.strip():
            raise ValidationError("Command cannot be empty")
        
        command = command.strip()
        
        if len(command) > max_length:
            raise ValidationError(f"Command too long (max: {max_length} chars)")
        
        # Check for suspicious patterns (basic check)
        dangerous_patterns = [
            r';\s*rm\s+-rf',  # Dangerous deletion
            r';\s*dd\s+if=',  # Disk operations
            r'>\s*/dev/',     # Device access
        ]
        
        for pattern in dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                raise ValidationError(
                    "Command contains potentially dangerous operations"
                )
        
        return command
    
    @staticmethod
    def validate_url(url: str) -> bool:
        """
        Basic URL validation.
        
        Args:
            url: URL string to validate
            
        Returns:
            True if URL appears valid
            
        Raises:
            ValidationError: If URL is invalid
        """
        url_pattern = re.compile(
            r'^https?://'  # http:// or https://
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain
            r'localhost|'  # localhost
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # IP
            r'(?::\d+)?'  # optional port
            r'(?:/?|[/?]\S+)$', re.IGNORECASE)
        
        if not url_pattern.match(url):
            raise ValidationError(f"Invalid URL format: {url}")
        
        return True


# Convenience functions
def safe_path(path: str, workspace: Optional[Path] = None) -> Path:
    """Shorthand for path validation."""
    return InputValidator.validate_file_path(path, workspace)


def safe_filename(filename: str) -> str:
    """Shorthand for filename sanitization."""
    return InputValidator.sanitize_filename(filename)


def safe_command(command: str) -> str:
    """Shorthand for command validation."""
    return InputValidator.validate_command_input(command)
