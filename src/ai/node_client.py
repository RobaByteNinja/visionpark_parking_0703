"""
VisionPark AI - NodeSyncClient Wrapper
Re-exports from src.sync.node_client for compatibility
"""

import sys
import os

# Add sync module to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'sync'))

# Re-export all classes from sync.node_client
from src.sync.node_client import (
    NodeSyncClient,
    SyncEvent,
    SyncEventType,
    VehicleRegistrationBlueprint,
    SQLiteQueue,
    CircuitBreaker,
    CircuitState,
    CircuitBreakerOpenError,
    VisionParkJSONEncoder,
    ZeroTrustAuth,
    create_sync_client,
    logger
)

__all__ = [
    'NodeSyncClient',
    'SyncEvent',
    'SyncEventType',
    'VehicleRegistrationBlueprint',
    'SQLiteQueue',
    'CircuitBreaker',
    'CircuitState',
    'CircuitBreakerOpenError',
    'VisionParkJSONEncoder',
    'ZeroTrustAuth',
    'create_sync_client',
    'logger'
]
