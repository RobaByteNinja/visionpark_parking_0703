#!/bin/bash

# VisionPark - Ethiopian Smart Parking System
# Startup script for both AI Service and Sync Service

set -e

echo "═══════════════════════════════════════════════════════════"
echo "🅿️  VisionPark - Ethiopian Smart Parking System"
echo "═══════════════════════════════════════════════════════════"
echo ""

# Configuration
export AI_SERVICE_PORT=8081
export SYNC_SERVICE_PORT=3001
export SYNC_SERVICE_URL="http://localhost:${SYNC_SERVICE_PORT}/api/parking-events"
export VEHICLE_IMGSZ=320
export PLATE_IMGSZ=256
export CONFIDENCE_THRESHOLD=0.5
export FRAME_SKIP=3

# Check if models exist
if [ ! -f "/app/visionpark_parking_0703/models/yolov8n.pt" ]; then
    echo "⚠️  YOLOv8n model not found. Downloading..."
    cd /app/visionpark_parking_0703/models
    python3 -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"
    echo "✅ Model downloaded"
fi

echo "📁 Project Directory: /app/visionpark_parking_0703"
echo "🤖 AI Service Port: ${AI_SERVICE_PORT}"
echo "🔄 Sync Service Port: ${SYNC_SERVICE_PORT}"
echo ""

# Function to cleanup processes on exit
cleanup() {
    echo ""
    echo "🛑 Shutting down services..."
    if [ -n "$AI_PID" ]; then
        kill $AI_PID 2>/dev/null || true
    fi
    if [ -n "$SYNC_PID" ]; then
        kill $SYNC_PID 2>/dev/null || true
    fi
    echo "✅ Services stopped"
    exit 0
}

trap cleanup SIGINT SIGTERM

# Start Sync Service (Node.js)
echo "🚀 Starting Sync Service (Node.js + Socket.IO)..."
cd /app/visionpark_parking_0703/sync_service
export PORT=${SYNC_SERVICE_PORT}
node src/server.js &
SYNC_PID=$!
echo "   PID: $SYNC_PID"

# Wait for Sync Service to be ready
echo "⏳ Waiting for Sync Service to be ready..."
for i in {1..30}; do
    if curl -s http://localhost:${SYNC_SERVICE_PORT}/health > /dev/null 2>&1; then
        echo "✅ Sync Service is ready"
        break
    fi
    sleep 1
    if [ $i -eq 30 ]; then
        echo "❌ Sync Service failed to start"
        exit 1
    fi
done

echo ""

# Start AI Service (Python/FastAPI)
echo "🚀 Starting AI Service (Python/FastAPI + YOLOv8 + EasyOCR)..."
cd /app/visionpark_parking_0703/ai_service
python3 -m uvicorn app.main:app --host 0.0.0.0 --port ${AI_SERVICE_PORT} &
AI_PID=$!
echo "   PID: $AI_PID"

# Wait for AI Service to be ready
echo "⏳ Waiting for AI Service to initialize (this may take 30-60s for model loading)..."
for i in {1..60}; do
    if curl -s http://localhost:${AI_SERVICE_PORT}/health > /dev/null 2>&1; then
        echo "✅ AI Service is ready"
        break
    fi
    sleep 2
    if [ $i -eq 60 ]; then
        echo "❌ AI Service failed to start"
        exit 1
    fi
done

echo ""
echo "═══════════════════════════════════════════════════════════"
echo "✅ VisionPark is running!"
echo "═══════════════════════════════════════════════════════════"
echo ""
echo "📊 Dashboard:        http://localhost:${SYNC_SERVICE_PORT}/"
echo "🔄 Sync Service:      http://localhost:${SYNC_SERVICE_PORT}/health"
echo "🤖 AI Service:       http://localhost:${AI_SERVICE_PORT}/health"
echo ""
echo "📡 API Endpoints:"
echo "   - Sync Service:   http://localhost:${SYNC_SERVICE_PORT}/api/status"
echo "   - AI Service:     http://localhost:${AI_SERVICE_PORT}/stats"
echo ""
echo "📝 Test Commands:"
echo "   curl http://localhost:${SYNC_SERVICE_PORT}/api/status"
echo "   curl http://localhost:${AI_SERVICE_PORT}/health"
echo ""
echo "⚠️  Press Ctrl+C to stop all services"
echo "═══════════════════════════════════════════════════════════"
echo ""

# Keep script running
wait
