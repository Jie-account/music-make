#!/usr/bin/env python3
"""从多轨 MIDI 剥离主旋律轨并调用 FluidSynth 渲染纯净典雅伴奏 BGM。"""

from __future__ import annotations

import argparse
import struct
import subprocess
from pathlib import Path


def _read_vlq(buf: bytes, pos: int) -> tuple[int, int]:
    """读取 MIDI 可变长度整数（VLQ）。"""
    value = 0
    while True:
        byte = buf[pos]
        pos += 1
        value = (value << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            return value, pos


def _encode_vlq(value: int) -> bytes:
    """编码 MIDI 可变长度整数（VLQ）。"""
    out = [value & 0x7F]
    value >>= 7
    while value > 0:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(out))


def strip_and_transpose_midi(
    src_mid: Path,
    dst_mid: Path,
    mute_channels: set[int],
    transpose: int = 0,
) -> dict[str, int]:
    """剥离指定主旋律通道并对非打击乐通道移调，写出纯净伴奏 MIDI。"""
    data = src_mid.read_bytes()
    hdr_id, hdr_len, fmt, ntracks, division = struct.unpack(">4sIHHH", data[:14])
    if hdr_id != b"MThd":
        raise ValueError(f"无效的 MIDI 文件头: {src_mid.as_posix()}")

    out_chunks = [data[: 8 + hdr_len]]
    pos = 8 + hdr_len
    kept_notes = 0
    dropped_notes = 0

    for _ in range(ntracks):
        tid, tlen = struct.unpack(">4sI", data[pos : pos + 8])
        pos += 8
        end = pos + tlen
        running_status = 0
        pending_dt = 0
        out_events = bytearray()

        while pos < end:
            dt, pos = _read_vlq(data, pos)
            pending_dt += dt
            status = data[pos]
            if status < 0x80:
                status = running_status
            else:
                pos += 1
                if status < 0xF0:
                    running_status = status

            if status == 0xFF:
                meta_type = data[pos]
                pos += 1
                mlen, pos = _read_vlq(data, pos)
                mdata = data[pos : pos + mlen]
                pos += mlen
                out_events.extend(_encode_vlq(pending_dt))
                pending_dt = 0
                out_events.extend(bytes([0xFF, meta_type]) + _encode_vlq(mlen) + mdata)
            elif status in (0xF0, 0xF7):
                slen, pos = _read_vlq(data, pos)
                sdata = data[pos : pos + slen]
                pos += slen
                out_events.extend(_encode_vlq(pending_dt))
                pending_dt = 0
                out_events.extend(bytes([status]) + _encode_vlq(slen) + sdata)
            else:
                ev_type = status & 0xF0
                ch = status & 0x0F
                if ev_type in (0xC0, 0xD0):
                    d1 = data[pos]
                    pos += 1
                    if ch in mute_channels:
                        continue
                    out_events.extend(_encode_vlq(pending_dt))
                    pending_dt = 0
                    out_events.extend(bytes([status, d1]))
                else:
                    d1, d2 = data[pos], data[pos + 1]
                    pos += 2
                    if ch in mute_channels:
                        if ev_type == 0x90 and d2 > 0:
                            dropped_notes += 1
                        continue
                    # 仅对非打击乐（通道 9 为 GM 鼓组）音符事件执行移调
                    if transpose != 0 and ch != 9 and ev_type in (0x80, 0x90, 0xA0):
                        d1 = max(0, min(127, d1 + transpose))
                    if ev_type == 0x90 and d2 > 0:
                        kept_notes += 1
                    out_events.extend(_encode_vlq(pending_dt))
                    pending_dt = 0
                    out_events.extend(bytes([status, d1, d2]))

        out_chunks.append(struct.pack(">4sI", tid, len(out_events)) + bytes(out_events))

    dst_mid.parent.mkdir(parents=True, exist_ok=True)
    dst_mid.write_bytes(b"".join(out_chunks))
    return {"kept_notes": kept_notes, "dropped_notes": dropped_notes}


def render_bgm_wav(
    fluidsynth_exe: Path,
    soundfont: Path,
    bgm_mid: Path,
    out_wav: Path,
    sample_rate: int = 48000,
    gain: float = 0.72,
) -> None:
    """调用 FluidSynth 渲染 48kHz 立体声管弦伴奏 WAV，保留温润音乐厅混响。"""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        fluidsynth_exe.as_posix(),
        "-ni",
        "-F",
        out_wav.as_posix(),
        "-r",
        str(sample_rate),
        "-g",
        str(gain),
        "-o",
        "synth.reverb.active=1",
        "-o",
        "synth.reverb.room-size=0.68",
        "-o",
        "synth.reverb.damp=0.35",
        "-o",
        "synth.reverb.level=0.52",
        "-o",
        "synth.chorus.active=1",
        soundfont.as_posix(),
        bgm_mid.as_posix(),
    ]
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="剥离 MIDI 主旋律并渲染纯净典雅伴奏 BGM")
    parser.add_argument("--src-mid", required=True, help="原始完整 MIDI 路径")
    parser.add_argument("--out-mid", required=True, help="输出纯伴奏 MIDI 路径")
    parser.add_argument("--out-wav", required=True, help="输出纯伴奏 WAV 路径")
    parser.add_argument("--fluidsynth", required=True, help="fluidsynth.exe 路径")
    parser.add_argument("--soundfont", required=True, help="SoundFont (.sf2/.sf3) 路径")
    parser.add_argument("--mute-channels", default="0", help="逗号分隔的待剥离通道号，默认 0")
    parser.add_argument("--transpose", type=int, default=0, help="移调半音数（正数升调，默认 0）")
    args = parser.parse_args()

    mute = {int(x.strip()) for x in args.mute_channels.split(",") if x.strip()}
    stats = strip_and_transpose_midi(
        Path(args.src_mid),
        Path(args.out_mid),
        mute_channels=mute,
        transpose=args.transpose,
    )
    print(f"已生成纯伴奏 MIDI: {Path(args.out_mid).as_posix()} ({stats})")
    render_bgm_wav(
        Path(args.fluidsynth),
        Path(args.soundfont),
        Path(args.out_mid),
        Path(args.out_wav),
    )
    print(f"已渲染纯伴奏 WAV: {Path(args.out_wav).as_posix()}")


if __name__ == "__main__":
    main()
