#!/usr/bin/env python
"""
Download Ethiopian License Plate Dataset from Roboflow
"""
import os
from roboflow import Roboflow

# Initialize Roboflow (public dataset, no API key needed for download)
rf = Roboflow(api_key="")

# Download the Ethiopian Plate Number dataset
# Dataset: alpnr/ethiopian-plate-nuber
print("Downloading Ethiopian Plate Number dataset from Roboflow...")
project = rf.workspace("alpnr").project("ethiopian-plate-nuber")
dataset = project.version(1).download("yolov8", location="/app/visionpark_parking_0703/data/plate_dataset")

print(f"✅ Dataset downloaded to: /app/visionpark_parking_0703/data/plate_dataset")
print(f"Dataset structure:")
for root, dirs, files in os.walk("/app/visionpark_parking_0703/data/plate_dataset"):
    level = root.replace("/app/visionpark_parking_0703/data/plate_dataset", "").count(os.sep)
    indent = " " * 2 * level
    print(f"{indent}{os.path.basename(root)}/")
    subindent = " " * 2 * (level + 1)
    for file in files[:5]:  # Show first 5 files
        print(f"{subindent}{file}")
    if len(files) > 5:
        print(f"{subindent}... and {len(files) - 5} more files")
