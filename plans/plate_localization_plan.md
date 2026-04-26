# VisionPark Stage 2: Plate Localization Plan

## Goal
Fine-tune YOLOv8n to localize Ethiopian license plates from vehicle crops with high precision (mAP@0.5 ≥ 0.85) and CPU-optimized performance (<200ms).

## Research Summary
- **Plate Formats**: Ethiopian plates vary significantly (Standard: AA-12345, Diplomatic: 04-USA-123, Regional: 2-AA-5678). A single-class YOLOv8n model is robust for these variations if trained with diverse augmentations.
- **Dataset**: Utilizing the provided 'Ethiopian plate nuber.v1i.yolov8' dataset.
- **Inference**: `imgsz=256` is ideal for event-triggered CPU inference.

## Approach
1.  **Data Preparation**:
    - Locate and extract the dataset zip.
    - Verify class mapping (0=license_plate).
    - Apply augmentations: rotation, jitter, blur, perspective warp.
2.  **Training**:
    - Fine-tune `yolov8n.pt` for 100 epochs.
    - Use `imgsz=256`, batch=32, early stopping.
3.  **Optimization & Export**:
    - Export to ONNX and TorchScript.
    - Benchmark latency on CPU.
4.  **Inference Wrapper**:
    - Implement `plate_locator.py` with adaptive histogram equalization.
    - Function: `localize_plate(vehicle_crop)`.
5.  **Integration Logic**:
    - Trigger only on Stage 1 ENTRY events.
    - Pass result to Stage 3 (EasyOCR).

## Subtasks
1. Extract and verify dataset from zip file -> `data/plate_dataset/`
2. Configure `data.yaml` for single-class plate detection -> file
3. Train YOLOv8n for 100 epochs with imgsz=256 -> `runs/detect/plate_train/weights/best.pt`
4. Export model to ONNX -> `/models/plate_locator/best.onnx`
5. Create `src/ai/plate_locator.py` with preprocessing (CLAHE) and localization logic -> file
6. Implement validation script with visualization (crop -> detect -> final) -> `test_suite/test_plate_locator.py`
7. Generate performance report in `reports/plate_localization_metrics.md` -> file

## Deliverables
| File Path | Description |
|-----------|-------------|
| `/models/plate_locator/best.onnx` | Fine-tuned plate localization model |
| `/src/ai/plate_locator.py` | Inference wrapper with CLAHE preprocessing |
| `/reports/plate_localization_metrics.md` | Accuracy and latency report |

## Evaluation Criteria
- mAP@0.5 ≥ 0.85
- Inference latency < 200ms on CPU
- Successful localization of diverse plate formats (Standard, Diplomatic)
