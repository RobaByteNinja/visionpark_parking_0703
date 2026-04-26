# VisionPark 2.0 Optimization & Zero-Trust Plan

## Goal
Optimize the full VisionPark 2.0 AI pipeline for <1s end-to-end latency while ensuring Zero-Trust compliance and Vehicle Registration Blueprint integration.

## Research Summary
- **Diplomatic Codes**: Ethiopia uses codes 01-132. While a full list is hard to find, the system will use a lookup table for known codes (01=Italy, 04=USA, etc.) and a generic "Diplomatic Mission" for others.
- **Region Codes**: AA (Addis Ababa), OR (Oromia), AM (Amhara), TG (Tigray), SO (Somali), AF (Afar), BG (Benishangul-Gumuz), GA (Gambela), HR (Harari), SD (Sidama), SW (South West), SN (SNNP), ET (National).
- **Latency**: Current latency is ~456ms. Optimization will focus on frame skipping, model quantization (INT8), and async I/O.
- **Zero-Trust**: Backend re-validation of plates, Chapa-only payments, and AI-sourced billing timestamps.

## Approach
1. **Profiling & Monitoring**:
   - Implement `@timing_logger` decorator for each stage.
   - Add profiling middleware to FastAPI.
2. **AI Pipeline Optimization**:
   - **Frame Skipping**: Process every 3rd frame by default, dynamic based on activity.
   - **Model Quantization**: Export YOLOv8 models to INT8 ONNX.
   - **Event Filtering**: Trigger Stage 2+3 only on entry/exit events or active reservations.
3. **Zero-Trust & Blueprint Integration**:
   - Pre-compile regex for standard, temporary, and diplomatic plates.
   - Implement in-memory caches for diplomatic codes and region mappings.
   - Enforce Chapa 4-channel strategy (telebirr, cbe, coop, boa).
4. **Async & Threading**:
   - Use `asyncio.gather` for parallel Socket.IO emits.
   - Run CV loop in a background thread.
5. **Configuration (`/config/performance.yaml`)**:
   - Tunable parameters for frame skipping, imgsz, and cache TTL.

## Subtasks
1. Create `/config/performance.yaml` with all tunable parameters and regex patterns. (verify: file exists)
2. Implement `@timing_logger` and profiling middleware in `ai_service/app/main.py`. (verify: logs show timing for each stage)
3. Optimize `VehicleDetector` and `PlateLocator` with frame skipping and INT8 quantization. (verify: latency decreases, accuracy remains >90%)
4. Implement Zero-Trust guards: backend plate re-validation, Chapa provider whitelist, and AI-driven billing. (verify: malformed requests rejected, billing uses AI timestamps)
5. Update `NodeSyncClient` with `asyncio.gather` and non-blocking POST. (verify: sync latency < 10ms)
6. Generate `/reports/latency_analysis.md` and `/docs/optimization_tradeoffs.md`. (verify: reports exist with p50/p95/p99 metrics)

## Deliverables
| File Path | Description |
|-----------|-------------|
| `/app/visionpark_parking_0703/config/performance.yaml` | Performance & Zero-Trust configuration |
| `/app/visionpark_parking_0703/ai_service/app/main.py` | Optimized FastAPI service |
| `/app/visionpark_parking_0703/reports/latency_analysis.md` | Latency & Compliance report |
| `/app/visionpark_parking_0703/docs/optimization_tradeoffs.md` | Optimization documentation |

## Evaluation Criteria
- End-to-end latency p95 < 900ms.
- Accuracy > 90% for vehicle detection and plate OCR.
- Zero-Trust: All plates re-validated; Chapa-only payments enforced.
- Blueprint: All registration fields correctly mapped and cached.
