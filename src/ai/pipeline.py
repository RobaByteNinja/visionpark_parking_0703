"""
VisionPark 3-Stage AI Pipeline
Integrates vehicle detection, plate localization, and OCR with sub-second latency.
"""

import os
import sys
import cv2
import numpy as np
import time
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("VisionPipeline")

# Import stage components
from .vehicle_detector import VehicleDetector, VehicleDetection
from .plate_locator import PlateLocator, PlateDetection
from .ocr_engine import OCREngine, OCRResult
from .plate_validator import EthiopianPlateValidator, PlateValidationResult


@dataclass
class PipelineStageResult:
    """Result from a single pipeline stage"""
    success: bool
    stage_name: str
    processing_time_ms: float
    data: Any = None
    error: Optional[str] = None


@dataclass
class PipelineResult:
    """Complete pipeline result"""
    success: bool
    vehicle: Optional[Dict] = None
    plate: Optional[Dict] = None
    ocr: Optional[Dict] = None
    validation: Optional[PlateValidationResult] = None
    processing_time_ms: float = 0.0
    timing_breakdown: Dict[str, float] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class VisionPipeline:
    """
    3-Stage AI Pipeline for VisionPark
    Stage 1: Vehicle Detection (YOLOv8n)
    Stage 2: Plate Localization (YOLOv8n)
    Stage 3: OCR Recognition (EasyOCR)
    """

    def __init__(
        self,
        vehicle_model_path: str = None,
        plate_model_path: str = None,
        ocr_languages: List[str] = None,
        use_gpu: bool = False,
        confidence_threshold: float = 0.5
    ):
        """
        Initialize the 3-stage pipeline.

        Args:
            vehicle_model_path: Path to vehicle detection model
            plate_model_path: Path to plate localization model
            ocr_languages: OCR language codes (default: ['en'])
            use_gpu: Enable GPU acceleration
            confidence_threshold: Minimum detection confidence
        """
        self.confidence_threshold = confidence_threshold
        self.timing_stats = {
            'total_runs': 0,
            'successful_runs': 0,
            'failed_runs': 0,
            'avg_latency_ms': 0.0,
            'p95_latency_ms': 0.0,
            'latencies': []
        }

        # Initialize Stage 1: Vehicle Detector
        logger.info("🚀 Initializing Stage 1: Vehicle Detector...")
        if vehicle_model_path is None:
            vehicle_model_path = '/app/visionpark_parking_0703/models/vehicle_detector/best.onnx'

        self.vehicle_detector = VehicleDetector(
            model_path=vehicle_model_path,
            confidence_threshold=confidence_threshold,
            imgsz=320
        )

        # Initialize Stage 2: Plate Locator
        logger.info("🚀 Initializing Stage 2: Plate Locator...")
        if plate_model_path is None:
            plate_model_path = '/app/visionpark_parking_0703/models/plate_locator/best.onnx'

        self.plate_locator = PlateLocator(
            model_path=plate_model_path,
            confidence_threshold=confidence_threshold,
            imgsz=256,
            use_clahe=True
        )

        # Initialize Stage 3: OCR Engine
        logger.info("🚀 Initializing Stage 3: OCR Engine...")
        self.ocr_engine = OCREngine(
            languages=ocr_languages or ['en'],
            gpu=use_gpu,
            min_confidence=0.6,
            use_validator=True
        )

        # Initialize Plate Validator
        self.plate_validator = EthiopianPlateValidator()

        logger.info("✅ Pipeline initialization complete!")

    def process(self, image: np.ndarray, zone_id: Optional[str] = None) -> PipelineResult:
        """
        Run the full 3-stage pipeline on an image.

        Args:
            image: Input image (BGR format)
            zone_id: Optional zone identifier for entry/exit detection

        Returns:
            PipelineResult with detection results and timing
        """
        total_start = time.perf_counter()
        timing_breakdown = {}

        # Stage 1: Vehicle Detection
        stage1_start = time.perf_counter()
        vehicles = self.vehicle_detector.detect(image)
        stage1_time = (time.perf_counter() - stage1_start) * 1000
        timing_breakdown['stage1_vehicle_detection'] = stage1_time

        if not vehicles:
            total_time = (time.perf_counter() - total_start) * 1000
            self._update_stats(False, total_time)
            return PipelineResult(
                success=False,
                processing_time_ms=total_time,
                timing_breakdown=timing_breakdown,
                error="No vehicles detected"
            )

        # Take highest confidence vehicle
        vehicle = max(vehicles, key=lambda v: v.confidence)

        # Crop vehicle region
        x1, y1, x2, y2 = vehicle.bbox
        vehicle_crop = image[y1:y2, x1:x2]

        # Stage 2: Plate Localization
        stage2_start = time.perf_counter()
        plates = self.plate_locator.detect(vehicle_crop)
        stage2_time = (time.perf_counter() - stage2_start) * 1000
        timing_breakdown['stage2_plate_localization'] = stage2_time

        if not plates:
            total_time = (time.perf_counter() - total_start) * 1000
            self._update_stats(False, total_time)
            return PipelineResult(
                success=False,
                vehicle={
                    'vehicle_id': vehicle.vehicle_id,
                    'class_name': vehicle.class_name,
                    'confidence': vehicle.confidence,
                    'bbox': vehicle.bbox,
                    'centroid': vehicle.centroid
                },
                processing_time_ms=total_time,
                timing_breakdown=timing_breakdown,
                error="No plates detected"
            )

        # Take highest confidence plate
        plate = max(plates, key=lambda p: p.confidence)

        # Crop plate region
        plate_crop = self.plate_locator.crop_plate(vehicle_crop, plate.bbox)

        # Stage 3: OCR Recognition
        stage3_start = time.perf_counter()
        ocr_results = self.ocr_engine.recognize(plate_crop)
        stage3_time = (time.perf_counter() - stage3_start) * 1000
        timing_breakdown['stage3_ocr_recognition'] = stage3_time

        if not ocr_results:
            total_time = (time.perf_counter() - total_start) * 1000
            self._update_stats(False, total_time)
            return PipelineResult(
                success=False,
                vehicle={
                    'vehicle_id': vehicle.vehicle_id,
                    'class_name': vehicle.class_name,
                    'confidence': vehicle.confidence,
                    'bbox': vehicle.bbox
                },
                plate={
                    'bbox': plate.bbox,
                    'confidence': plate.confidence
                },
                processing_time_ms=total_time,
                timing_breakdown=timing_breakdown,
                error="OCR failed to recognize text"
            )

        # Get best OCR result
        ocr_result = max(ocr_results, key=lambda r: r.confidence)

        # Validate plate
        validation_start = time.perf_counter()
        validation = self.plate_validator.validate_plate(ocr_result.normalized_text)
        validation_time = (time.perf_counter() - validation_start) * 1000
        timing_breakdown['plate_validation'] = validation_time

        # Calculate total time
        total_time = (time.perf_counter() - total_start) * 1000
        timing_breakdown['total'] = total_time

        # Update statistics
        self._update_stats(True, total_time)

        return PipelineResult(
            success=True,
            vehicle={
                'vehicle_id': vehicle.vehicle_id,
                'class_name': vehicle.class_name,
                'confidence': vehicle.confidence,
                'bbox': vehicle.bbox,
                'centroid': vehicle.centroid,
                'in_zone': vehicle.in_zone,
                'zone_id': vehicle.zone_id or zone_id
            },
            plate={
                'bbox': plate.bbox,
                'confidence': plate.confidence,
                'plate_image': plate_crop
            },
            ocr={
                'text': ocr_result.text,
                'normalized_text': ocr_result.normalized_text,
                'confidence': ocr_result.confidence,
                'bbox': ocr_result.bbox
            },
            validation=validation,
            processing_time_ms=total_time,
            timing_breakdown=timing_breakdown
        )

    def process_file(self, image_path: str, zone_id: Optional[str] = None) -> PipelineResult:
        """
        Process an image file.

        Args:
            image_path: Path to image file
            zone_id: Optional zone identifier

        Returns:
            PipelineResult
        """
        image = cv2.imread(image_path)
        if image is None:
            return PipelineResult(
                success=False,
                error=f"Failed to load image: {image_path}"
            )
        return self.process(image, zone_id)

    def _update_stats(self, success: bool, latency_ms: float):
        """Update pipeline statistics"""
        self.timing_stats['total_runs'] += 1
        if success:
            self.timing_stats['successful_runs'] += 1
        else:
            self.timing_stats['failed_runs'] += 1

        self.timing_stats['latencies'].append(latency_ms)
        if len(self.timing_stats['latencies']) > 1000:
            self.timing_stats['latencies'] = self.timing_stats['latencies'][-1000:]

        # Calculate statistics
        if self.timing_stats['latencies']:
            self.timing_stats['avg_latency_ms'] = sum(self.timing_stats['latencies']) / len(self.timing_stats['latencies'])
            self.timing_stats['p95_latency_ms'] = np.percentile(self.timing_stats['latencies'], 95)

    def get_stats(self) -> Dict[str, Any]:
        """Get pipeline statistics"""
        return {
            'pipeline': self.timing_stats,
            'vehicle_detector': self.vehicle_detector.get_performance_stats(),
            'plate_locator': self.plate_locator.get_performance_stats(),
            'ocr_engine': self.ocr_engine.get_performance_stats()
        }

    def benchmark(self, image_path: str, num_runs: int = 100) -> Dict[str, float]:
        """
        Benchmark the pipeline.

        Args:
            image_path: Path to test image
            num_runs: Number of benchmark runs

        Returns:
            Benchmark statistics
        """
        logger.info(f"Running benchmark with {num_runs} iterations...")

        # Load image once
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"Failed to load image: {image_path}")

        latencies = []
        stage1_times = []
        stage2_times = []
        stage3_times = []

        for i in range(num_runs):
            start = time.perf_counter()
            result = self.process(image)
            total_time = (time.perf_counter() - start) * 1000

            latencies.append(total_time)
            if result.timing_breakdown:
                stage1_times.append(result.timing_breakdown.get('stage1_vehicle_detection', 0))
                stage2_times.append(result.timing_breakdown.get('stage2_plate_localization', 0))
                stage3_times.append(result.timing_breakdown.get('stage3_ocr_recognition', 0))

        latencies = np.array(latencies)

        stats = {
            'total_mean_ms': float(np.mean(latencies)),
            'total_median_ms': float(np.median(latencies)),
            'total_std_ms': float(np.std(latencies)),
            'total_min_ms': float(np.min(latencies)),
            'total_max_ms': float(np.max(latencies)),
            'total_p95_ms': float(np.percentile(latencies, 95)),
            'total_p99_ms': float(np.percentile(latencies, 99)),
            'stage1_mean_ms': float(np.mean(stage1_times)) if stage1_times else 0,
            'stage2_mean_ms': float(np.mean(stage2_times)) if stage2_times else 0,
            'stage3_mean_ms': float(np.mean(stage3_times)) if stage3_times else 0,
            'fps': float(1000.0 / np.mean(latencies)) if np.mean(latencies) > 0 else 0,
            'success_rate': self.timing_stats['successful_runs'] / max(self.timing_stats['total_runs'], 1)
        }

        return stats


