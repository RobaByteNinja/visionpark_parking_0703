"""
VisionPark 2.0 - Ethiopian Plate Validator (Standalone Module)
Pre-compiled regex patterns for Zero-Trust plate validation.
"""

import re
import time
from typing import Dict, Tuple, Optional, List
from dataclasses import dataclass


@dataclass
class PlateValidationResult:
    """Result of plate validation"""
    is_valid: bool
    plate_type: str
    region_code: Optional[str]
    region_name: Optional[str]
    normalized_plate: str
    confidence: float
    processing_time_ms: float
    errors: List[str]


class EthiopianPlateValidator:
    """
    Ethiopian License Plate Validator with pre-compiled regex patterns.
    Supports Zero-Trust backend validation.
    """
    
    # Ethiopian region codes and names
    REGION_CODES = {
        'AA': 'Addis Ababa',
        'DD': 'Dire Dawa',
        'ET': 'Ethiopia (Federal)',
        'OR': 'Oromia',
        'AM': 'Amhara',
        'TG': 'Tigray',
        'TI': 'Tigray',
        'SO': 'Somali',
        'AF': 'Afar',
        'BG': 'Benishangul-Gumuz',
        'GA': 'Gambela',
        'HR': 'Harari',
        'SD': 'Sidama',
        'SW': 'South West Ethiopia',
        'SN': 'SNNP',
    }
    
    # Pre-compiled regex patterns for performance
    PATTERNS = {
        # Standard plates: AA-12345 (7 chars after normalization)
        'standard': re.compile(r'^[A-Z]{2}[0-9]{5}$'),
        
        # Commercial plates: 3AA1234 (3 prefix + 2 letters + 4 digits)
        'commercial': re.compile(r'^[0-9][A-Z]{2}[0-9]{4}$'),
        
        # Government/Institutional: 011234 (2 digits + 4 digits)
        'government': re.compile(r'^[0-9]{2}[0-9]{4}$'),
        
        # Temporary/Police plates: 6 chars
        'temporary': re.compile(r'^[A-Z0-9]{6}$'),
        
        # Diplomatic: 2-3 digit country code + 4 digits (e.g., 041234)
        'diplomatic': re.compile(r'^(0[1-9]|[1-9][0-9]|1[0-2][0-9]|13[0-2])[0-9]{4}$'),
        
        # Simplified diplomatic check
        'diplomatic_simple': re.compile(r'^[0-9]{2,3}[0-9]{4}$'),
    }
    
    # License type mapping
    LICENSE_TYPES = {
        'standard': ['private', 'taxi', 'commercial'],
        'government': ['government', 'police', 'un', 'au', 'red_cross'],
        'diplomatic': ['temporary', 'diplomatic'],
    }
    
    def __init__(self):
        self.validation_stats = {
            'total_checked': 0,
            'valid': 0,
            'invalid': 0,
        }
    
    def normalize_plate(self, plate_raw: str) -> str:
        """
        Normalize plate string: uppercase, remove non-alphanumeric chars.
        Matches frontend normalization: plate.toUpperCase().replace(/[^A-Z0-9]/g, "")
        """
        if not plate_raw:
            return ""
        return plate_raw.upper().replace(r'[^A-Z0-9]', '').replace('-', '').replace(' ', '')
    
    def detect_region(self, normalized_plate: str) -> Tuple[Optional[str], Optional[str]]:
        """Extract region code from normalized plate"""
        if len(normalized_plate) < 2:
            return None, None
        
        # Check first 2 chars as region code
        code = normalized_plate[:2]
        if code in self.REGION_CODES:
            return code, self.REGION_CODES[code]
        
        # Check for commercial format (3-AA-1234 -> 3AA1234)
        if len(normalized_plate) >= 3:
            code = normalized_plate[1:3]
            if code in self.REGION_CODES:
                return code, self.REGION_CODES[code]
        
        return None, None
    
    def validate_plate(self, plate_raw: str, plate_frontend: Optional[str] = None) -> PlateValidationResult:
        """
        Validate Ethiopian license plate with Zero-Trust backend re-validation.
        
        Args:
            plate_raw: Raw plate string from OCR
            plate_frontend: Plate as received from frontend (for comparison)
            
        Returns:
            PlateValidationResult with validation details
        """
        start_time = time.perf_counter()
        errors = []
        
        self.validation_stats['total_checked'] += 1
        
        # Normalize the plate
        normalized = self.normalize_plate(plate_raw)
        
        if not normalized:
            errors.append("Empty plate after normalization")
            return PlateValidationResult(
                is_valid=False,
                plate_type='invalid',
                region_code=None,
                region_name=None,
                normalized_plate='',
                confidence=0.0,
                processing_time_ms=(time.perf_counter() - start_time) * 1000,
                errors=errors
            )
        
        # Detect region
        region_code, region_name = self.detect_region(normalized)
        
        # Determine plate type and validate
        plate_type = 'unknown'
        is_valid = False
        confidence = 0.0
        
        # Check standard format (AA12345)
        if self.PATTERNS['standard'].match(normalized) and len(normalized) == 7:
            plate_type = 'standard'
            is_valid = True
            confidence = 0.95
        
        # Check commercial format (3AA1234)
        elif self.PATTERNS['commercial'].match(normalized) and len(normalized) == 7:
            plate_type = 'commercial'
            is_valid = True
            confidence = 0.92
        
        # Check diplomatic format
        elif self.PATTERNS['diplomatic'].match(normalized):
            plate_type = 'diplomatic'
            is_valid = True
            confidence = 0.88
            # Extract country code for diplomatic plates
            country_code = int(normalized[:2]) if len(normalized) >= 6 else 0
            if country_code < 1 or country_code > 132:
                is_valid = False
                errors.append(f"Invalid diplomatic country code: {country_code}")
        
        # Check temporary/police format (6 chars)
        elif self.PATTERNS['temporary'].match(normalized) and len(normalized) == 6:
            plate_type = 'temporary'
            is_valid = True
            confidence = 0.85
        
        else:
            errors.append(f"Plate does not match any known pattern: {normalized}")
        
        # Zero-Trust: Compare with frontend value if provided
        if plate_frontend:
            frontend_normalized = self.normalize_plate(plate_frontend)
            if normalized != frontend_normalized:
                errors.append(f"Backend/Frontend mismatch: {normalized} vs {frontend_normalized}")
                is_valid = False
        
        processing_time_ms = (time.perf_counter() - start_time) * 1000
        
        if is_valid:
            self.validation_stats['valid'] += 1
        else:
            self.validation_stats['invalid'] += 1
        
        return PlateValidationResult(
            is_valid=is_valid,
            plate_type=plate_type,
            region_code=region_code,
            region_name=region_name,
            normalized_plate=normalized,
            confidence=confidence,
            processing_time_ms=processing_time_ms,
            errors=errors
        )
    
    def get_stats(self) -> Dict:
        """Get validation statistics"""
        total = self.validation_stats['total_checked']
        valid = self.validation_stats['valid']
        return {
            'total_checked': total,
            'valid': valid,
            'invalid': self.validation_stats['invalid'],
            'accuracy': (valid / total * 100) if total > 0 else 0.0
        }


# Convenience function for quick validation
def validate_plate(plate_raw: str) -> PlateValidationResult:
    """Quick validation without instantiating class"""
    validator = EthiopianPlateValidator()
    return validator.validate_plate(plate_raw)
