"""
VisionPark AI Service - FastAPI Orchestrator
Exposes detection endpoints for the 3-stage AI pipeline.
"""

import os
import sys
import cv2
import numpy as np
import time
import json
from typing import List, Dict, Optional, Any
from datetime import datetime
from pathlib import Path
import logging

from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Request, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("VisionParkAPI")

# Add src to path
sys.path.insert(0, '/app/visionpark_parking_0703/src/ai')
sys.path.insert(0, '/app/visionpark_parking_0703/src/sync')

from pipeline import VisionPipeline, PipelineResult
from node_client import NodeSyncClient, SyncEvent, create_event


# =============================================================================
# PYDANTIC MODELS
# =============================================================================

class ZoneConfig(BaseModel):
    """Zone configuration for polygon setup"""
    zone_id: str
    points: List[List[int]]  # List of [x, y] coordinates
    zone_type: str = "entry_exit"  # entry_exit, parking, restricted


class ProcessFrameResponse(BaseModel):
    """Response from frame processing"""
    success: bool
    vehicle: Optional[Dict] = None
    plate: Optional[Dict] = None
    ocr: Optional[Dict] = None
    validation: Optional[Dict] = None
    processing_time_ms: float
    timing_breakdown: Dict[str, float]
    timestamp: str


class HealthStatus(BaseModel):
    """Health check response"""
    status: str
    models_loaded: Dict[str, bool]
    sync_connected: bool
    pipeline_stats: Dict[str, Any]
    timestamp: str


class EventRequest(BaseModel):
    """Event request for sync"""
    event_type: str
    plate_number: Optional[str] = None
    zone_id: str = "main"
    vehicle_type: str = "car"
    vehicle_id: Optional[str] = None
    confidence: Optional[float] = None


# =============================================================================
# CONFIGURATION
# =============================================================================

SYNC_SERVICE_URL = os.getenv("SYNC_SERVICE_URL", "http://localhost:3001")
API_PORT = int(os.getenv("AI_SERVICE_PORT", "8081"))

# Global instances
pipeline: Optional[VisionPipeline] = None
sync_client: Optional[NodeSyncClient] = None

# Performance tracking
api_stats = {
    "total_requests": 0,
    "successful_detections": 0,
    "failed_detections": 0,
    "avg_latency_ms": 0.0,
    "p95_latency_ms": 0.0,
    "latencies": []
}


# =============================================================================
# INITIALIZATION
# =============================================================================

def init_pipeline():
    """Initialize the AI pipeline"""
    global pipeline
    
    logger.info("🚀 Initializing Vision Pipeline...")
    
    try:
        pipeline = VisionPipeline(
            confidence_threshold=0.5
        )
        logger.info("✅ Pipeline initialized successfully!")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to initialize pipeline: {e}")
        return False


def init_sync_client():
    """Initialize sync client"""
    global sync_client
    
    logger.info(f"🔄 Initializing NodeSyncClient to {SYNC_SERVICE_URL}...")
    
    try:
        sync_client = NodeSyncClient(
            base_url=SYNC_SERVICE_URL,
            endpoint="/api/parking-events",
            max_retries=3,
            timeout=5.0
        )
        logger.info("✅ Sync client initialized!")
        return True
    except Exception as e:
        logger.warning(f"⚠️ Sync client initialization failed: {e}")
        return False


# =============================================================================
# FASTAPI APP
# =============================================================================

