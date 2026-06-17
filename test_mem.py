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

import psutil
import os
import time
from ultralytics import YOLO
import numpy as np
import torch

def test_leak():
    print("Loading model...")
    model = YOLO("yolo26s.pt")
    process = psutil.Process(os.getpid())
    
    print("Start memory:", process.memory_info().rss / 1e6, "MB")
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    
    for i in range(150):
        results = model.track(frame, persist=True, tracker="botsort.yaml", device="mps", half=True, imgsz=480, verbose=False)
        if i % 25 == 0:
            print(f"Frame {i:3} memory:", process.memory_info().rss / 1e6, "MB")

if __name__ == "__main__":
    test_leak()
