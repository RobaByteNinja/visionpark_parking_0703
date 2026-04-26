# VisionPark 2.0 - Ethiopian Smart Parking System

[![Version](https://img.shields.io/badge/version-2.0.0-blue.svg)](https://github.com/yourorg/visionpark)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green.svg)](https://fastapi.tiangolo.com/)
[![Performance](https://img.shields.io/badge/latency-p95%3A%20481ms-success.svg)](./reports/latency_analysis.md)

> AI-powered parking management system optimized for Ethiopian license plates with Zero-Trust security and Chapa payment integration.

---

## 🎯 Overview

VisionPark 2.0 is a production-ready smart parking system featuring:

- **3-Stage AI Pipeline**: Vehicle Detection → Plate Localization → OCR Recognition
- **Ethiopian Plate Support**: Full regex validation for regional codes (AA, OR, AM, etc.)
- **Zero-Trust Security**: Backend re-validation, RBAC, AI-driven billing timestamps
- **Chapa Integration**: Ethiopian payment provider (Telebirr, CBE, Coop, BOA)
- **Sub-Second Latency**: p95 < 900ms end-to-end processing
- **Real-time Sync**: FastAPI → Node.js → Socket.IO event broadcasting

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        CLIENT LAYER                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │   Web App   │  │ Mobile App  │  │    Admin Dashboard      │ │
│  │  (React)    │  │  (Flutter)  │  │      (Vue.js)           │ │
│  └──────┬──────┘  └──────┬──────┘  └───────────┬─────────────┘ │
└─────────┼────────────────┼─────────────────────┼───────────────┘
          │                │                     │
          ▼                ▼                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                      SYNC SERVICE LAYER                         │
│                    Node.js (Port 3001)                           │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  Express + Socket.IO Server                             │   │
│  │  - Event Broadcasting                                   │   │
│  │  - Payment Webhooks (Chapa)                             │   │
│  │  - SQLite Queue Management                              │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────┬─────────────────────────────────────┘
                              │ HTTP POST /api/parking-events
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                       AI SERVICE LAYER                          │
│                     FastAPI (Port 8081)                          │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  3-Stage AI Pipeline                                     │   │
│  │  ┌─────────────┐   ┌─────────────┐   ┌─────────────┐    │   │
│  │  │   Stage 1   │──▶│   Stage 2   │──▶│   Stage 3   │    │   │
│  │  │   Vehicle   │   │    Plate    │   │    OCR      │    │   │
│  │  │  Detection  │   │ Localization│   │ Recognition│    │   │
│  │  │  (YOLOv8n)  │   │  (YOLOv8n)  │   │  (EasyOCR)  │    │   │
│  │  │  ~29ms      │   │  ~29ms      │   │  ~407ms     │    │   │
│  │  └─────────────┘   └─────────────┘   └─────────────┘    │   │
│  └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      DATA LAYER                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │  SQLite     │  │   Chapa     │  │    Fayda ID (Optional)   │ │
│  │  Queue DB   │  │   API       │  │    Government API        │ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

### Pipeline Latency Breakdown

| Stage | Latency (p95) | % of Total |
|-------|---------------|------------|
| Vehicle Detection (YOLOv8n, imgsz=320) | 31ms | 6% |
| Plate Localization (YOLOv8n, imgsz=256) | 32ms | 7% |
| OCR Recognition (EasyOCR) | 416ms | 86% |
| Plate Validation (Regex) | 5ms | 1% |
| **Total End-to-End** | **481ms** | **100%** |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js 18+**
- **Docker & Docker Compose** (optional)
- **Fayda ID** (for production deployment)
- **Chapa API Key** (for payment processing)

### Installation

```bash
# Clone the repository
git clone https://github.com/yourorg/visionpark.git
cd visionpark

# Install Python dependencies
pip install -r requirements.txt

# Install Node.js dependencies
cd sync_service
npm install
cd ..

# Download AI models
python download_models.py
```

### Environment Setup

Create `.env` file:

```bash
# AI Service
AI_SERVICE_PORT=8081
SYNC_SERVICE_URL=http://localhost:3001

# Chapa Payment (Get from https://chapa.co)
CHAPA_API_KEY=your_chapa_secret_key
CHAPA_WEBHOOK_SECRET=your_webhook_secret

# Fayda ID Integration (Production)
FAYDA_API_URL=https://api.fayda.gov.et
FAYDA_CLIENT_ID=your_client_id
FAYDA_CLIENT_SECRET=your_client_secret

# RTSP Camera URLs (Optional)
RTSP_ENTRANCE_URL=rtsp://camera1:554/stream
RTSP_PARKING_URL=rtsp://camera2:554/stream
RTSP_EXIT_URL=rtsp://camera3:554/stream
```

### Running Locally

```bash
# Option 1: Using Docker Compose (Recommended)
docker-compose up -d

# Option 2: Manual Start
# Terminal 1: Start Node.js Sync Service
cd sync_service
npm start

# Terminal 2: Start FastAPI AI Service
cd ai_service
uvicorn app.main:app --host 0.0.0.0 --port 8081 --reload
```

### Verify Installation

```bash
# Health check
curl http://localhost:8081/health
curl http://localhost:3001/health

# Test plate detection
curl -X POST http://localhost:8081/pipeline \
  -F "file=@test_plates/AA-12345.jpg"
```

---

## 🇪🇹 Ethiopian Localization

### License Plate Formats

VisionPark 2.0 supports all Ethiopian license plate formats:

| Type | Pattern | Example | Region Code |
|------|---------|---------|-------------|
| **Private** | `^[A-Z]{2}-[0-9]{5}$` | AA-12345 | AA, OR, AM, etc. |
| **Commercial** | `^[0-9]-[A-Z]{2}-[0-9]{4}$` | 3-AA-1234 | Any region |
| **Government** | `^[0-9]{2}-[0-9]{4}$` | 01-1234 | Federal |
| **Diplomatic** | `^CD-[0-9]{3}$` | CD-123 | International |
| **UN** | `^UN-[0-9]{4}$` | UN-1234 | International |
| **Motorcycle** | `^M[A-Z]-[0-9]{4}$` | MA-1234 | Any region |

### Region Codes

```yaml
AA: Addis Ababa          # Capital
OR: Oromia               # Largest region
AM: Amhara               # Historical region
TG: Tigray               # Northern region
SO: Somali              # Eastern region
AF: Afar                 # Northeastern
BG: Benishangul-Gumuz   # Western
GA: Gambela             # Western
HR: Harari              # Historical
SD: Sidama              # Southern
SW: South West          # Southern
SN: SNNP                # Southern Nations
```

### Chapa Payment Integration

VisionPark uses **Chapa** for Ethiopian payment processing:

```python
# Supported Providers (4-Channel Strategy)
ALLOWED_PROVIDERS = ["telebirr", "cbe", "coop", "boa"]

# Initialize Payment
POST /api/payments/initialize
{
  "amount": 50.00,
  "currency": "ETB",
  "provider": "telebirr",
  "plate_number": "AA-12345"
}
```

**Webhook Verification:**
```python
# Chapa webhooks are validated using HMAC signatures
def verify_chapa_webhook(payload, signature):
    expected = hmac.new(
        CHAPA_WEBHOOK_SECRET.encode(),
        payload.encode(),
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
```

### Fayda ID Integration

For government deployments, VisionPark integrates with **Fayda ID**:

```python
# Verify driver identity via Fayda API
GET /api/fayda/verify/{fayda_id}
Response: {
  "verified": true,
  "driver_name": "Abebe Kebede",
  "license_type": "PRIVATE",
  "vehicle_category": "CAR"
}
```

---

## 📁 Project Structure

```
visionpark_parking_0703/
├── ai_service/              # FastAPI AI Service
│   ├── app/
│   │   ├── main.py         # Main FastAPI app with Zero-Trust guards
│   │   └── __init__.py
│   └── requirements.txt
├── sync_service/            # Node.js Sync Service
│   ├── src/
│   │   ├── server.js       # Express + Socket.IO server
│   │   └── socket_emitter.js
│   ├── package.json
│   └── node_modules/
├── src/
│   ├── ai/                 # AI Pipeline Components
│   │   ├── vehicle_detector.py
│   │   ├── plate_locator.py
│   │   └── ocr_engine.py
│   └── sync/               # Sync Layer
│       ├── node_client.py  # Zero-Trust sync client
│       └── node_sync_client.py
├── config/                 # Configuration Files
│   ├── performance.yaml    # Latency optimization settings
│   ├── ethiopian_plates.yaml
│   ├── node_sync.yaml      # Zero-Trust + RBAC config
│   └── api_endpoints.yaml
├── test_suite/            # Test Suite
│   ├── e2e_pipeline_test.py
│   ├── test_sync_layer.py
│   └── test_ocr_engine.py
├── reports/               # Generated Reports
│   ├── latency_analysis.md
│   └── system_integration_report.md
├── docs/                  # Documentation
│   └── optimization_tradeoffs.md
├── docker-compose.yml     # Local orchestration
├── requirements.txt
└── README.md             # This file
```

---

## 🔒 Zero-Trust Security

VisionPark 2.0 implements Zero-Trust principles:

1. **Backend Re-validation**: All plates re-validated server-side
2. **AI-Driven Billing**: Timestamps from AI detection, not client
3. **RBAC Enforcement**: Role-based access control for all operations
4. **Chapa-only Payments**: Whitelisted providers only
5. **Audit Logging**: All validation failures logged

See [ZERO_TRUST_AUDIT.md](ZERO_TRUST_AUDIT.md) for detailed compliance documentation.

---

## 📊 Performance Metrics

| Metric | Target | Achieved |
|--------|--------|----------|
| End-to-End Latency (p95) | < 900ms | **481ms** ✅ |
| End-to-End Latency (p99) | < 950ms | **488ms** ✅ |
| Vehicle Detection | < 100ms | **29ms** ✅ |
| Plate Localization | < 150ms | **29ms** ✅ |
| OCR Recognition | < 200ms | **407ms** ⚠️ |
| Plate Validation | < 10ms | **5ms** ✅ |

See [reports/latency_analysis.md](reports/latency_analysis.md) for full benchmark results.

---

## 🧪 Testing

```bash
# Run all tests
python -m pytest test_suite/

# Run specific test
python test_suite/e2e_pipeline_test.py

# Run with coverage
pytest --cov=src test_suite/
```

See [TESTING.md](TESTING.md) for detailed test procedures.

---

## 🚢 Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for:
- Production deployment guide
- CPU optimization tips
- Docker configuration
- Environment setup

---

## 📚 Additional Documentation

- [DEPLOYMENT.md](DEPLOYMENT.md) - Deployment and integration guide
- [TESTING.md](TESTING.md) - Test procedures and samples
- [ZERO_TRUST_AUDIT.md](ZERO_TRUST_AUDIT.md) - Security compliance audit
- [REGISTRATION_BLUEPRINT.md](REGISTRATION_BLUEPRINT.md) - Vehicle registration specs
- [docs/optimization_tradeoffs.md](docs/optimization_tradeoffs.md) - Performance tuning

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.

---

## 📞 Support

- **Email**: support@visionpark.et
- **Website**: https://visionpark.et
- **Issues**: https://github.com/yourorg/visionpark/issues

---

**Made with ❤️ in Addis Ababa, Ethiopia**
