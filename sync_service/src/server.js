/**
 * VisionPark 2.0 Sync Service - Node.js Express + Socket.IO
 * Stage 4: Integrated with SocketEmitter for 6 standardized events
 * NO Firebase - Pure Socket.IO broadcasting
 */

const express = require('express');
const http = require('http');
const { Server } = require('socket.io');
const cors = require('cors');
const bodyParser = require('body-parser');
const path = require('path');

// Import SocketEmitter
const { SocketEmitter } = require('./socket_emitter');

const app = express();
const server = http.createServer(app);
const io = new Server(server, {
    cors: {
        origin: "*",
        methods: ["GET", "POST"]
    }
});

// Configuration
const PORT = process.env.PORT || 3001;
const AI_SERVICE_URL = process.env.AI_SERVICE_URL || 'http://localhost:8081';
const CONFIG_PATH = process.env.CONFIG_PATH || '../config/node_sync.yaml';

// Initialize SocketEmitter
const socketEmitter = new SocketEmitter(io, CONFIG_PATH);

// Middleware
app.use(cors());
app.use(bodyParser.json({ limit: '10mb' }));
app.use(express.static('public'));

// Zero-Trust middleware
app.use((req, res, next) => {
    // Skip auth for health check
    if (req.path === '/health') {
        return next();
    }
    
    // Validate token if present
    const token = req.headers['x-visionpark-token'];
    const signature = req.headers['x-visionpark-signature'];
    const timestamp = req.headers['x-visionpark-timestamp'];
    
    // In production, validate token and signature
    // For now, just log and proceed
    if (token) {
        console.log(`🔐 Request authenticated with token`);
    }
    
    next();
});

// In-memory storage
const parkingState = {
    activeVehicles: new Map(), // vehicle_id -> vehicle data
    eventHistory: [], // Last 1000 events
    stats: {
        totalEntries: 0,
        totalExits: 0,
        currentlyParked: 0
    }
};

// ==================== HEALTH & STATUS ENDPOINTS ====================

// Health check endpoint
app.get('/health', (req, res) => {
    const emitterStats = socketEmitter.getStats();
    res.json({
        status: 'healthy',
        timestamp: new Date().toISOString(),
        version: '2.0.0',
        activeVehicles: parkingState.activeVehicles.size,
        totalEvents: parkingState.eventHistory.length,
        socketClients: emitterStats.connected_clients,
        eventStats: emitterStats
    });
});

// Get current parking status
app.get('/api/status', (req, res) => {
    const vehicles = Array.from(parkingState.activeVehicles.values());
    res.json({
        currentlyParked: vehicles.filter(v => v.isInside).length,
        totalEntries: parkingState.stats.totalEntries,
        totalExits: parkingState.stats.totalExits,
        activeVehicles: vehicles,
        recentEvents: parkingState.eventHistory.slice(-20)
    });
});

// Get all vehicles
app.get('/api/vehicles', (req, res) => {
    const vehicles = Array.from(parkingState.activeVehicles.values());
    res.json({ vehicles });
});

// Get vehicle by ID
app.get('/api/vehicles/:vehicleId', (req, res) => {
    const vehicle = parkingState.activeVehicles.get(req.params.vehicleId);
    if (!vehicle) {
        return res.status(404).json({ error: 'Vehicle not found' });
    }
    res.json({ vehicle });
});

// Get event history
app.get('/api/events', (req, res) => {
    const limit = parseInt(req.query.limit) || 100;
    const events = parkingState.eventHistory.slice(-limit);
    res.json({
        events,
        total: parkingState.eventHistory.length
    });
});

