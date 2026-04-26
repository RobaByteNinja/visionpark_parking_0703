"""
VisionPark Node.js Sync Client
Async HTTP client with retry logic and circuit breaker pattern for Node.js sync integration.
"""

import os
import time
import asyncio
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum

import httpx
from httpx import AsyncClient, HTTPError, TimeoutException


class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class SyncEvent:
    """Event to sync with Node.js backend"""
    event_type: str  # ENTRY, EXIT, DETECTION
    vehicle_id: str
    timestamp: str
    plate_number: Optional[str] = None
    plate_confidence: float = 0.0
    confidence: float = 0.0
    zone_id: str = "main"
    processing_time_ms: float = 0.0
    vehicle_type: str = "unknown"
    bbox: Optional[List[int]] = None
    centroid: Optional[List[float]] = None
    size: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            "event_type": self.event_type,
            "vehicle_id": self.vehicle_id,
            "timestamp": self.timestamp,
            "plate_number": self.plate_number,
            "plate_confidence": self.plate_confidence,
            "confidence": self.confidence,
            "zone_id": self.zone_id,
            "processing_time_ms": self.processing_time_ms,
            "vehicle_type": self.vehicle_type,
            "bbox": self.bbox,
            "centroid": self.centroid,
            "size": self.size
        }


class CircuitBreaker:
    """Circuit breaker pattern implementation"""
    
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
        """Execute function with circuit breaker protection"""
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
            else:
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
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.half_open_calls = 0
        self.last_failure_time = None
    
    @property
    def is_open(self) -> bool:
        return self.state == CircuitState.OPEN


class CircuitBreakerOpenError(Exception):
    """Raised when circuit breaker is open"""
    pass


