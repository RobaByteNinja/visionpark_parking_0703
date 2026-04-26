"""
VisionPark OCR Engine
EasyOCR-based text recognition for Ethiopian license plates.
Supports English and Amharic (Ge'ez) characters with regex validation.
"""

import os
import re
import time
import cv2
import numpy as np
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field
from datetime import datetime
import yaml


@dataclass
class OCRResult:
    """Represents OCR recognition result"""
    text: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # x1, y1, x2, y2
    is_valid: bool
    normalized_text: str
    processing_time_ms: float
    validation_errors: Optional[List[str]] = None


class EthiopianPlateValidator:
    """Validator for Ethiopian license plate formats"""

    # Ethiopian regional codes
    REGIONAL_CODES = {
        'AA': 'Addis Ababa',
        'AB': 'Afar',
        'AM': 'Amhara',
        'BE': 'Benishangul-Gumuz',
        'DD': 'Dire Dawa',
        'GA': 'Gambela',
        'HA': 'Harari',
        'OR': 'Oromia',
        'SN': 'SNNP',
        'SO': 'Somali',
        'TI': 'Tigray',
        'SD': 'Sidama',
        'SW': 'South West Ethiopia'
    }

    # Common OCR errors and corrections for numeric portion
    OCR_CORRECTIONS = {
        'O': '0',  # Letter O to number 0
        'I': '1',  # Letter I to number 1
        'Z': '2',  # Letter Z to number 2
        'S': '5',  # Letter S to number 5
        'B': '8',  # Letter B to number 8
        'G': '6',  # Letter G to number 6
        'Q': '0',  # Letter Q to number 0
        'D': '0',  # Letter D to number 0
    }

    # Reverse corrections for regional codes (numbers that should be letters)
    REGIONAL_CODE_CORRECTIONS = {
        '0': 'O',  # Number 0 to letter O (for regional codes)
        '6': 'G',  # Number 6 to letter G (for regional codes)
    }

    # Plate patterns
    PATTERNS = {
        'standard_strict': r'^[A-Z]{2,3}-[0-9]{4,6}$',
        'standard_flexible': r'^[A-Z]{2,3}[-\s]?[0-9]{4,6}$',
        'diplomatic': r'^[0-9]{2}-[A-Z]{2,3}-[0-9]{1,6}$',
        'government': r'^GOV-[0-9]{4,6}$',
        'taxi': r'^T-[A-Z]{2,3}-[0-9]{4,6}$',
        'police': r'^P-[0-9]{4,6}$',
        'international': r'^IT-[0-9]{4,6}$',
        'cd': r'^CD-[0-9]{4,6}$',
    }

    def __init__(self, min_confidence: float = 0.6, max_edit_distance: int = 2):
        self.min_confidence = min_confidence
        self.max_edit_distance = max_edit_distance
        self.validation_stats = {
            'total_checked': 0,
            'valid': 0,
            'invalid': 0,
            'corrected': 0
        }

    def normalize_text(self, text: str) -> str:
        """Normalize plate text: uppercase, remove spaces, standardize hyphen"""
        if not text:
            return ""

        # Convert to uppercase
        text = text.upper()

        # Remove unwanted characters
        unwanted = ' .,_*#@$%&()[]{}<>/\\|'
        for char in unwanted:
            text = text.replace(char, '')

        # Replace spaces with hyphens
        text = text.replace(' ', '-')

        # Remove multiple consecutive hyphens
        while '--' in text:
            text = text.replace('--', '-')

        # Remove leading/trailing hyphens
        text = text.strip('-')

        return text

    def correct_ocr_errors(self, text: str) -> Tuple[str, List[str]]:
        """
        Apply OCR error corrections with smart regional code handling.
        
        Strategy:
        1. First, try to identify the regional code portion (first 2-3 letters before hyphen/numbers)
        2. Apply reverse corrections to regional codes (0->O, 6->G)
        3. Apply standard corrections to the numeric portion (O->0, G->6)
        """
        corrections = []
        corrected = list(text)
        
        # Find where the numeric portion starts (after regional code and optional hyphen)
        # Pattern: AA-12345 or AA12345
        # Also handle: 0A-12345 (where 0 should be O in regional code)
        numeric_start_idx = None
        hyphen_idx = None
        
        for i, char in enumerate(corrected):
            if char == '-':
                hyphen_idx = i
                numeric_start_idx = i + 1
                break
            elif char.isdigit():
                # Found a digit before hyphen - this might be part of regional code
                # Only mark as numeric start if we've seen at least 2 chars (regional code length)
                if i >= 2:
                    numeric_start_idx = i
                    break
        
        # If no numeric portion found, treat entire text as potential regional code
        if numeric_start_idx is None:
            numeric_start_idx = len(corrected)
        
        # Process regional code portion (before numeric_start_idx)
        # Regional code is typically 2-3 letters at the start
        for i in range(min(numeric_start_idx, len(corrected))):
            char = corrected[i]
            if char in self.REGIONAL_CODE_CORRECTIONS:
                # Apply reverse correction for regional codes
                corrected[i] = self.REGIONAL_CODE_CORRECTIONS[char]
                corrections.append(f"{char}->{self.REGIONAL_CODE_CORRECTIONS[char]}(region)")
        
        # Process numeric portion (from numeric_start_idx onwards)
        for i in range(numeric_start_idx, len(corrected)):
            char = corrected[i]
            if char in self.OCR_CORRECTIONS:
                # Apply standard correction for numeric portion
                corrected[i] = self.OCR_CORRECTIONS[char]
                corrections.append(f"{char}->{self.OCR_CORRECTIONS[char]}(num)")
        
        return ''.join(corrected), corrections

    def validate_regional_code(self, text: str) -> Tuple[bool, str]:
        """Check if text starts with valid regional code"""
        # Extract first 2-3 letters
        match = re.match(r'^([A-Z]{2,3})', text)
        if not match:
            return False, "No regional code found"

        code = match.group(1)
        if code in self.REGIONAL_CODES:
            return True, self.REGIONAL_CODES[code]

        return False, f"Unknown regional code: {code}"

    def validate_format(self, text: str) -> Tuple[bool, str, str]:
        """
        Validate plate format against known patterns.
        Returns: (is_valid, pattern_name, error_message)
        """
        if not text or len(text) < 6:
            return False, "none", "Text too short"

        if len(text) > 12:
            return False, "none", "Text too long"

        # Check each pattern
        for pattern_name, pattern in self.PATTERNS.items():
            if re.match(pattern, text):
                return True, pattern_name, ""

        return False, "none", "Does not match any known pattern"

    def validate(self, text: str, confidence: float = 1.0) -> Tuple[bool, str, List[str]]:
        """
        Full validation pipeline.
        Returns: (is_valid, normalized_text, validation_errors)
        """
        self.validation_stats['total_checked'] += 1
        errors = []

        # Check confidence
        if confidence < self.min_confidence:
            errors.append(f"Low confidence: {confidence:.2f} < {self.min_confidence}")

        # Normalize
        normalized = self.normalize_text(text)
        if not normalized:
            errors.append("Empty text after normalization")
            return False, "", errors

        # Apply OCR corrections
        corrected, corrections = self.correct_ocr_errors(normalized)
        if corrections:
            self.validation_stats['corrected'] += 1
            normalized = corrected

        # Validate format
        is_valid, pattern_name, error = self.validate_format(normalized)
        if error:
            errors.append(error)

        # Validate regional code (for standard plates)
        if pattern_name == 'standard_strict' or pattern_name == 'standard_flexible':
            valid_region, region_msg = self.validate_regional_code(normalized)
            if not valid_region:
                errors.append(region_msg)

        if is_valid and not errors:
            self.validation_stats['valid'] += 1
        else:
            self.validation_stats['invalid'] += 1

        return is_valid, normalized, errors

    def get_stats(self) -> Dict:
        """Get validation statistics"""
        return self.validation_stats.copy()