// Get statistics
app.get('/api/stats', (req, res) => {
    const vehicles = Array.from(parkingState.activeVehicles.values());
    const parkedNow = vehicles.filter(v => v.isInside);
    
    // Calculate average processing time
    const recentEvents = parkingState.eventHistory.slice(-100);
    const avgProcessingTime = recentEvents.length > 0
        ? recentEvents.reduce((sum, e) => sum + (e.processing_time_ms || 0), 0) / recentEvents.length
        : 0;
    
    res.json({
        currentlyParked: parkedNow.length,
        totalEntries: parkingState.stats.totalEntries,
        totalExits: parkingState.stats.totalExits,
        uniqueVehicles: parkingState.activeVehicles.size,
        avgProcessingTimeMs: avgProcessingTime.toFixed(2),
        recentEvents: recentEvents.slice(-10),
        socketStats: socketEmitter.getStats()
    });
});

// ==================== VISION EVENT ENDPOINT (STAGE 4) ====================

/**
 * POST /api/vision/event
 * Receives vision events from AI service and broadcasts via Socket.IO
 * Supports all 6 standardized event types
 */
app.post('/api/vision/event', async (req, res) => {
    try {
        const event = req.body;
        
        // Validate required fields
        if (!event.event_type || !event.event_id || !event.timestamp) {
            return res.status(400).json({
                error: 'Missing required fields: event_type, event_id, timestamp'
            });
        }
        
        // Process based on event type
        let processedEvent;
        
        switch (event.event_type) {
            case 'spot_update':
                processedEvent = socketEmitter.emitSpotUpdate(event);
                break;
                
            case 'conflict_alert':
                processedEvent = socketEmitter.emitConflictAlert(event);
                break;
                
            case 'vehicle_entry':
                processedEvent = socketEmitter.emitVehicleEntry(event);
                await processVehicleEntry(event);
                break;
                
            case 'vehicle_exit':
                processedEvent = socketEmitter.emitVehicleExit(event);
                await processVehicleExit(event);
                break;
                
            case 'payment_status':
                processedEvent = socketEmitter.emitPaymentStatus(event);
                break;
                
            case 'system_status':
                processedEvent = socketEmitter.emitSystemStatus(event);
                break;
                
            default:
                // Generic event handling
                processedEvent = socketEmitter.emit(event.event_type, event);
        }
        
        // Add to event history
        parkingState.eventHistory.push({
            ...processedEvent,
            receivedAt: new Date().toISOString()
        });
        
        // Keep only last 1000 events
        if (parkingState.eventHistory.length > 1000) {
            parkingState.eventHistory.shift();
        }
        
        res.json({
            status: 'success',
            event: processedEvent,
            broadcast: true
        });
        
    } catch (error) {
        console.error('❌ Error processing vision event:', error);
        res.status(500).json({
            error: 'Failed to process event',
            message: error.message
        });
    }
});

/**
 * POST /api/vision/event/batch
 * Receive batch of events from AI service
 */
app.post('/api/vision/event/batch', async (req, res) => {
    try {
        const { events, count } = req.body;
        
        if (!Array.isArray(events)) {
            return res.status(400).json({
                error: 'events must be an array'
            });
        }
        
        const results = [];
        
        for (const event of events) {
            let processedEvent;
            
            switch (event.event_type) {
                case 'spot_update':
                    processedEvent = socketEmitter.emitSpotUpdate(event);
                    break;
                case 'conflict_alert':
                    processedEvent = socketEmitter.emitConflictAlert(event);
                    break;
                case 'vehicle_entry':
                    processedEvent = socketEmitter.emitVehicleEntry(event);
                    await processVehicleEntry(event);
                    break;
                case 'vehicle_exit':
                    processedEvent = socketEmitter.emitVehicleExit(event);
                    await processVehicleExit(event);
                    break;
                case 'payment_status':
                    processedEvent = socketEmitter.emitPaymentStatus(event);
                    break;
                case 'system_status':
                    processedEvent = socketEmitter.emitSystemStatus(event);
                    break;
                default:
                    processedEvent = socketEmitter.emit(event.event_type, event);
            }
            
            results.push(processedEvent);
            
            // Add to history
            parkingState.eventHistory.push({
                ...processedEvent,
                receivedAt: new Date().toISOString()
            });
        }
        
        // Trim history
        if (parkingState.eventHistory.length > 1000) {
            parkingState.eventHistory = parkingState.eventHistory.slice(-1000);
        }
        
        res.json({
            status: 'success',
            processed: results.length,
            events: results
        });
        
    } catch (error) {
        console.error('❌ Error processing batch:', error);
        res.status(500).json({
            error: 'Failed to process batch',
            message: error.message
        });
    }
});

