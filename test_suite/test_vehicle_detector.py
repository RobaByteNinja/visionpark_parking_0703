"""
Test script for vehicle_detector.py
Verifies Shapely polygon zones, centroid tracking, and size estimation.
"""

import sys
import numpy as np
import cv2
from datetime import datetime

# Add src to path
sys.path.insert(0, '/app/visionpark_parking_0703/src/ai')

from vehicle_detector import VehicleDetector, VehicleDetection


def create_test_frame_with_shapes(size=(640, 480)):
    """Create a test frame with colored rectangles simulating vehicles"""
    frame = np.ones((size[1], size[0], 3), dtype=np.uint8) * 50  # Dark gray background
    
    # Draw some rectangles as "vehicles"
    # Car (green rectangle)
    cv2.rectangle(frame, (100, 150), (200, 250), (0, 255, 0), -1)
    
    # Bus (orange rectangle)
    cv2.rectangle(frame, (300, 100), (450, 220), (0, 165, 255), -1)
    
    # Tuk-tuk (magenta rectangle)
    cv2.rectangle(frame, (500, 300), (580, 380), (255, 0, 255), -1)
    
    return frame


def test_zone_creation():
    """Test polygon zone creation with Shapely"""
    print("\n=== Testing Zone Creation ===")
    
    detector = VehicleDetector()
    
    # Create entry zone
    entry_zone_points = [(50, 50), (300, 50), (300, 300), (50, 300)]
    detector.add_zone("entry_zone", entry_zone_points, "entry_exit")
    
    # Create parking zone
    parking_zone_points = [(350, 100), (600, 100), (600, 400), (350, 400)]
    detector.add_zone("parking_zone", parking_zone_points, "parking")
    
    assert "entry_zone" in detector.zones
    assert "parking_zone" in detector.zones
    
    print(f"✅ Created {len(detector.zones)} zones")
    print(f"   - entry_zone: {len(entry_zone_points)} points")
    print(f"   - parking_zone: {len(parking_zone_points)} points")
    
    return detector


def test_point_in_zone(detector):
    """Test point-in-polygon checks"""
    print("\n=== Testing Point-in-Zone Checks ===")
    
    # Point inside entry zone
    inside_point = (150, 150)
    is_inside = detector.check_point_in_zone(inside_point, "entry_zone")
    print(f"   Point {inside_point} in entry_zone: {is_inside}")
    assert is_inside == True, "Point should be inside entry zone"
    
    # Point outside entry zone
    outside_point = (500, 500)
    is_outside = detector.check_point_in_zone(outside_point, "entry_zone")
    print(f"   Point {outside_point} in entry_zone: {is_outside}")
    assert is_outside == False, "Point should be outside entry zone"
    
    # Point on edge
    edge_point = (50, 150)
    is_on_edge = detector.check_point_in_zone(edge_point, "entry_zone")
    print(f"   Point {edge_point} in entry_zone: {is_on_edge}")
    
    print("✅ Point-in-zone checks passed")


def test_bbox_zone_intersection(detector):
    """Test bounding box zone intersection"""
    print("\n=== Testing BBox-Zone Intersection ===")
    
    # Bbox fully inside zone
    inside_bbox = (100, 100, 200, 200)
    is_in, overlap = detector.check_bbox_zone_intersection(inside_bbox, "entry_zone")
    print(f"   BBox {inside_bbox} in entry_zone: {is_in} (overlap: {overlap:.2f})")
    assert is_in == True, "BBox should be inside zone"
    
    # Bbox partially overlapping
    partial_bbox = (250, 150, 400, 350)
    is_in, overlap = detector.check_bbox_zone_intersection(partial_bbox, "entry_zone")
    print(f"   BBox {partial_bbox} in entry_zone: {is_in} (overlap: {overlap:.2f})")
    
    # Bbox outside zone
    outside_bbox = (500, 500, 600, 600)
    is_in, overlap = detector.check_bbox_zone_intersection(outside_bbox, "entry_zone")
    print(f"   BBox {outside_bbox} in entry_zone: {is_in} (overlap: {overlap:.2f})")
    assert is_in == False, "BBox should be outside zone"
    
    print("✅ BBox-zone intersection checks passed")


