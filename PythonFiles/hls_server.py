import os
import subprocess
import signal
import shutil
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

HLS_DIR = "/tmp/hls"

# Membersihkan sisa file sampah lama di RAM agar tidak corrupt
if os.path.exists(HLS_DIR):
    shutil.rmtree(HLS_DIR)
os.makedirs(HLS_DIR, exist_ok=True)

processes = {}

def start_gstreamer_hls(sensor_id, output_name, flip_method=0):
    """
    Pipeline GStreamer yang ditambahkan parameter 'insert-sps-pps' dan 'idrinterval'
    agar setiap potongan file (.ts) bisa didecode langsung oleh VLC, Browser, dan Cockpit.
    """
    cmd = (
        f"gst-launch-1.0 nvarguscamerasrc sensor-id={sensor_id} ! "
        f"'video/x-raw(memory:NVMM), width=1280, height=720, framerate=30/1' ! "
        f"nvvidconv flip-method={flip_method} ! 'video/x-raw(memory:NVMM), width=640, height=360' ! "
        f"nvv4l2h264enc bitrate=2000000 insert-sps-pps=true idrinterval=30 ! h264parse ! "
        f"hlssink target-duration=1 max-files=5 "
        f"location={HLS_DIR}/{output_name}_%05d.ts "
        f"playlist-location={HLS_DIR}/{output_name}.m3u8"
    )
    
    print(f"Memulai GStreamer untuk Kamera {sensor_id} ({output_name})...")
    return subprocess.Popen(cmd, shell=True, preexec_fn=os.setsid)

@app.on_event("startup")
def startup_event():
    processes["cam0"] = start_gstreamer_hls(sensor_id=0, output_name="cam0", flip_method=0)
    processes["cam1"] = start_gstreamer_hls(sensor_id=1, output_name="cam1", flip_method=0)

app.mount("/hls", StaticFiles(directory=HLS_DIR), name="hls")

@app.on_event("shutdown")
def shutdown_event():
    print("\nMenghentikan semua pipeline GStreamer...")
    for name, proc in processes.items():
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception as e:
            print(f"Gagal menghentikan {name}: {e}")
    print("Semua proses berhasil dibersihkan.")