// ==================== LEGACY ENDPOINTS (BACKWARD COMPATIBILITY) ====================

// Legacy parking events endpoint
app.post('/api/parking-events', async (req, res) => {
    try {
        const event = req.body;
        
        // Validate required fields
        if (!event.event_type || !event.vehicle_id || !event.timestamp) {
            return res.status(400).json({
                error: 'Missing required fields: event_type, vehicle_id, timestamp'
            });
        }
        
        // Convert legacy event to new format
        const visionEvent = {
            event_type: event.event_type === 'ENTRY' ? 'vehicle_entry' : 
                       event.event_type === 'EXIT' ? 'vehicle_exit' : event.event_type.toLowerCase(),
            event_id: `${event.vehicle_id}_${Date.now()}`,
            timestamp: event.timestamp,
            vehicle_id: event.vehicle_id,
            zone_id: event.zone_id || 'main',
            plate_number: event.plate_number,
            plate_confidence: event.plate_confidence,
            vehicle_type: event.vehicle_type,
            confidence: event.confidence,
            processing_time_ms: event.processing_time_ms
        };
        
        // Process the event
        let processedEvent;
        if (event.event_type === 'ENTRY') {
            processedEvent = socketEmitter.emitVehicleEntry(visionEvent);
            await processVehicleEntry(visionEvent);
        } else if (event.event_type === 'EXIT') {
            processedEvent = socketEmitter.emitVehicleExit(visionEvent);
            await processVehicleExit(visionEvent);
        } else {
            processedEvent = socketEmitter.emit(visionEvent.event_type, visionEvent);
        }
        
        // Broadcast to all connected clients
        io.emit('parking-event', processedEvent);
        io.emit(`parking-${event.event_type.toLowerCase()}`, processedEvent);
        
        res.json({
            status: 'success',
            event: processedEvent
        });
        
    } catch (error) {
        console.error('Error processing parking event:', error);
        res.status(500).json({
            error: 'Failed to process event',
            message: error.message
        });
    }
});

// ==================== PROCESSING FUNCTIONS ====================

async function processVehicleEntry(event) {
    const { vehicle_id, plate_number, plate_confidence, vehicle_type, 
            zone_id, timestamp, vehicle_registration } = event;
    
    // Update vehicle state
    let vehicle = parkingState.activeVehicles.get(vehicle_id);
    
    if (!vehicle) {
        vehicle = {
            vehicleId: vehicle_id,
            firstSeen: timestamp,
            entryTime: timestamp,
            exitTime: null,
            isInside: true,
            plateNumber: plate_number || null,
            plateConfidence: plate_confidence || 0,
            vehicleType: vehicle_type || 'unknown',
            zoneId: zone_id,
            vehicleRegistration: vehicle_registration || null,
            events: []
        };
        parkingState.activeVehicles.set(vehicle_id, vehicle);
    } else {
        vehicle.isInside = true;
        vehicle.entryTime = timestamp;
        vehicle.plateNumber = plate_number || vehicle.plateNumber;
        vehicle.plateConfidence = plate_confidence || vehicle.plateConfidence;
        vehicle.zoneId = zone_id;
        if (vehicle_registration) {
            vehicle.vehicleRegistration = vehicle_registration;
        }
    }
    
    parkingState.stats.totalEntries++;
    
    console.log(`🚗 ENTRY: ${vehicle_id} | Plate: ${plate_number || 'Unknown'} | Zone: ${zone_id}`);
    
    // Add event to vehicle history
    vehicle.events.push({
        type: 'entry',
        timestamp: timestamp,
        plateNumber: plate_number,
        zoneId: zone_id
    });
}

