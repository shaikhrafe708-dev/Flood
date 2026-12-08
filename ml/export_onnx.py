"""Export best.pt to ONNX (fast CPU inference for the web backend). Usage: python -m ml.export_onnx"""
import torch
from .model import UNet

ck = torch.load("models/best.pt")
m = UNet(2, ck["base"]); m.load_state_dict(ck["model"]); m.eval()
torch.onnx.export(m, torch.zeros(1, 2, 256, 256), "models/flood_unet.onnx",
                  input_names=["sar"], output_names=["logits"],
                  dynamic_axes={"sar": {0: "b", 2: "h", 3: "w"}, "logits": {0: "b", 2: "h", 3: "w"}},
                  opset_version=17)
print("saved models/flood_unet.onnx")
