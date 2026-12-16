#!/usr/bin/env python3
"""调用本地隔离 RVC v2 (CUDA) 环境将清晰干声转换为赛马娘（小马）声线。"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def convert_voice(
    rvc_python: Path,
    input_wav: Path,
    output_wav: Path,
    model_pth: Path,
    index_path: Path | None = None,
    pitch_shift: int = 0,
    index_rate: float = 0.65,
    protect: float = 0.35,
    device: str = "cuda:0",
    f0_method: str = "rmvpe",
) -> None:
    """运行 rvc_python CLI，将输入人声干声转换为指定赛马娘声线模型。"""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        rvc_python.as_posix(),
        "-m",
        "rvc_python",
        "cli",
        "-i",
        input_wav.as_posix(),
        "-o",
        output_wav.as_posix(),
        "-mp",
        model_pth.as_posix(),
        "-de",
        device,
        "-v",
        "v2",
        "-me",
        f0_method,
        "-pi",
        str(pitch_shift),
        "-ir",
        str(index_rate),
        "-pr",
        str(protect),
    ]
    if index_path and index_path.exists():
        cmd.extend(["-ip", index_path.as_posix()])

    print("执行 RVC v2 赛马娘声线转换:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print(f"转换完成: {output_wav.as_posix()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="将 OpenUtau 干声转换为赛马娘（东海帝皇/待兼诗歌剧）声线")
    parser.add_argument("--input", required=True, help="输入纯人声干声 WAV 路径")
    parser.add_argument("--output", required=True, help="输出转换后人声 WAV 路径")
    parser.add_argument("--model", required=True, help="RVC v2 模型 .pth 路径")
    parser.add_argument("--index", default="", help="可选特征检索 .index 路径")
    parser.add_argument("--pitch", type=int, default=0, help="音高微调半音数，默认 0")
    parser.add_argument("--index-rate", type=float, default=0.65, help="特征检索混合比例，默认 0.65")
    parser.add_argument("--protect", type=float, default=0.35, help="辅音与气息保护系数，默认 0.35")
    parser.add_argument("--device", default="cuda:0", help="推理设备，默认 cuda:0")
    parser.add_argument("--method", default="rmvpe", help="基频提取算法，默认 rmvpe")
    parser.add_argument(
        "--rvc-python",
        default="e:/workspace/music-make/tools/rvc/.venv/Scripts/python.exe",
        help="隔离 RVC Python 3.10 解释器路径",
    )
    args = parser.parse_args()

    convert_voice(
        rvc_python=Path(args.rvc_python),
        input_wav=Path(args.input),
        output_wav=Path(args.output),
        model_pth=Path(args.model),
        index_path=Path(args.index) if args.index else None,
        pitch_shift=args.pitch,
        index_rate=args.index_rate,
        protect=args.protect,
        device=args.device,
        f0_method=args.method,
    )


if __name__ == "__main__":
    main()
