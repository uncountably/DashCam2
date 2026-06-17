# DashCam with iPhone GPS Logging

This project is a real-time DashCam application that captures video feed from a webcam/camera, runs YOLO object detection, and overlays real-time GPS telemetry streamed directly from a USB-connected iPhone.

## Key Features

* **Real-time YOLO Object Detection**: Runs inference on the camera stream to detect and annotate objects.
* **iPhone GPS Telemetry Integration**: Runs a lightweight background server that gets high-accuracy GPS coordinates (latitude, longitude, speed, heading, altitude) via an HTML5 Geolocation client on the iPhone.
* **Automated USB Port Forwarding**: Launches `iproxy` to map the iPhone's `localhost` to the Mac, satisfying iOS Safari's strict "secure context" requirement for Geolocation.
* **CSV Logging**: Automatically logs all coordinates, speed, and heading data to `stream/gps_log_{session_id}.csv` for downstream analysis.
* **Translucent Video HUD**: Renders a clean telemetry heads-up display directly onto the annotated video stream.

---

## Getting Started

### Prerequisites
1. **iPhone**: Connected to this Mac using a USB-C/Lightning cable. Ensure you have "trusted" the Mac on your phone.
2. **libimobiledevice (`iproxy`)**: Must be installed on your Mac. If you have Homebrew, you can install it with:
   ```bash
   brew install libimobiledevice
   ```

### Running the App
1. Start the DashCam application using `uv`:
   ```bash
   uv run python main.py
   ```
2. Check the console output. You should see the following instructions:
   ```text
   ============================================================
   STARTING TELEMETRY SERVICES
   ============================================================
   iproxy successfully started automatically.

   INSTRUCTIONS:
   1. Ensure your iPhone is connected via USB-C to this Mac.
   2. Open Safari on your iPhone and go to: http://127.0.0.1:8080
   3. Allow location access when prompted.
   ============================================================
   ```
3. **Open Safari on your iPhone** and navigate to:
   ```text
   http://127.0.0.1:8080
   ```
   *(or `http://localhost:8080`)*
4. Allow location access when prompted. The page will display active streaming telemetry.
5. In the live camera feed window on your Mac, the HUD overlay will update from yellow/cyan `CONNECTING...` to green active GPS coordinates, speed (in mph), and compass heading.
6. Press `q` in the video window to quit.

### Telemetry Logs
All location data is continuously written to `stream/gps_log_{session_id}.csv` along with a video recording at `stream/dashcam_{session_id}.mp4`. The CSV log contains the following columns:
`local_time, iphone_timestamp, latitude, longitude, speed_mph, heading, altitude_m, accuracy_m, frame_index`

---

> [!NOTE]
> **Camera Permissions**: If you get a camera error such as `OpenCV: not authorized to capture video`, make sure your terminal application or IDE has been granted Camera access under **System Settings > Privacy & Security > Camera**.
