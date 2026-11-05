!pip install ultralytics lapx --quiet
import gc
import os
import time
import torch
from ultralytics import YOLO

VIDEO = "/content/video.mp4"
if not torch.cuda.is_available():
    raise RuntimeError("no GPU")

MODEL_YAML = """
nc: 10
backbone:
  - [-1, 1, Conv, [64, 3, 2]]    # 0
  - [-1, 1, Conv, [128, 3, 2]]   # 1
  - [-1, 2, C3k2, [256, False]]  # 2
head:
  - [-1, 1, nn.Upsample, [None, 2, "nearest"]]  # 3
  - [[-1, 2], 1, Concat, [1]]    # 4
  - [[9], 1, Detect, [nc]]       # 5
"""

model = YOLO("custom.yaml")
BATCH = 2
results = model.train(data="VisDrone.yaml", epochs=1, imgsz=1280, batch=BATCH)

for _ in range(10):
    t0 = time.time()
    _ = model(frame)
    print(time.time() - t0)

tracks = model.track(source=VIDEO, tracker="deepocsort.yaml", conf=0.35)
