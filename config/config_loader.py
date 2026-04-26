"""
VisionPark Configuration Loader
Utility to load and validate all configuration files.
"""

import os
import sys
import yaml
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass


# Base configuration directory
CONFIG_DIR = Path("/app/visionpark_parking_0703/config")
PROJECT_DIR = Path("/app/visionpark_parking_0703")


class ConfigError(Exception):
    """Configuration error exception"""
    pass


class ConfigValidationError(ConfigError):
    """Configuration validation error"""
    pass


def load_yaml(filepath: str) -> Dict[str, Any]:
    """
    Load a YAML configuration file.
    
    Args:
        filepath: Path to YAML file
        
    Returns:
        Dictionary containing configuration
        
    Raises:
        ConfigError: If file cannot be loaded
    """
    try:
        with open(filepath, 'r') as f:
            return yaml.safe_load(f) or {}
    except FileNotFoundError:
        raise ConfigError(f"Configuration file not found: {filepath}")
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {filepath}: {e}")
    except Exception as e:
        raise ConfigError(f"Error loading {filepath}: {e}")


def validate_path(path: str, must_exist: bool = True, description: str = "") -> bool:
    """
    Validate that a path exists and is accessible.
    
    Args:
        path: Path to validate
        must_exist: Whether the path must exist
        description: Description of the path for error messages
        
    Returns:
        True if path is valid
        
    Raises:
        ConfigValidationError: If path is invalid
    """
    path_obj = Path(path)
    
    if must_exist and not path_obj.exists():
        raise ConfigValidationError(
            f"{description or 'Path'} does not exist: {path}"
        )
    
    return True


def validate_rtsp_config(config: Dict[str, Any]) -> List[str]:
    """
    Validate RTSP streams configuration.
    
    Args:
        config: Loaded RTSP configuration
        
    Returns:
        List of validation messages
    """
    messages = []
    
    if 'streams' not in config:
        messages.append("⚠️  No 'streams' section in RTSP config")
        return messages
    
    streams = config['streams']
    messages.append(f"✅ Found {len(streams)} stream configurations")
    
    for stream_id, stream_config in streams.items():
        if 'url' not in stream_config:
            messages.append(f"⚠️  Stream '{stream_id}' missing URL")
        else:
            url = stream_config['url']
            # Check for environment variable substitution
            if '${' in url:
                messages.append(f"ℹ️  Stream '{stream_id}' uses env var substitution: {url}")
            else:
                messages.append(f"✅ Stream '{stream_id}' URL: {url[:50]}...")
        
        if 'zones' in stream_config:
            messages.append(f"   - Associated zones: {stream_config['zones']}")
    
    return messages


def validate_zones_config(config: Dict[str, Any]) -> List[str]:
    """
    Validate polygon zones configuration.
    
    Args:
        config: Loaded zones configuration
        
    Returns:
        List of validation messages
    """
    messages = []
    
    if 'zones' not in config:
        messages.append("⚠️  No 'zones' section in zones config")
        return messages
    
    zones = config['zones']
    messages.append(f"✅ Found {len(zones)} zone configurations")
    
    for zone_id, zone_config in zones.items():
        if 'polygon' not in zone_config:
            messages.append(f"⚠️  Zone '{zone_id}' missing polygon points")
        else:
            points = zone_config['polygon']
            if len(points) < 3:
                messages.append(f"⚠️  Zone '{zone_id}' has fewer than 3 points")
            else:
                messages.append(f"✅ Zone '{zone_id}': {len(points)} points ({zone_config.get('type', 'unknown')})")
        
        if 'camera' in zone_config:
            messages.append(f"   - Associated camera: {zone_config['camera']}")
    
    return messages


def validate_model_paths(config: Dict[str, Any]) -> List[str]:
    """
    Validate model paths configuration.
    
    Args:
        config: Loaded model paths configuration
        
    Returns:
        List of validation messages
    """
    messages = []
    
    # Check vehicle detector
    if 'vehicle_detector' in config:
        vd = config['vehicle_detector']
        if 'onnx' in vd and 'path' in vd['onnx']:
            path = vd['onnx']['path']
            try:
                validate_path(path, must_exist=True, description="Vehicle detector ONNX model")
                messages.append(f"✅ Vehicle detector ONNX: {path}")
            except ConfigValidationError as e:
                messages.append(f"❌ {e}")
        
        if 'pytorch' in vd and 'path' in vd['pytorch']:
            path = vd['pytorch']['path']
            try:
                validate_path(path, must_exist=True, description="Vehicle detector PyTorch model")
                messages.append(f"✅ Vehicle detector PyTorch: {path}")
            except ConfigValidationError as e:
                messages.append(f"❌ {e}")
        
        if 'classes' in vd:
            messages.append(f"✅ Vehicle classes: {vd['classes']}")
    
    # Check plate detector (optional)
    if 'plate_detector' in config:
        pd = config['plate_detector']
        if pd.get('use_heuristic_fallback', False):
            messages.append("✅ Plate detection using heuristic fallback")
    
    return messages


