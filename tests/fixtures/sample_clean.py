import json
import random

import numpy as np
import torch
import ultralytics
from ultralytics import YOLO

SEED = 0
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)


def run(name, cfg):
    model = YOLO(cfg)
    model.load("yolo11n.pt")
    model.train(data="VisDrone.yaml", epochs=100, imgsz=1280, batch=8, seed=SEED)
    m = model.val(split="val")
    f1 = 2 * m.box.mp * m.box.mr / (m.box.mp + m.box.mr)
    return {"name": name, "f1": f1}


res = [run("base", "yolo11n.yaml"), run("p2", "yolo11-p2.yaml")]
with open("out.json", "w") as fh:
    json.dump({"results": res, "ultralytics": ultralytics.__version__}, fh)
