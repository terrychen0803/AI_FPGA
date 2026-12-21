"""One-shot Vitis AI quantization script for Ultralytics YOLO26n.

This script combines the usual Vitis AI two-step flow:
  1. calib: run representative images and export quant_info.json
  2. test: reload quant_info.json and export the quantized xmodel

Example:
  cd /home/rc/Desktop/ultralytics
  python ultralytics/engine/quantize_yolo26n.py \
      --model runs/detect/runs/detect/human_yolo26_p2_fullcnn_b20-4/weights/best.pt \
      --data ultralytics/human.yaml \
      --split val \
      --imgsz 640 \
      --batch-size 1 \
      --subset-len 200 \
      --output-dir quantize_results/yolo26n

  # Rectangular input, height=384 and width=640:
  python ultralytics/engine/quantize_yolo26n.py \
      --model runs/detect/.../weights/best.pt \
      --data ultralytics/human.yaml \
      --imgsz 384 640 \
      --output-dir quantize_results/yolo26n_384x640
"""

import argparse
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from tqdm import tqdm

# Prefer the checked-out repository over any pip-installed ultralytics package.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ultralytics import YOLO  # noqa: E402
from ultralytics.data.augment import LetterBox  # noqa: E402
from ultralytics.data.utils import IMG_FORMATS, check_det_dataset  # noqa: E402
from ultralytics.nn.modules import Detect  # noqa: E402

try:
    from pytorch_nndct.apis import torch_quantizer
except ImportError as exc:  # pragma: no cover - depends on Vitis AI environment
    raise SystemExit(
        "pytorch_nndct is not available. Run this script inside a Vitis AI PyTorch environment."
    ) from exc


class ImageListDataset(Dataset):
    """Image-only dataset for Vitis AI calibration."""

    def __init__(
        self,
        image_paths: List[Path],
        image_shape: Tuple[int, int],
        stride: int = 32,
        stretch: bool = False,
    ):
        self.image_paths = image_paths
        self.img_h, self.img_w = image_shape
        self.stretch = stretch
        self.letterbox = LetterBox(new_shape=(self.img_h, self.img_w), auto=False, scale_fill=False, stride=stride)

    def __len__(self) -> int:
        return len(self.image_paths)

    def __getitem__(self, index: int) -> torch.Tensor:
        path = self.image_paths[index]
        image = cv2.imread(str(path))
        if image is None:
            raise FileNotFoundError(f"Unable to read image: {path}")
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        if self.stretch:
            image = cv2.resize(image, (self.img_w, self.img_h), interpolation=cv2.INTER_LINEAR)
        else:
            image = self.letterbox(image=image)
        image = image.astype(np.float32) / 255.0
        image = np.ascontiguousarray(image.transpose(2, 0, 1))
        return torch.from_numpy(image)


