# VisionPark 2.0 - Testing Guide

> Comprehensive testing procedures for manual and automated validation of the Ethiopian smart parking system.

---

## 📋 Table of Contents

1. [Test Environment Setup](#test-environment-setup)
2. [Manual Testing Procedures](#manual-testing-procedures)
3. [Automated Test Suite](#automated-test-suite)
4. [Ethiopian Plate Test Samples](#ethiopian-plate-test-samples)
5. [Performance Testing](#performance-testing)
6. [Zero-Trust Security Testing](#zero-trust-security-testing)
7. [Integration Testing](#integration-testing)

---

## 🧪 Test Environment Setup

### Prerequisites

```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-cov httpx

# Verify test data exists
ls -la test_data/
ls -la test_plates/

# Start services (if not running)
docker-compose up -d
# OR
python ai_service/app/main.py &
npm --prefix sync_service start &
```

### Test Data Structure

```
test_data/
├── plates/
│   ├── valid/
│   │   ├── AA-12345.jpg
│   │   ├── OR-54321.jpg
│   │   └── CD-089.jpg
│   ├── invalid/
│   │   ├── too_short.jpg
│   │   └── bad_format.jpg
│   └── edge_cases/
│       ├── dirty_plate.jpg
│       └── angled_plate.jpg
├── vehicles/
│   ├── cars/
│   ├── trucks/
│   └── motorcycles/
└── videos/
    ├── entrance_sample.mp4
    └── exit_sample.mp4
```

---

## 👤 Manual Testing Procedures

### 1. Health Check Tests

```bash
# Test AI Service Health
TEST 1.1: Basic Health Check
curl -s http://localhost:8081/health | jq .

Expected Response:
{
  "status": "healthy",
  "version": "2.0.0",
  "timestamp": "2026-04-26T10:30:00Z"
}

# Test Sync Service Health
TEST 1.2: Sync Service Health
curl -s http://localhost:3001/health | jq .

Expected Response:
{
  "status": "ok",
  "service": "visionpark-sync",
  "version": "2.0.0"
}
```

### 2. Vehicle Detection Tests

```bash
# TEST 2.1: Single Vehicle Detection
curl -X POST http://localhost:8081/detect \
  -F "file=@test_data/vehicles/car_single.jpg" \
  -F "zone_id=test_zone" | jq .

Expected: Detect 1 vehicle with bbox coordinates

# TEST 2.2: Multiple Vehicle Detection
curl -X POST http://localhost:8081/detect \
  -F "file=@test_data/vehicles/multi_car.jpg" \
  -F "zone_id=test_zone" | jq .

Expected: Detect 2+ vehicles with confidence > 0.5

# TEST 2.3: No Vehicle Detection
curl -X POST http://localhost:8081/detect \
  -F "file=@test_data/empty_scene.jpg" \
  -F "zone_id=test_zone" | jq .

Expected: Empty detections array or low confidence
```

### 3. Full Pipeline Tests

```bash
# TEST 3.1: Standard Ethiopian Plate (Addis Ababa)
curl -X POST http://localhost:8081/pipeline \
  -F "file=@test_plates/AA-12345.jpg" \
  -F "zone_id=entry_zone" | jq .

Expected Response:
{
  "success": true,
  "vehicle": {
    "vehicle_id": "vehicle_xxx",
    "class_name": "car",
    "confidence": 0.85,
    "bbox": [100, 200, 400, 500]
  },
  "plate": {
    "text": "AA-12345",
    "normalized_text": "AA12345",
    "confidence": 0.95,
    "is_valid": true,
    "license_type": "private",
    "region_code": "AA",
    "region_name": "Addis Ababa"
  },
  "processing_time_ms": 450
}

# TEST 3.2: Commercial Plate (Oromia)
curl -X POST http://localhost:8081/pipeline \
  -F "file=@test_plates/3-OR-1234.jpg" \
  -F "zone_id=parking_zone" | jq .

Expected: license_type="commercial", region_code="OR"

# TEST 3.3: Diplomatic Plate
curl -X POST http://localhost:8081/pipeline \
  -F "file=@test_plates/CD-089.jpg" \
  -F "zone_id=vip_zone" | jq .

Expected: license_type="diplomatic", diplomatic_country_code="089"
```

### 4. Sync Event Tests

```bash
# TEST 4.1: Manual Sync Event
curl -X POST http://localhost:8081/sync \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "ENTRY",
    "vehicle_id": "TEST-001",
    "plate_number": "AA-12345",
    "plate_confidence": 0.95,
    "zone_id": "entry_zone",
    "vehicle_type": "car",
    "entry_gate": "GATE-A"
  }' | jq .

Expected Response:
{
  "status": "success",
  "event": {
    "event_type": "ENTRY",
    "event_id": "TEST-001_xxx",
    "plate_number": "AA-12345",
    "receivedAt": "2026-04-26T10:30:00Z"
  }
}

# TEST 4.2: Vehicle Exit with Payment
curl -X POST http://localhost:8081/sync \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "EXIT",
    "vehicle_id": "TEST-001",
    "plate_number": "AA-12345",
    "zone_id": "exit_zone",
    "duration_minutes": 120,
    "fee_amount": 40.00,
    "currency": "ETB",
    "payment_method": "chapa",
    "provider": "telebirr"
  }' | jq .

Expected: Payment status synced, transaction recorded
```

### 5. Error Handling Tests

```bash
# TEST 5.1: Invalid Image Format
curl -X POST http://localhost:8081/pipeline \
  -F "file=@test_data/invalid.txt" \
  -F "zone_id=test_zone"

Expected: HTTP 400 Bad Request

# TEST 5.2: Missing Required Fields
curl -X POST http://localhost:8081/sync \
  -H "Content-Type: application/json" \
  -d '{"event_type": "ENTRY"}'

Expected: HTTP 422 Validation Error

# TEST 5.3: Invalid Plate Format
curl -X POST http://localhost:8081/sync \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "ENTRY",
    "plate_number": "INVALID-PLATE",
    "zone_id": "test_zone"
  }'

Expected: Validation error with plate format details
```

---

## 🤖 Automated Test Suite

### Running All Tests

```bash
# Run complete test suite
python -m pytest test_suite/ -v

# Run with coverage report
python -m pytest test_suite/ --cov=src --cov-report=html

# Run specific test file
python -m pytest test_suite/test_sync_layer.py -v

# Run with markers
python -m pytest test_suite/ -m "e2e" -v
python -m pytest test_suite/ -m "unit" -v
```

### Test Categories

#### Unit Tests

```python
# test_suite/test_ocr_engine.py
import pytest
from src.ai.ocr_engine import OCREngine

class TestOCREngine:
    def test_initialization(self):
        """Test OCR engine loads correctly"""
        engine = OCREngine()
        assert engine is not None
    
    def test_plate_normalization(self):
        """Test plate text normalization"""
        engine = OCREngine()
        result = engine.normalize_plate("aa-12345")
        assert result == "AA-12345"
    
    def test_character_correction(self):
        """Test smart character correction"""
        engine = OCREngine()
        # 0 in region position should become O
        result = engine.correct_plate("0A-12345")
        assert result == "OA-12345"
```

#### Integration Tests

```python
# test_suite/test_sync_layer.py
import pytest
import asyncio
from src.sync.node_client import NodeSyncClient

class TestSyncLayer:
    @pytest.mark.asyncio
    async def test_event_emit(self):
        """Test event emission to Node.js"""
        client = NodeSyncClient("http://localhost:3001")
        event = {
            "event_type": "TEST",
            "plate_number": "AA-12345"
        }
        result = await client.emit_event(event)
        assert result["status"] == "success"
    
    @pytest.mark.asyncio
    async def test_circuit_breaker(self):
        """Test circuit breaker opens on failures"""
        client = NodeSyncClient("http://invalid:3001")
        # Multiple failures should open circuit
        for _ in range(6):
            try:
                await client.emit_event({"test": "data"})
            except:
                pass
        
        assert client.circuit_breaker.state == "OPEN"
```

#### E2E Pipeline Tests

```python
# test_suite/e2e_pipeline_test.py
import pytest
import requests

class TestE2EPipeline:
    def test_full_pipeline(self):
        """Test complete pipeline: Upload → Detect → OCR → Sync"""
        # Upload image
        with open("test_plates/AA-12345.jpg", "rb") as f:
            response = requests.post(
                "http://localhost:8081/pipeline",
                files={"file": f},
                data={"zone_id": "test_zone"}
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify all stages
        assert data["success"] is True
        assert "vehicle" in data
        assert "plate" in data
        assert data["plate"]["is_valid"] is True
        assert data["processing_time_ms"] < 1000
```

### Test Markers

```python
# pytest.ini
[pytest]
markers =
    unit: Unit tests (fast, isolated)
    integration: Integration tests (requires services)
    e2e: End-to-end tests (full pipeline)
    slow: Tests that take > 5 seconds
    security: Security-related tests
    performance: Performance benchmarks
```

---

## 🇪🇹 Ethiopian Plate Test Samples

### Valid Plate Samples

| Filename | Plate Type | Expected Result | Region |
|----------|------------|-----------------|--------|
| `AA-12345.jpg` | Private | ✅ Valid | Addis Ababa |
| `OR-54321.jpg` | Private | ✅ Valid | Oromia |
| `AM-98765.jpg` | Private | ✅ Valid | Amhara |
| `3-AA-1234.jpg` | Commercial | ✅ Valid | Addis Ababa |
| `5-OR-5678.jpg` | Commercial | ✅ Valid | Oromia |
| `01-1234.jpg` | Government | ✅ Valid | Federal |
| `CD-089.jpg` | Diplomatic | ✅ Valid | International |
| `UN-1234.jpg` | UN Vehicle | ✅ Valid | International |
| `MA-5678.jpg` | Motorcycle | ✅ Valid | Addis Ababa |

### Invalid Plate Samples

| Filename | Input | Expected Error |
|----------|-------|----------------|
| `too_short.jpg` | "A-123" | ❌ Too short |
| `too_long.jpg` | "AAAA-12345678" | ❌ Too long |
| `no_numbers.jpg` | "AA-AAAA" | ❌ No numbers |
| `no_letters.jpg` | "12-34567" | ❌ No letters |
| `special_chars.jpg` | "AA-12@45" | ❌ Invalid characters |
| `lowercase.jpg` | "aa-12345" | ⚠️ Normalized to uppercase |

### Edge Cases

| Filename | Description | Expected Behavior |
|----------|-------------|-------------------|
| `dirty_plate.jpg` | Mud/snow covered | ⚠️ Low confidence |
| `angled_plate.jpg` | 45-degree angle | ⚠️ May fail detection |
| `night_plate.jpg` | Low light | ⚠️ Requires IR camera |
| `glare_plate.jpg` | Sun reflection | ⚠️ May need retry |
| `partial_plate.jpg` | Plate partially visible | ❌ Invalid detection |

### Region Code Test Matrix

```python
# Test all Ethiopian regions
REGION_TESTS = [
    ("AA-12345", "Addis Ababa", True),
    ("OR-12345", "Oromia", True),
    ("AM-12345", "Amhara", True),
    ("TG-12345", "Tigray", True),
    ("SO-12345", "Somali", True),
    ("AF-12345", "Afar", True),
    ("BG-12345", "Benishangul-Gumuz", True),
    ("GA-12345", "Gambela", True),
    ("HR-12345", "Harari", True),
    ("SD-12345", "Sidama", True),
    ("SW-12345", "South West Ethiopia", True),
    ("SN-12345", "SNNP", True),
    ("XX-12345", None, False),  # Invalid region
]
```

---

## ⚡ Performance Testing

### Latency Benchmarks

```bash
# Run latency benchmark
python test_suite/latency_benchmark.py --cycles 1000

# Expected output:
# p50: 471ms
# p95: 481ms
# p99: 488ms
```

### Load Testing

```bash
# Using Apache Bench
ab -n 1000 -c 10 -p test_data/payload.json \
   -T application/json \
   http://localhost:8081/pipeline

# Using wrk
wrk -t4 -c100 -d30s \
  --script test_suite/pipeline.lua \
  http://localhost:8081/pipeline
```

### Stress Testing

```python
# test_suite/stress_test.py
import asyncio
import aiohttp
import time

async def stress_test():
    async with aiohttp.ClientSession() as session:
        tasks = []
        start = time.time()
        
        for i in range(100):
            task = send_request(session, i)
            tasks.append(task)
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        elapsed = time.time() - start
        
        print(f"100 requests in {elapsed:.2f}s")
        print(f"Average: {elapsed/100*1000:.0f}ms")
```

---

## 🔒 Zero-Trust Security Testing

### Backend Re-validation Tests

```python
# test_suite/test_zerotrust.py
class TestZeroTrust:
    def test_plate_revalidation(self):
        """Verify backend re-validates all plates"""
        # Send plate with frontend validation
        response = requests.post(
            "http://localhost:8081/pipeline",
            files={"file": open("test_plates/AA-12345.jpg", "rb")},
            data={"plate_frontend": "AA-12345"}
        )
        
        data = response.json()
        # Backend must re-validate
        assert data["plate"]["backend_validated"] is True
        assert data["plate"]["frontend_match"] is True
    
    def test_invalid_plate_rejection(self):
        """Verify invalid plates are rejected"""
        response = requests.post(
            "http://localhost:8081/sync",
            json={
                "event_type": "ENTRY",
                "plate_number": "INVALID",
                "zone_id": "test_zone"
            }
        )
        
        assert response.status_code == 422
```

### Chapa Provider Whitelist Tests

```python
def test_chapa_provider_whitelist():
    """Only allowed providers accepted"""
    ALLOWED = ["telebirr", "cbe", "coop", "boa"]
    
    for provider in ALLOWED:
        response = requests.post(
            "http://localhost:8081/sync",
            json={
                "event_type": "PAYMENT",
                "provider": provider,
                "amount": 50.00
            }
        )
        assert response.status_code == 200
    
    # Invalid provider should fail
    response = requests.post(
        "http://localhost:8081/sync",
        json={
            "event_type": "PAYMENT",
            "provider": "invalid_provider",
            "amount": 50.00
        }
    )
    assert response.status_code == 403
```

### AI Timestamp Validation Tests

```python
def test_ai_timestamp_validation():
    """Verify AI timestamps used for billing"""
    import time
    
    ai_timestamp = int(time.time() * 1000)
    
    response = requests.post(
        "http://localhost:8081/sync",
        json={
            "event_type": "ENTRY",
            "plate_number": "AA-12345",
            "ai_timestamp_ms": ai_timestamp
        }
    )
    
    data = response.json()
    # AI timestamp must be recorded
    assert "ai_timestamp_ms" in data["event"]
    assert data["event"]["ai_timestamp_ms"] == ai_timestamp
```

---

## 🔌 Integration Testing

### FastAPI ↔ Node.js Integration

```python
def test_fastapi_nodejs_integration():
    """Verify events flow from FastAPI to Node.js"""
    # Send event via FastAPI
    response = requests.post(
        "http://localhost:8081/sync",
        json={
            "event_type": "TEST",
            "plate_number": "AA-12345",
            "test_id": "integration_001"
        }
    )
    
    assert response.status_code == 200
    
    # Verify event received by Node.js
    time.sleep(0.5)  # Allow for processing
    
    check_response = requests.get(
        "http://localhost:3001/api/events/integration_001"
    )
    
    assert check_response.status_code == 200
    assert check_response.json()["received"] is True
```

### Chapa Webhook Integration

```python
def test_chapa_webhook():
    """Test Chapa payment webhook flow"""
    import hmac
    import hashlib
    
    payload = {
        "tx_ref": "TEST-123",
        "status": "success",
        "amount": 50.00
    }
    
    # Generate signature
    secret = "test_webhook_secret"
    signature = hmac.new(
        secret.encode(),
        json.dumps(payload).encode(),
        hashlib.sha256
    ).hexdigest()
    
    response = requests.post(
        "http://localhost:3001/api/webhooks/chapa",
        json=payload,
        headers={"X-Chapa-Signature": signature}
    )
    
    assert response.status_code == 200
```

---

## 📊 Test Reports

### Generating Reports

```bash
# Run tests with JUnit XML output
pytest test_suite/ --junitxml=reports/test-results.xml

# Generate HTML report
pytest test_suite/ --html=reports/test-report.html --self-contained-html

# Coverage report
pytest test_suite/ --cov=src --cov-report=xml:reports/coverage.xml
```

### Interpreting Results

```
Test Summary
============
Total Tests: 156
Passed: 150
Failed: 4
Skipped: 2

Coverage: 87%
- src/ai/: 92%
- src/sync/: 85%
- ai_service/: 88%

Critical Tests: ✅ All Pass
- E2E Pipeline: ✅
- Zero-Trust Security: ✅
- Ethiopian Plate Validation: ✅
```

---

## 🔄 Continuous Integration

### GitHub Actions Example

```yaml
# .github/workflows/test.yml
name: VisionPark Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      
      - name: Set up Node.js
        uses: actions/setup-node@v3
        with:
          node-version: '18'
      
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          cd sync_service && npm install
      
      - name: Run tests
        run: |
          pytest test_suite/ --cov=src --cov-report=xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
```

---

## 📞 Support

For testing support:
- **Email**: qa@visionpark.et
- **Slack**: #visionpark-qa
- **Issues**: https://github.com/yourorg/visionpark/issues

---

**Last Updated**: 2026-04-26  
**Version**: 2.0.0
