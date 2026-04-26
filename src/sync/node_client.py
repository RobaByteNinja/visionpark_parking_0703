"""
VisionPark 2.0 - NodeSyncClient with SQLite Queue, Circuit Breaker, and Zero-Trust Security
Upgraded sync client for Stage 4 with Vehicle Registration Blueprint support.
"""

import os
import sys
import json
import time
import asyncio
import sqlite3
import hashlib
import hmac
import secrets
from typing import Dict, List, Optional, Any, Callable, Tuple
from dataclasses import dataclass, asdict, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
import threading
import logging

import httpx
import yaml
from httpx import AsyncClient, HTTPError, TimeoutException

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("NodeSyncClient")

class SyncEventType(str, Enum):
    """Standardized event types for VisionPark 2.0"""
    ENTRY = "entry"
    EXIT = "exit"
    SPOT_UPDATE = "spot_update"
    PAYMENT = "payment"
    ALERT = "alert"
    HEARTBEAT = "heartbeat"
    CONFLICT = "conflict"
    SYSTEM_LOG = "system_log"

@dataclass
class VehicleRegistrationBlueprint:
    """Ethiopian Vehicle Registration Blueprint (Stage 4)"""
    license_type: str  # private, commercial, government, diplomatic, NGO
    vehicle_category: str  # sedan, suv, truck, motorcycle, bus, tuk_tuk
    region_code: str  # AA, OR, AM, SN, TG, AF, SO, BG, GB, HR, SW, ET, CD
    plate_number: str
    owner_id: Optional[str] = None
    fayda_id: Optional[str] = None
    chapa_reference: Optional[str] = None
    
    def to_dict(self):
        return asdict(self)

@dataclass
class SyncEvent:
    """Standardized sync event payload"""
    event_type: SyncEventType
    event_id: str = field(default_factory=lambda: secrets.token_hex(8))
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    vehicle_id: Optional[str] = None
    zone_id: Optional[str] = None
    spot_id: Optional[str] = None
    status: Optional[str] = None
    severity: Optional[str] = "info"
    description: Optional[str] = None
    plate_number: Optional[str] = None
    plate_confidence: Optional[float] = None
    vehicle_type: Optional[str] = None
    confidence: Optional[float] = None
    processing_time_ms: Optional[float] = None
    duration_minutes: Optional[int] = None
    fee_amount: Optional[float] = None
    currency: str = "ETB"
    transaction_id: Optional[str] = None
    payment_method: Optional[str] = None
    provider: Optional[str] = None
    reference: Optional[str] = None
    component: Optional[str] = None
    message: Optional[str] = None
    metrics: Dict[str, Any] = field(default_factory=dict)
    error_count: int = 0
    alert_id: Optional[str] = None
    conflict_type: Optional[str] = None
    entry_time: Optional[str] = None
    exit_time: Optional[str] = None
    entry_gate: Optional[str] = None
    exit_gate: Optional[str] = None
    vehicle_registration: Optional[VehicleRegistrationBlueprint] = None

    def to_dict(self):
        result = {
            "event_type": self.event_type.value if isinstance(self.event_type, SyncEventType) else self.event_type,
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "vehicle_id": self.vehicle_id,
            "zone_id": self.zone_id,
            "spot_id": self.spot_id,
            "status": self.status,
            "severity": self.severity,
            "description": self.description,
            "plate_number": self.plate_number,
            "plate_confidence": self.plate_confidence,
            "vehicle_type": self.vehicle_type,
            "confidence": self.confidence,
            "processing_time_ms": self.processing_time_ms,
            "duration_minutes": self.duration_minutes,
            "fee_amount": self.fee_amount,
            "currency": self.currency,
            "transaction_id": self.transaction_id,
            "payment_method": self.payment_method,
            "provider": self.provider,
            "reference": self.reference,
            "component": self.component,
            "message": self.message,
            "metrics": self.metrics,
            "error_count": self.error_count,
            "alert_id": self.alert_id,
            "conflict_type": self.conflict_type,
            "entry_time": self.entry_time,
            "exit_time": self.exit_time,
            "entry_gate": self.entry_gate,
            "exit_gate": self.exit_gate,
        }
        
        if self.vehicle_registration:
            result["vehicle_registration"] = self.vehicle_registration.to_dict()
            
        return {k: v for k, v in result.items() if v is not None}

class VisionParkJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder to handle numpy types and other non-serializable objects"""
    def default(self, obj):
        import numpy as np
        if isinstance(obj, (np.integer,)): return int(obj)
        if isinstance(obj, (np.floating,)): return float(obj)
        if isinstance(obj, np.ndarray): return obj.tolist()
        if isinstance(obj, datetime): return obj.isoformat()
        if isinstance(obj, Path): return str(obj)
        if hasattr(obj, 'item'): return obj.item()  # PyTorch tensors
        return super().default(obj)

class SQLiteQueue:
    """
    Persistent SQLite-based event queue for offline buffering.
    Supports retry logic with exponential backoff.
    """
    def __init__(self, db_path: str = "./data/sync_queue.db", max_size: int = 10000):
        self.db_path = db_path
        self.max_size = max_size
        self._lock = threading.Lock()
        
        # Ensure directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database
        self._init_db()
        
    def _init_db(self):
        """Initialize SQLite database with required tables"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pending_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    event_id TEXT UNIQUE NOT NULL,
                    payload TEXT NOT NULL,
                    retry_count INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    processed_at TIMESTAMP,
                    status TEXT DEFAULT 'pending'
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS failed_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    error_message TEXT,
                    retry_count INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    failed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create indexes
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_pending_status 
                ON pending_events(status, created_at)
            """)
            
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_pending_event_id 
                ON pending_events(event_id)
            """)
            
            # Performance settings
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA cache_size=10000")
            
            conn.commit()

    def enqueue(self, event: SyncEvent) -> bool:
        """Add event to queue"""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    # Check queue size
                    cursor = conn.execute(
                        "SELECT COUNT(*) FROM pending_events WHERE status='pending'"
                    )
                    count = cursor.fetchone()[0]
                    
                    if count >= self.max_size:
                        logger.warning(f"Queue full ({count}/{self.max_size}), dropping event")
                        return False
                    
                    # Insert event
                    conn.execute("""
                        INSERT OR REPLACE INTO pending_events 
                        (event_type, event_id, payload, status) 
                        VALUES (?, ?, ?, 'pending')
                    """, (
                        event.event_type.value if isinstance(event.event_type, SyncEventType) else event.event_type,
                        event.event_id,
                        json.dumps(event.to_dict(), cls=VisionParkJSONEncoder)
                    ))
                    conn.commit()
                    return True
            except Exception as e:
                logger.error(f"Failed to enqueue event: {e}")
                return False

    def dequeue(self, batch_size: int = 50) -> List[Tuple[int, SyncEvent]]:
        """Get events from queue"""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.execute("""
                        SELECT id, payload FROM pending_events
                        WHERE status='pending'
                        ORDER BY created_at ASC
                        LIMIT ?
                    """, (batch_size,))
                    
                    events = []
                    for row in cursor.fetchall():
                        event_id, payload = row
                        data = json.loads(payload)
                        
                        # Reconstruct VehicleRegistration if present
                        vehicle_reg = None
                        if "vehicle_registration" in data:
                            reg_data = data.pop("vehicle_registration")
                            vehicle_reg = VehicleRegistrationBlueprint(**reg_data)
                        
                        event = SyncEvent(**data, vehicle_registration=vehicle_reg)
                        events.append((event_id, event))
                        
                    return events
            except Exception as e:
                logger.error(f"Failed to dequeue events: {e}")
                return []

    def mark_processed(self, event_id: int):
        """Mark event as processed"""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    conn.execute(
                        "UPDATE pending_events SET status='processed', processed_at=CURRENT_TIMESTAMP WHERE id=?",
                        (event_id,)
                    )
                    conn.commit()
            except Exception as e:
                logger.error(f"Failed to mark processed: {e}")

    def mark_failed(self, event_id: int, event: SyncEvent, error: str, max_retries: int):
        """Mark event as failed (will retry)"""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    # Get current retry count
                    cursor = conn.execute("SELECT retry_count FROM pending_events WHERE id=?", (event_id,))
                    row = cursor.fetchone()
                    if row:
                        retry_count = row[0] + 1
                        if retry_count >= max_retries:
                            # Move to failed_events
                            conn.execute("DELETE FROM pending_events WHERE id=?", (event_id,))
                            conn.execute(
                                "INSERT INTO failed_events (event_id, error_message) VALUES (?, ?)",
                                (event.event_id, error)
                            )
                        else:
                            # Update retry count
                            conn.execute(
                                "UPDATE pending_events SET retry_count=? WHERE id=?",
                                (retry_count, event_id)
                            )
                    conn.commit()
            except Exception as e:
                logger.error(f"Failed to mark failed: {e}")

    def get_stats(self) -> Dict[str, int]:
        """Get queue statistics"""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    pending = conn.execute("SELECT COUNT(*) FROM pending_events WHERE status='pending'").fetchone()[0]
                    failed = conn.execute("SELECT COUNT(*) FROM failed_events").fetchone()[0]
                    return {"pending": pending, "failed": failed}
            except Exception as e:
                logger.error(f"Failed to get stats: {e}")
                return {"pending": 0, "failed": 0}

    def cleanup_old_events(self, max_age_hours: int = 24):
        """Clean up old processed events"""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    conn.execute("""
                        DELETE FROM pending_events 
                        WHERE status='processed' 
                        AND processed_at < datetime('now', '-{} hours')
                    """.format(max_age_hours))
                    conn.commit()
            except Exception as e:
                logger.error(f"Failed to cleanup old events: {e}")


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Circuit breaker pattern for fault tolerance"""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 3
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[float] = None
        self.half_open_calls = 0
        self._lock = asyncio.Lock()
    
    async def call(self, func: Callable, *args, **kwargs) -> Any:
        async with self._lock:
            if self.state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    self.state = CircuitState.HALF_OPEN
                    self.half_open_calls = 0
                    self.success_count = 0
                else:
                    raise CircuitBreakerOpenError("Circuit breaker is OPEN")
            
            if self.state == CircuitState.HALF_OPEN:
                if self.half_open_calls >= self.half_open_max_calls:
                    raise CircuitBreakerOpenError("Circuit breaker is HALF_OPEN (max calls reached)")
                self.half_open_calls += 1
        
        try:
            result = await func(*args, **kwargs)
            await self._on_success()
            return result
        except Exception as e:
            await self._on_failure()
            raise e
    
    async def _on_success(self):
        async with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                self.success_count += 1
                if self.success_count >= self.half_open_max_calls:
                    self._reset()
            elif self.state == CircuitState.CLOSED:
                self.failure_count = max(0, self.failure_count - 1)
    
    async def _on_failure(self):
        async with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.state == CircuitState.HALF_OPEN:
                self.state = CircuitState.OPEN
            elif self.failure_count >= self.failure_threshold:
                self.state = CircuitState.OPEN
    
    def _should_attempt_reset(self) -> bool:
        if self.last_failure_time is None:
            return True
        return (time.time() - self.last_failure_time) >= self.recovery_timeout
    
    def _reset(self):
        self.failure_count = 0
        self.state = CircuitState.CLOSED
        self.last_failure_time = None
        self.half_open_calls = 0
        self.success_count = 0
    
    @property
    def is_open(self) -> bool:
        return self.state == CircuitState.OPEN
    
    def current_state(self) -> str:
        return self.state.value


class CircuitBreakerOpenError(Exception):
    pass


class ZeroTrustAuth:
    """Zero-Trust Security Module
    Implements JWT validation, HMAC signing, and RBAC
    """
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config.get("zero_trust", {})
        self.enabled = self.config.get("enabled", True)
        self.secret_key = os.getenv("VISIONPARK_SYNC_SECRET", secrets.token_hex(32))
        self.token_ttl = self.config.get("auth", {}).get("token_ttl_seconds", 3600)
        self.allowed_issuers = self.config.get("auth", {}).get("allowed_issuers", [])
        self.rbac_enabled = self.config.get("rbac", {}).get("enabled", True)
        self.roles = self.config.get("rbac", {}).get("roles", [])
    
    def generate_token(self, role: str = "ai_service") -> str:
        import base64
        
        payload = {
            "iss": "visionpark-ai-service",
            "role": role,
            "iat": datetime.utcnow().isoformat(),
            "exp": (datetime.utcnow() + timedelta(seconds=self.token_ttl)).isoformat()
        }
        
        payload_bytes = json.dumps(payload).encode()
        signature = hmac.new(
            self.secret_key.encode(),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        
        token = base64.b64encode(payload_bytes).decode() + "." + signature
        return token
    
    def validate_token(self, token: str) -> Tuple[bool, Dict[str, Any]]:
        if not self.enabled:
            return True, {"role": "ai_service"}
        
        try:
            parts = token.split(".")
            if len(parts) != 2:
                return False, {}
            
            import base64
            payload_bytes = base64.b64decode(parts[0])
            signature = parts[1]
            
            # Verify signature
            expected_sig = hmac.new(
                self.secret_key.encode(),
                payload_bytes,
                hashlib.sha256
            ).hexdigest()
            
            if not hmac.compare_digest(signature, expected_sig):
                return False, {}
            
            payload = json.loads(payload_bytes)
            
            # Check expiration
            exp = datetime.fromisoformat(payload.get("exp", "2000-01-01"))
            if datetime.utcnow() > exp:
                return False, {}
            
            return True, payload
        except Exception as e:
            logger.error(f"Token validation error: {e}")
            return False, {}
    
    def sign_request(self, payload: Dict[str, Any]) -> str:
        payload_str = json.dumps(payload, sort_keys=True, cls=VisionParkJSONEncoder)
        signature = hmac.new(
            self.secret_key.encode(),
            payload_str.encode(),
            hashlib.sha256
        ).hexdigest()
        return signature
    
    def verify_request(self, payload: Dict[str, Any], signature: str) -> bool:
        expected = self.sign_request(payload)
        return hmac.compare_digest(signature, expected)
    
    def check_permission(self, role: str, permission: str) -> bool:
        if not self.rbac_enabled:
            return True
        
        for r in self.roles:
            if r.get("name") == role:
                perms = r.get("permissions", [])
                # Check for wildcard
                if "*" in perms or permission in perms:
                    return True
                # Check for wildcard prefix
                for p in perms:
                    if p.endswith("*") and permission.startswith(p[:-1]):
                        return True
        return False


class NodeSyncClient:
    """Upgraded Node.js Sync Client with:
    - SQLite persistent queue for offline buffering
    - Circuit breaker pattern for fault tolerance
    - Zero-Trust security (JWT + HMAC)
    - Vehicle Registration Blueprint support
    - 6 standardized event types
    """
    
    def __init__(self, config_path: str = "./config/node_sync.yaml"):
        self.config = self._load_config(config_path)
        
        # Service endpoints
        sync_config = self.config.get("sync_service", {})
        self.base_url = os.getenv(
            "SYNC_SERVICE_URL",
            sync_config.get("endpoints", {}).get("base_url", "http://localhost:3001")
        )
        self.vision_endpoint = sync_config.get("endpoints", {}).get("vision", "/api/vision/event")
        self.full_url = f"{self.base_url.rstrip('/')}{self.vision_endpoint}"
        
        # Circuit breaker
        cb_config = self.config.get("circuit_breaker", {})
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=cb_config.get("failure_threshold", 5),
            recovery_timeout=cb_config.get("recovery_timeout_seconds", 30.0),
            half_open_max_calls=cb_config.get("half_open_max_calls", 3)
        )
        
        # SQLite Queue
        queue_config = self.config.get("sqlite_queue", {})
        self.queue = SQLiteQueue(
            db_path=queue_config.get("db_path", "./data/sync_queue.db"),
            max_size=queue_config.get("max_queue_size", 10000)
        )
        self.max_retries = queue_config.get("max_retry_attempts", 5)
        self.retry_delay = queue_config.get("retry_delay_seconds", 5)
        
        # Batch processing
        batch_config = queue_config.get("batch", {})
        self.batch_size = batch_config.get("size", 50)
        self.flush_interval = batch_config.get("flush_interval_seconds", 10)
        
        # Zero-Trust Auth
        self.auth = ZeroTrustAuth(self.config)
        self.token = self.auth.generate_token("ai_service")
        
        # HTTP client
        self.client: Optional[AsyncClient] = None
        self.timeout = 5.0
        
        # Stats
        self.stats = {
            "sent": 0,
            "queued": 0,
            "failed": 0,
            "retried": 0,
            "batches_sent": 0
        }
        
        # Background tasks
        self._flush_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False
    
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        try:
            with open(config_path, 'r') as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.warning(f"Failed to load config from {config_path}: {e}")
            return {}
    
    async def __aenter__(self):
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def connect(self):
        if self.client is None:
            limits = httpx.Limits(max_keepalive_connections=20, max_connections=100)
            timeout = httpx.Timeout(self.timeout, connect=2.0)
            self.client = AsyncClient(limits=limits, timeout=timeout)
            logger.info(f"✅ Sync client connected to {self.base_url}")
        
        self._running = True
        
        # Start background flush task
        self._flush_task = asyncio.create_task(self._auto_flush())
        
        # Start cleanup task
        self._cleanup_task = asyncio.create_task(self._auto_cleanup())
    
    async def close(self):
        self._running = False
        
        # Cancel background tasks
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
        
        # Final flush
        await self.flush()
        
        if self.client:
            await self.client.aclose()
            self.client = None
            logger.info("✅ Sync client closed")
    
    async def _auto_flush(self):
        while self._running:
            try:
                await asyncio.sleep(self.flush_interval)
                await self.flush()
            except Exception as e:
                logger.error(f"Auto-flush error: {e}")
    
    async def _auto_cleanup(self):
        cleanup_interval = 24 * 3600  # 24 hours
        while self._running:
            try:
                await asyncio.sleep(cleanup_interval)
                self.queue.cleanup_old_events()
            except Exception as e:
                logger.error(f"Auto-cleanup error: {e}")
    
    def _calculate_delay(self, attempt: int) -> float:
        return min(self.retry_delay * (2 ** attempt), 60.0)
    
    async def _send_request(self, event: SyncEvent) -> Dict[str, Any]:
        if not self.client:
            raise RuntimeError("Client not connected")
        
        payload = event.to_dict()
        
        # Add HMAC signature
        signature = self.auth.sign_request(payload)
        
        headers = {
            "Content-Type": "application/json",
            "X-VisionPark-Token": self.token,
            "X-VisionPark-Signature": signature,
            "X-VisionPark-Timestamp": datetime.utcnow().isoformat()
        }
        
        async def do_request():
            # Use manual JSON serialization with custom encoder to handle numpy types
            content = json.dumps(payload, cls=VisionParkJSONEncoder).encode('utf-8')
            response = await self.client.post(
                self.full_url,
                content=content,
                headers=headers
            )
            response.raise_for_status()
            return response.json()
        
        return await self.circuit_breaker.call(do_request)
        
    async def _send_batch_request(self, events: List[SyncEvent]) -> Dict[str, Any]:
        if not self.client:
            raise RuntimeError("Client not connected")
            
        payload = {
            "batch": True,
            "events": [e.to_dict() for e in events],
            "count": len(events),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        signature = self.auth.sign_request(payload)
        
        headers = {
            "Content-Type": "application/json",
            "X-VisionPark-Token": self.token,
            "X-VisionPark-Signature": signature,
            "X-VisionPark-Timestamp": datetime.utcnow().isoformat()
        }
        
        content = json.dumps(payload, cls=VisionParkJSONEncoder).encode('utf-8')
        response = await self.client.post(
            f"{self.base_url}/api/vision/event/batch",
            content=content,
            headers=headers
        )
        response.raise_for_status()
        return response.json()
    
    async def send_event(self, event: SyncEvent) -> Dict[str, Any]:
        """Send event to Node.js sync service.
        If circuit is open or request fails, queue for later retry."""
        # If circuit is open, queue immediately
        if self.circuit_breaker.is_open:
            if self.queue.enqueue(event):
                self.stats["queued"] += 1
                logger.info(f"📦 Queued event (circuit open): {event.event_type}")
                return {"status": "queued", "reason": "circuit_open"}
            else:
                self.stats["failed"] += 1
                raise Exception("Failed to queue event")
        
        # Try to send
        try:
            result = await self._send_request(event)
            self.stats["sent"] += 1
            logger.info(f"✅ Sent event: {event.event_type}")
            return result
            
        except CircuitBreakerOpenError:
            # Queue for retry
            if self.queue.enqueue(event):
                self.stats["queued"] += 1
                logger.info(f"📦 Queued event (circuit opened): {event.event_type}")
                return {"status": "queued", "reason": "circuit_opened"}
            else:
                raise
                
        except Exception as e:
            # Queue for retry
            if self.queue.enqueue(event):
                self.stats["queued"] += 1
                self.stats["failed"] += 1
                logger.warning(f"📦 Queued event (send failed): {event.event_type} - {e}")
                return {"status": "queued", "reason": str(e)}
            else:
                raise
    
    async def flush(self):
        events = self.queue.dequeue(self.batch_size)
        
        if not events:
            return
        
        event_objects = [e for _, e in events]
        event_ids = [eid for eid, _ in events]
        
        try:
            result = await self._send_batch_request(event_objects)
            
            # Mark all as processed
            for event_id in event_ids:
                self.queue.mark_processed(event_id)
            
            self.stats["sent"] += len(event_objects)
            self.stats["batches_sent"] += 1
            logger.info(f"✅ Batch sent: {len(event_objects)} events")
            
        except Exception as e:
            logger.error(f"❌ Batch failed: {e}")
            
            # Mark all as failed (will retry)
            for event_id, event in events:
                self.queue.mark_failed(event_id, event, str(e), self.max_retries)
            
            self.stats["failed"] += len(event_objects)
    
    async def health_check(self) -> Dict[str, Any]:
        if not self.client:
            return {"status": "not_connected"}
        
        try:
            response = await self.client.get(
                f"{self.base_url}/health",
                timeout=2.0
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}
    
    def get_stats(self) -> Dict[str, Any]:
        queue_stats = self.queue.get_stats()
        return {
            **self.stats,
            "circuit_state": self.circuit_breaker.current_state(),
            "circuit_open": self.circuit_breaker.is_open,
            "queue": queue_stats,
            "endpoint": self.full_url,
            "zero_trust_enabled": self.auth.enabled
        }
    
    # Convenience methods for 6 standardized event types
    
    async def emit_spot_update(
        self,
        spot_id: str,
        status: str,  # occupied, vacant, reserved
        zone_id: Optional[str] = None,
        vehicle_id: Optional[str] = None,
        plate_number: Optional[str] = None,
        confidence: float = 0.0
    ) -> Dict[str, Any]:
        event = SyncEvent(
            event_type=SyncEventType.SPOT_UPDATE,
            event_id=f"spot_{spot_id}_{int(time.time() * 1000)}",
            timestamp=datetime.utcnow().isoformat(),
            spot_id=spot_id,
            status=status,
            zone_id=zone_id,
            vehicle_id=vehicle_id,
            plate_number=plate_number,
            confidence=confidence
        )
        return await self.send_event(event)
    
    async def emit_conflict_alert(
        self,
        alert_id: str,
        conflict_type: str,  # double_parking, invalid_zone, overtime
        severity: str = "medium",  # low, medium, high, critical
        description: Optional[str] = None,
        plate_number: Optional[str] = None
    ) -> Dict[str, Any]:
        event = SyncEvent(
            event_type=SyncEventType.CONFLICT,
            event_id=alert_id,
            alert_id=alert_id,
            conflict_type=conflict_type,
            severity=severity,
            description=description,
            plate_number=plate_number
        )
        return await self.send_event(event)
    
    async def emit_vehicle_entry(
        self,
        vehicle_id: str,
        zone_id: str,
        plate_number: str,
        plate_confidence: float = 0.0,
        vehicle_type: str = "unknown",
        entry_gate: Optional[str] = None,
        vehicle_registration: Optional[VehicleRegistrationBlueprint] = None
    ) -> Dict[str, Any]:
        event = SyncEvent(
            event_type=SyncEventType.ENTRY,
            event_id=f"entry_{vehicle_id}_{int(time.time() * 1000)}",
            vehicle_id=vehicle_id,
            zone_id=zone_id,
            plate_number=plate_number,
            plate_confidence=plate_confidence,
            vehicle_type=vehicle_type,
            entry_gate=entry_gate,
            entry_time=datetime.utcnow().isoformat(),
            vehicle_registration=vehicle_registration
        )
        return await self.send_event(event)
    
    async def emit_vehicle_exit(
        self,
        vehicle_id: str,
        zone_id: str,
        plate_number: str,
        duration_minutes: Optional[float] = None,
        exit_gate: Optional[str] = None,
        fee_amount: Optional[float] = None,
        currency: str = "ETB"
    ) -> Dict[str, Any]:
        event = SyncEvent(
            event_type=SyncEventType.EXIT,
            event_id=f"exit_{vehicle_id}_{int(time.time() * 1000)}",
            vehicle_id=vehicle_id,
            zone_id=zone_id,
            plate_number=plate_number,
            duration_minutes=duration_minutes,
            exit_gate=exit_gate,
            exit_time=datetime.utcnow().isoformat(),
            fee_amount=fee_amount,
            currency=currency
        )
        return await self.send_event(event)
    
    async def emit_payment_status(
        self,
        transaction_id: str,
        status: str,  # pending, success, failed, refunded
        fee_amount: float,
        currency: str = "ETB",
        payment_method: Optional[str] = None,
        provider: Optional[str] = None,
        reference: Optional[str] = None
    ) -> Dict[str, Any]:
        event = SyncEvent(
            event_type=SyncEventType.PAYMENT,
            event_id=f"payment_{transaction_id}",
            transaction_id=transaction_id,
            status=status,
            fee_amount=fee_amount,
            currency=currency,
            payment_method=payment_method,
            provider=provider,
            reference=reference
        )
        return await self.send_event(event)
    
    async def emit_system_status(
        self,
        status: str,  # healthy, degraded, critical
        component: Optional[str] = None,
        message: Optional[str] = None,
        metrics: Optional[Dict[str, Any]] = None,
        error_count: int = 0
    ) -> Dict[str, Any]:
        event = SyncEvent(
            event_type=SyncEventType.SYSTEM_LOG,
            event_id=f"status_{component or 'system'}_{int(time.time() * 1000)}",
            status=status,
            component=component,
            message=message,
            metrics=metrics or {},
            error_count=error_count
        )
        return await self.send_event(event)


# Factory function for quick client creation
def create_sync_client(config_path: str = "./config/node_sync.yaml") -> NodeSyncClient:
    return NodeSyncClient(config_path)


# Example usage
if __name__ == "__main__":
    async def test():
        print("🧪 Testing NodeSyncClient Stage 4...")
        
        # Create client
        client = create_sync_client("./config/node_sync.yaml")
        
        async with client:
            # Health check
            health = await client.health_check()
            print(f"Health: {health}")
            
            # Create Vehicle Registration Blueprint
            vehicle_reg = VehicleRegistrationBlueprint(
                license_type="private",
                vehicle_category="sedan",
                region_code="AA",
                plate_number="AA-12345"
            )
            
            print(f"Vehicle Registration: {vehicle_reg.to_dict()}")
            
            # Test all 6 event types
            events = [
                ("spot_update", lambda: client.emit_spot_update("A1", "occupied", zone_id="main")),
                ("conflict_alert", lambda: client.emit_conflict_alert("alert_001", "double_parking", plate_number="A2")),
                ("vehicle_entry", lambda: client.emit_vehicle_entry("veh_001", "main", "AA-12345", 0.95, "car", vehicle_registration=vehicle_reg)),
                ("vehicle_exit", lambda: client.emit_vehicle_exit("veh_001", "main", "AA-12345", 45.5, fee_amount=50.0)),
                ("payment_status", lambda: client.emit_payment_status("txn_001", "success", 50.0, provider="chapa")),
                ("system_status", lambda: client.emit_system_status("healthy", "ai_service", "All systems operational")),
            ]
            
            for name, emit_func in events:
                try:
                    result = await emit_func()
                    print(f"✅ {name}: {result.get('status', 'sent')}")
                except Exception as e:
                    print(f"⚠️ {name}: {e}")
            
            # Check stats
            stats = client.get_stats()
            print(f"\n📊 Stats: {json.dumps(stats, indent=2, default=str)}")
            
            # Check queue
            queue_stats = client.queue.get_stats()
            print(f"📦 Queue: {queue_stats}")
        
        print("\n✅ Test complete!")
    
    asyncio.run(test())
