# VisionPark Vehicle Detection Fine-tuning Plan

## Goal
Fine-tune YOLOv8n to detect Ethiopian vehicles including Tuk-tuks (Bajaj) with high accuracy (≥85% mAP) and CPU-optimized performance (≥10 FPS), integrating with a Node.js sync layer.

## Research Summary
- **Tuk-tuks (Bajaj)**: Common in Ethiopia but not in COCO. Option B (custom class) is preferred for better precision if data exists, otherwise Option A (motorcycle mapping) with metadata.
- **Dataset**: Roboflow 'ethiopian-plate-nuber' primarily contains plates; vehicle detection will require augmentation with COCO and custom Ethiopian street imagery.
- **Hardware**: CPU-only target requires `imgsz=320` and potentially ONNX/OpenVINO export.

## Approach
1.  **Data Preparation**:
    - Download Roboflow dataset.
    - Supplement with COCO (car, bus, truck, motorcycle).
    - Add custom "Tuk-tuk" images (Bajaj) labeled as class 4.
    - Implement Ethiopian-specific augmentations (dust, low-light).
2.  **Training**:
    - Fine-tune `yolov8n.pt` with custom `data.yaml`.
    - 50 epochs, SGD, imgsz=320.
3.  **Optimization & Export**:
    - Export to ONNX and TorchScript.
    - Benchmark FPS on CPU.
4.  **Inference Wrapper**:
    - Implement `vehicle_detector.py` with Shapely polygon logic.
    - Add size estimation based on class and bbox aspect ratio.
5.  **Integration**:
    - Async HTTP POST to Node.js backend with retry logic.

## Subtasks
1. Setup training environment and download datasets (Roboflow + COCO subset) -> `data/`
2. Prepare custom Tuk-tuk images and merge into YOLO format -> `data/processed/`
3. Train YOLOv8n model with specified hyperparameters -> `runs/detect/train/weights/best.pt`
4. Export model to ONNX and TorchScript -> `/models/vehicle_detector/best.onnx`
5. Create `src/ai/vehicle_detector.py` with Shapely zone logic and size estimation -> file
6. Implement async HTTP client for Node.js sync (POST http://localhost:3001/api/vision/event) -> file
7. Generate validation report `reports/vehicle_detection_metrics.md` -> file

## Deliverables
| File Path | Description |
|-----------|-------------|
| `/models/vehicle_detector/best.onnx` | Fine-tuned CPU-optimized model |
| `/reports/vehicle_detection_metrics.md` | Accuracy and performance report |
| `/src/ai/vehicle_detector.py` | Inference wrapper with zone logic |

## Evaluation Criteria
- mAP@0.5 ≥ 85%
- CPU Inference ≥ 10 FPS
- Successful Tuk-tuk vs Motorcycle differentiation
- Successful event push to Node.js backend