class OCREngine:
    """
    EasyOCR-based OCR engine for Ethiopian license plates.
    Supports English and Amharic (Ge'ez) characters.
    """

    def __init__(
        self,
        languages: List[str] = None,
        gpu: bool = False,
        min_confidence: float = 0.6,
        use_validator: bool = True,
        contrast_enhancement: bool = True
    ):
        """
        Initialize OCR engine.

        Args:
            languages: List of language codes ['en', 'am'] for English/Amharic
            gpu: Use GPU for inference
            min_confidence: Minimum confidence threshold
            use_validator: Enable plate format validation
            contrast_enhancement: Apply contrast enhancement preprocessing
        """
        self.languages = languages or ['en']  # Note: 'am' (Amharic) not supported by EasyOCR
        self.gpu = gpu and self._check_gpu()
        self.min_confidence = min_confidence
        self.use_validator = use_validator
        self.contrast_enhancement = contrast_enhancement

        # Initialize validator
        self.validator = EthiopianPlateValidator(min_confidence=min_confidence) if use_validator else None

        # Initialize EasyOCR reader
        self.reader = None
        self._init_reader()

        # Performance tracking
        self.inference_times = []
        self.preprocess_times = []
        self.total_recognitions = 0

    def _check_gpu(self) -> bool:
        """Check if GPU is available"""
        try:
            import torch
            return torch.cuda.is_available()
        except ImportError:
            return False

    def _init_reader(self):
        """Initialize EasyOCR reader"""
        try:
            import easyocr
            print(f"📝 Initializing EasyOCR with languages: {self.languages}")
            self.reader = easyocr.Reader(
                self.languages,
                gpu=self.gpu,
                verbose=False
            )
            print(f"✅ EasyOCR initialized (GPU: {self.gpu})")
        except ImportError:
            raise ImportError("EasyOCR not installed. Run: pip install easyocr")
        except Exception as e:
            print(f"⚠️ EasyOCR initialization warning: {e}")
            raise

    def preprocess(self, image: np.ndarray) -> np.ndarray:
        """
        Preprocess image for OCR.

        Args:
            image: Input image (BGR format)

        Returns:
            Preprocessed image
        """
        start_time = time.time()

        # Ensure image is not empty
        if image is None or image.size == 0:
            return image

        # Convert to grayscale if needed
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()

        # Resize if too small (OCR works better with larger text)
        h, w = gray.shape[:2]
        min_height = 64
        if h < min_height:
            scale = min_height / h
            new_w = int(w * scale)
            new_h = int(h * scale)
            gray = cv2.resize(gray, (new_w, new_h), interpolation=cv2.INTER_CUBIC)

        # Apply contrast enhancement
        if self.contrast_enhancement:
            # CLAHE
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            gray = clahe.apply(gray)

            # Denoise
            gray = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)

        # Normalize
        gray = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)

        # Convert back to BGR for EasyOCR
        processed = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

        preprocess_time = (time.time() - start_time) * 1000
        self.preprocess_times.append(preprocess_time)
        if len(self.preprocess_times) > 100:
            self.preprocess_times.pop(0)

        return processed

    def recognize(self, image: np.ndarray) -> List[OCRResult]:
        """
        Recognize text in image.

        Args:
            image: Input image (BGR format), typically a cropped plate

        Returns:
            List of OCRResult objects
        """
        start_time = time.time()

        # Preprocess
        processed = self.preprocess(image)

        # Run OCR
        inference_start = time.time()

        if self.reader is None:
            raise RuntimeError("OCR reader not initialized")

        # EasyOCR readtext returns: [(bbox, text, confidence), ...]
        results = self.reader.readtext(processed)

        inference_time = (time.time() - inference_start) * 1000

        # Parse results
        ocr_results = []
        for result in results:
            bbox, text, confidence = result

            # Convert bbox format
            # EasyOCR returns [[x1,y1], [x2,y1], [x2,y2], [x1,y2]]
            x1 = int(min(p[0] for p in bbox))
            y1 = int(min(p[1] for p in bbox))
            x2 = int(max(p[0] for p in bbox))
            y2 = int(max(p[1] for p in bbox))

            # Validate if enabled
            is_valid = True
            normalized_text = text
            errors = []

            if self.validator:
                is_valid, normalized_text, errors = self.validator.validate(text, confidence)

            total_time = (time.time() - start_time) * 1000

            ocr_result = OCRResult(
                text=text,
                confidence=confidence,
                bbox=(x1, y1, x2, y2),
                is_valid=is_valid,
                normalized_text=normalized_text,
                processing_time_ms=total_time,
                validation_errors=errors
            )
            ocr_results.append(ocr_result)

        # Track performance
        self.inference_times.append(inference_time)
        if len(self.inference_times) > 100:
            self.inference_times.pop(0)
        self.total_recognitions += len(ocr_results)

        return ocr_results

    def recognize_plate(self, plate_image: np.ndarray) -> Optional[OCRResult]:
        """
        Recognize license plate text (returns best result).

        Args:
            plate_image: Cropped plate image

        Returns:
            Best OCRResult or None
        """
        results = self.recognize(plate_image)

        if not results:
            return None

        # Sort by confidence and validity
        # Valid results first, then by confidence
        results.sort(key=lambda r: (not r.is_valid, -r.confidence))

        return results[0]

    def get_performance_stats(self) -> Dict[str, float]:
        """Get OCR performance statistics"""
        stats = {
            'avg_latency_ms': 0.0,
            'avg_preprocess_ms': 0.0,
            'avg_inference_ms': 0.0,
            'fps': 0.0,
            'total_recognitions': self.total_recognitions
        }

        if self.inference_times:
            avg_latency = sum(self.inference_times) / len(self.inference_times)
            stats['avg_latency_ms'] = round(avg_latency, 2)
            stats['fps'] = round(1000.0 / avg_latency, 2) if avg_latency > 0 else 0.0

        if self.preprocess_times:
            avg_preprocess = sum(self.preprocess_times) / len(self.preprocess_times)
            stats['avg_preprocess_ms'] = round(avg_preprocess, 2)
            stats['avg_inference_ms'] = round(stats['avg_latency_ms'] - avg_preprocess, 2)

        if self.validator:
            stats['validation'] = self.validator.get_stats()

        return stats

    def visualize(
        self,
        image: np.ndarray,
        results: List[OCRResult],
        show_invalid: bool = True
    ) -> np.ndarray:
        """
        Visualize OCR results on image.

        Args:
            image: Input image
            results: List of OCRResult objects
            show_invalid: Show invalid results in different color

        Returns:
            Annotated image
        """
        output = image.copy()

        for result in results:
            x1, y1, x2, y2 = result.bbox

            # Color based on validity
            if result.is_valid:
                color = (0, 255, 0)  # Green
                label = f"{result.normalized_text} ({result.confidence:.2f})"
            else:
                color = (0, 0, 255) if show_invalid else (128, 128, 128)
                label = f"{result.text} ({result.confidence:.2f}) INVALID"

            # Draw bounding box
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)

            # Draw label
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
        Benchmark OCR latency.

        Args:
            image: Test image
            num_runs: Number of benchmark runs

        Returns:
            Benchmark statistics
        """
        print(f"Running OCR benchmark with {num_runs} iterations...")

        latencies = []
        for i in range(num_runs):
            start = time.time()
            self.recognize(image)
            latencies.append((time.time() - start) * 1000)

        latencies = np.array(latencies)

        return {
            'mean_ms': float(np.mean(latencies)),
            'median_ms': float(np.median(latencies)),
            'std_ms': float(np.std(latencies)),
            'min_ms': float(np.min(latencies)),
            'max_ms': float(np.max(latencies)),
            'p95_ms': float(np.percentile(latencies, 95)),
            'p99_ms': float(np.percentile(latencies, 99)),
            'fps': float(1000.0 / np.mean(latencies))
        }


def recognize_text(
    image: np.ndarray,
    languages: List[str] = None,
    min_confidence: float = 0.6
) -> List[OCRResult]:
    """
    Quick text recognition function.

    Args:
        image: Input image
        languages: Language codes ['en', 'am']
        min_confidence: Minimum confidence threshold

    Returns:
        List of OCRResult objects
    """
    engine = OCREngine(
        languages=languages,
        min_confidence=min_confidence
    )
    return engine.recognize(image)


def recognize_plate_text(
    plate_image: np.ndarray,
    min_confidence: float = 0.6
) -> Optional[OCRResult]:
    """
    Quick plate text recognition function.

    Args:
        plate_image: Cropped plate image
        min_confidence: Minimum confidence threshold

    Returns:
        Best OCRResult or None
    """
    engine = OCREngine(
        min_confidence=min_confidence
    )
    return engine.recognize_plate(plate_image)


if __name__ == "__main__":
    # Test the OCR engine
    print("Testing OCREngine...")
    
    # Create a test image with text (simulated plate)
    test_image = np.ones((100, 300, 3), dtype=np.uint8) * 255
    cv2.putText(
        test_image,
        "AA-12345",
        (20, 70),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.5,
        (0, 0, 0),
        3
    )
    
    # Initialize engine
    engine = OCREngine(languages=['en'])
    
    # Run recognition
    results = engine.recognize(test_image)
    
    print(f"Found {len(results)} text region(s)")
    for r in results:
        print(f"  Text: {r.text}")
        print(f"  Normalized: {r.normalized_text}")
        print(f"  Valid: {r.is_valid}")
        print(f"  Confidence: {r.confidence:.2f}")
        print(f"  Processing time: {r.processing_time_ms:.2f}ms")
    
    print(f"\nPerformance: {engine.get_performance_stats()}")
    
    # Run benchmark
    benchmark_stats = engine.benchmark(test_image, num_runs=10)
    print(f"\nBenchmark (10 runs):")
    for key, value in benchmark_stats.items():
        print(f"  {key}: {value:.2f}")
    
    print("✅ OCREngine test complete!")
