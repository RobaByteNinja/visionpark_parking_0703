"""
VisionPark Vehicle Detector
YOLOv8n-based vehicle detection with Shapely polygon zone checks,
centroid tracking, and size estimation for Ethiopian vehicles including Tuk-tuks.
"""

import os
import time
import cv2
import numpy as np
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime

from shapely.geometry import Polygon, Point


@dataclass
class VehicleDetection:
    """Represents a detected vehicle"""
    vehicle_id: str
    class_id: int
    class_name: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # x1, y1, x2, y2
    centroid: Tuple[float, float]
    size: float  # Area in pixels
    timestamp: datetime = field(default_factory=datetime.now)
    in_zone: bool = False
    zone_id: Optional[str] = None


@dataclass
class ZoneConfig:
    """Polygon zone configuration"""
    zone_id: str
    polygon: Polygon
    points: List[Tuple[int, int]]
    zone_type: str = "entry_exit"  # entry_exit, parking, restricted


class VehicleTracker:
    """Simple centroid-based vehicle tracker"""
    
    def __init__(self, max_disappeared: int = 30, max_distance: float = 50.0):
        self.next_id = 0
        self.objects: Dict[str, Dict] = {}
        self.disappeared: Dict[str, int] = {}
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance
        
    def register(self, centroid: Tuple[float, float], detection: Dict) -> str:
        """Register a new vehicle"""
        vehicle_id = f"vehicle_{self.next_id:06d}"
        self.next_id += 1
        self.objects[vehicle_id] = {
            'centroid': centroid,
            'detection': detection,
            'first_seen': datetime.now(),
            'last_seen': datetime.now(),
            'history': [centroid]
        }
        self.disappeared[vehicle_id] = 0
        return vehicle_id
    
    def deregister(self, vehicle_id: str):
        """Remove a vehicle from tracking"""
        if vehicle_id in self.objects:
            del self.objects[vehicle_id]
        if vehicle_id in self.disappeared:
            del self.disappeared[vehicle_id]
    
    def update(self, detections: List[Dict]) -> List[Tuple[str, Tuple[float, float], Dict]]:
        """Update tracker with new detections, return matched IDs"""
        if len(detections) == 0:
            # Mark all existing objects as disappeared
            for vehicle_id in list(self.disappeared.keys()):
                self.disappeared[vehicle_id] += 1
                if self.disappeared[vehicle_id] > self.max_disappeared:
                    self.deregister(vehicle_id)
            return []
        
        # Extract centroids from detections
        input_centroids = []
        for det in detections:
            bbox = det['bbox']
            cx = (bbox[0] + bbox[2]) / 2.0
            cy = (bbox[1] + bbox[3]) / 2.0
            input_centroids.append((cx, cy))
        
        # If no existing objects, register all as new
        if len(self.objects) == 0:
            results = []
            for i, det in enumerate(detections):
                vehicle_id = self.register(input_centroids[i], det)
                results.append((vehicle_id, input_centroids[i], det))
            return results
        
        # Compute distances between existing and new centroids
        object_ids = list(self.objects.keys())
        object_centroids = [self.objects[oid]['centroid'] for oid in object_ids]
        
        # Calculate distance matrix
        D = np.zeros((len(object_centroids), len(input_centroids)))
        for i, obj_cent in enumerate(object_centroids):
            for j, inp_cent in enumerate(input_centroids):
                D[i, j] = np.sqrt((obj_cent[0] - inp_cent[0])**2 + (obj_cent[1] - inp_cent[1])**2)
        
        # Find matches using Hungarian algorithm approach (simplified)
        rows = D.min(axis=1).argsort()
        cols = D.argmin(axis=1)[rows]
        
        used_rows = set()
        used_cols = set()
        results = []
        
        for row, col in zip(rows, cols):
            if row in used_rows or col in used_cols:
                continue
            
            if D[row, col] > self.max_distance:
                continue
            
            vehicle_id = object_ids[row]
            self.objects[vehicle_id]['centroid'] = input_centroids[col]
            self.objects[vehicle_id]['detection'] = detections[col]
            self.objects[vehicle_id]['last_seen'] = datetime.now()
            self.objects[vehicle_id]['history'].append(input_centroids[col])
            self.disappeared[vehicle_id] = 0
            
            results.append((vehicle_id, input_centroids[col], detections[col]))
            used_rows.add(row)
            used_cols.add(col)
        
        # Handle unmatched existing objects
        unused_rows = set(range(0, D.shape[0])).difference(used_rows)
        for row in unused_rows:
            vehicle_id = object_ids[row]
            self.disappeared[vehicle_id] += 1
            if self.disappeared[vehicle_id] > self.max_disappeared:
                self.deregister(vehicle_id)
        
        # Register new objects
        unused_cols = set(range(0, D.shape[1])).difference(used_cols)
        for col in unused_cols:
            vehicle_id = self.register(input_centroids[col], detections[col])
            results.append((vehicle_id, input_centroids[col], detections[col]))
        
        return results


