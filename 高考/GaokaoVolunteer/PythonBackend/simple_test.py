# -*- coding: utf-8 -*-
print("Hello from simple test!")
import sys
print(f"Python version: {sys.version}")
print(f"Frozen: {getattr(sys, 'frozen', False)}")
print(f"Executable: {sys.executable}")
print(f"Path: {sys.path}")

try:
    from PIL import Image
    print("PIL imported successfully!")
except Exception as e:
    print(f"PIL import failed: {e}")

try:
    import pytesseract
    print("pytesseract imported successfully!")
except Exception as e:
    print(f"pytesseract import failed: {e}")

try:
    from pdf2image import convert_from_path
    print("pdf2image imported successfully!")
except Exception as e:
    print(f"pdf2image import failed: {e}")

print("Test completed!")
