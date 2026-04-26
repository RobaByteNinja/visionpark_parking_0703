from fastapi import FastAPI, File, UploadFile, HTTPException, WebSocket
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import cv2
import numpy as np
from datetime import datetime
import io
from PIL import Image

app = FastAPI(title="VisionPark AI Module")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global storage for latest detection
latest_detection = {
    "vehicle_detected": False,
    "timestamp": None,
    "vehicle_class": None,
    "plate_number": None,
    "confidence": 0.0,
    "spot_id": None,
    "status": None
}

@app.get("/")
async def root():
    return {
        "service": "VisionPark AI Module",
        "version": "2.0",
        "status": "running",
        "endpoints": {
            "detect_frame": "POST /api/vision/detect-frame",
            "live_stream": "GET /api/vision/stream",
            "latest_detection": "GET /api/vision/latest-detection",
            "health": "GET /health"
        }
    }

@app.post("/api/vision/detect-frame")
async def detect_frame(frame: UploadFile = File(...), source: str = "upload"):
    """
    Process a single video frame for vehicle and plate detection
    Component-based: Can be called independently by any layer
    """
    try:
        # Read image
        contents = await frame.read()
        nparr = np.frombuffer(contents, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        # Run YOLOv8 detection (your existing code)
        results = vehicle_model(img, imgsz=320, verbose=False)
        
        detection_result = {
            "vehicle_detected": False,
            "timestamp": datetime.now().isoformat(),
            "source": source,
            "vehicle_class": None,
            "plate_number": None,
            "confidence": 0.0,
            "spot_id": None,
            "status": None,
            "bounding_boxes": []
        }
        
        # Process detections
        for result in results:
            for box in result.boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                conf = float(box.conf[0])
                cls = int(box.cls[0])
                
                detection_result["vehicle_detected"] = True
                detection_result["vehicle_class"] = model.names[cls]
                detection_result["confidence"] = conf
                detection_result["bounding_boxes"].append({
                    "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                    "class": model.names[cls],
                    "confidence": conf
                })
                
                # Trigger plate detection if vehicle detected
                if conf > 0.5:
                    vehicle_crop = img[y1:y2, x1:x2]
                    plate_result = await detect_license_plate(vehicle_crop)
                    detection_result["plate_number"] = plate_result.get("plate")
                    
                    # Determine spot occupancy (simplified)
                    detection_result["status"] = "occupied" if conf > 0.7 else "free"
                    detection_result["spot_id"] = f"DETECTED_{cls}"
        
        # Update global latest detection
        global latest_detection
        latest_detection = detection_result
        
        return JSONResponse(content=detection_result)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

async def detect_license_plate(vehicle_crop):
    """
    Stage 2 & 3: Plate localization and OCR
    """
    try:
        # Run plate localization model
        plate_results = plate_model(vehicle_crop, imgsz=256, verbose=False)
        
        for result in plate_results:
            if len(result.boxes) > 0:
                box = result.boxes[0]
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                plate_crop = vehicle_crop[y1:y2, x1:x2]
                
                # Run EasyOCR
                ocr_results = ocr.readtext(plate_crop)
                if ocr_results:
                    plate_text = ocr_results[0][1]
                    normalized = normalize_plate(plate_text)
                    return {"plate": normalized, "confidence": ocr_results[0][2]}
        
        return {"plate": None, "confidence": 0}
    except:
        return {"plate": None, "confidence": 0}

@app.get("/api/vision/latest-detection")
async def get_latest_detection():
    """
    Get the most recent detection result
    Used by frontend for polling
    """
    return latest_detection

@app.get("/api/vision/stream")
async def video_stream(source: str):
    """
    Stream processed video with AI overlay
    source: RTSP URL or 'usb' for USB camera
    """
    async def generate():
        cap = cv2.VideoCapture(source if source != 'usb' else 0)
        
        while True:
            success, frame = cap.read()
            if not success:
                break
            
            # Run detection
            results = vehicle_model(frame, imgsz=320, verbose=False)
            
            # Draw bounding boxes
            for result in results:
                for box in result.boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    conf = float(box.conf[0])
                    cls = int(box.cls[0])
                    
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, f"{model.names[cls]} {conf:.2f}", 
                               (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            
            # Encode frame
            ret, jpeg = cv2.imencode('.jpg', frame)
            if not ret:
                continue
            
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
        
        cap.release()
    
    return StreamingResponse(generate(), media_type='multipart/x-mixed-replace; boundary=frame')

@app.websocket("/ws/vision")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket for real-time detection streaming
    """
    await websocket.accept()
    try:
        while True:
            # Send latest detection
            await websocket.send_json(latest_detection)
            await asyncio.sleep(0.5)
    except:
        pass

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "ai_models_loaded": True,
        "timestamp": datetime.now().isoformat()
    }