class YoloRawHeadWrapper(nn.Module):
    """Return per-scale raw NCHW YOLO head tensors for DPU-friendly quantization."""

    def __init__(self, model: nn.Module):
        super().__init__()
        self.model = model.eval()
        self.head = self.model.model[-1] if hasattr(self.model, "model") else None

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, ...]:
        if not isinstance(self.head, Detect):
            return self._flatten_output(self.model(x))

        features = self._forward_to_detect_inputs(x)
        box_head, cls_head = self._select_head_modules()

        outputs = []  # type: List[torch.Tensor]
        for i, feature in enumerate(features):
            outputs.append(box_head[i](feature))
            outputs.append(cls_head[i](feature))
        return tuple(outputs)

    def train(self, mode: bool = True):  # keep BN/dropout in eval during Vitis AI tracing/calibration
        super().train(False)
        return self

    def _forward_to_detect_inputs(self, x: torch.Tensor) -> List[torch.Tensor]:
        """Run the model up to Detect and return the feature maps consumed by Detect."""
        y = []  # type: List[Optional[torch.Tensor]]
        save = set(getattr(self.model, "save", []))

        for module in self.model.model:
            if module is self.head:
                if module.f == -1:
                    return [x]
                if isinstance(module.f, int):
                    return [y[module.f]]
                return [x if j == -1 else y[j] for j in module.f]

            if module.f != -1:
                x = y[module.f] if isinstance(module.f, int) else [x if j == -1 else y[j] for j in module.f]
            x = module(x)
            y.append(x if module.i in save else None)

        raise RuntimeError("Detect head was not reached during forward")

    def _select_head_modules(self) -> Tuple[nn.ModuleList, nn.ModuleList]:
        """Select inference head modules without calling Detect.forward()."""
        if self.head.end2end and hasattr(self.head, "one2one_cv2") and hasattr(self.head, "one2one_cv3"):
            return self.head.one2one_cv2, self.head.one2one_cv3
        if getattr(self.head, "cv2", None) is None or getattr(self.head, "cv3", None) is None:
            raise RuntimeError("Detect one2many heads were fused away, but no one2one heads are available")
        return self.head.cv2, self.head.cv3

    @staticmethod
    def _flatten_output(output) -> Tuple[torch.Tensor, ...]:
        tensors = []  # type: List[torch.Tensor]

        def visit(value):
            if torch.is_tensor(value):
                tensors.append(value)
            elif isinstance(value, dict):
                for key in ("boxes", "scores", "one2one", "one2many"):
                    if key in value:
                        visit(value[key])
            elif isinstance(value, (list, tuple)):
                for item in value:
                    visit(item)

        visit(output)
        if not tensors:
            raise RuntimeError(f"Model forward returned no tensors: {type(output).__name__}")
        return tuple(tensors)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="One-shot YOLO26n Vitis AI quantization")
    parser.add_argument("--model", default="yolo26n.pt", help="Path to YOLO26n .pt checkpoint")
    parser.add_argument("--data", required=True, help="Dataset YAML or image directory/file for calibration")
    parser.add_argument("--split", default="val", choices=("train", "val", "test"), help="YAML split to use")
    parser.add_argument(
        "--imgsz",
        nargs="+",
        default=["640"],
        help="Input size as SIZE or HEIGHT WIDTH. Comma form HEIGHT,WIDTH is also accepted.",
    )
    parser.add_argument("--height", type=int, default=None, help="Override input height")
    parser.add_argument("--width", type=int, default=None, help="Override input width")
    parser.add_argument("--batch-size", type=int, default=1, help="Calibration/export batch size")
    parser.add_argument("--subset-len", type=int, default=200, help="Maximum calibration images")
    parser.add_argument("--output-dir", default="quantize_results/yolo26n", help="Quantization output directory")
    parser.add_argument("--device", default="cuda:0", help="Device for quantization, e.g. cuda:0 or cpu")
    parser.add_argument("--num-workers", type=int, default=0, help="DataLoader workers")
    parser.add_argument("--stretch", action="store_true", help="Use direct resize instead of Ultralytics letterbox")
    parser.add_argument("--no-fuse", action="store_true", help="Do not fuse Conv/BN or remove one2many inference head")
    parser.add_argument("--skip-forward-test", action="store_true", help="Skip forward pass in test quantizer mode")
    parser.add_argument("--no-export-xmodel", action="store_true", help="Only export quant_info.json")
    parser.add_argument("--deploy-check", action="store_true", help="Enable Vitis AI deploy_check when exporting xmodel")
    parser.add_argument("--reuse-output", action="store_true", help="Reuse an existing output directory without backup")
    return parser.parse_args()


def parse_image_shape(args: argparse.Namespace) -> Tuple[int, int]:
    values = []  # type: List[int]
    for value in args.imgsz:
        for part in str(value).replace(",", " ").split():
            values.append(int(part))

    if len(values) == 1:
        height = width = values[0]
    elif len(values) == 2:
        height, width = values
    else:
        raise ValueError("--imgsz expects one value or two values: SIZE or HEIGHT WIDTH")

    if args.height is not None:
        height = args.height
    if args.width is not None:
        width = args.width
    if height <= 0 or width <= 0:
        raise ValueError(f"Input height and width must be positive, got {height}x{width}")
    return height, width


def collect_images(data: str, split: str, subset_len: int) -> List[Path]:
    path = Path(data).expanduser()
    if path.suffix.lower() in {".yaml", ".yml"}:
        dataset = check_det_dataset(str(path), autodownload=False)
        sources = dataset.get(split)
        if not sources:
            raise ValueError(f"No '{split}' split found in dataset YAML: {data}")
        source_paths = [Path(p) for p in (sources if isinstance(sources, list) else [sources])]
    else:
        source_paths = [path]

    images = []  # type: List[Path]
    for source in source_paths:
        source = source.expanduser()
        if source.is_dir():
            images.extend(p for p in sorted(source.rglob("*")) if is_image_file(p))
        elif source.is_file() and source.suffix.lower() == ".txt":
            images.extend(read_image_list(source))
        elif source.is_file() and is_image_file(source):
            images.append(source)

    if not images:
        raise FileNotFoundError(f"No calibration images found from '{data}' split='{split}'")
    return images[:subset_len] if subset_len > 0 else images


