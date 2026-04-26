/**
 * VisionPark 2.0 - Socket.IO Emitter Module
 * Handles 6 standardized events with role-based filtering
 * NO Firebase - Pure Socket.IO broadcasting
 */

const { Server } = require('socket.io');
const yaml = require('js-yaml');
const fs = require('fs');
const path = require('path');

class SocketEmitter {
    constructor(io, configPath = './config/node_sync.yaml') {
        this.io = io;
        this.config = this.loadConfig(configPath);
        this.eventConfig = this.config.event_types || {};
        this.rbacConfig = this.config.zero_trust?.rbac || { enabled: false, roles: [] };
        
        // Track connected clients by role
        this.clients = new Map(); // socketId -> { socket, role, permissions, joinedRooms }
        
        // Event statistics
        this.stats = {
            spot_update: { emitted: 0, received: 0 },
            conflict_alert: { emitted: 0, received: 0 },
            vehicle_entry: { emitted: 0, received: 0 },
            vehicle_exit: { emitted: 0, received: 0 },
            payment_status: { emitted: 0, received: 0 },
            system_status: { emitted: 0, received: 0 },
            total: { emitted: 0, received: 0 }
        };
        
        this.setupConnectionHandlers();
    }
    
    loadConfig(configPath) {
        try {
            const fullPath = path.resolve(configPath);
            if (fs.existsSync(fullPath)) {
                const content = fs.readFileSync(fullPath, 'utf8');
                return yaml.load(content);
            }
        } catch (error) {
            console.warn('⚠️  Could not load config, using defaults:', error.message);
        }
        
        // Default configuration
        return {
            event_types: {
                spot_update: { emit_channels: ['parking:spots'] },
                conflict_alert: { emit_channels: ['alerts:conflicts'] },
                vehicle_entry: { emit_channels: ['vehicles:entry'] },
                vehicle_exit: { emit_channels: ['vehicles:exit'] },
                payment_status: { emit_channels: ['payments:status'] },
                system_status: { emit_channels: ['system:status'] }
            },
            zero_trust: {
                rbac: {
                    enabled: true,
                    roles: [
                        { name: 'ai_service', permissions: ['emit:*', 'read:*'] },
                        { name: 'admin', permissions: ['*'] },
                        { name: 'operator', permissions: ['read:*', 'emit:manual_override'] },
                        { name: 'viewer', permissions: ['read:*'] }
                    ]
                }
            }
        };
    }
    
    setupConnectionHandlers() {
        this.io.on('connection', (socket) => {
            console.log(`🔌 Client connected: ${socket.id}`);
            
            // Authenticate client
            this.authenticateClient(socket);
            
            // Handle role subscription
            socket.on('subscribe', (data) => {
                this.handleSubscribe(socket, data);
            });
            
            // Handle room unsubscription
            socket.on('unsubscribe', (data) => {
                this.handleUnsubscribe(socket, data);
            });
            
            // Handle disconnection
            socket.on('disconnect', () => {
                console.log(`🔌 Client disconnected: ${socket.id}`);
                this.clients.delete(socket.id);
            });
        });
    }
    
    authenticateClient(socket) {
        // Extract role from handshake auth or query
        const role = socket.handshake.auth?.role || 
                     socket.handshake.query?.role || 
                     'viewer';
        
        const token = socket.handshake.auth?.token || 
                      socket.handshake.query?.token;
        
        // Get permissions for role
        const permissions = this.getRolePermissions(role);
        
        // Store client info
        this.clients.set(socket.id, {
            socket,
            role,
            permissions,
            joinedRooms: new Set(),
            connectedAt: new Date().toISOString()
        });
        
        // Send initial state
        socket.emit('authenticated', {
            role,
            permissions,
            message: 'Connected to VisionPark Sync Service'
        });
        
        console.log(`✅ Client ${socket.id} authenticated as ${role}`);
    }
    
    getRolePermissions(role) {
        if (!this.rbacConfig.enabled) {
            return ['*']; // All permissions if RBAC disabled
        }
        
        const roleConfig = this.rbacConfig.roles.find(r => r.name === role);
        return roleConfig?.permissions || ['read:status'];
    }
    
