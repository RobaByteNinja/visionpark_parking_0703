"""
VisionPark 2.0 - Polygon Zone Manager (Standalone Module)
Manages polygon zones for entry/exit detection with in-memory caching.
"""

import time
import json
from typing import Dict, List, Tuple, Optional, Set
from dataclasses import dataclass, asdict
from pathlib import Path
import numpy as np
from collections import defaultdict


@dataclass
class ZoneConfig:
    """Configuration for a parking zone"""
    zone_id: str
    name: str
    polygon: List[Tuple[int, int]]  # List of (x, y) points
    zone_type: str  # 'entry', 'exit', 'parking', 'restricted'
    max_capacity: int = 0
    current_occupancy: int = 0
    hourly_rate: float = 0.0
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ZoneEvent:
    """Event triggered by zone entry/exit"""
    event_id: str
    zone_id: str
    vehicle_id: str
    plate_number: str
    event_type: str  # 'entry', 'exit', 'dwell'
    timestamp: float
    confidence: float
    processing_time_ms: float


class PolygonZoneManager:
    """
    Manages polygon zones for vehicle entry/exit detection.
    Uses in-memory caching for fast lookups.
    """
    
    def __init__(self, config_path: Optional[str] = None):
        self.zones: Dict[str, ZoneConfig] = {}
        self.zone_polygons: Dict[str, np.ndarray] = {}
        self.vehicle_zones: Dict[str, Set[str]] = defaultdict(set)  # vehicle_id -> set of zone_ids
        self.zone_history: List[ZoneEvent] = []
        self.max_history_size = 10000
        
        # In-memory cache for point-in-polygon results
        self._pip_cache: Dict[Tuple[str, Tuple[int, int]], Tuple[bool, float]] = {}
        self._cache_ttl_seconds = 1.0  # Cache TTL for point-in-polygon
        
        if config_path and Path(config_path).exists():
            self.load_zones(config_path)
    
    def load_zones(self, config_path: str):
        """Load zones from YAML/JSON configuration"""
        import yaml
        
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        zones_config = config.get('zones', [])
        for zone_data in zones_config:
            zone = ZoneConfig(
                zone_id=zone_data['id'],
                name=zone_data.get('name', zone_data['id']),
                polygon=[(p['x'], p['y']) for p in zone_data['polygon']],
                zone_type=zone_data.get('type', 'parking'),
                max_capacity=zone_data.get('max_capacity', 0),
                hourly_rate=zone_data.get('hourly_rate', 0.0)
            )
            self.add_zone(zone)
    
    def add_zone(self, zone: ZoneConfig):
        """Add a zone to the manager"""
        self.zones[zone.zone_id] = zone
        # Convert polygon to numpy array for efficient computation
        self.zone_polygons[zone.zone_id] = np.array(zone.polygon, dtype=np.int32)
    
    def point_in_polygon(self, point: Tuple[int, int], zone_id: str) -> bool:
        """
        Check if a point is inside a polygon zone.
        Uses ray casting algorithm with caching.
        """
        # Check cache first
        cache_key = (zone_id, point)
        current_time = time.time()
        
        if cache_key in self._pip_cache:
            result, timestamp = self._pip_cache[cache_key]
            if current_time - timestamp < self._cache_ttl_seconds:
                return result
        
        # Compute point-in-polygon
        x, y = point
        polygon = self.zone_polygons.get(zone_id)
        if polygon is None:
            return False
        
        # Ray casting algorithm
        n = len(polygon)
        inside = False
        j = n - 1
        
        for i in range(n):
            xi, yi = polygon[i]
            xj, yj = polygon[j]
            
            if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
                inside = not inside
            j = i
        
        # Cache result
        self._pip_cache[cache_key] = (inside, current_time)
        return inside
    
    def check_vehicle_in_zones(self, vehicle_bbox: Tuple[int, int, int, int]) -> List[str]:
        """
        Check which zones a vehicle (by bounding box center) is in.
        Returns list of zone IDs.
        """
        x1, y1, x2, y2 = vehicle_bbox
        center_x = (x1 + x2) // 2
        center_y = (y1 + y2) // 2
        
        matching_zones = []
        for zone_id in self.zones:
            if self.point_in_polygon((center_x, center_y), zone_id):
                matching_zones.append(zone_id)
        
        return matching_zones
    
    def process_vehicle_position(self, vehicle_id: str, plate_number: str, 
                                  bbox: Tuple[int, int, int, int],
                                  confidence: float = 0.0) -> List[ZoneEvent]:
        """
        Process vehicle position and generate entry/exit events.
        Returns list of events triggered.
        """
        start_time = time.perf_counter()
        events = []
        current_zones = set(self.check_vehicle_in_zones(bbox))
        previous_zones = self.vehicle_zones.get(vehicle_id, set())
        
        # Detect entries (new zones)
        entered_zones = current_zones - previous_zones
        for zone_id in entered_zones:
            event = ZoneEvent(
                event_id=f"{vehicle_id}_{zone_id}_{int(time.time()*1000)}",
                zone_id=zone_id,
                vehicle_id=vehicle_id,
                plate_number=plate_number,
                event_type='entry',
                timestamp=time.time(),
                confidence=confidence,
                processing_time_ms=(time.perf_counter() - start_time) * 1000
            )
            events.append(event)
            self.zone_history.append(event)
            
            # Update zone occupancy
            if zone_id in self.zones:
                self.zones[zone_id].current_occupancy += 1
        
        # Detect exits (left zones)
        exited_zones = previous_zones - current_zones
        for zone_id in exited_zones:
            event = ZoneEvent(
                event_id=f"{vehicle_id}_{zone_id}_{int(time.time()*1000)}",
                zone_id=zone_id,
                vehicle_id=vehicle_id,
                plate_number=plate_number,
                event_type='exit',
                timestamp=time.time(),
                confidence=confidence,
                processing_time_ms=(time.perf_counter() - start_time) * 1000
            )
            events.append(event)
            self.zone_history.append(event)
            
            # Update zone occupancy
            if zone_id in self.zones:
                self.zones[zone_id].current_occupancy = max(0, self.zones[zone_id].current_occupancy - 1)
        
        # Update vehicle zone tracking
        self.vehicle_zones[vehicle_id] = current_zones
        
        # Trim history if needed
        if len(self.zone_history) > self.max_history_size:
            self.zone_history = self.zone_history[-self.max_history_size:]
        
        return events
    
    def get_zone_status(self, zone_id: str) -> Optional[Dict]:
        """Get current status of a zone"""
        if zone_id not in self.zones:
            return None
        
        zone = self.zones[zone_id]
        return {
            'zone_id': zone.zone_id,
            'name': zone.name,
            'type': zone.zone_type,
            'current_occupancy': zone.current_occupancy,
            'max_capacity': zone.max_capacity,
            'available_spots': max(0, zone.max_capacity - zone.current_occupancy),
            'hourly_rate': zone.hourly_rate
        }
    
    def get_all_zone_status(self) -> List[Dict]:
        """Get status of all zones"""
        return [self.get_zone_status(zid) for zid in self.zones]
    
    def get_vehicle_history(self, vehicle_id: str) -> List[ZoneEvent]:
        """Get zone history for a specific vehicle"""
        return [e for e in self.zone_history if e.vehicle_id == vehicle_id]
    
    def clear_cache(self):
        """Clear the point-in-polygon cache"""
        self._pip_cache.clear()
    
    def get_stats(self) -> Dict:
        """Get zone manager statistics"""
        return {
            'total_zones': len(self.zones),
            'tracked_vehicles': len(self.vehicle_zones),
            'total_events': len(self.zone_history),
            'cache_size': len(self._pip_cache),
            'zones': {zid: self.get_zone_status(zid) for zid in self.zones}
        }