def run_pipeline(image_path: str) -> PipelineResult:
    """
    Quick pipeline execution function.

    Args:
        image_path: Path to image file

    Returns:
        PipelineResult
    """
    pipeline = VisionPipeline()
    return pipeline.process_file(image_path)


if __name__ == "__main__":
    # Test the pipeline
    import sys

    if len(sys.argv) > 1:
        test_image = sys.argv[1]
    else:
        # Try to find a test image
        test_candidates = [
            '/app/visionpark_parking_0703/test_plates/AA-12345.jpg',
            '/app/visionpark_parking_0703/test_output.jpg',
        ]
        test_image = None
        for candidate in test_candidates:
            if os.path.exists(candidate):
                test_image = candidate
                break

    if test_image is None:
        print("❌ No test image found. Please provide an image path.")
        sys.exit(1)

    print(f"🧪 Testing pipeline with: {test_image}")

    pipeline = VisionPipeline()
    result = pipeline.process_file(test_image)

    print(f"\n📊 Pipeline Result:")
    print(f"  Success: {result.success}")
    print(f"  Total Time: {result.processing_time_ms:.2f}ms")
    print(f"\n  Timing Breakdown:")
    for stage, time_ms in result.timing_breakdown.items():
        print(f"    {stage}: {time_ms:.2f}ms")

    if result.vehicle:
        print(f"\n  Vehicle: {result.vehicle['class_name']} (conf: {result.vehicle['confidence']:.2f})")

    if result.ocr:
        print(f"\n  OCR Text: {result.ocr['text']}")
        print(f"  Normalized: {result.ocr['normalized_text']}")
        print(f"  OCR Confidence: {result.ocr['confidence']:.2f}")

    if result.validation:
        print(f"\n  Plate Valid: {result.validation.is_valid}")
        print(f"  Plate Type: {result.validation.plate_type}")
        print(f"  Region: {result.validation.region_name} ({result.validation.region_code})")
        print(f"  Normalized Plate: {result.validation.normalized_plate}")