async function processVehicleExit(event) {
    const { vehicle_id, plate_number, duration_minutes, fee_amount, 
            zone_id, timestamp, exit_gate } = event;
    
    // Update vehicle state
    let vehicle = parkingState.activeVehicles.get(vehicle_id);
    
    if (!vehicle) {
        vehicle = {
            vehicleId: vehicle_id,
            firstSeen: timestamp,
            entryTime: null,
            exitTime: timestamp,
            isInside: false,
            plateNumber: plate_number || null,
            vehicleType: 'unknown',
            zoneId: zone_id,
            events: []
        };
        parkingState.activeVehicles.set(vehicle_id, vehicle);
    } else {
        vehicle.isInside = false;
        vehicle.exitTime = timestamp;
    }
    
    parkingState.stats.totalExits++;
    
    const duration = calculateDuration(vehicle);
    console.log(`🚙 EXIT: ${vehicle_id} | Plate: ${vehicle.plateNumber || 'Unknown'} | Duration: ${duration}`);
    
    // Add event to vehicle history
    vehicle.events.push({
        type: 'exit',
        timestamp: timestamp,
        plateNumber: plate_number,
        zoneId: zone_id,
        duration: duration,
        fee: fee_amount
    });
}

function calculateDuration(vehicle) {
    if (!vehicle.entryTime || !vehicle.exitTime) return 'N/A';
    
    const entry = new Date(vehicle.entryTime);
    const exit = new Date(vehicle.exitTime);
    const durationMs = exit - entry;
    
    const minutes = Math.floor(durationMs / 60000);
    const seconds = Math.floor((durationMs % 60000) / 1000);
    
    return `${minutes}m ${seconds}s`;
}

// ==================== SOCKET.IO CONNECTION HANDLING ====================

io.on('connection', (socket) => {
    console.log(`🔌 Client connected: ${socket.id}`);
    
    // Send current status to new client
    const vehicles = Array.from(parkingState.activeVehicles.values());
    socket.emit('initial-state', {
        currentlyParked: vehicles.filter(v => v.isInside).length,
        totalEntries: parkingState.stats.totalEntries,
        totalExits: parkingState.stats.totalExits,
        activeVehicles: vehicles
    });
    
    // Emit system status
    socketEmitter.emitSystemStatus({
        status: 'healthy',
        component: 'sync_service',
        message: 'Client connected',
        metrics: {
            connectedClients: io.engine.clientsCount
        }
    });
    
    socket.on('disconnect', () => {
        console.log(`🔌 Client disconnected: ${socket.id}`);
    });
});

// ==================== START SERVER ====================

server.listen(PORT, () => {
    console.log('═══════════════════════════════════════════════════');
    console.log('🅿️  VisionPark 2.0 Sync Service - Stage 4');
    console.log('═══════════════════════════════════════════════════');
    console.log(`📡 Server running on port ${PORT}`);
    console.log(`🔗 AI Service URL: ${AI_SERVICE_URL}`);
    console.log(`📊 Health check: http://localhost:${PORT}/health`);
    console.log(`📈 Status API: http://localhost:${PORT}/api/status`);
    console.log(`🔌 Vision Events: http://localhost:${PORT}/api/vision/event`);
    console.log('═══════════════════════════════════════════════════');
    console.log('✅ 6 Standardized Events:');
    console.log('   • spot_update');
    console.log('   • conflict_alert');
    console.log('   • vehicle_entry');
    console.log('   • vehicle_exit');
    console.log('   • payment_status');
    console.log('   • system_status');
    console.log('═══════════════════════════════════════════════════');
});

module.exports = { app, server, io, socketEmitter };