    checkPermission(clientInfo, permission) {
        if (!this.rbacConfig.enabled) return true;
        
        const permissions = clientInfo.permissions;
        
        // Check for wildcard
        if (permissions.includes('*')) return true;
        if (permissions.includes(permission)) return true;
        
        // Check for wildcard prefix
        for (const p of permissions) {
            if (p.endsWith('*') && permission.startsWith(p.slice(0, -1))) {
                return true;
            }
        }
        
        return false;
    }
    
    handleSubscribe(socket, data) {
        const clientInfo = this.clients.get(socket.id);
        if (!clientInfo) return;
        
        const { channels } = data;
        
        if (!Array.isArray(channels)) {
            socket.emit('error', { message: 'channels must be an array' });
            return;
        }
        
        for (const channel of channels) {
            // Check permission for channel
            const requiredPerm = `read:${channel.split(':')[0]}`;
            
            if (this.checkPermission(clientInfo, requiredPerm) || 
                this.checkPermission(clientInfo, 'read:*')) {
                socket.join(channel);
                clientInfo.joinedRooms.add(channel);
                console.log(`📡 ${socket.id} subscribed to ${channel}`);
            } else {
                socket.emit('error', { 
                    message: `Permission denied for channel: ${channel}` 
                });
            }
        }
        
        socket.emit('subscribed', { channels: Array.from(clientInfo.joinedRooms) });
    }
    
    handleUnsubscribe(socket, data) {
        const clientInfo = this.clients.get(socket.id);
        if (!clientInfo) return;
        
        const { channels } = data;
        
        for (const channel of channels) {
            socket.leave(channel);
            clientInfo.joinedRooms.delete(channel);
            console.log(`📡 ${socket.id} unsubscribed from ${channel}`);
        }
        
        socket.emit('unsubscribed', { channels: Array.from(clientInfo.joinedRooms) });
    }
    
    // ==================== 6 STANDARDIZED EVENT EMITTERS ====================
    
    /**
     * 1. Spot Update - Parking spot status changes
     */
    emitSpotUpdate(data) {
        const eventName = 'spot_update';
        const config = this.eventConfig[eventName];
        
        const payload = {
            event_type: eventName,
            event_id: data.event_id || `spot_${data.spot_id}_${Date.now()}`,
            timestamp: data.timestamp || new Date().toISOString(),
            spot_id: data.spot_id,
            status: data.status, // occupied, vacant, reserved
            zone_id: data.zone_id,
            vehicle_id: data.vehicle_id,
            plate_number: data.plate_number,
            confidence: data.confidence,
            // Vehicle Registration Blueprint
            vehicle_registration: data.vehicle_registration
        };
        
        // Emit to specific channels
        const channels = [
            'parking:spots',
            `parking:zone:${data.zone_id}`,
            `parking:spot:${data.spot_id}`
        ];
        
        this.broadcast(eventName, payload, channels);
        this.stats.spot_update.emitted++;
        this.stats.total.emitted++;
        
        console.log(`🅿️  Spot Update: ${data.spot_id} → ${data.status}`);
        return payload;
    }
    
    /**
     * 2. Conflict Alert - Double parking or invalid parking
     */
    emitConflictAlert(data) {
        const eventName = 'conflict_alert';
        const config = this.eventConfig[eventName];
        
        const payload = {
            event_type: eventName,
            event_id: data.event_id || data.alert_id,
            timestamp: data.timestamp || new Date().toISOString(),
            alert_id: data.alert_id,
            conflict_type: data.conflict_type, // double_parking, invalid_zone, overtime
            spot_id: data.spot_id,
            severity: data.severity || 'medium', // low, medium, high, critical
            description: data.description,
            vehicle_id: data.vehicle_id,
            plate_number: data.plate_number,
            // Vehicle Registration Blueprint
            vehicle_registration: data.vehicle_registration
        };
        
        // Emit to alert channels
        const channels = [
            'alerts:conflicts',
            'alerts:all',
            `alerts:severity:${data.severity || 'medium'}`,
            `parking:spot:${data.spot_id}`
        ];
        
        this.broadcast(eventName, payload, channels);
        this.stats.conflict_alert.emitted++;
        this.stats.total.emitted++;
        
        console.log(`🚨 Conflict Alert: ${data.conflict_type} at ${data.spot_id}`);
        return payload;
    }
    
