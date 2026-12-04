# -*- coding: utf-8 -*-
import subprocess
import sys

exe_path = r"D:\opencode\gz\高考\GaokaoVolunteer\PythonBackend\dist\GaokaoPythonBackend.exe"

print(f"Testing executable: {exe_path}")
print("-" * 50)

try:
    result = subprocess.run(
        [exe_path],
        capture_output=True,
        text=True,
        timeout=30
    )
    
    print("STDOUT:")
    print(result.stdout)
    print("\nSTDERR:")
    print(result.stderr)
    print("\nReturn code:", result.returncode)
    
except subprocess.TimeoutExpired:
    print("Process timed out")
except Exception as e:
    print(f"Error: {e}")
