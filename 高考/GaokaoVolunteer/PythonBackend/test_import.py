# -*- coding: utf-8 -*-
import sys
import traceback

try:
    print("Step 1: Importing main...")
    import main
    print("SUCCESS: main imported")
except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()
    sys.exit(1)

print("\nStep 2: Testing server start...")
try:
    import threading
    import time
    
    def start_server():
        import uvicorn
        uvicorn.run(main.app, host="127.0.0.1", port=8000, reload=False, log_level="info")
    
    thread = threading.Thread(target=start_server)
    thread.daemon = True
    thread.start()
    
    time.sleep(2)
    print("SUCCESS: Server started")
    
except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()