    /**
     * 3. Vehicle Entry - Vehicle enters parking
     */
    emitVehicleEntry(data) {
        const eventName = 'vehicle_entry';
        const config = this.eventConfig[eventName];
        
        const payload = {
            event_type: eventName,
            event_id: data.event_id || `entry_${data.vehicle_id}_${Date.now()}`,
            timestamp: data.timestamp || new Date().toISOString(),
            vehicle_id: data.vehicle_id,
            zone_id: data.zone_id,
            plate_number: data.plate_number,
            plate_confidence: data.plate_confidence,
            vehicle_type: data.vehicle_type,
            entry_gate: data.entry_gate,
            entry_time: data.entry_time || new Date().toISOString(),
            // Vehicle Registration Blueprint
            vehicle_registration: data.vehicle_registration || {
                license_plate: data.plate_number,
                license_type: this.detectLicenseType(data.plate_number),
                vehicle_category: data.vehicle_type,
                region_code: this.extractRegionCode(data.plate_number),
                region_name: this.getRegionName(data.plate_number),
                entry_timestamp: data.entry_time || new Date().toISOString()
            }
        };
        
        // Emit to vehicle channels
        const channels = [
            'vehicles:entry',
            'parking:activity',
            `parking:zone:${data.zone_id}`,
            `vehicles:${data.vehicle_id}`
        ];
        
        this.broadcast(eventName, payload, channels);
        this.stats.vehicle_entry.emitted++;
        this.stats.total.emitted++;
        
        console.log(`🚗 Vehicle Entry: ${data.plate_number || data.vehicle_id} → ${data.zone_id}`);
        return payload;
    }
    
    /**
     * 4. Vehicle Exit - Vehicle exits parking
     */
    emitVehicleExit(data) {
        const eventName = 'vehicle_exit';
        const config = this.eventConfig[eventName];
        
        const payload = {
            event_type: eventName,
            event_id: data.event_id || `exit_${data.vehicle_id}_${Date.now()}`,
            timestamp: data.timestamp || new Date().toISOString(),
            vehicle_id: data.vehicle_id,
            zone_id: data.zone_id,
            plate_number: data.plate_number,
            duration_minutes: data.duration_minutes,
            exit_gate: data.exit_gate,
            exit_time: data.exit_time || new Date().toISOString(),
            fee_amount: data.fee_amount,
            currency: data.currency || 'ETB',
            // Vehicle Registration Blueprint
            vehicle_registration: data.vehicle_registration
        };
        
        // Emit to vehicle channels
        const channels = [
            'vehicles:exit',
            'parking:activity',
            `parking:zone:${data.zone_id}`,
            `vehicles:${data.vehicle_id}`
        ];
        
        this.broadcast(eventName, payload, channels);
        this.stats.vehicle_exit.emitted++;
        this.stats.total.emitted++;
        
        console.log(`🚙 Vehicle Exit: ${data.plate_number || data.vehicle_id} (${data.duration_minutes}min)`);
        return payload;
    }
    
    /**
     * 5. Payment Status - Payment transaction update
     */
    emitPaymentStatus(data) {
        const eventName = 'payment_status';
        const config = this.eventConfig[eventName];
        
        const payload = {
            event_type: eventName,
            event_id: data.event_id || `payment_${data.transaction_id}`,
            timestamp: data.timestamp || new Date().toISOString(),
            transaction_id: data.transaction_id,
            status: data.status, // pending, success, failed, refunded
            amount: data.amount,
            currency: data.currency || 'ETB',
            vehicle_id: data.vehicle_id,
            plate_number: data.plate_number,
            payment_method: data.payment_method, // chapa, cash, card
            provider: data.provider, // chapa, telebirr, cbe_birr
            reference: data.reference
        };
        
        // Emit to payment channels
        const channels = [
            'payments:status',
            'payments:all',
            `payments:method:${data.payment_method || 'unknown'}`,
            `vehicles:${data.vehicle_id}`
        ];
        
        this.broadcast(eventName, payload, channels);
        this.stats.payment_status.emitted++;
        this.stats.total.emitted++;
        
        console.log(`💳 Payment Status: ${data.transaction_id} → ${data.status}`);
        return payload;
    }
    
