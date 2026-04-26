# VisionPark 2.0 - Deployment Guide

> Complete deployment guide for FastAPI + Node.js integration with CPU optimization for Ethiopian smart parking deployments.

---

## 📋 Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Prerequisites](#prerequisites)
3. [Local Deployment](#local-deployment)
4. [Production Deployment](#production-deployment)
5. [CPU Optimization](#cpu-optimization)
6. [Integration Guide](#integration-guide)
7. [Troubleshooting](#troubleshooting)

---

## 🏗️ Architecture Overview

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
│  │  │  Detection  │   │ Localization│   │  Recognition│    │   │
│  │  │  (YOLOv8n)  │   │  (YOLOv8n)  │   │  (EasyOCR)  │    │   │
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

---

## 📝 Prerequisites

### System Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| CPU | 4 cores | 8+ cores (Intel/AMD) |
| RAM | 8 GB | 16 GB |
| Storage | 20 GB SSD | 50 GB SSD |
| OS | Ubuntu 20.04+ | Ubuntu 22.04 LTS |

### Software Requirements

```bash
# Python 3.11+
python3 --version  # Should be 3.11 or higher

# Node.js 18+
node --version     # Should be v18.x or higher
npm --version      # Should be 9.x or higher

# Docker (optional)
docker --version   # 24.x or higher
docker-compose --version  # 2.x or higher
```

### Ethiopian-Specific Requirements

1. **Chapa Account**: Register at https://chapa.co
   - Get API Key for payment processing
   - Configure webhook URL

2. **Fayda ID** (Production only):
   - Contact Ethiopian Information Network Security Agency (INSA)
   - Obtain OAuth2 credentials

3. **RTSP Cameras** (Optional):
   - Entrance camera
   - Parking area camera(s)
   - Exit camera

---

## 🖥️ Local Deployment

### Option 1: Docker Compose (Recommended)

```bash
# 1. Clone repository
git clone https://github.com/yourorg/visionpark.git
cd visionpark

# 2. Create environment file
cat > .env << 'EOF'
# AI Service
AI_SERVICE_PORT=8081
SYNC_SERVICE_URL=http://sync_service:3001

# Sync Service
SYNC_SERVICE_PORT=3001
AI_SERVICE_URL=http://ai_service:8081

# Chapa Payment
CHAPA_API_KEY=your_chapa_secret_key
CHAPA_WEBHOOK_SECRET=your_webhook_secret

# Database
SQLITE_DB_PATH=/data/sync_queue.db

# Logging
LOG_LEVEL=INFO
EOF

# 3. Start services
docker-compose up -d

# 4. Verify deployment
curl http://localhost:8081/health
curl http://localhost:3001/health
```

### Option 2: Manual Deployment

#### Step 1: AI Service (FastAPI)

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Download models (if not present)
python download_models.py

# Start FastAPI service
cd ai_service
uvicorn app.main:app --host 0.0.0.0 --port 8081 --workers 4
```

#### Step 2: Sync Service (Node.js)

```bash
# Install dependencies
cd sync_service
npm install

# Start Node.js service
npm start
# Or with nodemon for development
npm run dev
```

#### Step 3: Verify Integration

```bash
# Test health endpoints
curl http://localhost:8081/health
curl http://localhost:3001/health

# Test pipeline endpoint
curl -X POST http://localhost:8081/pipeline \
  -F "file=@test_data/sample_plate.jpg" \
  -F "zone_id=entry_zone"

# Test sync event
curl -X POST http://localhost:8081/sync \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "ENTRY",
    "vehicle_id": "TEST-001",
    "plate_number": "AA-12345",
    "confidence": 0.95,
    "zone_id": "entry_zone",
    "vehicle_type": "car"
  }'
```

---

## 🚀 Production Deployment

### Server Setup

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install dependencies
sudo apt install -y python3.11 python3.11-venv python3-pip \
    nodejs npm nginx sqlite3

# Create service user
sudo useradd -r -s /bin/false visionpark
sudo mkdir -p /opt/visionpark
sudo chown visionpark:visionpark /opt/visionpark

# Clone repository
cd /opt/visionpark
sudo -u visionpark git clone https://github.com/yourorg/visionpark.git .
```

### Systemd Services

#### AI Service

```bash
# Create service file
sudo tee /etc/systemd/system/visionpark-ai.service > /dev/null << 'EOF'
[Unit]
Description=VisionPark AI Service
After=network.target

[Service]
Type=simple
User=visionpark
Group=visionpark
WorkingDirectory=/opt/visionpark/ai_service
Environment=PATH=/opt/visionpark/venv/bin
Environment=AI_SERVICE_PORT=8081
Environment=SYNC_SERVICE_URL=http://localhost:3001
Environment=PYTHONPATH=/opt/visionpark
ExecStart=/opt/visionpark/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8081 --workers 4
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable visionpark-ai
sudo systemctl start visionpark-ai
```

#### Sync Service

```bash
# Create service file
sudo tee /etc/systemd/system/visionpark-sync.service > /dev/null << 'EOF'
[Unit]
Description=VisionPark Sync Service
After=network.target

[Service]
Type=simple
User=visionpark
Group=visionpark
WorkingDirectory=/opt/visionpark/sync_service
Environment=NODE_ENV=production
Environment=SYNC_SERVICE_PORT=3001
Environment=AI_SERVICE_URL=http://localhost:8081
ExecStart=/usr/bin/node src/server.js
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable visionpark-sync
sudo systemctl start visionpark-sync
```

### Nginx Reverse Proxy

```bash
# Create nginx config
sudo tee /etc/nginx/sites-available/visionpark > /dev/null << 'EOF'
upstream ai_service {
    server 127.0.0.1:8081;
}

upstream sync_service {
    server 127.0.0.1:3001;
}

server {
    listen 80;
    server_name api.visionpark.et;
    
    # Redirect to HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name api.visionpark.et;

    ssl_certificate /etc/ssl/certs/visionpark.crt;
    ssl_certificate_key /etc/ssl/private/visionpark.key;

    # AI Service
    location /ai/ {
        proxy_pass http://ai_service/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Timeouts for AI processing
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    # Sync Service
    location /sync/ {
        proxy_pass http://sync_service/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Chapa Webhooks
    location /webhooks/chapa {
        proxy_pass http://sync_service/api/webhooks/chapa;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
EOF

sudo ln -s /etc/nginx/sites-available/visionpark /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

---

## ⚡ CPU Optimization

### ONNX Runtime Optimization

```python
# config/performance.yaml
models:
  vehicle_detector:
    imgsz: 320              # Reduced from 640
    quantization:
      enabled: true
      format: "INT8"       # 4x faster than FP32
      calibration_samples: 100
    
  plate_locator:
    imgsz: 256              # Reduced from 640
    quantization:
      enabled: true
      format: "INT8"
```

### Frame Skipping Strategy

```python
# For 30 FPS cameras, process every 3rd frame = 10 FPS effective
frame_skip:
  enabled: true
  skip_count: 3
  adaptive: true
  
  # Motion detection to catch fast vehicles
  motion_detection:
    enabled: true
    threshold: 0.15
```

### Threading Configuration

```python
# ai_service/app/main.py
import os

# Set ONNX Runtime threads
os.environ["OMP_NUM_THREADS"] = "4"
os.environ["MKL_NUM_THREADS"] = "4"

# FastAPI workers
# Formula: (2 x $num_cores) + 1
# For 4-core CPU: 9 workers
uvicorn app.main:app --workers 9
```

### Memory Optimization

```python
# Limit model cache
class VehicleDetector:
    def __init__(self):
        self.model = None
        
    def load_model(self):
        if self.model is None:
            self.model = onnxruntime.InferenceSession(
                model_path,
                providers=['CPUExecutionProvider'],
                sess_options=self._get_session_options()
            )
    
    def _get_session_options(self):
        opts = onnxruntime.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 2
        opts.enable_mem_pattern = True
        opts.enable_cpu_mem_arena = True
        return opts
```

### Performance Benchmarks

| Configuration | Latency (p95) | CPU Usage | Throughput |
|--------------|---------------|-----------|------------|
| Default (FP32) | 850ms | 85% | 12 FPS |
| INT8 Quantized | 481ms | 65% | 20 FPS |
| + Frame Skip (3x) | 481ms | 35% | 30 FPS |
| + Optimized Threads | 450ms | 45% | 35 FPS |

---

## 🔌 Integration Guide

### FastAPI → Node.js Integration

```python
# src/sync/node_client.py
import httpx
import asyncio

class NodeSyncClient:
    def __init__(self, base_url: str = "http://localhost:3001"):
        self.base_url = base_url
        self.client = httpx.AsyncClient(
            timeout=2.0,
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10
            )
        )
    
    async def emit_event(self, event: dict) -> dict:
        """Send event to Node.js sync service"""
        response = await self.client.post(
            f"{self.base_url}/api/parking-events",
            json=event,
            headers={
                "X-VisionPark-Token": self._get_auth_token(),
                "Content-Type": "application/json"
            }
        )
        return response.json()
```

### Node.js Event Broadcasting

```javascript
// sync_service/src/socket_emitter.js
const { Server } = require('socket.io');

class SocketEmitter {
  constructor(io) {
    this.io = io;
  }

  emitSpotUpdate(spotData) {
    // Broadcast to all clients in zone
    this.io.to(`zone:${spotData.zone_id}`).emit('spot_update', {
      spot_id: spotData.spot_id,
      status: spotData.status,
      plate_number: spotData.plate_number,
      timestamp: new Date().toISOString()
    });
  }

  emitConflictAlert(alertData) {
    // Only emit to attendants
    this.io.to('role:attendant').emit('conflict_alert', {
      alert_id: alertData.alert_id,
      severity: alertData.severity,
      description: alertData.description
    });
  }
}
```

### Chapa Webhook Handler

```javascript
// sync_service/src/server.js
app.post('/api/webhooks/chapa', async (req, res) => {
  // Verify webhook signature
  const signature = req.headers['x-chapa-signature'];
  const isValid = verifyChapaSignature(req.body, signature);
  
  if (!isValid) {
    return res.status(401).json({ error: 'Invalid signature' });
  }
  
  // Process payment
  const { tx_ref, status, amount } = req.body;
  
  // Update payment status
  await updatePaymentStatus(tx_ref, status, amount);
  
  // Emit to clients
  io.emit('payment_status', {
    transaction_id: tx_ref,
    status: status,
    amount: amount,
    currency: 'ETB'
  });
  
  res.json({ received: true });
});
```

---

## 🔧 Troubleshooting

### Common Issues

#### 1. High Latency (>1s)

```bash
# Check CPU usage
top -p $(pgrep -d',' -f "uvicorn|node")

# Check ONNX Runtime threads
echo $OMP_NUM_THREADS

# Solution: Reduce image size
# Edit config/performance.yaml
models:
  vehicle_detector:
    imgsz: 256  # Reduce from 320
```

#### 2. Sync Service Connection Failed

```bash
# Check if Node.js is running
curl http://localhost:3001/health

# Check logs
sudo journalctl -u visionpark-sync -f

# Restart service
sudo systemctl restart visionpark-sync
```

#### 3. SQLite Queue Full

```bash
# Check queue size
sqlite3 /data/sync_queue.db "SELECT COUNT(*) FROM pending_events;"

# Clear old events
sqlite3 /data/sync_queue.db "DELETE FROM pending_events WHERE status='processed' AND created_at < datetime('now', '-7 days');"
```

#### 4. Chapa Webhook Not Received

```bash
# Check webhook URL is accessible from internet
curl -I https://api.visionpark.et/webhooks/chapa

# Verify Chapa dashboard webhook configuration
# Ensure SSL certificate is valid
```

### Debug Mode

```bash
# Enable debug logging
export LOG_LEVEL=DEBUG
export VISIONPARK_DEBUG=1

# Run with verbose output
python -m ai_service.app.main --reload --log-level debug
```

---

## 📊 Monitoring

### Health Check Endpoints

| Service | Endpoint | Expected Response |
|---------|----------|-------------------|
| AI Service | `GET /health` | `{"status": "healthy"}` |
| Sync Service | `GET /health` | `{"status": "ok"}` |
| SQLite Queue | `GET /stats` | Queue statistics |

### Metrics Collection

```bash
# Install Prometheus node exporter
sudo apt install prometheus-node-exporter

# View metrics
curl http://localhost:8081/metrics
curl http://localhost:3001/metrics
```

---

## 📞 Support

For deployment support:
- **Email**: devops@visionpark.et
- **Slack**: #visionpark-deployments
- **Issues**: https://github.com/yourorg/visionpark/issues

---

**Last Updated**: 2026-04-26  
**Version**: 2.0.0