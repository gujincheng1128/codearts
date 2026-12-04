# -*- coding: utf-8 -*-
import subprocess
import time
import os

exe_path = r"D:\opencode\gz\高考\GaokaoVolunteer\PythonBackend\dist\GaokaoPythonBackend.exe"

print(f"Testing executable: {exe_path}")
print("-" * 50)

# Clear old log files
for f in ['output.log', 'error.log']:
    if os.path.exists(f):
        os.remove(f)

try:
    process = subprocess.Popen(
        [exe_path],
        stdout=open('output.log', 'w'),
        stderr=open('error.log', 'w'),
        text=True
    )
    
    print(f"Process started with PID: {process.pid}")
    time.sleep(5)
    
    if process.poll() is None:
        print("Server is still running")
        process.terminate()
        process.wait()
        print("Process terminated")
    else:
        print(f"Process exited with code: {process.returncode}")
    
    print("\n=== Standard Output ===")
    if os.path.exists('output.log'):
        with open('output.log', 'r', encoding='utf-8', errors='ignore') as f:
            print(f.read())
    
    print("\n=== Standard Error ===")
    if os.path.exists('error.log'):
        with open('error.log', 'r', encoding='utf-8', errors='ignore') as f:
            print(f.read())
            
except Exception as e:
    print(f"Error: {e}")