    /**
     * 6. System Status - System health and diagnostics
     */
    emitSystemStatus(data) {
        const eventName = 'system_status';
        const config = this.eventConfig[eventName];
        
        const payload = {
            event_type: eventName,
            event_id: data.event_id || `status_${data.component || 'system'}_${Date.now()}`,
            timestamp: data.timestamp || new Date().toISOString(),
            status: data.status, // healthy, degraded, critical
            component: data.component, // ai_service, sync_service, database
            message: data.message,
            metrics: data.metrics,
            error_count: data.error_count || 0
        };
        
        // Emit to system channels
        const channels = [
            'system:status',
            'system:all'
        ];
        
        if (data.component) {
            channels.push(`system:${data.component}`);
        }
        
        this.broadcast(eventName, payload, channels);
        this.stats.system_status.emitted++;
        this.stats.total.emitted++;
        
        console.log(`🔧 System Status: ${data.component || 'system'} → ${data.status}`);
        return payload;
    }
    
    // ==================== HELPER METHODS ====================
    
    broadcast(eventName, payload, channels) {
        // Emit to specific rooms/channels
        for (const channel of channels) {
            this.io.to(channel).emit(eventName, payload);
        }
        
        // Also emit to general parking channel
        this.io.emit(eventName, payload);
        
        // Update received stats for connected clients
        const room = this.io.sockets.adapter.rooms.get(eventName);
        if (room) {
            this.stats[eventName].received += room.size;
        }
    }
    
    detectLicenseType(plateNumber) {
        if (!plateNumber) return 'UNKNOWN';
        
        const plate = plateNumber.toUpperCase().replace(/\s/g, '');
        
        // Ethiopian license plate patterns
        if (/^[A-Z]{2}-\d{5}$/.test(plate)) return 'PRIVATE';
        if (/^\d-[A-Z]{2}-\d{4}$/.test(plate)) return 'COMMERCIAL';
        if (/^\d{2}-\d{4}$/.test(plate)) return 'GOVERNMENT';
        if (/^CD-\d{3}$/.test(plate)) return 'DIPLOMATIC';
        if (/^UN-\d{4}$/.test(plate)) return 'UN';
        if (/^M[A-Z]-\d{4}$/.test(plate)) return 'MOTORCYCLE';
        
        return 'UNKNOWN';
    }
    
    extractRegionCode(plateNumber) {
        if (!plateNumber) return null;
        
        const plate = plateNumber.toUpperCase().replace(/\s/g, '');
        
        // Match patterns like AA-12345 or 3-AA-1234
        const match = plate.match(/^([A-Z]{2})-/) || plate.match(/^\d-([A-Z]{2})-/);
        if (match) {
            return match[1];
        }
        
        return null;
    }
    
    getRegionName(plateNumber) {
        const regionCode = this.extractRegionCode(plateNumber);
        
        const regions = {
            'AA': 'Addis Ababa',
            'ET': 'Ethiopia (Federal)',
            'OR': 'Oromia',
            'AM': 'Amhara',
            'SN': 'SNNPR',
            'TI': 'Tigray',
            'AF': 'Afar',
            'SO': 'Somali',
            'BE': 'Benishangul-Gumuz',
            'GA': 'Gambela',
            'HA': 'Harari',
            'DD': 'Dire Dawa',
            'SD': 'Sidama',
            'SW': 'South West'
        };
        
        return regions[regionCode] || null;
    }
    
    getStats() {
        return {
            ...this.stats,
            connected_clients: this.clients.size,
            clients: Array.from(this.clients.entries()).map(([id, info]) => ({
                id,
                role: info.role,
                permissions: info.permissions,
                joinedRooms: Array.from(info.joinedRooms),
                connectedAt: info.connectedAt
            }))
        };
    }
    
    // Generic emit method for custom events
    emit(eventName, data, channels = []) {
        const payload = {
            event_type: eventName,
            event_id: data.event_id || `${eventName}_${Date.now()}`,
            timestamp: data.timestamp || new Date().toISOString(),
            ...data
        };
        
        this.broadcast(eventName, payload, channels);
        
        if (this.stats[eventName]) {
            this.stats[eventName].emitted++;
        }
        this.stats.total.emitted++;
        
        return payload;
    }
}

module.exports = { SocketEmitter };
