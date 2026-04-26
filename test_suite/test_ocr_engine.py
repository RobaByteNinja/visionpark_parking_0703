"""
Test script for OCR Engine
Tests EasyOCR with Ethiopian plate images
"""

import sys
import os
import cv2
import numpy as np
from pathlib import Path

# Add src to path
sys.path.insert(0, '/app/visionpark_parking_0703/src/ai')

from ocr_engine import OCREngine


def create_test_plate_image(plate_text: str, size=(256, 512)):
    """Create a synthetic plate image for testing"""
    # White background
    img = np.ones((*size, 3), dtype=np.uint8) * 255
    
    # Add some noise
    noise = np.random.normal(0, 5, img.shape).astype(np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    
    # Draw plate text
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 1.5
    thickness = 3
    
    # Get text size
    text_size = cv2.getTextSize(plate_text, font, font_scale, thickness)[0]
    
    # Center text
    x = (size[1] - text_size[0]) // 2
    y = (size[0] + text_size[1]) // 2
    
    # Draw text
    cv2.putText(img, plate_text, (x, y), font, font_scale, (0, 0, 0), thickness)
    
    return img


def test_ocr_engine():
    """Test OCR engine on sample images"""
    print("=" * 60)
    print("Testing VisionPark OCR Engine")
    print("=" * 60)
    
    # Initialize OCR engine
    print("\n📝 Initializing OCR Engine with languages ['en']...")
    engine = OCREngine(
        languages=['en'],
        gpu=False,
        min_confidence=0.6,
        use_validator=True
    )
    print("✅ OCR Engine initialized")
    
    # Test cases with expected plates
    test_cases = [
        ("AA-12345", True),
        ("AAA-1234", True),
        ("OR-54321", True),
        ("AB-123456", True),
        ("AA12345", True),  # Without hyphen
    ]
    
    results_summary = []
    
    print("\n" + "=" * 60)
    print("Testing on Synthetic Plate Images")
    print("=" * 60)
    
    for plate_text, expected_valid in test_cases:
        print(f"\n🧪 Testing plate: {plate_text}")
        
        # Create test image
        test_img = create_test_plate_image(plate_text)
        
        # Run OCR
        result = engine.recognize_plate(test_img)
        
        if result:
            print(f"   Detected: {result.text}")
            print(f"   Normalized: {result.normalized_text}")
            print(f"   Confidence: {result.confidence:.2f}")
            print(f"   Valid: {result.is_valid}")
            print(f"   Processing time: {result.processing_time_ms:.2f}ms")
            
            results_summary.append({
                'expected': plate_text,
                'detected': result.text,
                'normalized': result.normalized_text,
                'confidence': result.confidence,
                'is_valid': result.is_valid,
                'time_ms': result.processing_time_ms
            })
        else:
            print(f"   ❌ No text detected")
            results_summary.append({
                'expected': plate_text,
                'detected': None,
                'normalized': None,
                'confidence': 0,
                'is_valid': False,
                'time_ms': 0
            })
    
    # Test on real dataset images
    print("\n" + "=" * 60)
    print("Testing on Real Plate Dataset Images")
    print("=" * 60)
    
    test_dir = Path('/app/visionpark_parking_0703/data/plate_dataset/test/images')
    if test_dir.exists():
        test_images = list(test_dir.glob('*.jpg'))[:5]  # Test first 5
        
        for img_path in test_images:
            print(f"\n🖼️  Testing: {img_path.name}")
            
            img = cv2.imread(str(img_path))
            if img is None:
                print(f"   ❌ Failed to load image")
                continue
            
            result = engine.recognize_plate(img)
            
            if result:
                print(f"   Detected: {result.text}")
                print(f"   Normalized: {result.normalized_text}")
                print(f"   Confidence: {result.confidence:.2f}")
                print(f"   Valid: {result.is_valid}")
                print(f"   Processing time: {result.processing_time_ms:.2f}ms")
            else:
                print(f"   ⚠️  No text detected")
    
    # Performance stats
    print("\n" + "=" * 60)
    print("Performance Statistics")
    print("=" * 60)
    stats = engine.get_performance_stats()
    print(f"Average latency: {stats['avg_latency_ms']:.2f}ms")
    print(f"Average preprocess: {stats['avg_preprocess_ms']:.2f}ms")
    print(f"Average inference: {stats['avg_inference_ms']:.2f}ms")
    print(f"FPS: {stats['fps']:.2f}")
    print(f"Total recognitions: {stats['total_recognitions']}")
    
    if 'validation' in stats:
        val_stats = stats['validation']
        print(f"\nValidation Stats:")
        print(f"  Total checked: {val_stats['total_checked']}")
        print(f"  Valid: {val_stats['valid']}")
        print(f"  Invalid: {val_stats['invalid']}")
        print(f"  Corrected: {val_stats['corrected']}")
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    valid_count = sum(1 for r in results_summary if r['is_valid'])
    total_count = len(results_summary)
    
    print(f"Valid plates detected: {valid_count}/{total_count}")
    
    if valid_count >= total_count * 0.8:
        print("✅ PASS: OCR Engine working correctly")
    else:
        print("⚠️  WARNING: Some plates not detected correctly")
    
    return valid_count >= total_count * 0.8


if __name__ == "__main__":
    success = test_ocr_engine()
    sys.exit(0 if success else 1)