class VehicleDetector:
    """
    YOLOv8n-based vehicle detector with Shapely polygon zones,
    centroid tracking, and size estimation.
    """
    
    CLASS_NAMES = ['car', 'bus', 'truck', 'motorcycle', 'tuk_tuk']
    
    def __init__(
        self,
        model_path: str = None,
        confidence_threshold: float = 0.5,
        iou_threshold: float = 0.45,
        imgsz: int = 320
    ):
        """
        Initialize the vehicle detector.
        
        Args:
            model_path: Path to model file (.pt or .onnx)
            confidence_threshold: Detection confidence threshold
            iou_threshold: NMS IoU threshold
            imgsz: Input image size
        """
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.imgsz = imgsz
        self.zones: Dict[str, ZoneConfig] = {}
        self.tracker = VehicleTracker()
        
        # Set default model path
        if model_path is None:
            model_path = '/app/visionpark_parking_0703/models/vehicle_detector/best.onnx'
        
        self.model_path = model_path
        
        # Initialize model
        self._init_model()
        
        # Performance tracking
        self.inference_times = []
        self.total_detections = 0
    
    def _init_model(self):
        """Initialize the detection model"""
        from ultralytics import YOLO
        
        # Use the trained model
        pt_path = '/app/visionpark_parking_0703/runs/detect/train/weights/best.pt'
        if os.path.exists(pt_path):
            self.model = YOLO(pt_path)
            print(f"✅ Loaded YOLO model: {pt_path}")
        else:
            # Fallback to base YOLOv8n
            self.model = YOLO('yolov8n.pt')
            print("⚠️ Using base YOLOv8n model")
    
    def add_zone(
        self,
        zone_id: str,
        points: List[Tuple[int, int]],
        zone_type: str = "entry_exit"
    ):
        """
        Add a polygon zone for entry/exit detection.
        
        Args:
            zone_id: Unique zone identifier
            points: List of (x, y) polygon vertices
            zone_type: Type of zone (entry_exit, parking, restricted)
        """
        polygon = Polygon(points)
        self.zones[zone_id] = ZoneConfig(
            zone_id=zone_id,
            polygon=polygon,
            points=points,
            zone_type=zone_type
        )
        print(f"📍 Added zone '{zone_id}' with {len(points)} points ({zone_type})")
    
    def check_point_in_zone(
        self,
        point: Tuple[float, float],
        zone_id: str
    ) -> bool:
        """
        Check if a point is inside a zone using Shapely.
        
        Args:
            point: (x, y) coordinates
            zone_id: Zone identifier
            
        Returns:
            True if point is inside the zone
        """
        if zone_id not in self.zones:
            return False
        
        shapely_point = Point(point)
        return self.zones[zone_id].polygon.contains(shapely_point)
    
    def check_bbox_zone_intersection(
        self,
        bbox: Tuple[int, int, int, int],
        zone_id: str,
        min_overlap: float = 0.5
    ) -> Tuple[bool, float]:
        """
        Check if bounding box intersects with zone.
        
        Args:
            bbox: (x1, y1, x2, y2) bounding box
            zone_id: Zone identifier
            min_overlap: Minimum overlap ratio (0-1)
            
        Returns:
            (is_in_zone, overlap_ratio)
        """
        if zone_id not in self.zones:
            return False, 0.0
        
        # Create bbox polygon
        x1, y1, x2, y2 = bbox
        bbox_poly = Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])
        
        zone_poly = self.zones[zone_id].polygon
        
        if not bbox_poly.intersects(zone_poly):
            return False, 0.0
        
        # Calculate intersection area
        intersection = bbox_poly.intersection(zone_poly)
        intersection_area = intersection.area
        bbox_area = bbox_poly.area
        
        overlap_ratio = intersection_area / bbox_area if bbox_area > 0 else 0.0
        
        return overlap_ratio >= min_overlap, overlap_ratio
    
    def detect(self, frame: np.ndarray) -> List[VehicleDetection]:
        """
        Detect vehicles in a frame.
        
        Args:
            frame: Input image (BGR format)
            
        Returns:
            List of VehicleDetection objects
        """
        start_time = time.time()
        
        # Run YOLO inference
        results = self.model(frame, imgsz=self.imgsz, verbose=False)
        
        raw_detections = []
        for r in results:
            boxes = r.boxes
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                if conf >= self.confidence_threshold:
                    raw_detections.append({
                        'class_id': cls_id,
                        'class_name': self.CLASS_NAMES[cls_id] if cls_id < len(self.CLASS_NAMES) else 'unknown',
                        'confidence': conf,
                        'bbox': (x1, y1, x2, y2)
                    })
        
        # Track detections
        tracked = self.tracker.update(raw_detections)
        
        # Create VehicleDetection objects
        detections = []
        for vehicle_id, centroid, det in tracked:
            bbox = det['bbox']
            size = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
            
            # Check zone status
            in_zone = False
            zone_id = None
            for zid, zone in self.zones.items():
                is_in, _ = self.check_bbox_zone_intersection(bbox, zid)
                if is_in:
                    in_zone = True
                    zone_id = zid
                    break
            
            detection = VehicleDetection(
                vehicle_id=vehicle_id,
                class_id=det['class_id'],
                class_name=det['class_name'],
                confidence=det['confidence'],
                bbox=bbox,
                centroid=centroid,
                size=size,
                in_zone=in_zone,
                zone_id=zone_id
            )
            detections.append(detection)
        
        # Track performance
        inference_time = (time.time() - start_time) * 1000  # ms
        self.inference_times.append(inference_time)
        if len(self.inference_times) > 100:
            self.inference_times.pop(0)
        self.total_detections += len(detections)
        
        return detections
    
    def get_performance_stats(self) -> Dict[str, float]:
        """Get detection performance statistics"""
        if not self.inference_times:
            return {'avg_latency_ms': 0.0, 'fps': 0.0, 'total_detections': 0}
        
        avg_latency = sum(self.inference_times) / len(self.inference_times)
        fps = 1000.0 / avg_latency if avg_latency > 0 else 0.0
        
        return {
            'avg_latency_ms': round(avg_latency, 2),
            'fps': round(fps, 2),
            'total_detections': self.total_detections
        }
    
    def visualize(
        self,
        frame: np.ndarray,
        detections: List[VehicleDetection],
        show_zones: bool = True,
        show_centroids: bool = True
    ) -> np.ndarray:
        """
        Visualize detections on frame.
        
        Args:
            frame: Input image
            detections: List of VehicleDetection objects
            show_zones: Draw zone polygons
            show_centroids: Draw centroid markers
            
        Returns:
            Annotated image
        """
        output = frame.copy()
        
        # Draw zones
        if show_zones:
            for zone_id, zone in self.zones.items():
                points = np.array(zone.points, np.int32)
                points = points.reshape((-1, 1, 2))
                color = (0, 255, 0) if zone.zone_type == "entry_exit" else (255, 0, 0)
                cv2.polylines(output, [points], True, color, 2)
                
                # Zone label
                centroid = zone.polygon.centroid
                cv2.putText(
                    output,
                    zone_id,
                    (int(centroid.x), int(centroid.y)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2
                )
        
        # Draw detections
        colors = {
            'car': (0, 255, 0),
            'bus': (255, 165, 0),
            'truck': (0, 0, 255),
            'motorcycle': (255, 255, 0),
            'tuk_tuk': (255, 0, 255)
        }
        
        for det in detections:
            x1, y1, x2, y2 = det.bbox
            color = colors.get(det.class_name, (128, 128, 128))
            
            # Bounding box
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
            
            # Label
            label = f"{det.vehicle_id[:12]}: {det.class_name} {det.confidence:.2f}"
            if det.in_zone:
                label += f" [IN {det.zone_id}]"
            
            label_size = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2)[0]
            cv2.rectangle(
                output,
                (x1, y1 - label_size[1] - 10),
                (x1 + label_size[0], y1),
                color,
                -1
            )
            cv2.putText(
                output,
                label,
                (x1, y1 - 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                2
            )
            
            # Centroid
            if show_centroids:
                cx, cy = int(det.centroid[0]), int(det.centroid[1])
                cv2.circle(output, (cx, cy), 5, color, -1)
                
                # Size text
                size_text = f"Size: {det.size:.0f}px"
                cv2.putText(
                    output,
                    size_text,
                    (x1, y2 + 15),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.4,
                    color,
                    1
                )
        
        return output


def detect_vehicles(
    frame: np.ndarray,
    model_path: str = None,
    confidence: float = 0.5
) -> List[VehicleDetection]:
    """
    Quick vehicle detection function.
    
    Args:
        frame: Input image
        model_path: Path to model
        confidence: Confidence threshold
        
    Returns:
        List of VehicleDetection objects
    """
    detector = VehicleDetector(model_path=model_path, confidence_threshold=confidence)
    return detector.detect(frame)


if __name__ == "__main__":
    # Test the detector
    print("Testing VehicleDetector...")
    
    # Create a test frame
    test_frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    
    # Initialize detector
    detector = VehicleDetector()
    
    # Add a test zone
    detector.add_zone("test_zone", [(100, 100), (500, 100), (500, 400), (100, 400)])
    
    # Run detection
    detections = detector.detect(test_frame)
    
    print(f"Found {len(detections)} detections")
    print(f"Performance: {detector.get_performance_stats()}")
    
    print("✅ VehicleDetector test complete!")
