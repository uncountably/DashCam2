# DashCam
# Copyright (C) 2026 Addison Grant
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import cv2
import time
import os
import json
import csv
import threading
import subprocess
import atexit
from http.server import HTTPServer, BaseHTTPRequestHandler
from ultralytics import YOLO

# Thread-safe global storage for the latest GPS telemetry
gps_data = {
    "latitude": None,
    "longitude": None,
    "speed": None,       # m/s from Geolocation API
    "heading": None,     # degrees relative to North
    "altitude": None,    # meters
    "accuracy": None,    # meters
    "timestamp": None,   # epoch ms from client device
    "frame_index": 0     # current video frame index
}
gps_lock = threading.Lock()
session_id = time.strftime("%Y%m%d_%H%M%S")
stream_dir = "stream"
os.makedirs(stream_dir, exist_ok=True)
csv_filename = os.path.join(stream_dir, f"gps_log_{session_id}.csv")
video_filename = os.path.join(stream_dir, f"dashcam_{session_id}.mp4")

class GPSHTTPRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Suppress logging to console to prevent polluting stdout
        pass

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-type", "text/html")
            self.end_headers()
            
            # Premium dark dashboard served to the iPhone Safari client
            html = """<!DOCTYPE html>
<html>
<head>
    <title>DashCam GPS Logger</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: #0f172a;
            color: #f8fafc;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            height: 100vh;
            margin: 0;
            padding: 20px;
            box-sizing: border-box;
        }
        .card {
            background: rgba(30, 41, 59, 0.7);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border-radius: 20px;
            padding: 32px 24px;
            width: 100%;
            max-width: 380px;
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.3), 0 8px 10px -6px rgba(0, 0, 0, 0.3);
            border: 1px solid rgba(255, 255, 255, 0.08);
            text-align: center;
        }
        h1 {
            font-size: 1.6rem;
            font-weight: 700;
            margin: 0 0 8px 0;
            background: linear-gradient(135deg, #38bdf8, #3b82f6);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        p {
            color: #94a3b8;
            margin: 0 0 24px 0;
            font-size: 0.9rem;
            line-height: 1.4;
        }
        .status {
            font-size: 0.95rem;
            font-weight: 600;
            padding: 14px;
            border-radius: 12px;
            background: #1e293b;
            margin-bottom: 24px;
            transition: all 0.3s ease;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }
        .status.active {
            background: rgba(16, 185, 129, 0.15);
            color: #34d399;
            border-color: rgba(52, 211, 153, 0.25);
            box-shadow: 0 0 12px rgba(52, 211, 153, 0.1);
        }
        .status.error {
            background: rgba(239, 68, 68, 0.15);
            color: #f87171;
            border-color: rgba(248, 113, 113, 0.25);
            box-shadow: 0 0 12px rgba(248, 113, 113, 0.1);
        }
        .data-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 12px;
            text-align: left;
        }
        .data-item {
            background: rgba(15, 23, 42, 0.4);
            padding: 14px;
            border-radius: 12px;
            border: 1px solid rgba(255, 255, 255, 0.03);
        }
        .label {
            font-size: 0.7rem;
            color: #64748b;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            font-weight: 600;
        }
        .val {
            font-size: 1.15rem;
            font-weight: 700;
            color: #e2e8f0;
            margin-top: 4px;
        }
    </style>
</head>
<body>
    <div class="card">
        <h1>DashCam GPS</h1>
        <p>Keep Safari open on your iPhone to stream telemetry to your Mac.</p>
        <div id="status" class="status">Waiting for location permission...</div>
        <div class="data-grid">
            <div class="data-item"><div class="label">Lat</div><div id="lat" class="val">-</div></div>
            <div class="data-item"><div class="label">Lon</div><div id="lon" class="val">-</div></div>
            <div class="data-item"><div class="label">Speed</div><div id="speed" class="val">-</div></div>
            <div class="data-item"><div class="label">Heading</div><div id="heading" class="val">-</div></div>
        </div>
    </div>
    <script>
        const statusEl = document.getElementById('status');
        const latEl = document.getElementById('lat');
        const lonEl = document.getElementById('lon');
        const speedEl = document.getElementById('speed');
        const headingEl = document.getElementById('heading');

        if (!("geolocation" in navigator)) {
            statusEl.textContent = "Error: Geolocation not supported";
            statusEl.className = "status error";
        } else {
            navigator.geolocation.watchPosition(
                (position) => {
                    const coords = position.coords;
                    const data = {
                        latitude: coords.latitude,
                        longitude: coords.longitude,
                        speed: coords.speed,
                        heading: coords.heading,
                        altitude: coords.altitude,
                        accuracy: coords.accuracy,
                        timestamp: position.timestamp
                    };
                    
                    statusEl.textContent = "Streaming GPS Telemetry...";
                    statusEl.className = "status active";
                    
                    latEl.textContent = coords.latitude.toFixed(5);
                    lonEl.textContent = coords.longitude.toFixed(5);
                    
                    if (coords.speed !== null && coords.speed >= 0) {
                        const mph = coords.speed * 2.23694;
                        speedEl.textContent = mph.toFixed(1) + " mph";
                    } else {
                        speedEl.textContent = "0.0 mph";
                    }
                    
                    if (coords.heading !== null && !isNaN(coords.heading)) {
                        headingEl.textContent = coords.heading.toFixed(0) + "°";
                    } else {
                        headingEl.textContent = "-";
                    }

                    fetch('/gps', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify(data)
                    }).catch(err => {
                        console.error('Error posting GPS:', err);
                        statusEl.textContent = "Lost connection to Mac";
                        statusEl.className = "status error";
                    });
                },
                (err) => {
                    console.error('GPS error:', err);
                    statusEl.textContent = "Permission / GPS Error: " + err.message;
                    statusEl.className = "status error";
                },
                {
                    enableHighAccuracy: true,
                    maximumAge: 0,
                    timeout: 10000
                }
            );
        }
    </script>
</body>
</html>
"""
            self.wfile.write(html.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/gps":
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            try:
                data = json.loads(post_data.decode('utf-8'))
                
                # Update shared thread-safe location object
                with gps_lock:
                    gps_data.update(data)
                
                # Append telemetry to CSV log
                local_time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
                speed_ms = data.get("speed")
                speed_mph = speed_ms * 2.23694 if speed_ms is not None and speed_ms >= 0 else 0.0
                
                with open(csv_filename, mode='a', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        local_time_str,
                        data.get("timestamp"),
                        data.get("latitude"),
                        data.get("longitude"),
                        speed_mph,
                        data.get("heading"),
                        data.get("altitude"),
                        data.get("accuracy"),
                        gps_data.get("frame_index", 0)
                    ])
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok"}).encode('utf-8'))
            except Exception as e:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(str(e).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

class VideoCaptureThread:
    """Asynchronous camera reading to prevent blocking the main inference loop."""
    def __init__(self, src=0):
        self.cap = cv2.VideoCapture(src)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.ret, self.frame = self.cap.read()
        self.frame_id = 0
        self.running = True
        self.thread = threading.Thread(target=self.update, daemon=True)
        
    def start(self):
        self.thread.start()
        return self
        
    def update(self):
        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                time.sleep(0.01)
                continue
            self.ret = ret
            self.frame = frame
            self.frame_id += 1
            
    def read(self):
        return self.ret, self.frame
        
    def release(self):
        self.running = False
        self.thread.join(timeout=1.0)
        self.cap.release()
        
    def get(self, propId):
        return self.cap.get(propId)
        
    def isOpened(self):
        return self.cap.isOpened()

class VideoWriterThread:
    """Asynchronous video writing to guarantee perfect real-time playback speed."""
    def __init__(self, filename, fourcc, fps, frame_size):
        self.video_out = cv2.VideoWriter(filename, fourcc, fps, frame_size)
        self.fps = fps
        self.frame_duration = 1.0 / fps
        self.latest_frame = None
        self.running = True
        self.thread = threading.Thread(target=self.update, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def write(self, frame):
        self.latest_frame = frame

    def update(self):
        while self.running:
            start_time = time.time()
            if self.latest_frame is not None:
                self.video_out.write(self.latest_frame)
            elapsed = time.time() - start_time
            sleep_time = self.frame_duration - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def release(self):
        self.running = False
        self.thread.join(timeout=1.0)
        self.video_out.release()

def start_gps_server():
    server = HTTPServer(('0.0.0.0', 8080), GPSHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server

def start_iproxy():
    try:
        # Launch iproxy in background: forward iPhone port 8080 to Mac port 8080
        proc = subprocess.Popen(
            ["iproxy", "8080", "8080"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        # Check if it died immediately (e.g. port already in use or command not found)
        time.sleep(0.5)
        if proc.poll() is not None:
            stdout, stderr = proc.communicate()
            print(f"Warning: iproxy exited immediately. Stderr: {stderr.decode().strip()}")
            return None
        print("iproxy successfully started automatically.")
        return proc
    except Exception as e:
        print("Warning: Could not start iproxy automatically:", e)
        print("Please run 'iproxy 8080 8080' manually in your terminal.")
        return None

def get_compass_direction(heading):
    if heading is None:
        return "N/A"
    if heading != heading:  # Check for NaN
        return "N/A"
    directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    idx = int(((heading + 22.5) % 360) / 45)
    return f"{heading:.0f}° {directions[idx]}"

def main():
    # 1. Initialize the YOLO26 Nano model (auto-downloads on first run)
    print("Loading Ultralytics YOLO26...")
    model = YOLO("yolo26n.pt") 

    # 2. Set up CSV Logging file if not exists
    if not os.path.exists(csv_filename):
        with open(csv_filename, mode='w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["local_time", "iphone_timestamp", "latitude", "longitude", "speed_mph", "heading", "altitude_m", "accuracy_m", "frame_index"])

    # 3. Start background telemetry servers
    print("\n" + "="*60)
    print("STARTING TELEMETRY SERVICES")
    print("="*60)
    server = start_gps_server()
    iproxy_proc = start_iproxy()
    print("\nINSTRUCTIONS:")
    print("1. Ensure your iPhone is connected via USB-C to this Mac.")
    print("2. Open Safari on your iPhone and go to: http://127.0.0.1:8080")
    print("3. Allow location access when prompted.")
    print("="*60 + "\n")

    # 4. Set up the webcam hardware resource using background threading
    cap = VideoCaptureThread(0).start()
    if not cap.isOpened():
        print("Error: Could not open the webcam.")
        if iproxy_proc:
            iproxy_proc.terminate()
        return
        
    # 5. Set up VideoWriter
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0 or fps != fps: # Handle 0 or NaN
        fps = 30.0
    # Hardcode FPS to 30.0 to prevent OpenCV Mac bugs from returning weird hardware framerates
    fps = 30.0
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    video_out = VideoWriterThread(video_filename, fourcc, fps, (width, height)).start()
    print(f"Recording video to: {video_filename}")
    print(f"Logging GPS to: {csv_filename}")
    
    def cleanup():
        print("\nCleaning up DashCam resources and saving MP4...")
        cap.release()
        video_out.release()
        cv2.destroyAllWindows()
        if iproxy_proc:
            iproxy_proc.terminate()
            iproxy_proc.wait()
            
    atexit.register(cleanup)

    show_video = os.environ.get("SHOW_VIDEO", "1").lower() not in ("0", "false")
    if not show_video:
        print("YOLO26 stream started in HEADLESS mode. Press Ctrl+C to exit.")
    else:
        print("YOLO26 stream started. Press 'q' to exit.")
    
    consecutive_failures = 0
    max_retries = 5
    
    prev_frame_time = time.time()
    fps_smoothed = 0.0
    last_frame_id = -1

    while True:
        # Prevent the main loop from spinning on the same frame
        if hasattr(cap, 'frame_id') and cap.frame_id == last_frame_id:
            time.sleep(0.005)
            continue
        if hasattr(cap, 'frame_id'):
            last_frame_id = cap.frame_id

        ret, frame = cap.read()

        # Handle hardware drops and retry gracefully
        if not ret:
            consecutive_failures += 1
            print(f"Warning: Dropped frame. Retry {consecutive_failures}/{max_retries}...")
            time.sleep(0.5) 
            if consecutive_failures >= max_retries:
                print("Error: Too many consecutive failures. Exiting.")
                break
            continue 
            
        consecutive_failures = 0

        # Calculate live FPS
        current_time = time.time()
        time_diff = current_time - prev_frame_time
        prev_frame_time = current_time
        if time_diff > 0:
            current_fps = 1.0 / time_diff
            fps_smoothed = current_fps if fps_smoothed == 0.0 else (0.9 * fps_smoothed + 0.1 * current_fps)

        # Rotate the raw frame 180 degrees
        rotated_frame = cv2.rotate(frame, cv2.ROTATE_180)
        
        # Increment global frame index so GPS logger can sync
        with gps_lock:
            gps_data["frame_index"] += 1

        # Run YOLO26 inference with ByteTrack on the Apple Silicon GPU
        # We pass verbose=False to keep the terminal clean
        # Setting imgsz=480 cuts the math by 40% to maintain sustained high FPS
        results = model.track(rotated_frame, persist=True, tracker="bytetrack.yaml", device="mps", half=True, imgsz=480, verbose=False)

        # 6. Apply high-performance privacy pixelation to people and vehicles
        blur_classes = {0, 1, 2, 3, 5, 7}  # COCO: person, bicycle, car, motorcycle, bus, truck
        annotated_frame = rotated_frame.copy()
        for box in results[0].boxes:
            if int(box.cls[0]) in blur_classes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                roi = annotated_frame[y1:y2, x1:x2]
                if roi.shape[0] > 0 and roi.shape[1] > 0:
                    # Pixelation is faster than large kernel box blurs and looks professional
                    fh, fw = roi.shape[:2]
                    small = cv2.resize(roi, (max(1, fw // 15), max(1, fh // 15)), interpolation=cv2.INTER_LINEAR)
                    annotated_frame[y1:y2, x1:x2] = cv2.resize(small, (fw, fh), interpolation=cv2.INTER_NEAREST)

        # 7. Extract the annotated frame containing all bounding boxes and labels
        # Pass the pixelated frame as the base image so boxes are drawn cleanly on top
        annotated_frame = results[0].plot(img=annotated_frame)

        # 7. Add HUD Overlay (GPS Telemetry)
        with gps_lock:
            current_gps = gps_data.copy()

        # Draw semi-transparent box for HUD in the top-left (optimized ROI blending)
        hx1, hy1, hx2, hy2 = 15, 15, 285, 160
        # Check boundaries just in case the camera resolution is very small
        if annotated_frame.shape[0] > hy2 and annotated_frame.shape[1] > hx2:
            hud_roi = annotated_frame[hy1:hy2, hx1:hx2]
            overlay_roi = hud_roi.copy()
            cv2.rectangle(overlay_roi, (0, 0), (hx2-hx1, hy2-hy1), (26, 15, 15), -1)
            cv2.addWeighted(overlay_roi, 0.65, hud_roi, 0.35, 0, hud_roi)

        # Draw text overlay inside HUD box
        if current_gps["latitude"] is not None:
            lat = current_gps["latitude"]
            lon = current_gps["longitude"]
            speed_ms = current_gps["speed"]
            speed_mph = speed_ms * 2.23694 if speed_ms is not None and speed_ms >= 0 else 0.0
            heading = current_gps["heading"]
            heading_str = get_compass_direction(heading)
            
            hud_lines = [
                f"LAT:  {lat:.6f}",
                f"LON:  {lon:.6f}",
                f"SPD:  {speed_mph:.1f} mph",
                f"HDG:  {heading_str}",
                f"FPS:  {fps_smoothed:.1f}"
            ]
        else:
            hud_lines = [
                "GPS Telemetry",
                "Status: CONNECTING...",
                "Open Safari to:",
                "http://127.0.0.1:8080",
                f"FPS:  {fps_smoothed:.1f}"
            ]

        y_offset = 40
        for line in hud_lines:
            # Drop shadow
            cv2.putText(annotated_frame, line, (27, y_offset + 1), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
            # White text (yellow-ish green if active, cyan if waiting)
            color = (150, 255, 150) if current_gps["latitude"] is not None else (255, 255, 100)
            cv2.putText(annotated_frame, line, (25, y_offset), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
            y_offset += 22

        # Display the smart overlay window if enabled
        show_video = os.environ.get("SHOW_VIDEO", "1").lower() not in ("0", "false")
        if show_video:
            cv2.imshow('YOLO26 Live Detection', annotated_frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        
        # Write the annotated frame to the MP4 file
        video_out.write(annotated_frame)

    # Cleanup is handled automatically by atexit.register(cleanup)

if __name__ == '__main__':
    main()