app = FastAPI(
    title="VisionPark AI Service",
    description="3-Stage AI Pipeline for Ethiopian License Plate Recognition",
    version="2.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# TIMING MIDDLEWARE
# =============================================================================

@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    """Middleware to log request latency"""
    start = time.perf_counter()
    
    response = await call_next(request)
    
    duration = (time.perf_counter() - start) * 1000
    
    # Add timing header
    response.headers["X-Response-Time-Ms"] = str(round(duration, 2))
    
    # Log timing
    logger.info(f"{request.method} {request.url.path} - {duration:.2f}ms")
    
    return response


# =============================================================================
# API ENDPOINTS
# =============================================================================

@app.get("/health", response_model=HealthStatus)
async def health_check():
    """Health check endpoint"""
    global pipeline, sync_client
    
    models_loaded = {
        "pipeline": pipeline is not None
    }
    
    sync_connected = False
    if sync_client:
        try:
            health = await sync_client.health_check()
            sync_connected = health.get("status") == "healthy"
        except:
            pass
    
    return HealthStatus(
        status="healthy" if pipeline else "degraded",
        models_loaded=models_loaded,
        sync_connected=sync_connected,
        pipeline_stats=api_stats,
        timestamp=datetime.now().isoformat()
    )


@app.post("/process-frame", response_model=ProcessFrameResponse)
async def process_frame(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    zone_id: Optional[str] = Form(None)
):
    """
    Process a frame through the 3-stage pipeline.
    
    - Stage 1: Vehicle Detection
    - Stage 2: Plate Localization  
    - Stage 3: OCR Recognition
    """
    global pipeline, api_stats
    
    if not pipeline:
        raise HTTPException(status_code=503, detail="Pipeline not initialized")
    
    start_time = time.perf_counter()
    
    # Read image
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    
    if frame is None:
        raise HTTPException(status_code=400, detail="Invalid image format")
    
    # Run pipeline
    result = pipeline.process(frame, zone_id)
    
    # Update stats
    api_stats["total_requests"] += 1
    if result.success:
        api_stats["successful_detections"] += 1
    else:
        api_stats["failed_detections"] += 1
    
    api_stats["latencies"].append(result.processing_time_ms)
    if len(api_stats["latencies"]) > 1000:
        api_stats["latencies"] = api_stats["latencies"][-1000:]
    
    # Calculate percentiles
    if api_stats["latencies"]:
        api_stats["avg_latency_ms"] = sum(api_stats["latencies"]) / len(api_stats["latencies"])
        api_stats["p95_latency_ms"] = np.percentile(api_stats["latencies"], 95)
    
    # Sync event if successful
    if result.success and result.validation and result.validation.is_valid and sync_client:
        try:
            event = create_event(
                event_type="ENTRY" if result.vehicle and result.vehicle.get('in_zone') else "DETECTION",
                vehicle_id=result.vehicle.get('vehicle_id') if result.vehicle else None,
                plate_number=result.validation.normalized_plate,
                confidence=result.validation.confidence,
                zone_id=zone_id or "main",
                vehicle_type=result.vehicle.get('class_name', 'car') if result.vehicle else 'car'
            )
            
            # Add additional metadata
            event["plate_format"] = result.validation.plate_type
            event["region_code"] = result.validation.region_code
            event["region_name"] = result.validation.region_name
            event["license_type"] = result.validation.plate_type
            event["processing_time_ms"] = result.processing_time_ms
            
            background_tasks.add_task(sync_client.send_event, event)
            logger.info(f"📤 Queued sync event for plate: {result.validation.normalized_plate}")
        except Exception as e:
            logger.error(f"❌ Failed to queue sync event: {e}")
    
    # Build response
    return ProcessFrameResponse(
        success=result.success,
        vehicle=result.vehicle,
        plate=result.plate,
        ocr=result.ocr,
        validation={
            "is_valid": result.validation.is_valid,
            "plate_type": result.validation.plate_type,
            "region_code": result.validation.region_code,
            "region_name": result.validation.region_name,
            "normalized_plate": result.validation.normalized_plate,
            "confidence": result.validation.confidence,
            "errors": result.validation.errors
        } if result.validation else None,
        processing_time_ms=result.processing_time_ms,
        timing_breakdown=result.timing_breakdown,
        timestamp=result.timestamp
    )


@app.post("/configure-zone")
async def configure_zone(config: ZoneConfig):
    """
    Configure a polygon zone for entry/exit detection.
    
    Args:
        config: Zone configuration with zone_id, points, and zone_type
    """
    global pipeline
    
    if not pipeline:
        raise HTTPException(status_code=503, detail="Pipeline not initialized")
    
    try:
        # Convert points to tuples for vehicle_detector
        points_tuples = [(p[0], p[1]) for p in config.points]
        
        pipeline.vehicle_detector.add_zone(
            zone_id=config.zone_id,
            points=points_tuples,
            zone_type=config.zone_type
        )
        
        return {
            "success": True,
            "zone_id": config.zone_id,
            "points_count": len(config.points),
            "zone_type": config.zone_type
        }
    except Exception as e:
        logger.error(f"❌ Failed to configure zone: {e}")
        raise HTTPException(status_code=500, detail=f"Zone configuration failed: {str(e)}")


@app.get("/stats")
async def get_stats():
    """Get API and pipeline statistics"""
    global pipeline, api_stats
    
    stats = {
        "api": api_stats,
        "pipeline": pipeline.get_stats() if pipeline else None
    }
    
    return stats


@app.post("/sync-event")
async def sync_event(event: EventRequest):
    """Manually sync an event to the Node.js backend"""
    global sync_client
    
    if not sync_client:
        raise HTTPException(status_code=503, detail="Sync client not initialized")
    
    try:
        event_obj = create_event(
            event_type=event.event_type,
            vehicle_id=event.vehicle_id,
            plate_number=event.plate_number,
            confidence=event.confidence,
            zone_id=event.zone_id,
            vehicle_type=event.vehicle_type
        )
        
        result = await sync_client.send_event(event_obj)
        return {"success": True, "result": result}
    except Exception as e:
        logger.error(f"❌ Sync failed: {e}")
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")


@app.post("/validate-plate")
async def validate_plate(plate: str):
    """Validate a license plate using Ethiopian plate validator"""
    global pipeline
    
    if not pipeline:
        raise HTTPException(status_code=503, detail="Pipeline not initialized")
    
    result = pipeline.plate_validator.validate_plate(plate)
    
    return {
        "is_valid": result.is_valid,
        "plate_type": result.plate_type,
        "region_code": result.region_code,
        "region_name": result.region_name,
        "normalized_plate": result.normalized_plate,
        "confidence": result.confidence,
        "errors": result.errors
    }


# =============================================================================
# STARTUP EVENT
# =============================================================================

@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    logger.info("🚀 Starting VisionPark AI Service...")
    
    # Initialize pipeline
    init_pipeline()
    
    # Initialize sync client
    init_sync_client()
    
    logger.info(f"✅ Service ready on port {API_PORT}")


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=API_PORT,
        reload=False,
        workers=1
    )