class NodeSyncClient:
    """
    Async HTTP client for Node.js sync service with retry and circuit breaker.
    
    Features:
    - Async HTTP POST with httpx
    - Exponential backoff retry logic
    - Circuit breaker pattern for fault tolerance
    - Connection pooling for efficiency
    - Batch sending support
    """
    
    def __init__(
        self,
        base_url: str = None,
        endpoint: str = "/api/parking-events",
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 10.0,
        timeout: float = 5.0,
        circuit_failure_threshold: int = 5,
        circuit_recovery_timeout: float = 30.0,
        batch_size: int = 10,
        flush_interval: float = 5.0
    ):
        """
        Initialize sync client.
        
        Args:
            base_url: Node.js service base URL
            endpoint: API endpoint path
            max_retries: Maximum retry attempts
            base_delay: Initial retry delay (seconds)
            max_delay: Maximum retry delay (seconds)
            timeout: Request timeout (seconds)
            circuit_failure_threshold: Failures before opening circuit
            circuit_recovery_timeout: Seconds before attempting recovery
            batch_size: Max events per batch
            flush_interval: Auto-flush interval (seconds)
        """
        self.base_url = base_url or os.getenv(
            "SYNC_SERVICE_URL", 
            "http://localhost:3001"
        )
        self.endpoint = endpoint
        self.full_url = f"{self.base_url.rstrip('/')}{endpoint}"
        
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.timeout = timeout
        
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        
        # Circuit breaker
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=circuit_failure_threshold,
            recovery_timeout=circuit_recovery_timeout
        )
        
        # HTTP client
        self.client: Optional[AsyncClient] = None
        
        # Batch queue
        self._batch: List[SyncEvent] = []
        self._batch_lock = asyncio.Lock()
        self._flush_task: Optional[asyncio.Task] = None
        
        # Stats
        self.stats = {
            "sent": 0,
            "failed": 0,
            "retried": 0,
            "batches_sent": 0
        }
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
    
    async def connect(self):
        """Initialize HTTP client with connection pooling"""
        if self.client is None:
            limits = httpx.Limits(
                max_keepalive_connections=20,
                max_connections=100
            )
            timeout = httpx.Timeout(self.timeout, connect=2.0)
            self.client = AsyncClient(
                limits=limits,
                timeout=timeout
            )
            print(f"✅ Sync client connected to {self.base_url}")
            
            # Start background flush task
            self._flush_task = asyncio.create_task(self._auto_flush())
    
    async def close(self):
        """Close HTTP client and cleanup"""
        # Cancel auto-flush task
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        
        # Flush remaining events
        await self.flush()
        
        if self.client:
            await self.client.aclose()
            self.client = None
            print("✅ Sync client closed")
    
    async def _auto_flush(self):
        """Background task to periodically flush batch"""
        while True:
            try:
                await asyncio.sleep(self.flush_interval)
                await self.flush()
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"⚠️ Auto-flush error: {e}")
    
    def _calculate_delay(self, attempt: int) -> float:
        """Calculate exponential backoff delay"""
        delay = self.base_delay * (2 ** attempt)
        return min(delay, self.max_delay)
    
    async def _send_with_retry(
        self, 
        event: SyncEvent,
        attempt: int = 0
    ) -> Dict[str, Any]:
        """Send event with exponential backoff retry"""
        try:
            return await self._send_request(event)
        except (HTTPError, TimeoutException, ConnectionError) as e:
            if attempt >= self.max_retries:
                raise e
            
            delay = self._calculate_delay(attempt)
            self.stats["retried"] += 1
            print(f"⏳ Retry {attempt + 1}/{self.max_retries} after {delay:.1f}s: {e}")
            await asyncio.sleep(delay)
            return await self._send_with_retry(event, attempt + 1)
    
    async def _send_request(self, event: SyncEvent) -> Dict[str, Any]:
        """Send single event via HTTP POST"""
        if not self.client:
            raise RuntimeError("Client not connected. Use 'async with' or call connect()")
        
        payload = event.to_dict()
        
        async def do_request():
            response = await self.client.post(
                self.full_url,
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()
        
        return await self.circuit_breaker.call(do_request)
    
    async def _send_batch_request(self, events: List[SyncEvent]) -> Dict[str, Any]:
        """Send batch of events"""
        if not self.client:
            raise RuntimeError("Client not connected")
        
        payload = {
            "batch": True,
            "events": [e.to_dict() for e in events],
            "count": len(events),
            "timestamp": datetime.now().isoformat()
        }
        
        async def do_request():
            response = await self.client.post(
                f"{self.base_url}/api/parking-events/batch",
                json=payload,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            return response.json()
        
        return await self.circuit_breaker.call(do_request)
    
    async def send_event(self, event: SyncEvent) -> Dict[str, Any]:
        """
        Send event to Node.js sync service.
        
        Args:
            event: SyncEvent to send
            
        Returns:
            Response from server
        """
        try:
            result = await self._send_with_retry(event)
            self.stats["sent"] += 1
            return result
        except Exception as e:
            self.stats["failed"] += 1
            print(f"❌ Failed to send event: {e}")
            raise
    
    async def queue_event(self, event: SyncEvent):
        """
        Add event to batch queue for efficient sending.
        
        Args:
            event: SyncEvent to queue
        """
        async with self._batch_lock:
            self._batch.append(event)
            
            # Auto-flush if batch is full
            if len(self._batch) >= self.batch_size:
                await self._flush_batch()
    
    async def flush(self):
        """Flush all queued events"""
        async with self._batch_lock:
            if self._batch:
                await self._flush_batch()
    
    async def _flush_batch(self):
        """Internal: flush current batch"""
        if not self._batch:
            return
        
        events = self._batch.copy()
        self._batch = []
        
        try:
            result = await self._send_batch_request(events)
            self.stats["sent"] += len(events)
            self.stats["batches_sent"] += 1
            print(f"✅ Batch sent: {len(events)} events")
            return result
        except Exception as e:
            self.stats["failed"] += len(events)
            print(f"❌ Batch failed: {e}")
            raise
    
    async def health_check(self) -> Dict[str, Any]:
        """Check Node.js service health"""
        if not self.client:
            raise RuntimeError("Client not connected")
        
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
        """Get client statistics"""
        return {
            **self.stats,
            "circuit_state": self.circuit_breaker.state.value,
            "circuit_open": self.circuit_breaker.is_open,
            "queued_events": len(self._batch),
            "endpoint": self.full_url
        }


# Convenience function for quick sync
def create_event(
    event_type: str,
    vehicle_id: str,
    plate_number: Optional[str] = None,
    confidence: float = 0.0,
    zone_id: str = "main",
    vehicle_type: str = "unknown",
    **kwargs
) -> SyncEvent:
    """Create a sync event with current timestamp"""
    return SyncEvent(
        event_type=event_type,
        vehicle_id=vehicle_id,
        timestamp=datetime.now().isoformat(),
        plate_number=plate_number,
        confidence=confidence,
        zone_id=zone_id,
        vehicle_type=vehicle_type,
        **kwargs
    )


# Example usage
if __name__ == "__main__":
    async def test():
        """Test the sync client"""
        print("Testing NodeSyncClient...")
        
        async with NodeSyncClient() as client:
            # Health check
            health = await client.health_check()
            print(f"Health: {health}")
            
            # Create and send event
            event = create_event(
                event_type="ENTRY",
                vehicle_id="test-001",
                plate_number="AA-12345",
                confidence=0.95,
                zone_id="main",
                vehicle_type="car"
            )
            
            try:
                result = await client.send_event(event)
                print(f"Sent: {result}")
            except Exception as e:
                print(f"Send failed (expected if no server): {e}")
            
            print(f"Stats: {client.get_stats()}")
    
    asyncio.run(test())
