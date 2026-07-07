import os
import subprocess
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

# Tempat menyimpan file streaming sementara (di RAM / tmp)
HLS_DIR = "/tmp/hls"
os.makedirs(HLS_DIR, exist_ok=True)

def start_hls_pipeline(sensor_id, output_name):
    """Menjalankan GStreamer dengan Hardware Accelerator Jetson untuk membuat stream HLS (.m3u8)"""
    cmd = (
        f"gst-launch-1.0 nvarguscamerasrc sensor-id={sensor_id} ! "
        f"'video/x-raw(memory:NVMM), width=1280, height=720, framerate=30/1' ! "
        f"nvvidconv ! 'video/x-raw(memory:NVMM), width=640, height=360' ! "
        f"nvv4l2h264enc bitrate=3000000 ! h264parse ! "
        f"hlssink target-duration=1 max-files=5 "
        f"location={HLS_DIR}/{output_name}_%05d.ts "
        f"playlist-location={HLS_DIR}/{output_name}.m3u8"
    )
    # Jalankan perintah GStreamer di background
    return subprocess.Popen(cmd, shell=True)

# 🚀 Jalankan proses encoding untuk kedua kamera secara otomatis saat server start
process_cam0 = start_hls_pipeline(sensor_id=0, output_name="cam0")
process_cam1 = start_hls_pipeline(sensor_id=1, output_name="cam1")

# Jalur HTTP agar Cockpit bisa mendownload file video HLS (.m3u8)
app.mount("/hls", StaticFiles(directory=HLS_DIR), name="hls")

@app.on_event("shutdown")
def shutdown_event():
    # Matikan GStreamer dengan bersih saat server FastAPI dimatikan
    process_cam0.terminate()
    process_cam1.terminate()
