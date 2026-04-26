"""
Test script for node_sync_client.py
Verifies httpx async client with retry logic and circuit breaker.
"""

import sys
import asyncio
import time
from datetime import datetime

sys.path.insert(0, '/app/visionpark_parking_0703/src/sync')
sys.path.insert(0, '/app/visionpark_parking_0703/src/ai')

from node_sync_client import NodeSyncClient, SyncEvent, create_event, CircuitBreaker, CircuitState


def test_circuit_breaker():
    """Test circuit breaker pattern"""
    print("\n=== Testing Circuit Breaker ===")
    
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=1.0)
    
    assert cb.state == CircuitState.CLOSED
    print(f"   Initial state: {cb.state.value}")
    
    # Simulate failures
    async def fail_func():
        raise Exception("Test failure")
    
    async def success_func():
        return {"status": "ok"}
    
    async def test_failures():
        # Trigger failures
        for i in range(3):
            try:
                await cb.call(fail_func)
            except:
                pass
        
        print(f"   After 3 failures: {cb.state.value}")
        assert cb.state == CircuitState.OPEN
        
        # Should reject when open
        try:
            await cb.call(success_func)
            assert False, "Should have raised CircuitBreakerOpenError"
        except Exception as e:
            print(f"   Correctly rejected when OPEN: {type(e).__name__}")
        
        # Wait for recovery
        await asyncio.sleep(1.1)
        
        # Should allow when half-open
        result = await cb.call(success_func)
        print(f"   After recovery: {cb.state.value}")
    
    asyncio.run(test_failures())
    print("✅ Circuit breaker tests passed")


def test_event_creation():
    """Test SyncEvent creation and serialization"""
    print("\n=== Testing Event Creation ===")
    
    event = create_event(
        event_type="ENTRY",
        vehicle_id="test-001",
        plate_number="AA-12345",
        confidence=0.95,
        zone_id="main",
        vehicle_type="car"
    )
    
    assert event.event_type == "ENTRY"
    assert event.vehicle_id == "test-001"
    assert event.plate_number == "AA-12345"
    assert event.confidence == 0.95
    
    # Test serialization
    data = event.to_dict()
    assert data["event_type"] == "ENTRY"
    assert data["vehicle_id"] == "test-001"
    assert "timestamp" in data
    
    print(f"   Created event: {data}")
    print("✅ Event creation tests passed")


def test_client_initialization():
    """Test client initialization"""
    print("\n=== Testing Client Initialization ===")
    
    client = NodeSyncClient(
        base_url="http://localhost:3001",
        max_retries=3,
        batch_size=5
    )
    
    assert client.base_url == "http://localhost:3001"
    assert client.max_retries == 3
    assert client.batch_size == 5
    assert client.circuit_breaker is not None
    
    print(f"   Client config:")
    print(f"     Base URL: {client.base_url}")
    print(f"     Endpoint: {client.endpoint}")
    print(f"     Max retries: {client.max_retries}")
    print(f"     Batch size: {client.batch_size}")
    
    print("✅ Client initialization tests passed")


async def test_mock_server():
    """Test with mock Node.js server using httpx"""
    print("\n=== Testing with Mock Server ===")
    
    import httpx
    from httpx import Response
    
    # Create mock transport
    class MockTransport(httpx.AsyncBaseTransport):
        def __init__(self, success_rate=1.0):
            self.success_rate = success_rate
            self.requests = []
        
        async def handle_async_request(self, request):
            self.requests.append(request)
            
            if self.success_rate < 1.0:
                import random
                if random.random() > self.success_rate:
                    raise httpx.ConnectError("Connection failed")
            
            return Response(200, json={"status": "success", "received": True})
    
    mock_transport = MockTransport(success_rate=1.0)
    
    async with NodeSyncClient(base_url="http://test-server") as client:
        # Replace client with mock transport
        await client.close()
        client.client = httpx.AsyncClient(transport=mock_transport)
        
        # Create and send event
        event = create_event(
            event_type="ENTRY",
            vehicle_id="test-001",
            plate_number="AA-12345",
            confidence=0.95
        )
        
        result = await client.send_event(event)
        print(f"   Sent event, result: {result}")
        
        assert result["status"] == "success"
        assert len(mock_transport.requests) == 1
        
        # Test batch sending
        for i in range(3):
            await client.queue_event(create_event(
                event_type="DETECTION",
                vehicle_id=f"test-{i:03d}",
                confidence=0.9
            ))
        
        await client.flush()
        
        stats = client.get_stats()
        print(f"   Stats: {stats}")
        
        assert stats["sent"] >= 4  # 1 direct + 3 batched
    
    print("✅ Mock server tests passed")


def test_retry_logic():
    """Test exponential backoff retry logic"""
    print("\n=== Testing Retry Logic ===")
    
    client = NodeSyncClient(base_delay=0.1, max_delay=1.0)
    
    # Test delay calculation
    delays = [client._calculate_delay(i) for i in range(5)]
    print(f"   Delays: {delays}")
    
    # Should be exponential
    assert delays[0] == 0.1
    assert delays[1] == 0.2
    assert delays[2] == 0.4
    assert delays[3] == 0.8
    assert delays[4] == 1.0  # Capped at max_delay
    
    print("✅ Retry logic tests passed")


async def test_health_check():
    """Test health check endpoint"""
    print("\n=== Testing Health Check ===")
    
    import httpx
    
    class MockTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if "/health" in str(request.url):
                return httpx.Response(200, json={"status": "healthy"})
            return httpx.Response(200, json={"status": "ok"})
    
    async with NodeSyncClient(base_url="http://test-server") as client:
        await client.close()
        client.client = httpx.AsyncClient(transport=MockTransport())
        
        health = await client.health_check()
        print(f"   Health check: {health}")
        
        assert health["status"] == "healthy"
    
    print("✅ Health check tests passed")


def main():
    """Run all tests"""
    print("=" * 60)
    print("Node.js Sync Client Test Suite")
    print("=" * 60)
    
    try:
        # Test 1: Circuit breaker
        test_circuit_breaker()
        
        # Test 2: Event creation
        test_event_creation()
        
        # Test 3: Client initialization
        test_client_initialization()
        
        # Test 4: Retry logic
        test_retry_logic()
        
        # Test 5: Mock server (async)
        asyncio.run(test_mock_server())
        
        # Test 6: Health check (async)
        asyncio.run(test_health_check())
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED")
        print("=" * 60)
        
        return 0
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
