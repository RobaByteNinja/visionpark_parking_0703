# Stage 3: OCR Engine & System Integration

## Goal
Implement Stage 3 (OCR Engine with Ethiopian validation) and integrate the full 3-stage AI pipeline (Vehicle -> Plate -> OCR) into a FastAPI service, connecting it to the Node.js Sync Layer.

## Research Summary
- **OCR Engine**: EasyOCR supports Amharic with the language code `'am'`. However, Ethiopian license plates often use a mix of Latin characters (AA, ET, etc.) and numbers.
- **Plate Formats**: Standard Ethiopian plates follow patterns like `AA-12345` (2 letters, 5 digits) or `3-12345 AA` (Region code, digits, letters).
- **Regex Validation**: Primary pattern for Latin-based extraction: `^[A-Z]{1,3}[-\s]?\d{4,6}$` or `^\d{1}[-\s]?\d{5}[-\s]?[A-Z]{2}$`.
- **Latency**: EasyOCR on CPU can be slow (~300-800ms). Optimization via `paragraph=False`, `detail=0`, and image resizing is required to stay under the 1s end-to-end target.

## Approach
1. **OCR Module**: Create `src/ai/ocr_engine.py` using EasyOCR with `['en', 'am']`. Implement a `recognize` method that takes plate crops, applies thresholding/denoising, and validates against Ethiopian regex.
2. **AI Pipeline Service**: Build `ai_service/app/main.py` using FastAPI.
    - Endpoint `/process`: Receives RTSP frame (or simulated image), runs Stage 1 (Vehicle), if Entry detected -> Stage 2 (Plate), then Stage 3 (OCR).
    - Integrates `NodeSyncClient` to push results to the Node.js backend.
3. **Integration Testing**: End-to-end test from image input to Node.js receipt.

## Subtasks
1. Implement `src/ai/ocr_engine.py` with EasyOCR and Ethiopian regex validation. (verify: test with sample plate images, check text accuracy)
2. Build FastAPI `ai_service/app/main.py` integrating all 3 stages and the sync client. (verify: service starts on port 8081, `/health` returns 200)
3. Implement a mock RTSP/Frame provider script to test the pipeline end-to-end. (verify: logs show Vehicle -> Plate -> OCR -> Sync flow)
4. Generate final integration report `reports/system_integration_report.md`. (verify: report exists with end-to-end latency metrics)

## Deliverables
| File Path | Description |
|-----------|-------------|
| `/app/visionpark_parking_0703/src/ai/ocr_engine.py` | OCR module with Ethiopian plate validation |
| `/app/visionpark_parking_0703/ai_service/app/main.py` | FastAPI AI Pipeline Service |
| `/app/visionpark_parking_0703/reports/system_integration_report.md` | Final performance and integration report |

## Evaluation Criteria
- End-to-end latency (AI Service) < 800ms (leaving 200ms for network/sync).
- OCR Accuracy > 85% on clear plate crops.
- Successful delivery of `parking_event` to Node.js service.
