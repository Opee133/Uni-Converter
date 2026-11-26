from pathlib import Path
from PIL import Image

input_path = Path("test.png")
output_path = input_path.with_suffix(".jpg")

image = Image.open(input_path)
image.save(output_path)

print(f"Saved {output_path}")
