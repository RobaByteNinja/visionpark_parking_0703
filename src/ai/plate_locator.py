"""
VisionPark Plate Locator
YOLOv8n-based license plate localization with CLAHE preprocessing
for Ethiopian license plates.
"""

import os
import time
import cv2
import numpy as np
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class PlateDetection:
    """Represents a detected license plate"""
    bbox: Tuple[int, int, int, int]  # x1, y1, x2, y2
    confidence: float
    class_id: int
    class_name: str
    timestamp: datetime
    processing_time_ms: float


class PlateLocator:
    """
    YOLOv8n-based license plate locator with CLAHE preprocessing.
    Optimized for Ethiopian license plates.
    """

    CLASS_NAMES = ['license_plate']

    def __init__(
        self,
        model_path: str = None,
        confidence_threshold: float = 0.5,
        iou_threshold: float = 0.45,
        imgsz: int = 256,
        use_clahe: bool = True,
        clahe_clip_limit: float = 2.0,
        clahe_grid_size: Tuple[int, int] = (8, 8)
    ):
        """
        Initialize the plate locator.

        Args:
            model_path: Path to model file (.pt or .onnx)
            confidence_threshold: Detection confidence threshold
            iou_threshold: NMS IoU threshold
            imgsz: Input image size
            use_clahe: Enable CLAHE preprocessing
            clahe_clip_limit: CLAHE clip limit
            clahe_grid_size: CLAHE grid size (tiles)
        """
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.imgsz = imgsz
        self.use_clahe = use_clahe
        self.clahe_clip_limit = clahe_clip_limit
        self.clahe_grid_size = clahe_grid_size

        # Set default model path
        if model_path is None:
            model_path = '/app/visionpark_parking_0703/models/plate_locator/best.onnx'

        self.model_path = model_path

        # Initialize CLAHE
        if self.use_clahe:
            self.clahe = cv2.createCLAHE(
                clipLimit=self.clahe_clip_limit,
                tileGridSize=self.clahe_grid_size
            )
        else:
            self.clahe = None

        # Initialize model
        self._init_model()

        # Performance tracking
        self.inference_times = []
        self.preprocess_times = []
        self.total_detections = 0

    def _init_model(self):
        """Initialize the detection model"""
        from ultralytics import YOLO

        if os.path.exists(self.model_path):
            self.model = YOLO(self.model_path)
            print(f"✅ Loaded plate locator model: {self.model_path}")
        else:
            # Fallback to PT model if ONNX not found
            pt_path = '/app/visionpark_parking_0703/runs/detect/plate_train/weights/best.pt'
            if os.path.exists(pt_path):
                self.model = YOLO(pt_path)
                print(f"✅ Loaded plate locator model (PT): {pt_path}")
            else:
                raise FileNotFoundError(f"Plate locator model not found at {self.model_path}")

    def preprocess(self, image: np.ndarray) -> np.ndarray:
        """
        Apply CLAHE preprocessing to enhance plate visibility.

        Args:
            image: Input image (BGR format)

        Returns:
            Preprocessed image
        """
        if not self.use_clahe or self.clahe is None:
            return image

        # Convert to LAB color space for better contrast enhancement
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)

        # Apply CLAHE to L channel
        l_enhanced = self.clahe.apply(l)

        # Merge back
        lab_enhanced = cv2.merge([l_enhanced, a, b])

        # Convert back to BGR
        enhanced = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2BGR)

        return enhanced

    def detect(self, image: np.ndarray) -> List[PlateDetection]:
        """
        Detect license plates in an image.

        Args:
            image: Input image (BGR format), typically a vehicle crop

        Returns:
            List of PlateDetection objects
        """
        start_time = time.time()

        # Preprocess
        preprocess_start = time.time()
        processed_image = self.preprocess(image)
        preprocess_time = (time.time() - preprocess_start) * 1000
        self.preprocess_times.append(preprocess_time)

        # Run YOLO inference
        inference_start = time.time()
        results = self.model(
            processed_image,
            imgsz=self.imgsz,
            verbose=False,
            conf=self.confidence_threshold,
            iou=self.iou_threshold
        )
        inference_time = (time.time() - inference_start) * 1000

        # Parse detections
        detections = []
        for r in results:
            boxes = r.boxes
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])

                detection = PlateDetection(
                    bbox=(x1, y1, x2, y2),
                    confidence=conf,
                    class_id=cls_id,
                    class_name=self.CLASS_NAMES[cls_id] if cls_id < len(self.CLASS_NAMES) else 'unknown',
                    timestamp=datetime.now(),
                    processing_time_ms=inference_time + preprocess_time
                )
                detections.append(detection)

        # Track performance
        total_time = (time.time() - start_time) * 1000
        self.inference_times.append(total_time)
        if len(self.inference_times) > 100:
            self.inference_times.pop(0)
        if len(self.preprocess_times) > 100:
            self.preprocess_times.pop(0)
        self.total_detections += len(detections)

        return detections

    def get_performance_stats(self) -> Dict[str, float]:
        """Get detection performance statistics"""
        stats = {
            'avg_latency_ms': 0.0,
            'avg_preprocess_ms': 0.0,
            'avg_inference_ms': 0.0,
            'fps': 0.0,
            'total_detections': self.total_detections
        }

        if self.inference_times:
            avg_latency = sum(self.inference_times) / len(self.inference_times)
            stats['avg_latency_ms'] = round(avg_latency, 2)
            stats['fps'] = round(1000.0 / avg_latency, 2) if avg_latency > 0 else 0.0

        if self.preprocess_times:
            avg_preprocess = sum(self.preprocess_times) / len(self.preprocess_times)
            stats['avg_preprocess_ms'] = round(avg_preprocess, 2)
            # Inference time is total minus preprocess
            stats['avg_inference_ms'] = round(stats['avg_latency_ms'] - avg_preprocess, 2)

        return stats

    def crop_plate(self, image: np.ndarray, bbox: Tuple[int, int, int, int]) -> np.ndarray:
        """
        Crop the plate region from the image.

        Args:
            image: Input image
            bbox: (x1, y1, x2, y2) bounding box

        Returns:
            Cropped plate image
        """
        x1, y1, x2, y2 = bbox
        # Ensure bounds
        h, w = image.shape[:2]
        x1 = max(0, x1)
        y1 = max(0, y1)
        x2 = min(w, x2)
        y2 = min(h, y2)

        return image[y1:y2, x1:x2]

    def visualize(
        self,
        image: np.ndarray,
        detections: List[PlateDetection],
        show_confidence: bool = True
    ) -> np.ndarray:
        """
        Visualize detections on image.

        Args:
            image: Input image
            detections: List of PlateDetection objects
            show_confidence: Show confidence scores

        Returns:
            Annotated image
        """
        output = image.copy()

        for det in detections:
            x1, y1, x2, y2 = det.bbox

            # Draw bounding box (green for plates)
            color = (0, 255, 0)
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)

            # Draw label
            if show_confidence:
                label = f"{det.class_name} {det.confidence:.2f}"
            else:
                label = det.class_name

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

        return output

    def benchmark(self, image: np.ndarray, num_runs: int = 100) -> Dict[str, float]:
        """
        Benchmark the model latency.

        Args:
            image: Test image
            num_runs: Number of benchmark runs

        Returns:
            Benchmark statistics
        """
        print(f"Running benchmark with {num_runs} iterations...")

        latencies = []
        for _ in range(num_runs):
            start = time.time()
            self.detect(image)
            latencies.append((time.time() - start) * 1000)

        latencies = np.array(latencies)

        stats = {
            'mean_ms': float(np.mean(latencies)),
            'median_ms': float(np.median(latencies)),
            'std_ms': float(np.std(latencies)),
            'min_ms': float(np.min(latencies)),
            'max_ms': float(np.max(latencies)),
            'p95_ms': float(np.percentile(latencies, 95)),
            'p99_ms': float(np.percentile(latencies, 99)),
            'fps': float(1000.0 / np.mean(latencies))
        }

        return stats


