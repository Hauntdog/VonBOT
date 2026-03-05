"""
Configuration management for VonBot.
Centralizes all configuration values for easy management.
"""
from dataclasses import dataclass, field, asdict
from typing import Optional
from pathlib import Path
import yaml


@dataclass
class LLMConfig:
    """LLM-related configuration."""
    default_model: str = "phi3:mini"
    ollama_base_url: str = "http://localhost:11434"
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    chat_temperature: float = 0.8
    timeout_seconds: int = 60


@dataclass
class BotConfig:
    """Telegram bot configuration."""
    max_message_length: int = 4000
    command_timeout_seconds: int = 300
    max_history_messages: int = 5


@dataclass
class SecurityConfig:
    """Security-related configuration."""
    allowed_file_extensions: list[str] = field(default_factory=lambda: [
        '.py', '.js', '.txt', '.md', '.json', '.yaml', '.csv'
    ])
    max_file_size_mb: int = 10
    enable_code_execution: bool = True
    sandbox_mode: bool = False


@dataclass
class PathConfig:
    """Path-related configuration."""
    workspace_dir: Path = field(default_factory=lambda: Path.home() / "Documents" / "VonBot_Code")
    log_dir: Path = field(default_factory=lambda: Path("data/logs"))
    temp_dir: Path = field(default_factory=lambda: Path("data/temp"))
    docs_dir: Path = field(default_factory=lambda: Path("data/docs"))
    
    def __post_init__(self):
        """Ensure all directories exist."""
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.docs_dir.mkdir(parents=True, exist_ok=True)


@dataclass
class VonBotConfig:
    """Main configuration container for VonBot."""
    llm: LLMConfig = field(default_factory=LLMConfig)
    bot: BotConfig = field(default_factory=BotConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    paths: PathConfig = field(default_factory=PathConfig)
    
    @classmethod
    def from_yaml(cls, config_path: Optional[Path] = None) -> 'VonBotConfig':
        """
        Load configuration from YAML file.
        
        Args:
            config_path: Optional path to YAML configuration file.
                        If not provided, looks in default location.
            
        Returns:
            VonBotConfig instance with loaded settings
        """
        if config_path is None:
            config_path = Path(__file__).parent / "settings.yaml"
        
        try:
            with open(config_path, 'r') as f:
                data = yaml.safe_load(f) or {}
            
            return cls(
                llm=LLMConfig(**data.get('llm', {})),
                bot=BotConfig(**data.get('bot', {})),
                security=SecurityConfig(**data.get('security', {})),
                paths=PathConfig(**data.get('paths', {}))
            )
        except FileNotFoundError:
            # Return default config if file doesn't exist
            return cls()
    
    def to_dict(self) -> dict:
        """Convert config to dictionary for serialization.
        
        Path objects are automatically converted to strings so the result
        is JSON/YAML serializable.
        """
        def _serialize(obj):
            """Convert Path objects to strings for serialization."""
            if isinstance(obj, Path):
                return str(obj)
            return obj

        raw = asdict(self)
        return {
            section: {
                k: _serialize(v) for k, v in values.items()
            }
            for section, values in raw.items()
        }


class ConfigManager:
    """
    Configuration manager with dependency injection support.
    Replaces global state with instance-based configuration.
    """
    
    def __init__(self, config: Optional[VonBotConfig] = None):
        """
        Initialize configuration manager.
        
        Args:
            config: Optional pre-configured config instance.
                   If not provided, loads from default YAML file.
        """
        self._config = config
    
    @property
    def config(self) -> VonBotConfig:
        """Get the current configuration."""
        if self._config is None:
            self._config = VonBotConfig.from_yaml()
        return self._config
    
    def load_from_file(self, config_path: Path) -> 'ConfigManager':
        """Load configuration from a specific file."""
        self._config = VonBotConfig.from_yaml(config_path)
        return self
    
    def load_from_dict(self, config_dict: dict) -> 'ConfigManager':
        """Load configuration from a dictionary."""
        self._config = VonBotConfig(
            llm=LLMConfig(**config_dict.get('llm', {})),
            bot=BotConfig(**config_dict.get('bot', {})),
            security=SecurityConfig(**config_dict.get('security', {})),
            paths=PathConfig(**config_dict.get('paths', {}))
        )
        return self
    
    def reload(self) -> 'ConfigManager':
        """Reload configuration from default YAML file."""
        self._config = None
        return self
    
    def get_path_config(self) -> PathConfig:
        """Get path configuration."""
        return self.config.paths


# Module-level functions for backward compatibility
_config_manager: Optional[ConfigManager] = None


def get_config() -> VonBotConfig:
    """
    Get the global configuration instance.
    
    Returns:
        VonBotConfig instance
    """
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager.config


def reload_config() -> VonBotConfig:
    """Reload configuration from file."""
    global _config_manager
    _config_manager = ConfigManager()
    return get_config()


def create_config_manager(config: Optional[VonBotConfig] = None) -> ConfigManager:
    """
    Create a new configuration manager instance.
    Use this for dependency injection instead of global state.
    
    Args:
        config: Optional pre-configured config instance.
    
    Returns:
        ConfigManager instance
    """
    return ConfigManager(config)
