import cv2
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import threading
import time

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- CLASS UNTUK MEMBACA KAMERA DI BACKGROUND THREAD ---
class CameraStream:
    def __init__(self, sensor_id, flip_method=0):
        self.sensor_id = sensor_id
        self.flip_method = flip_method
        self.frame = None
        self.started = False
        self.lock = threading.Lock()
        self.cap = None

    def gstreamer_pipeline(self):
        return (
            f"nvarguscamerasrc sensor-id={self.sensor_id} ! "
            "video/x-raw(memory:NVMM), width=1280, height=720, framerate=30/1 ! "
            f"nvvidconv flip-method={self.flip_method} ! "
            "video/x-raw, width=640, height=360, format=(string)BGRx ! "
            "videoconvert ! "
            "video/x-raw, format=(string)BGR ! appsink drop=true"
        )

    def start(self):
        if self.started:
            return self
        self.started = True
        self.cap = cv2.VideoCapture(self.gstreamer_pipeline(), cv2.CAP_GSTREAMER)
        
        # Jalankan thread untuk membaca frame
        self.thread = threading.Thread(target=self.update, args=())
        self.thread.daemon = True
        self.thread.start()
        return self

    def update(self):
        while self.started:
            if self.cap.isOpened():
                success, frame = self.cap.read()
                if success:
                    with self.lock:
                        self.frame = frame.copy()
                else:
                    time.sleep(0.01)
            else:
                time.sleep(0.1)

    def get_frame(self):
        with self.lock:
            if self.frame is not None:
                return self.frame.copy()
            return None

    def stop(self):
        self.started = False
        if self.cap:
            self.cap.release()

# --- INISIALISASI KAMERA SAAT SERVER JALAN ---
# Kamera akan langsung menyala sekali dan standby di background
cam0 = CameraStream(sensor_id=0).start()
cam1 = CameraStream(sensor_id=1).start()


def generate_frames(camera_instance):
    """Mengambil frame terakhir dari memori tanpa membuka ulang pipeline GStreamer"""
    while True:
        frame = camera_instance.get_frame()
        if frame is None:
            time.sleep(0.01)
            continue

        # Kompres frame ke format JPEG
        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            continue

        frame_bytes = buffer.tobytes()

        # Format MJPEG standar
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        
        # Batasi sedikit delay untuk menghemat CPU (sekitar ~30 FPS)
        time.sleep(0.03)


# 🎥 Endpoint untuk Kamera 1 (Sensor ID 0)
@app.get("/video_feed3")
def video_feed_1():
    return StreamingResponse(generate_frames(cam0), media_type="multipart/x-mixed-replace; boundary=frame")

# 🎥 Endpoint untuk Kamera 2 (Sensor ID 1)
@app.get("/video_feed4")
def video_feed_2():
    return StreamingResponse(generate_frames(cam1), media_type="multipart/x-mixed-replace; boundary=frame")