def test_model_loading():
    """Test model initialization"""
    print("\n=== Testing Model Loading ===")
    
    detector = VehicleDetector()
    assert detector.model is not None
    print(f"✅ Model loaded successfully")
    print(f"   Model path: {detector.model_path}")
    print(f"   Classes: {detector.CLASS_NAMES}")
    
    return detector


def test_detection(detector):
    """Test vehicle detection on synthetic frame"""
    print("\n=== Testing Vehicle Detection ===")
    
    # Create test frame
    test_frame = create_test_frame_with_shapes()
    print(f"   Test frame shape: {test_frame.shape}")
    
    # Add zones
    detector.add_zone("test_zone", [(50, 50), (300, 50), (300, 300), (50, 300)])
    
    # Run detection
    detections = detector.detect(test_frame)
    
    print(f"   Detections found: {len(detections)}")
    
    for det in detections:
        print(f"   - {det.vehicle_id}: {det.class_name} (conf: {det.confidence:.2f})")
        print(f"     BBox: {det.bbox}, Size: {det.size:.0f}px")
        print(f"     Centroid: ({det.centroid[0]:.1f}, {det.centroid[1]:.1f})")
        print(f"     In zone: {det.in_zone}, Zone ID: {det.zone_id}")
    
    # Get performance stats
    stats = detector.get_performance_stats()
    print(f"   Performance: {stats}")
    
    print("✅ Detection test complete")
    
    return detections


def test_centroid_tracking():
    """Test centroid-based vehicle tracking"""
    print("\n=== Testing Centroid Tracking ===")
    
    detector = VehicleDetector()
    
    # Simulate two frames with moving "vehicles"
    frame1 = np.ones((480, 640, 3), dtype=np.uint8) * 50
    cv2.rectangle(frame1, (100, 100), (200, 200), (0, 255, 0), -1)
    
    frame2 = np.ones((480, 640, 3), dtype=np.uint8) * 50
    cv2.rectangle(frame2, (110, 105), (210, 205), (0, 255, 0), -1)  # Slightly moved
    
    # Run detection on both frames
    dets1 = detector.detect(frame1)
    print(f"   Frame 1: {len(dets1)} detections")
    
    dets2 = detector.detect(frame2)
    print(f"   Frame 2: {len(dets2)} detections")
    
    # Check if IDs are consistent
    if dets1 and dets2:
        print(f"   Vehicle ID consistency: {dets1[0].vehicle_id} -> {dets2[0].vehicle_id}")
    
    print("✅ Centroid tracking test complete")


def test_visualization(detector):
    """Test visualization output"""
    print("\n=== Testing Visualization ===")
    
    test_frame = create_test_frame_with_shapes()
    detector.add_zone("viz_zone", [(50, 50), (300, 50), (300, 300), (50, 300)])
    
    detections = detector.detect(test_frame)
    
    # Visualize
    output = detector.visualize(test_frame, detections, show_zones=True, show_centroids=True)
    
    assert output.shape == test_frame.shape
    print(f"   Output shape: {output.shape}")
    
    # Save visualization
    output_path = '/app/visionpark_parking_0703/test_output.jpg'
    cv2.imwrite(output_path, output)
    print(f"   Saved visualization to: {output_path}")
    
    print("✅ Visualization test complete")


def main():
    """Run all tests"""
    print("=" * 60)
    print("Vehicle Detector Test Suite")
    print("=" * 60)
    
    try:
        # Test 1: Model loading
        detector = test_model_loading()
        
        # Test 2: Zone creation
        detector = test_zone_creation()
        
        # Test 3: Point-in-zone
        test_point_in_zone(detector)
        
        # Test 4: BBox-zone intersection
        test_bbox_zone_intersection(detector)
        
        # Test 5: Detection
        test_detection(detector)
        
        # Test 6: Centroid tracking
        test_centroid_tracking()
        
        # Test 7: Visualization
        test_visualization(detector)
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED")
        print("=" * 60)
        
        return 0
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