def read_image_list(file: Path) -> List[Path]:
    root = file.parent
    images = []  # type: List[Path]
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        path = Path(line).expanduser()
        if not path.is_absolute():
            path = (root / path).resolve()
        if path.is_file() and is_image_file(path):
            images.append(path)
    return images


def is_image_file(path: Path) -> bool:
    return path.suffix[1:].lower() in IMG_FORMATS


def load_quant_model(model_path: str, device: torch.device, fuse: bool = True) -> nn.Module:
    yolo = YOLO(model_path, task="detect")
    if fuse and hasattr(yolo.model, "fuse"):
        yolo.model.fuse(verbose=False)
    model = YoloRawHeadWrapper(yolo.model).to(device)
    model.eval()
    return model


def forward_loop(model: nn.Module, dataloader: DataLoader, device: torch.device, desc: str) -> None:
    model.eval()
    with torch.no_grad():
        for images in tqdm(dataloader, total=len(dataloader), ncols=100, desc=desc):
            _ = model(images.to(device, non_blocking=True))


def create_dataloader(args: argparse.Namespace, image_shape: Tuple[int, int], stride: int) -> DataLoader:
    images = collect_images(args.data, args.split, args.subset_len)
    print(f"Using {len(images)} calibration images from {args.data} split={args.split}")
    dataset = ImageListDataset(images, image_shape=image_shape, stride=stride, stretch=args.stretch)
    return DataLoader(
        dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=str(args.device).startswith("cuda"),
    )


def export_xmodel(quantizer, output_dir: Path, deploy_check: bool) -> None:
    try:
        quantizer.export_xmodel(str(output_dir), deploy_check=deploy_check)
    except TypeError:
        cwd = Path.cwd()
        try:
            os.chdir(output_dir)
            quantizer.export_xmodel(deploy_check=deploy_check)
        finally:
            os.chdir(cwd)


def prepare_output_dir(output_dir: Path, reuse: bool) -> Path:
    """Create a clean output directory, backing up stale Vitis AI artifacts by default."""
    stale_markers = ("quant_info.json", "YoloRawHeadWrapper.py", "YoloRawHeadWrapper_int.xmodel", "__pycache__")
    if output_dir.exists() and not reuse and any((output_dir / marker).exists() for marker in stale_markers):
        suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = output_dir.with_name(f"{output_dir.name}.bak_{suffix}")
        shutil.move(str(output_dir), str(backup_dir))
        print(f"Backed up existing quantization output to {backup_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def main() -> None:
    args = parse_args()
    image_shape = parse_image_shape(args)
    img_h, img_w = image_shape
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir = prepare_output_dir(output_dir, reuse=args.reuse_output)

    device = torch.device(args.device if torch.cuda.is_available() or not args.device.startswith("cuda") else "cpu")
    dummy_input = torch.randn(args.batch_size, 3, img_h, img_w, device=device)

    model = load_quant_model(args.model, device, fuse=not args.no_fuse)
    stride_tensor = getattr(model.model, "stride", torch.tensor([32]))
    stride = int(stride_tensor.detach().cpu().max().item())
    dataloader = create_dataloader(args, image_shape=image_shape, stride=stride)
    print(f"Input shape: batch={args.batch_size}, channels=3, height={img_h}, width={img_w}")

    print("[1/4] Creating calibration quantizer")
    calib_quantizer = torch_quantizer(
        1,
        model,
        (dummy_input,),
        output_dir=str(output_dir),
        device=device,
    )

    print("[2/4] Running calibration forward passes")
    forward_loop(calib_quantizer.quant_model, dataloader, device, "calib")
    calib_quantizer.export_quant_config()
    print(f"Saved quantization config to {output_dir}")

    if args.no_export_xmodel:
        print("Done. Skipped test quantizer and xmodel export.")
        return

    del calib_quantizer, model
    if device.type == "cuda":
        torch.cuda.empty_cache()

    print("[3/4] Creating test quantizer from exported quant_info.json")
    test_model = load_quant_model(args.model, device, fuse=not args.no_fuse)
    test_quantizer = torch_quantizer(
        2,
        test_model,
        (dummy_input,),
        output_dir=str(output_dir),
        device=device,
    )

    if not args.skip_forward_test:
        print("[4/4] Running quantized forward check")
        forward_loop(test_quantizer.quant_model, dataloader, device, "test")
    else:
        print("[4/4] Skipping quantized forward check")

    export_xmodel(test_quantizer, output_dir, deploy_check=args.deploy_check)
    print(f"Done. Quantized outputs are in {output_dir}")


if __name__ == "__main__":
    main()
