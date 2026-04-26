# Stage 4: FastAPI → Node.js Sync Layer (Zero-Trust)

## Goal
Implement a robust, Zero-Trust synchronization layer between FastAPI (AI logic) and Node.js Express (Socket.IO broadcasting) using the exact Vehicle Registration Blueprint.

## Research Summary
- **Diplomatic Codes**: Ethiopia uses codes 01-132 for diplomatic missions (e.g., 01=Italy, 04=USA).
- **Region Codes**: Standard codes include AA (Addis Ababa), OR (Oromia), AM (Amhara), TG (Tigray), SO (Somali), AF (Afar), BG (Benishangul-Gumuz), GA (Gambela), HR (Harari), SD (Sidama), SW (South West), SN (SNNP), ET (National).
- **Plate Validation**: 
  - Standard: 7 chars (e.g., 3AA1234)
  - Temporary/Police: 6 chars
  - Diplomatic: 2-3 digit country code + 4 digits.
- **Sync Pattern**: FastAPI (httpx) -> Node.js (Express) -> Socket.IO (Broadcast).

## Approach
1. **FastAPI Sync Client (`/src/sync/node_client.py`)**:
   - `NodeSyncClient` class with `httpx.AsyncClient`.
   - Exponential backoff retry (1s, 2s, 4s).
   - Circuit breaker (30s timeout).
   - SQLite-backed local queue for offline persistence.
   - Blueprint-compliant payload construction.
2. **Node.js Socket Emitter (`/sync_service/src/socket_emitter.js`)**:
   - `emitVisionEvent` function to broadcast standardized events (`spot_update`, `conflict_alert`, etc.).
   - Role-based filtering for socket emits.
3. **Configuration (`/config/node_sync.yaml`)**:
   - Endpoint URLs, retry settings, and Chapa provider whitelist.
4. **Validation Logic**:
   - Shared regex patterns for plate normalization and validation.
   - Diplomatic country code lookup table.

## Subtasks
1. Create `/config/node_sync.yaml` with endpoints, timeouts, and allowed Chapa providers. (verify: file exists and matches spec)
2. Implement `/src/sync/node_client.py` with retry, circuit breaker, and SQLite queue. (verify: test script sends event, fails gracefully when Node is down, and replays)
3. Implement `/sync_service/src/socket_emitter.js` in the Node.js service. (verify: mock event triggers correct Socket.IO emit)
4. Update FastAPI `/pipeline` endpoint to use the new `NodeSyncClient` with the full blueprint payload. (verify: end-to-end flow from AI detection to Node.js logs)
5. Create `/test_suite/test_sync_layer.py` with mocks for end-to-end verification. (verify: all 6 standardized events are emitted correctly)

## Deliverables
| File Path | Description |
|-----------|-------------|
| `/app/visionpark_parking_0703/src/sync/node_client.py` | FastAPI Sync Client with persistence |
| `/app/visionpark_parking_0703/sync_service/src/socket_emitter.js` | Node.js Socket.IO emitter |
| `/app/visionpark_parking_0703/config/node_sync.yaml` | Sync layer configuration |
| `/app/visionpark_parking_0703/test_suite/test_sync_layer.py` | Integration tests for sync layer |

## Evaluation Criteria
- End-to-end latency < 1s.
- Zero-Trust: Backend re-validates plates; Chapa-only payments.
- Persistence: Events queued in SQLite when Node.js is offline.
- Blueprint Compliance: All required fields (region, category, license_type) present in payload.
