#!/usr/bin/env python3
"""将 OpenUtau 导出的哈基米干声与纯净典雅伴奏 BGM 融合混音，并完成母带响度标准化。"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


def find_ffmpeg() -> Path:
    """自动定位本机 FFmpeg 可执行文件路径。"""
    import shutil

    found = shutil.which("ffmpeg")
    if found:
        return Path(found)
    winget_root = Path.home() / "AppData/Local/Microsoft/WinGet/Packages"
    for exe in winget_root.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"):
        return exe
    raise FileNotFoundError("未找到 ffmpeg.exe，请确认已通过 winget 安装 Gyan.FFmpeg")


def run_mix_and_master(
    bgm_wav: Path,
    vocal_wav: Path,
    out_wav: Path,
    out_mp3: Path,
    vocal_gain_db: float = 1.5,
    bgm_gain_db: float = -3.0,
    target_lufs: float = -14.0,
) -> None:
    """执行典雅音乐厅空间融合、平衡混音与两遍 EBU R128 响度标准化。"""
    ffmpeg = find_ffmpeg()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)

    # 滤镜链说明：
    # 1) 人声轨 [1:a]：极柔和噪声门清除 RVC 静音段底噪 -> 去 95Hz 低频 -> 2.8kHz 清透感 +1.2dB
    #    -> 8.5kHz 空气感 +1.0dB -> 柔顺压缩 -> 典雅音乐厅早反射/柔和混响（aecho）-> 增益调节
    # 2) 伴奏轨 [0:a]：在 2.6kHz 处做轻微 -1.5dB 避让，给人声留出清晰舞台空间 -> 增益调节
    # 3) amix 精确对齐混音并施加防削波限幅器
    mix_filter = (
        f"[0:a]aresample=48000,"
        f"equalizer=f=2600:t=q:w=1.4:g=-1.5,"
        f"volume={bgm_gain_db}dB[bgm];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
        f"agate=threshold=-48dB:ratio=4:attack=15:release=180,"
        f"highpass=f=95,"
        f"equalizer=f=2800:t=q:w=1.2:g=1.2,"
        f"equalizer=f=8500:t=q:w=1.0:g=1.0,"
        f"acompressor=threshold=-18dB:ratio=2.5:attack=12:release=140:makeup=1.2,"
        f"aecho=0.84:0.86:48|84|138:0.20|0.14|0.09,"
        f"volume={vocal_gain_db}dB[vox];"
        f"[bgm][vox]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"alimiter=limit=0.95:level=disabled[premix]"
    )

    tmp_premix = out_wav.with_name(out_wav.stem + "_premix.wav")
    subprocess.run(
        [
            ffmpeg.as_posix(),
            "-y",
            "-i",
            bgm_wav.as_posix(),
            "-i",
            vocal_wav.as_posix(),
            "-filter_complex",
            mix_filter,
            "-map",
            "[premix]",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s24le",
            tmp_premix.as_posix(),
        ],
        check=True,
    )

    # 第一遍 loudnorm 测量实际集成响度与真峰值
    probe = subprocess.run(
        [
            ffmpeg.as_posix(),
            "-i",
            tmp_premix.as_posix(),
            "-af",
            f"loudnorm=I={target_lufs}:TP=-1.0:LRA=9:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", probe.stderr, re.S)
    if not match:
        raise RuntimeError("loudnorm 第一遍响度测量失败，未解析到 JSON 输出")
    stats = json.loads(match.group(0))

    loudnorm_pass2 = (
        f"loudnorm=I={target_lufs}:TP=-1.0:LRA=9:linear=true:"
        f"measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}:"
        f"measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}"
    )

    # 第二遍精确线性响度标准化 -> 输出 48kHz 24-bit 无损 WAV
    subprocess.run(
        [
            ffmpeg.as_posix(),
            "-y",
            "-i",
            tmp_premix.as_posix(),
            "-af",
            loudnorm_pass2,
            "-ar",
            "48000",
            "-c:a",
            "pcm_s24le",
            out_wav.as_posix(),
        ],
        check=True,
    )

    # 同步导出 320kbps MP3 方便播放与分享
    subprocess.run(
        [
            ffmpeg.as_posix(),
            "-y",
            "-i",
            out_wav.as_posix(),
            "-ar",
            "48000",
            "-b:a",
            "320k",
            out_mp3.as_posix(),
        ],
        check=True,
    )

    tmp_premix.unlink(missing_ok=True)
    print(f"母带完成 -> WAV: {out_wav.as_posix()}")
    print(f"母带完成 -> MP3: {out_mp3.as_posix()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="典雅管弦 BGM 与哈基米人声混音母带脚本")
    parser.add_argument("--bgm", required=True, help="纯净伴奏 WAV 路径")
    parser.add_argument("--vocal", required=True, help="OpenUtau 导出的纯人声干声 WAV 路径")
    parser.add_argument("--out-wav", required=True, help="输出无损成品 WAV 路径")
    parser.add_argument("--out-mp3", required=True, help="输出 320kbps MP3 路径")
    parser.add_argument("--vocal-gain-db", type=float, default=1.5, help="人声增益 (dB)")
    parser.add_argument("--bgm-gain-db", type=float, default=-3.0, help="伴奏增益 (dB)")
    parser.add_argument("--target-lufs", type=float, default=-14.0, help="目标集成响度 (LUFS)")
    args = parser.parse_args()

    run_mix_and_master(
        Path(args.bgm),
        Path(args.vocal),
        Path(args.out_wav),
        Path(args.out_mp3),
        vocal_gain_db=args.vocal_gain_db,
        bgm_gain_db=args.bgm_gain_db,
        target_lufs=args.target_lufs,
    )


if __name__ == "__main__":
    main()
