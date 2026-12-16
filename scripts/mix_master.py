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
    vocal_preset: str = "elegant",
) -> None:
    """执行典雅音乐厅空间融合、平衡混音与两遍 EBU R128 响度标准化。"""
    ffmpeg = find_ffmpeg()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)

    # 按声线风格选择人声 EQ 塑形链：
    # - elegant: 典雅清透女高音（轻提 2.8kHz 与 8.5kHz 空气感）
    # - tang: 模仿 B 站修改版诗歌剧“唐感”（去厚重胸声，微提 1.3kHz 呆萌鼻亮腔并柔化齿音）
    # - utau: 原声切片 WORLD 鬼畜拼接调音（收紧低频杂波、微提 2kHz 清晰度并柔化 5.2kHz 声码器毛刺）
    if vocal_preset == "tang":
        vocal_eq = (
            "highpass=f=150,"
            "equalizer=f=1300:t=q:w=1.3:g=2.2,"
            "equalizer=f=3000:t=q:w=1.2:g=1.4,"
            "equalizer=f=7000:t=q:w=1.2:g=-1.2"
        )
    elif vocal_preset == "utau":
        # 原声拼接鬼畜调音圆润化预设：保留温润中低频厚度，削减尖利鼻尖与高频毛刺，呈现丝滑光泽感
        vocal_eq = (
            "highpass=f=120,"
            "equalizer=f=360:t=q:w=0.9:g=2.0,"
            "equalizer=f=1250:t=q:w=1.1:g=0.8,"
            "equalizer=f=2900:t=q:w=1.3:g=-2.2,"
            "equalizer=f=4800:t=q:w=1.2:g=-3.4,"
            "lowpass=f=9000"
        )
    else:
        vocal_eq = (
            "highpass=f=95,"
            "equalizer=f=2800:t=q:w=1.2:g=1.2,"
            "equalizer=f=8500:t=q:w=1.0:g=1.0"
        )

    if vocal_preset == "utau":
        comp_filter = "acompressor=threshold=-18dB:ratio=2.2:attack=16:release=150:makeup=1.2"
        echo_filter = "aecho=0.84:0.86:46|86|142:0.22|0.15|0.10"
    else:
        comp_filter = "acompressor=threshold=-18dB:ratio=2.5:attack=12:release=140:makeup=1.2"
        echo_filter = "aecho=0.84:0.86:48|84|138:0.20|0.14|0.09"

    mix_filter = (
        f"[0:a]aresample=48000,"
        f"equalizer=f=2600:t=q:w=1.4:g=-1.5,"
        f"volume={bgm_gain_db}dB[bgm];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
        f"agate=threshold=-48dB:ratio=4:attack=15:release=180,"
        f"{vocal_eq},"
        f"{comp_filter},"
        f"{echo_filter},"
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
    parser.add_argument(
        "--vocal-preset",
        choices=("elegant", "tang", "utau"),
        default="elegant",
        help="人声 EQ 预设：elegant（典雅清透）、tang（修改版诗歌剧呆萌扁亮）或 utau（原声拼接鬼畜调音）",
    )
    args = parser.parse_args()

    run_mix_and_master(
        Path(args.bgm),
        Path(args.vocal),
        Path(args.out_wav),
        Path(args.out_mp3),
        vocal_gain_db=args.vocal_gain_db,
        bgm_gain_db=args.bgm_gain_db,
        target_lufs=args.target_lufs,
        vocal_preset=args.vocal_preset,
    )


if __name__ == "__main__":
    main()