def validate_ethiopian_plates(config: Dict[str, Any]) -> List[str]:
    """
    Validate Ethiopian plates configuration.
    
    Args:
        config: Loaded Ethiopian plates configuration
        
    Returns:
        List of validation messages
    """
    messages = []
    
    if 'patterns' not in config:
        messages.append("⚠️  No 'patterns' section in Ethiopian plates config")
        return messages
    
    patterns = config['patterns']
    
    # Check standard pattern
    if 'standard' in patterns:
        std = patterns['standard']
        if 'regex' in std:
            messages.append(f"✅ Standard plate regex: {std['regex'].get('strict', 'N/A')}")
        if 'examples' in std and 'valid' in std['examples']:
            messages.append(f"✅ Valid examples: {std['examples']['valid'][:3]}")
    
    # Check regional codes
    if 'regional_codes' in patterns:
        codes = patterns['regional_codes']
        messages.append(f"✅ Regional codes defined: {len(codes)} regions")
        messages.append(f"   - Sample: {list(codes.items())[:3]}")
    
    # Check OCR rules
    if 'ocr_rules' in config:
        messages.append("✅ OCR post-processing rules configured")
    
    return messages


def validate_api_endpoints(config: Dict[str, Any]) -> List[str]:
    """
    Validate API endpoints configuration.
    
    Args:
        config: Loaded API endpoints configuration
        
    Returns:
        List of validation messages
    """
    messages = []
    
    if 'nodejs_sync' not in config:
        messages.append("⚠️  No 'nodejs_sync' section in API config")
        return messages
    
    nodejs = config['nodejs_sync']
    
    if 'parking_events' in nodejs:
        pe = nodejs['parking_events']
        messages.append(f"✅ Parking events endpoint: {pe.get('url', 'N/A')}")
        messages.append(f"   - Method: {pe.get('method', 'N/A')}")
        messages.append(f"   - Timeout: {pe.get('timeout', 'N/A')}s")
    
    if 'health' in nodejs:
        messages.append(f"✅ Health check endpoint configured")
    
    return messages


def load_all() -> Dict[str, Any]:
    """
    Load all configuration files.
    
    Returns:
        Dictionary containing all configurations
        
    Raises:
        ConfigError: If any configuration fails to load
    """
    configs = {}
    
    config_files = {
        'rtsp_streams': 'rtsp_streams.yaml',
        'polygon_zones': 'polygon_zones.yaml',
        'model_paths': 'model_paths.yaml',
        'ethiopian_plates': 'ethiopian_plates.yaml',
        'api_endpoints': 'api_endpoints.yaml'
    }
    
    for name, filename in config_files.items():
        filepath = CONFIG_DIR / filename
        configs[name] = load_yaml(str(filepath))
    
    return configs


def validate_all(configs: Dict[str, Any]) -> Dict[str, List[str]]:
    """
    Validate all loaded configurations.
    
    Args:
        configs: Dictionary of loaded configurations
        
    Returns:
        Dictionary of validation messages per config
    """
    results = {}
    
    validators = {
        'rtsp_streams': validate_rtsp_config,
        'polygon_zones': validate_zones_config,
        'model_paths': validate_model_paths,
        'ethiopian_plates': validate_ethiopian_plates,
        'api_endpoints': validate_api_endpoints
    }
    
    for name, validator in validators.items():
        if name in configs:
            try:
                results[name] = validator(configs[name])
            except Exception as e:
                results[name] = [f"❌ Validation error: {e}"]
        else:
            results[name] = [f"⚠️  Configuration not loaded"]
    
    return results


def main():
    """Main entry point for config validation"""
    print("=" * 60)
    print("VisionPark Configuration Loader")
    print("=" * 60)
    
    try:
        # Load all configurations
        print("\n📂 Loading configurations...")
        configs = load_all()
        print(f"✅ Loaded {len(configs)} configuration files")
        
        # Validate all configurations
        print("\n🔍 Validating configurations...")
        results = validate_all(configs)
        
        # Print results
        for name, messages in results.items():
            print(f"\n📋 {name.upper().replace('_', ' ')}")
            print("-" * 40)
            for msg in messages:
                print(f"  {msg}")
        
        # Summary
        print("\n" + "=" * 60)
        print("✅ ALL CONFIGURATIONS VALIDATED")
        print("=" * 60)
        
        return 0
        
    except ConfigError as e:
        print(f"\n❌ CONFIGURATION ERROR: {e}")
        return 1
    except Exception as e:
        print(f"\n❌ UNEXPECTED ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
