# VisionPark 2.0 - Vehicle Registration Blueprint

> Complete specification for Ethiopian vehicle registration data model, license types, categories, regions, and plate validation rules.

---

## 📋 Table of Contents

1. [Overview](#overview)
2. [License Types](#license-types)
3. [Vehicle Categories](#vehicle-categories)
4. [Region Codes](#region-codes)
5. [Plate Patterns](#plate-patterns)
6. [Diplomatic Codes](#diplomatic-codes)
7. [Data Schema](#data-schema)
8. [Validation Rules](#validation-rules)
9. [Chapa Integration](#chapa-integration)
10. [API Examples](#api-examples)

---

## 🎯 Overview

The Vehicle Registration Blueprint defines the complete data model for Ethiopian vehicle registration within VisionPark 2.0. This specification ensures consistent handling of license plates across all system components.

### Key Components

| Component | Description | File Location |
|-----------|-------------|---------------|
| License Types | Classification of vehicle licenses | `config/performance.yaml` |
| Vehicle Categories | Vehicle type classifications | `config/performance.yaml` |
| Region Codes | Ethiopian regional mappings | `config/ethiopian_plates.yaml` |
| Plate Patterns | Regex validation patterns | `config/performance.yaml` |
| Diplomatic Codes | Country code mappings | `ai_service/app/main.py` |

---

## 📄 License Types

### Standard License Types

| Code | Name | Pattern | Example | Color |
|------|------|---------|---------|-------|
| `private` | Private Vehicle | `^[A-Z]{2}-[0-9]{5}$` | AA-12345 | White |
| `taxi` | Taxi | `^[A-Z]{2}-[0-9]{5}$` | AA-12345 | Yellow |
| `commercial` | Commercial | `^[0-9]-[A-Z]{2}-[0-9]{4}$` | 3-AA-1234 | Yellow |
| `government` | Government | `^[0-9]{2}-[0-9]{4}$` | 01-1234 | Red |
| `police` | Police | `^[A-Z0-9]{6}$` | POLICE | Blue |
| `diplomatic` | Diplomatic | `^CD-[0-9]{3}$` | CD-123 | Blue |
| `un` | UN Vehicle | `^UN-[0-9]{4}$` | UN-1234 | Blue |
| `au` | African Union | `^AU-[0-9]{4}$` | AU-1234 | Blue |
| `red_cross` | Red Cross | `^RC-[0-9]{4}$` | RC-1234 | Red |
| `temporary` | Temporary | `^[A-Z0-9]{6}$` | TEMP12 | White |
| `motorcycle` | Motorcycle | `^M[A-Z]-[0-9]{4}$` | MA-1234 | White |

### License Type Detection Logic

```python
# ai_service/app/main.py
class VehicleRegistrationBlueprint:
    LICENSE_TYPES = {
        "private": {"name": "Private Vehicle", "color": "white"},
        "taxi": {"name": "Taxi", "color": "yellow"},
        "commercial": {"name": "Commercial", "color": "yellow"},
        "government": {"name": "Government", "color": "red"},
        "police": {"name": "Police", "color": "blue"},
        "un": {"name": "UN Vehicle", "color": "blue"},
        "au": {"name": "African Union", "color": "blue"},
        "red_cross": {"name": "Red Cross", "color": "red"},
        "temporary": {"name": "Temporary", "color": "white"},
        "diplomatic": {"name": "Diplomatic", "color": "blue"}
    }
    
    def _detect_license_type(self, plate_normalized: str, fmt: str) -> str:
        """Auto-detect license type from plate pattern"""
        if fmt == "diplomatic":
            return "diplomatic"
        elif fmt == "un":
            return "un"
        elif fmt == "government":
            return "government"
        elif fmt == "commercial":
            return "commercial"
        elif fmt == "motorcycle":
            return "private"  # Motorcycles use private plates
        else:
            return "private"
```

---

## 🚗 Vehicle Categories

### Category Classifications

| Code | Name | Icon | Description |
|------|------|------|-------------|
| `pt_12` | Public Transport (1-2 seats) | 🚌 | Small buses |
| `pt_24` | Public Transport (2-4 seats) | 🚐 | Minibuses |
| `pt_25plus` | Public Transport (25+ seats) | 🚍 | Large buses |
| `bicycle` | Bicycle | 🚲 | Non-motorized |
| `motorcycle` | Motorcycle | 🏍️ | Two-wheeler |
| `tuk_tuk` | Tuk-Tuk | 🛺 | Three-wheeler |
| `df_35` | Dry Freight (3.5t) | 🚚 | Small trucks |
| `df_70` | Dry Freight (7.0t) | 🚛 | Medium trucks |
| `df_71plus` | Dry Freight (7t+) | 🚛 | Heavy trucks |
| `lc_28` | Liquid Cargo (28kL) | 🛢️ | Tanker small |
| `lc_28plus` | Liquid Cargo (28kL+) | 🛢️ | Tanker large |
| `mach_5t` | Machinery (5t) | 🏗️ | Light machinery |
| `mach_10t` | Machinery (10t) | 🏗️ | Medium machinery |
| `mach_10tplus` | Machinery (10t+) | 🏗️ | Heavy machinery |

### Category Mapping

```yaml
# config/performance.yaml
vehicle_categories:
  # Public Transport
  pt_12:
    name: "Public Transport (1-2 seats)"
    icon: "🚌"
  pt_24:
    name: "Public Transport (2-4 seats)"
    icon: "🚐"
  pt_25plus:
    name: "Public Transport (25+ seats)"
    icon: "🚍"
  
  # Two Wheelers
  bicycle:
    name: "Bicycle"
    icon: "🚲"
  motorcycle:
    name: "Motorcycle"
    icon: "🏍️"
  tuk_tuk:
    name: "Tuk-Tuk"
    icon: "🛺"
  
  # Dry Freight
  df_35:
    name: "Dry Freight (3.5t)"
    icon: "🚚"
  df_70:
    name: "Dry Freight (7.0t)"
    icon: "🚛"
  df_71plus:
    name: "Dry Freight (7t+)"
    icon: "🚛"
  
  # Liquid Cargo
  lc_28:
    name: "Liquid Cargo (28kL)"
    icon: "🛢️"
  lc_28plus:
    name: "Liquid Cargo (28kL+)"
    icon: "🛢️"
  
  # Machineries
  mach_5t:
    name: "Machinery (5t)"
    icon: "🏗️"
  mach_10t:
    name: "Machinery (10t)"
    icon: "🏗️"
  mach_10tplus:
    name: "Machinery (10t+)"
    icon: "🏗️"
```

### Vehicle Category Detection

```python
# Vehicle category inferred from:
# 1. Vehicle detection class (car, truck, motorcycle, bus)
# 2. License type (motorcycle plates)
# 3. Manual override from operator

def detect_vehicle_category(vehicle_class: str, license_type: str) -> str:
    """Detect vehicle category from detection and license"""
    if license_type == "motorcycle" or vehicle_class == "motorcycle":
        return "motorcycle"
    elif vehicle_class == "truck":
        return "df_35"  # Default to smallest truck category
    elif vehicle_class == "bus":
        return "pt_24"  # Default to minibus
    else:
        return "car"  # Default private vehicle
```

---

## 🌍 Region Codes

### Ethiopian Region Mapping

| Code | Name | Type | Population (est.) |
|------|------|------|---------------------|
| `AA` | Addis Ababa | Federal City | 5M+ |
| `DD` | Dire Dawa | Federal City | 500K |
| `OR` | Oromia | Regional | 35M+ |
| `AM` | Amhara | Regional | 25M+ |
| `TG` | Tigray | Regional | 6M |
| `SO` | Somali | Regional | 6M |
| `AF` | Afar | Regional | 2M |
| `BG` | Benishangul-Gumuz | Regional | 1M |
| `GA` | Gambela | Regional | 500K |
| `HR` | Harari | Regional | 250K |
| `SD` | Sidama | Regional | 3M |
| `SW` | South West Ethiopia | Regional | 2M |
| `SN` | SNNP | Regional | 15M |
| `ET` | Ethiopia (Federal) | National | - |

### Region Code Detection

```python
# ai_service/app/main.py
class VehicleRegistrationBlueprint:
    REGION_CODES = {
        "ET": "Ethiopia",
        "AA": "Addis Ababa",
        "DD": "Dire Dawa",
        "OR": "Oromia",
        "AM": "Amhara",
        "TG": "Tigray",
        "SO": "Somali",
        "AF": "Afar",
        "BG": "Benishangul-Gumuz",
        "GA": "Gambela",
        "HR": "Harari",
        "SD": "Sidama",
        "SW": "South West Ethiopia",
        "SN": "SNNP"
    }
    
    def _detect_region(self, plate_normalized: str, result: Dict):
        """Detect region from plate"""
        # Standard format: AA12345 -> AA
        if len(plate_normalized) >= 7:
            region_code = plate_normalized[:2]
            if region_code in self._region_cache:
                result["region_code"] = region_code
                result["region_name"] = self._region_cache[region_code]
```

### Region Code Examples

| Plate | Region Code | Region Name | License Type |
|-------|-------------|-------------|--------------|
| AA-12345 | AA | Addis Ababa | Private |
| OR-54321 | OR | Oromia | Private |
| 3-AA-1234 | AA | Addis Ababa | Commercial |
| 5-OR-5678 | OR | Oromia | Commercial |
| CD-089 | - | International | Diplomatic |
| UN-1234 | - | International | UN |

---

## 🔢 Plate Patterns

### Pre-compiled Regex Patterns

```python
# ai_service/app/main.py
class VehicleRegistrationBlueprint:
    """Vehicle Registration Blueprint with pre-compiled regex patterns"""
    
    # Pre-compiled regex patterns for performance
    REGEX_PATTERNS = {
        "standard": re.compile(r"^[A-Z]{2}[0-9]{5}$"),           # AA12345
        "commercial": re.compile(r"^[0-9][A-Z]{2}[0-9]{4}$"),    # 3AA1234
        "government": re.compile(r"^[0-9]{6}$"),                # 011234
        "diplomatic": re.compile(r"^CD[0-9]{3}$"),              # CD123
        "un": re.compile(r"^UN[0-9]{4}$"),                       # UN1234
        "motorcycle": re.compile(r"^M[A-Z][0-9]{4}$"),          # MA1234
        "temporary": re.compile(r"^[A-Z0-9]{6}$"),              # TEMP12
        "police": re.compile(r"^[A-Z0-9]{6}$"),                # POLICE
    }
    
    DIPLOMATIC_COUNTRY_PATTERN = re.compile(r"^(0[1-9]|[1-9][0-9]|1[0-2][0-9]|13[0-2])$")
```

### Pattern Details

#### Standard Plates

```yaml
# config/performance.yaml
regex_patterns:
  standard:
    pattern: "^[A-Z]{2}-[0-9]{5}$"
    normalized_pattern: "^[A-Z]{2}[0-9]{5}$"
    example: "AA-12345"
    normalized_example: "AA12345"
    description: "Private vehicles, taxis"
    
  commercial:
    pattern: "^[0-9]-[A-Z]{2}-[0-9]{4}$"
    normalized_pattern: "^[0-9][A-Z]{2}[0-9]{4}$"
    example: "3-AA-1234"
    normalized_example: "3AA1234"
    description: "Commercial vehicles with load class"
    
  government:
    pattern: "^[0-9]{2}-[0-9]{4}$"
    normalized_pattern: "^[0-9]{6}$"
    example: "01-1234"
    normalized_example: "011234"
    description: "Government vehicles"
    
  diplomatic:
    pattern: "^CD-[0-9]{3}$"
    normalized_pattern: "^CD[0-9]{3}$"
    example: "CD-123"
    normalized_example: "CD123"
    description: "Diplomatic missions"
    country_code_pattern: "^(0[1-9]|[1-9][0-9]|1[0-2][0-9]|13[0-2])$"
    
  un:
    pattern: "^UN-[0-9]{4}$"
    normalized_pattern: "^UN[0-9]{4}$"
    example: "UN-1234"
    normalized_example: "UN1234"
    description: "United Nations vehicles"
    
  motorcycle:
    pattern: "^M[A-Z]-[0-9]{4}$"
    normalized_pattern: "^M[A-Z][0-9]{4}$"
    example: "MA-1234"
    normalized_example: "MA1234"
    description: "Motorcycles"
```

### Normalization Rules

```python
def normalize_plate(self, plate_raw: str) -> str:
    """Normalize plate: uppercase, remove non-alphanumeric except hyphen"""
    if not plate_raw:
        return ""
    # Frontend normalization: toUpperCase().replace(/[^A-Z0-9]/g, "")
    return plate_raw.upper().replace("-", "").replace(" ", "")
```

| Input | Normalized | Valid |
|-------|------------|-------|
| `AA-12345` | `AA12345` | ✅ |
| `aa-12345` | `AA12345` | ✅ |
| `AA 12345` | `AA12345` | ✅ |
| `AA-1234` | `AA1234` | ❌ (too short) |
| `AAA-12345` | `AAA12345` | ❌ (too many letters) |

---

## 🌐 Diplomatic Codes

### Country Code Range

Diplomatic plates use codes **01-132** representing different countries.

```python
# ai_service/app/main.py
def _get_country_name(self, code: str) -> str:
    """Get diplomatic country name from code"""
    country_map = {
        "01": "Italy",
        "02": "France",
        "03": "UK",
        "04": "USA",
        "05": "Belgium",
        "06": "Turkey",
        "07": "Egypt",
        "08": "Greece",
        "09": "Czech Republic",
        "10": "Russia",
        "28": "Somalia",
        "29": "Iran",
        "30": "Nigeria",
        "31": "Malawi",
        "32": "Senegal",
        "33": "Democratic Republic of Congo",
        "52": "Sierra Leone",
        "53": "Rwanda",
        "54": "Guinea",
        "56": "China",
        "58": "Uganda",
        "59": "Argentina",
        "64": "Romania",
        "66": "Cuba",
        "67": "Niger",
        "80": "Sahrawi Arab Democratic Republic",
        "81": "Palestinian Authority",
        "82": "Angola",
        "103": "Mauritania",
        "104": "Ukraine",
        "105": "Denmark",
        "106": "Swaziland",
        "107": "Brazil",
        "121": "Ecuador",
        "122": "Azerbaijan",
        "123": "Chile",
        "124": "Fiji",
        "125": "Bangladesh",
        "126": "Uruguay",
        "127": "Sri Lanka",
        "128": "Jordan",
        "129": "Oman"
    }
    return country_map.get(code, f"Country-{code}")
```

### Diplomatic Plate Examples

| Plate | Country Code | Country Name |
|-------|--------------|--------------|
| CD-001 | 001 | Italy |
| CD-004 | 004 | USA |
| CD-028 | 028 | Somalia |
| CD-056 | 056 | China |
| CD-089 | 089 | Unknown (Generic) |
| CD-104 | 104 | Ukraine |
| CD-129 | 129 | Oman |

---

## 📊 Data Schema

### VehicleRegistrationBlueprint Dataclass

```python
# src/sync/node_client.py
@dataclass
class VehicleRegistrationBlueprint:
    """
    Vehicle Registration Blueprint with Ethiopian plate support.
    
    Fields:
    - license_plate: Normalized license plate number
    - license_type: Type of license (PRIVATE, COMMERCIAL, GOVERNMENT, etc.)
    - vehicle_category: Vehicle category (CAR, SUV, TRUCK, etc.)
    - region_code: Ethiopian region code (AA, OR, AM, etc.)
    - region_name: Full region name
    - entry_timestamp: When vehicle entered
    - exit_timestamp: When vehicle exited
    - parking_spot_id: Assigned parking spot
    - confidence_scores: Detection confidence scores
    """
    license_plate: str
    license_type: str = "PRIVATE"
    vehicle_category: str = "CAR"
    region_code: Optional[str] = None
    region_name: Optional[str] = None
    entry_timestamp: Optional[str] = None
    exit_timestamp: Optional[str] = None
    parking_spot_id: Optional[str] = None
    confidence_scores: Dict[str, float] = field(default_factory=dict)
```

### SyncEvent Dataclass

```python
# src/sync/node_client.py
@dataclass
class SyncEvent:
    """
    Standardized sync event for VisionPark 2.0
    Supports all 6 event types with Vehicle Registration Blueprint
    """
    event_type: str
    event_id: str
    timestamp: str
    vehicle_id: Optional[str] = None
    zone_id: Optional[str] = None
    spot_id: Optional[str] = None
    status: Optional[str] = None
    plate_number: Optional[str] = None
    plate_confidence: float = 0.0
    vehicle_type: str = "unknown"
    confidence: float = 0.0
    processing_time_ms: float = 0.0
    duration_minutes: Optional[float] = None
    fee_amount: Optional[float] = None
    currency: str = "ETB"
    transaction_id: Optional[str] = None
    payment_method: Optional[str] = None
    provider: Optional[str] = None
    # Vehicle Registration Blueprint
    vehicle_registration: Optional[VehicleRegistrationBlueprint] = None
```

### JSON Schema

```json
{
  "vehicle_registration": {
    "license_plate": "AA-12345",
    "license_type": "PRIVATE",
    "vehicle_category": "CAR",
    "region_code": "AA",
    "region_name": "Addis Ababa",
    "entry_timestamp": "2026-04-26T10:30:00Z",
    "exit_timestamp": null,
    "parking_spot_id": "A-12",
    "confidence_scores": {
      "vehicle_detection": 0.95,
      "plate_localization": 0.92,
      "ocr_recognition": 0.88
    }
  }
}
```

---

## ✅ Validation Rules

### Field Validation Matrix

| Field | Required | Type | Validation | Example |
|-------|----------|------|------------|---------|
| license_plate | ✅ | string | Regex pattern | AA-12345 |
| license_type | ✅ | enum | From LICENSE_TYPES | PRIVATE |
| vehicle_category | ✅ | enum | From VEHICLE_CATEGORIES | CAR |
| region_code | ⚠️ | string | From REGION_CODES | AA |
| region_name | ❌ | string | Auto-derived | Addis Ababa |
| entry_timestamp | ⚠️ | ISO8601 | Valid datetime | 2026-04-26T10:30:00Z |
| exit_timestamp | ❌ | ISO8601 | > entry_timestamp | 2026-04-26T12:30:00Z |
| parking_spot_id | ❌ | string | Alphanumeric | A-12 |
| confidence_scores | ❌ | object | Float 0-1 | {"detection": 0.95} |

### Validation Logic

```python
def validate_registration(data: Dict) -> Tuple[bool, List[str]]:
    """Validate vehicle registration data"""
    errors = []
    
    # Required fields
    required = ["license_plate", "license_type", "vehicle_category"]
    for field in required:
        if field not in data or not data[field]:
            errors.append(f"Missing required field: {field}")
    
    # License type validation
    if data.get("license_type") not in LICENSE_TYPES:
        errors.append(f"Invalid license_type: {data.get('license_type')}")
    
    # Vehicle category validation
    if data.get("vehicle_category") not in VEHICLE_CATEGORIES:
        errors.append(f"Invalid vehicle_category: {data.get('vehicle_category')}")
    
    # Region code validation
    if data.get("region_code") and data["region_code"] not in REGION_CODES:
        errors.append(f"Invalid region_code: {data.get('region_code')}")
    
    # Plate format validation
    if data.get("license_plate"):
        blueprint = VehicleRegistrationBlueprint(license_plate=data["license_plate"])
        if not blueprint.region_code:
            errors.append(f"Invalid plate format: {data['license_plate']}")
    
    return len(errors) == 0, errors
```

---

## 💳 Chapa Integration

### Payment Fields

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| transaction_id | string | Chapa transaction reference | tx-123456 |
| status | enum | pending, success, failed, refunded | success |
| amount | float | Payment amount | 50.00 |
| currency | string | Always ETB | ETB |
| payment_method | enum | chapa, cash, card | chapa |
| provider | enum | telebirr, cbe, coop, boa | telebirr |
| reference | string | External reference | REF-123 |

### Chapa Webhook Payload

```json
{
  "event": "charge.success",
  "data": {
    "tx_ref": "VISIONPARK-123456",
    "amount": "50.00",
    "currency": "ETB",
    "status": "success",
    "reference": "1234567890",
    "customer": {
      "email": "driver@example.com",
      "phone_number": "+251911123456"
    },
    "customizations": {
      "plate_number": "AA-12345"
    }
  }
}
```

---

## 🔌 API Examples

### Create Registration

```bash
# POST /api/registration
curl -X POST http://localhost:8081/api/registration \
  -H "Content-Type: application/json" \
  -d '{
    "license_plate": "AA-12345",
    "license_type": "PRIVATE",
    "vehicle_category": "CAR",
    "entry_timestamp": "2026-04-26T10:30:00Z",
    "parking_spot_id": "A-12"
  }'

Response:
{
  "success": true,
  "registration": {
    "id": "reg-123456",
    "license_plate": "AA-12345",
    "license_type": "PRIVATE",
    "vehicle_category": "CAR",
    "region_code": "AA",
    "region_name": "Addis Ababa",
    "entry_timestamp": "2026-04-26T10:30:00Z",
    "parking_spot_id": "A-12",
    "status": "active"
  }
}
```

### Get Registration

```bash
# GET /api/registration/{plate}
curl http://localhost:8081/api/registration/AA-12345

Response:
{
  "success": true,
  "registration": {
    "license_plate": "AA-12345",
    "license_type": "PRIVATE",
    "vehicle_category": "CAR",
    "region_code": "AA",
    "region_name": "Addis Ababa",
    "entry_timestamp": "2026-04-26T10:30:00Z",
    "exit_timestamp": null,
    "duration_minutes": 120,
    "fee_amount": 40.00,
    "currency": "ETB"
  }
}
```

### Update Registration

```bash
# PATCH /api/registration/{plate}
curl -X PATCH http://localhost:8081/api/registration/AA-12345 \
  -H "Content-Type: application/json" \
  -d '{
    "exit_timestamp": "2026-04-26T12:30:00Z",
    "payment_method": "chapa",
    "provider": "telebirr",
    "transaction_id": "tx-123456"
  }'
```

---

## 📚 References

- [Ethiopian Transport Authority](https://www.eta.gov.et)
- [Chapa API Documentation](https://developer.chapa.co)
- [Fayda ID Integration Guide](https://fayda.gov.et/developers)

---

**Last Updated**: 2026-04-26  
**Version**: 2.0.0  
**Maintainer**: VisionPark Engineering Team