def detect_plates(
    image: np.ndarray,
    model_path: str = None,
    confidence: float = 0.5,
    use_clahe: bool = True
) -> List[PlateDetection]:
    """
    Quick plate detection function.

    Args:
        image: Input image (BGR format)
        model_path: Path to model
        confidence: Confidence threshold
        use_clahe: Enable CLAHE preprocessing

    Returns:
        List of PlateDetection objects
    """
    locator = PlateLocator(
        model_path=model_path,
        confidence_threshold=confidence,
        use_clahe=use_clahe
    )
    return locator.detect(image)


if __name__ == "__main__":
    # Test the plate locator
    print("Testing PlateLocator...")

    # Create a test image (simulated vehicle crop)
    test_image = np.random.randint(0, 255, (256, 256, 3), dtype=np.uint8)

    # Initialize locator
    locator = PlateLocator()

    # Run detection
    detections = locator.detect(test_image)

    print(f"Found {len(detections)} plate(s)")
    print(f"Performance: {locator.get_performance_stats()}")

    # Run benchmark
    benchmark_stats = locator.benchmark(test_image, num_runs=10)
    print(f"\nBenchmark (10 runs):")
    for key, value in benchmark_stats.items():
        print(f"  {key}: {value:.2f}")

    print("✅ PlateLocator test complete!")
