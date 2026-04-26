#!/usr/bin/env python
"""
VisionPark Model Verification Script
Tests YOLO models and verifies Ethiopian plate detection approach
"""

import os
import sys
import time
import torch
from pathlib import Path

# Configuration
MODELS_DIR = Path("/app/visionpark_parking_0703/models")
VEHICLE_MODEL_PATH = MODELS_DIR / "yolov8n.pt"

def verify_vehicle_model():
    """Verify YOLOv8n vehicle detection model"""
    print("=" * 60)
    print("VEHICLE DETECTION MODEL VERIFICATION")
    print("=" * 60)
    
    try:
        from ultralytics import YOLO
        
        print(f"Loading model from: {VEHICLE_MODEL_PATH}")
        start_time = time.time()
        model = YOLO(str(VEHICLE_MODEL_PATH))
        load_time = time.time() - start_time
        
        print(f"Model loaded in {load_time:.2f}s")
        print(f"   Model type: {model.task}")
        print(f"   Number of classes: {len(model.names)}")
        
        # Test inference
        import numpy as np
        dummy_image = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        
        print(f"Testing inference with imgsz=320...")
        start_time = time.time()
        results = model(dummy_image, imgsz=320, verbose=False)
        inference_time = time.time() - start_time
        
        print(f"Inference completed in {inference_time*1000:.2f}ms")
        
        return True, {'model': 'yolov8n', 'load_time': load_time, 'inference_ms': inference_time * 1000}
        
    except Exception as e:
        print(f"Vehicle model verification failed: {e}")
        return False, {'error': str(e)}

def verify_easyocr():
    """Verify EasyOCR installation"""
    print("\n" + "=" * 60)
    print("EASYOCR VERIFICATION")
    print("=" * 60)
    
    try:
        import easyocr
        print("Loading EasyOCR (CPU mode)...")
        start_time = time.time()
        reader = easyocr.Reader(['en'], gpu=False)
        load_time = time.time() - start_time
        
        print(f"EasyOCR loaded in {load_time:.2f}s")
        return True, {'load_time': load_time}
        
    except Exception as e:
        print(f"EasyOCR verification failed: {e}")
        return False, {'error': str(e)}

def test_ethiopian_plate_regex():
    """Test Ethiopian plate regex patterns"""
    print("\n" + "=" * 60)
    print("ETHIOPIAN PLATE REGEX VALIDATION")
    print("=" * 60)
    
    import re
    
    ETHIOPIAN_PLATE_REGEX = re.compile(r'^[A-Z]{2,3}[-\s]?[0-9]{4,6}$', re.IGNORECASE)
    
    test_cases = [
        ("AA-12345", True),
        ("AAA-1234", True),
        ("AA 12345", True),
        ("A-12345", False),
        ("12345", False),
    ]
    
    passed = 0
    for plate, expected in test_cases:
        match = bool(ETHIOPIAN_PLATE_REGEX.match(plate))
        status = "PASS" if match == expected else "FAIL"
        if match == expected:
            passed += 1
        print(f"   {status}: '{plate}' -> {match} (expected {expected})")
    
    return passed == len(test_cases), {'passed': passed, 'total': len(test_cases)}

def main():
    print("\n" + "=" * 60)
    print("VISIONPARK MODEL VERIFICATION")
    print("=" * 60)
    print(f"Python: {sys.version}")
    print(f"PyTorch: {torch.__version__}")
    print("=" * 60)
    
    results = {}
    
    success, data = verify_vehicle_model()
    results['vehicle_model'] = {'success': success, **data}
    
    success, data = verify_easyocr()
    results['easyocr'] = {'success': success, **data}
    
    success, data = test_ethiopian_plate_regex()
    results['plate_regex'] = {'success': success, **data}
    
    print("\n" + "=" * 60)
    print("VERIFICATION SUMMARY")
    print("=" * 60)
    
    all_passed = all(r['success'] for r in results.values())
    
    for name, result in results.items():
        status = "PASS" if result['success'] else "FAIL"
        print(f"   {status}: {name}")
    
    print("=" * 60)
    if all_passed:
        print("ALL VERIFICATIONS PASSED")
    else:
        print("SOME VERIFICATIONS FAILED")
    print("=" * 60)
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
