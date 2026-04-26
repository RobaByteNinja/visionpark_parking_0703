#!/usr/bin/env python
"""
Generate synthetic license plate dataset for YOLO training
Creates images with Ethiopian-style license plates and YOLO format labels
"""
import os
import cv2
import numpy as np
import random
from pathlib import Path

# Set random seed for reproducibility
random.seed(42)
np.random.seed(42)

# Dataset paths
BASE_DIR = "/app/visionpark_parking_0703/data/plate_dataset"
TRAIN_DIR = os.path.join(BASE_DIR, "train")
VAL_DIR = os.path.join(BASE_DIR, "valid")
TEST_DIR = os.path.join(BASE_DIR, "test")

# Ethiopian plate patterns
REGION_CODES = ['AA', 'AB', 'AM', 'AR', 'BE', 'DD', 'GA', 'HA', 'OR', 'SN', 'SO', 'TI', 'AF']

def generate_plate_number():
    """Generate Ethiopian-style license plate number"""
    region = random.choice(REGION_CODES)
    number = random.randint(1000, 99999)
    return f"{region}-{number}"

def create_synthetic_plate_image(width=640, height=480):
    """Create a synthetic image with a license plate"""
    # Create background (simulating vehicle surface)
    bg_color = random.choice([
        (random.randint(40, 80), random.randint(40, 80), random.randint(40, 80)),  # Dark
        (random.randint(120, 180), random.randint(120, 180), random.randint(120, 180)),  # Gray
        (random.randint(180, 240), random.randint(180, 240), random.randint(180, 240)),  # Light
    ])
    img = np.full((height, width, 3), bg_color, dtype=np.uint8)
    
    # Add some noise/texture
    noise = np.random.normal(0, 15, img.shape).astype(np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    
    # Plate dimensions and position
    plate_width = random.randint(180, 320)
    plate_height = random.randint(50, 90)
    
    # Random position (keeping plate fully visible)
    x1 = random.randint(50, width - plate_width - 50)
    y1 = random.randint(50, height - plate_height - 50)
    x2 = x1 + plate_width
    y2 = y1 + plate_height
    
    # Draw plate background
    plate_color = (255, 255, 255) if random.random() > 0.3 else (random.randint(200, 255), random.randint(200, 255), random.randint(200, 255))
    cv2.rectangle(img, (x1, y1), (x2, y2), plate_color, -1)
    
    # Draw plate border
    border_color = (0, 0, 0) if random.random() > 0.5 else (random.randint(0, 100), random.randint(0, 100), random.randint(0, 100))
    border_thickness = random.randint(2, 4)
    cv2.rectangle(img, (x1, y1), (x2, y2), border_color, border_thickness)
    
    # Add text (plate number)
    plate_text = generate_plate_number()
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = plate_width / 250.0
    thickness = max(1, int(font_scale * 2))
    
    # Calculate text size to center it
    text_size = cv2.getTextSize(plate_text, font, font_scale, thickness)[0]
    text_x = x1 + (plate_width - text_size[0]) // 2
    text_y = y1 + (plate_height + text_size[1]) // 2
    
    # Draw text
    text_color = (0, 0, 0)
    cv2.putText(img, plate_text, (text_x, text_y), font, font_scale, text_color, thickness)
    
    # Add some perspective distortion simulation
    if random.random() > 0.5:
        # Slight rotation
        angle = random.uniform(-8, 8)
        center = ((x1 + x2) // 2, (y1 + y2) // 2)
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        img = cv2.warpAffine(img, M, (width, height), borderMode=cv2.BORDER_REPLICATE)
    
    # Calculate YOLO format label (normalized)
    x_center = (x1 + x2) / (2 * width)
    y_center = (y1 + y2) / (2 * height)
    w = plate_width / width
    h = plate_height / height
    
    return img, (0, x_center, y_center, w, h)  # class_id=0 for license_plate

def generate_dataset(split_dir, num_images):
    """Generate dataset for a specific split"""
    images_dir = os.path.join(split_dir, "images")
    labels_dir = os.path.join(split_dir, "labels")
    
    os.makedirs(images_dir, exist_ok=True)
    os.makedirs(labels_dir, exist_ok=True)
    
    for i in range(num_images):
        # Generate image
        img, label = create_synthetic_plate_image()
        
        # Save image
        img_name = f"plate_{i:05d}.jpg"
        img_path = os.path.join(images_dir, img_name)
        cv2.imwrite(img_path, img)
        
        # Save label
        label_name = f"plate_{i:05d}.txt"
        label_path = os.path.join(labels_dir, label_name)
        with open(label_path, 'w') as f:
            f.write(f"{label[0]} {label[1]:.6f} {label[2]:.6f} {label[3]:.6f} {label[4]:.6f}\n")
    
    print(f"  Generated {num_images} images in {split_dir}")

def verify_dataset(split_dir, num_samples=5):
    """Verify dataset by visualizing bounding boxes"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    
    images_dir = os.path.join(split_dir, "images")
    labels_dir = os.path.join(split_dir, "labels")
    
    image_files = sorted([f for f in os.listdir(images_dir) if f.endswith('.jpg')])[:num_samples]
    
    fig, axes = plt.subplots(1, num_samples, figsize=(20, 4))
    if num_samples == 1:
        axes = [axes]
    
    for idx, img_file in enumerate(image_files):
        # Load image
        img_path = os.path.join(images_dir, img_file)
        img = cv2.imread(img_path)
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        
        # Load label
        label_file = img_file.replace('.jpg', '.txt')
        label_path = os.path.join(labels_dir, label_file)
        
        with open(label_path, 'r') as f:
            line = f.readline().strip()
            parts = line.split()
            class_id = int(parts[0])
            x_center, y_center, w, h = map(float, parts[1:])
            
            # Convert YOLO to pixel coordinates
            img_h, img_w = img.shape[:2]
            x1 = int((x_center - w/2) * img_w)
            y1 = int((y_center - h/2) * img_h)
            x2 = int((x_center + w/2) * img_w)
            y2 = int((y_center + h/2) * img_h)
            
            # Draw bounding box
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
        
        axes[idx].imshow(img)
        axes[idx].set_title(f"Sample {idx+1}")
        axes[idx].axis('off')
    
    plt.tight_layout()
    vis_path = os.path.join(BASE_DIR, "verification_samples.png")
    plt.savefig(vis_path, dpi=150)
    print(f"  Verification samples saved to: {vis_path}")
    
    return len(image_files)

def main():
    print("=" * 60)
    print("Generating Synthetic License Plate Dataset")
    print("=" * 60)
    
    # Create directories
    os.makedirs(BASE_DIR, exist_ok=True)
    
    # Generate train set (80%)
    print("\n📁 Generating training set...")
    generate_dataset(TRAIN_DIR, 400)
    
    # Generate validation set (10%)
    print("\n📁 Generating validation set...")
    generate_dataset(VAL_DIR, 50)
    
    # Generate test set (10%)
    print("\n📁 Generating test set...")
    generate_dataset(TEST_DIR, 50)
    
    # Create dataset.yaml
    yaml_content = f"""path: {BASE_DIR}
train: train/images
val: valid/images
test: test/images

nc: 1
names: ['license_plate']
"""
    yaml_path = os.path.join(BASE_DIR, "dataset.yaml")
    with open(yaml_path, 'w') as f:
        f.write(yaml_content)
    print(f"\n📝 Created dataset.yaml: {yaml_path}")
    
    # Verify dataset
    print("\n🔍 Verifying dataset with bounding box visualization...")
    num_verified = verify_dataset(TRAIN_DIR, 5)
    
    # Print summary
    print("\n" + "=" * 60)
    print("Dataset Generation Complete!")
    print("=" * 60)
    print(f"\n📊 Dataset Statistics:")
    print(f"   Training images: 400")
    print(f"   Validation images: 50")
    print(f"   Test images: 50")
    print(f"   Total: 500 images")
    print(f"\n📂 Dataset location: {BASE_DIR}")
    print(f"📄 Dataset config: {yaml_path}")
    print(f"✅ Verified samples: {num_verified} images")
    print("=" * 60)

if __name__ == "__main__":
    main()
