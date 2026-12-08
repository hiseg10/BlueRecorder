
import sys
import sounddevice as sd
import socket
import time
import os

LOG_FILE = "d:/Dev/_tools/BlueRecorder/bridge_log.txt"

def log(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.ctime()}] {msg}\n")
    except:
        pass

def find_device_index(name):
    try:
        devices = sd.query_devices()
        for i, d in enumerate(devices):
            if d['name'] == name and d['max_input_channels'] > 0:
                return i
        for i, d in enumerate(devices):
            if name.lower() in d['name'].lower() and d['max_input_channels'] > 0:
                return i
    except:
        pass
    return None

def audio_bridge(device_name, host='127.0.0.1', port=12345, samplerate=48000):
    log(f"--- UDP BRIDGE STARTING ---")
    log(f"Device: {device_name}, Port: {port}, Samplerate: {samplerate}")
    
    idx = find_device_index(device_name)
    if idx is None:
        log(f"ERROR: Device '{device_name}' not found.")
        return
    
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 2 * 1024 * 1024)
    except:
        pass
        
    dest = (host, port)

    def callback(indata, frames, time_info, status):
        try:
            # Envia o buffer bruto
            sock.sendto(indata.tobytes(), dest)
        except:
            raise sd.CallbackStop

    try:
        # Aumentei o blocksize para 4096 para reduzir jitter
        with sd.InputStream(device=idx, channels=2, samplerate=samplerate, dtype='int16', 
                           blocksize=4096, callback=callback):
            log("Capture stream active.")
            while True:
                time.sleep(1)
    except Exception as e:
        log(f"CRITICAL ERROR: {e}")
    finally:
        sock.close()
        log("--- BRIDGE STOPPED ---")

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(1)
    sr = int(sys.argv[3]) if len(sys.argv) > 3 else 48000
    audio_bridge(sys.argv[1], port=int(sys.argv[2]) if len(sys.argv)>2 else 12345, samplerate=sr)
