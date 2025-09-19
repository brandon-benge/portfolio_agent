"""
logging_utils.py

Provides a single, project-wide logging function that respects the logging_level from params.yaml.
"""
import yaml
import os
from typing import Dict, Any, Optional

def get_config() -> Dict[str, Any]:
    """
    Load configuration from params.yaml.
    Returns a dictionary of configuration values.
    """
    config_path = os.path.join(os.path.dirname(__file__), 'params.yaml')
    try:
        with open(config_path) as f:
            return yaml.safe_load(f)
    except Exception:
        return {}

_config_cache: Optional[Dict[str, Any]] = None

def log(msg: str, level: str, config: Optional[Dict[str, Any]] = None) -> None:
    """
    Project-wide logging function. Respects logging_level from params.yaml or provided config.
    """
    global _config_cache
    levels = ["DEBUG", "INFO", "WARNING", "ERROR"]
    if config is None:
        if _config_cache is None:
            _config_cache = get_config()
        config_obj = _config_cache
    else:
        config_obj = config
    config_level = str(config_obj.get("logging_level", "INFO")).upper()
    if config_level not in levels:
        config_level = "INFO"
    if levels.index(level) >= levels.index(config_level):
        print(f"[{level}] {msg}")
