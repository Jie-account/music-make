#!/usr/bin/env python3
"""模仿 B 站修改版诗歌剧“唐感”哈基米调音风格：
结合 MIDI 精确词组边界与 Praat PSOLA，在保留原曲旋律音准与典雅反差的前提下，
注入呆萌颗粒断句、憨萌起音上滑、直白去油腻化、招牌尾音轻拐弯与修改版共振峰塑形。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call
import soundfile as sf

# 导入全曲 37 句歌词与 MIDI 解析逻辑，自动识别每个哈基米词组的起音边界
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_ustx import FULL_LYRIC_LINES, extract_melody_and_tempos  # noqa: E402

# 定义每个完整哈基米词组的起始音节规则，用于自动切分词组边界以施加呆萌颗粒断句
WORD_PATTERNS: list[tuple[str, ...]] = [
    ("ha", "ya", "ku", "nai", "long"),
    ("ha", "ya", "ku", "na", "lu"),
    ("nan", "bei", "lv", "dou"),
    ("ye", "guo", "nai", "long"),
    ("o", "ma", "zi", "li"),
    ("za", "bu", "za", "bu"),
    ("ye", "da", "ye", "da"),
    ("ding", "dong", "ji"),
    ("ha", "ji", "mi"),
    ("a", "xi", "ga"),
    ("man", "bo"),
    ("ji", "mi"),
]


def tick_to_sec(tick: int, tpqn: int, tempos: list[tuple[int, float]]) -> float:
    """将 MIDI tick 精确换算为秒（支持变速表）。"""
    sec = 0.0
    prev_t = 0
    cur_bpm = 120.0
    for tt, bpm in tempos:
        if tick <= tt:
            break
        sec += (tt - prev_t) * 60.0 / (tpqn * cur_bpm)
        prev_t = tt
        cur_bpm = bpm
    sec += (tick - prev_t) * 60.0 / (tpqn * cur_bpm)
    return sec


def build_word_events(
    src_mid: Path,
    transpose: int = 3,
) -> list[dict[str, float | int | str | bool]]:
    """解析全曲 558 个音符并标注词组起音、句尾长音与目标 MIDI 音高。"""
    tpqn, tempos, raw_notes = extract_melody_and_tempos(src_mid, melody_channel=0)

    # 按与 build_ustx.py 一致的 216 tick 休止切分 37 个乐句
    lines: list[list[list[int]]] = []
    cur = [raw_notes[0]]
    for n in raw_notes[1:]:
        if n[0] - (cur[-1][0] + cur[-1][1]) >= 216:
            lines.append(cur)
            cur = [n]
        else:
            cur.append(n)
    lines.append(cur)

    if len(lines) != len(FULL_LYRIC_LINES):
        raise ValueError(f"乐句数量不匹配: MIDI={len(lines)}, 歌词={len(FULL_LYRIC_LINES)}")

    events: list[dict[str, float | int | str | bool]] = []
    for m_line, l_line in zip(lines, FULL_LYRIC_LINES):
        # 贪心识别每个词组的首音位置
        word_starts: set[int] = set()
        idx = 0
        while idx < len(l_line):
            if l_line[idx].startswith("+"):
                idx += 1
                continue
            word_starts.add(idx)
            matched_len = 1
            for pat in WORD_PATTERNS:
                plen = len(pat)
                # 允许词组内部带 "+" 连滑（如 a xi + ga 或 man + bo +）
                raw_non_slur = []
                scan = idx
                while scan < len(l_line) and len(raw_non_slur) < plen:
                    if not l_line[scan].startswith("+"):
                        raw_non_slur.append(l_line[scan])
                    scan += 1
                if tuple(raw_non_slur) == pat:
                    matched_len = scan - idx
                    break
            idx += matched_len

        for i, ((st_tick, dur_tick, pitch), lyr) in enumerate(zip(m_line, l_line)):
            t0 = tick_to_sec(st_tick, tpqn, tempos)
            # 若后续紧跟 "+" 连滑，将该音符有效持续时间延伸至连滑末端用于识别句尾长音
            end_tick = st_tick + dur_tick
            j = i + 1
            while j < len(m_line) and l_line[j].startswith("+"):
                end_tick = m_line[j][0] + m_line[j][1]
                j += 1
            t1 = tick_to_sec(end_tick, tpqn, tempos)
            single_t1 = tick_to_sec(st_tick + dur_tick, tpqn, tempos)
            events.append({
                "t0": t0,
                "t1": t1,
                "dur": t1 - t0,
                "note_dur": single_t1 - t0,
                "tone": pitch + transpose,
                "lyric": lyr,
                "is_word_start": i in word_starts,
                "is_line_start": i == 0,
                "is_line_end": j >= len(m_line) and not lyr.startswith("+"),
            })
    return events


def apply_bouncy_phrasing(
    wav: np.ndarray,
    sr: int,
    events: list[dict[str, float | int | str | bool]],
    dip_ms: float = 42.0,
    dip_floor: float = 0.08,
    accent_gain: float = 1.16,
) -> np.ndarray:
    """在哈基米词组边界施加自适应微气口断句与轻弹性起音，打破平滑美声感并保护短促弱起音清晰度。"""
    out = wav.astype(np.float64, copy=True)
    n_samples = len(out)
    max_dip_sec = dip_ms / 1000.0
    accent_len = int(sr * 0.095)

    for idx, ev in enumerate(events):
        if not ev["is_word_start"]:
            continue
        t0 = float(ev["t0"])
        cur_note_dur = float(ev.get("note_dur", ev["dur"]))
        prev_note_dur = float(events[idx - 1].get("note_dur", events[idx - 1]["dur"])) if idx > 0 else 0.5
        center = int(round(t0 * sr))

        # 自适应微气口：前音或当前音越短，凹槽与起音淡入越克制，防止吞掉弱起短字（如“南”）
        local_dip_sec = min(max_dip_sec, prev_note_dur * 0.26)
        local_attack_sec = min(0.010, cur_note_dur * 0.12)
        local_floor = 0.18 if cur_note_dur < 0.22 else dip_floor
        dip_len = max(int(sr * 0.008), int(sr * local_dip_sec))
        attack_len = max(int(sr * 0.004), int(sr * local_attack_sec))

        # 句内词组边界施加平滑余弦凹槽（句首本身前方已静音，无需再切）
        if not ev["is_line_start"] and center > dip_len and center + attack_len < n_samples:
            s0 = max(0, center - dip_len)
            s1 = center
            fade_down = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, s1 - s0)))
            env_down = local_floor + (1.0 - local_floor) * fade_down
            out[s0:s1] *= env_down

            # 词组首音清脆起音淡入（防爆音同时带出弹跳感）
            s2 = min(n_samples, center + attack_len)
            fade_up = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, s2 - s1)))
            env_up = local_floor + (1.0 - local_floor) * fade_up
            out[s1:s2] *= env_up

        # 对词组起音施加轻弹性重音包络（+1.3 dB 轻跳感，让“哈/曼/阿/椰/南”更有小马灵动感）
        a0 = max(0, center)
        a1 = min(n_samples, center + min(accent_len, max(int(sr * 0.05), int(sr * cur_note_dur * 0.75))))
        if a1 > a0:
            bump = 1.0 + (accent_gain - 1.0) * np.sin(np.linspace(0.0, np.pi, a1 - a0))
            out[a0:a1] *= bump

    return np.clip(out, -0.98, 0.98).astype(np.float32)


def apply_tang_pitch_inflections(
    wav: np.ndarray,
    sr: int,
    events: list[dict[str, float | int | str | bool]],
    scoop_semitones: float = -1.45,
    scoop_ms: float = 68.0,
    flatten_strength: float = 0.46,
    tail_hook_semitones: float = 0.45,
) -> np.ndarray:
    """使用 Praat PSOLA PitchTier 注入诗歌剧“唐感”起音上滑、呆萌直音化与招牌尾音轻拐弯。"""
    snd = parselmouth.Sound(wav.astype(np.float64), sampling_frequency=sr)
    # 提取宽音域高精度基频并构建 Manipulation
    manip = call(snd, "To Manipulation", 0.01, 120.0, 900.0)
    pitch_tier = call(manip, "Extract pitch tier")
    n_pts = call(pitch_tier, "Get number of points")
    if n_pts == 0:
        return wav

    times = np.array([call(pitch_tier, "Get time from index", i + 1) for i in range(n_pts)])
    freqs = np.array([call(pitch_tier, "Get value at index", i + 1) for i in range(n_pts)])
    new_freqs = freqs.copy()

    scoop_sec = scoop_ms / 1000.0
    for ev in events:
        t0 = float(ev["t0"])
        t1 = float(ev["t1"])
        dur = float(ev["dur"])
        lyric = str(ev["lyric"])
        if lyric.startswith("+"):
            continue

        # 1) 中长音适度直音化（减轻成熟成人慢颤音，呈现天真执着的呆萌唱感）
        if dur >= 0.35:
            mid_start = t0 + min(0.08, dur * 0.25)
            mid_end = t1 - min(0.12, dur * 0.22)
            if mid_end > mid_start:
                mask = (times >= mid_start) & (times <= mid_end)
                if np.any(mask):
                    med_f = float(np.median(new_freqs[mask]))
                    # 按半音差向中位音高平滑靠拢
                    semi_dev = 12.0 * np.log2(np.maximum(new_freqs[mask], 50.0) / med_f)
                    # 仅收敛小幅颤音波动（<= 1.2 半音），不破坏真正的大跳滑音
                    small = np.abs(semi_dev) <= 1.2
                    semi_adj = np.where(small, semi_dev * (1.0 - flatten_strength), semi_dev)
                    new_freqs[mask] = med_f * (2.0 ** (semi_adj / 12.0))

        # 2) 词组首音憨萌起音上滑（Scoop-Up：从低 ~1.35 半音俏皮“咧”到目标音高）
        if ev["is_word_start"] and dur >= 0.16:
            s_dur = min(scoop_sec, dur * 0.45)
            mask = (times >= t0) & (times <= t0 + s_dur)
            if np.any(mask):
                prog = (times[mask] - t0) / max(s_dur, 1e-4)
                # 二次缓出曲线：起步低，随后轻盈上滑到位
                shift = scoop_semitones * ((1.0 - prog) ** 1.8)
                new_freqs[mask] *= 2.0 ** (shift / 12.0)

        # 3) 乐句结尾长音招牌“曼波~♪”式呆萌微拐弯（先轻沉再微挑，克制而不跑调）
        if ev["is_line_end"] and dur >= 0.55 and tail_hook_semitones != 0.0:
            hook_dur = min(0.19, dur * 0.30)
            h_start = t1 - hook_dur
            mask = (times >= h_start) & (times <= t1)
            if np.any(mask):
                prog = (times[mask] - h_start) / max(hook_dur, 1e-4)
                # 先微压 -0.25 半音，尾端轻扬 +tail_hook_semitones 半音
                curve = -0.25 * np.sin(prog * np.pi) + tail_hook_semitones * (prog ** 2.2)
                new_freqs[mask] *= 2.0 ** (curve / 12.0)

    # 写回新的 PitchTier 并 PSOLA 重合成
    new_tier = call("Create PitchTier", "tang_pitch", 0.0, snd.duration)
    for t_val, f_val in zip(times, new_freqs):
        call(new_tier, "Add point", float(t_val), float(np.clip(f_val, 80.0, 1200.0)))
    call([manip, new_tier], "Replace pitch tier")
    resynth = call(manip, "Get resynthesis (overlap-add)")
    out = resynth.values[0].astype(np.float32)

    # 严格对齐采样点数，确保与 BGM 保持毫秒级零漂移
    if len(out) > len(wav):
        out = out[: len(wav)]
    elif len(out) < len(wav):
        out = np.pad(out, (0, len(wav) - len(out)))
    return out


def apply_formant_shift(
    wav: np.ndarray,
    sr: int,
    formant_ratio: float = 1.085,
) -> np.ndarray:
    """使用 Praat Change gender 仅上移声道共振峰（不改基频音高），塑造修改版诗歌剧幼态呆萌唐感音色。"""
    if abs(formant_ratio - 1.0) < 1e-3:
        return wav
    snd = parselmouth.Sound(wav.astype(np.float64), sampling_frequency=sr)
    # new_pitch_median=0 表示保持原基频不变，仅按 formant_ratio 偏移共振峰
    shifted = call(snd, "Change gender", 120.0, 900.0, formant_ratio, 0.0, 1.0, 1.0)
    out = shifted.values[0].astype(np.float32)
    if len(out) > len(wav):
        out = out[: len(wav)]
    elif len(out) < len(wav):
        out = np.pad(out, (0, len(wav) - len(out)))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 B 站风格修改版“唐感”诗歌剧干声（支持局部试听与全曲批处理）")
    parser.add_argument("--src-mid", required=True, help="原始完整 MIDI 路径")
    parser.add_argument("--base-vocal", required=True, help="OpenUtau 导出的纯净干声 WAV")
    parser.add_argument("--out-pre-rvc", required=True, help="断句与滑音修饰后的 RVC 前干声 WAV")
    parser.add_argument("--out-final-vocal", required=True, help="最终共振峰修饰后的唐感诗歌剧干声 WAV")
    parser.add_argument("--rvc-model", required=True, help="待兼诗歌剧 RVC .pth 路径")
    parser.add_argument("--rvc-index", required=True, help="待兼诗歌剧 RVC .index 路径")
    parser.add_argument("--transpose", type=int, default=3, help="工程移调半音数，默认 3")
    parser.add_argument("--index-rate", type=float, default=0.82, help="诗歌剧特征检索占比（高值强注入呆萌口癖）")
    parser.add_argument("--protect", type=float, default=0.15, help="辅音保护（低值呈现轻微大舌头唐感）")
    parser.add_argument("--formant-ratio", type=float, default=1.09, help="共振峰偏移倍率（>1 更幼态扁亮呆萌）")
    parser.add_argument("--scoop", type=float, default=-1.45, help="词组起音上滑深度（半音）")
    parser.add_argument("--tail-hook", type=float, default=0.45, help="句尾长音招牌微上挑幅度（半音）")
    parser.add_argument("--dip-ms", type=float, default=42.0, help="词组边界微气口断句最大时长（毫秒，短音自动收敛）")
    parser.add_argument("--slice-start", type=float, default=0.0, help="仅处理起始秒（试听加速用）")
    parser.add_argument("--slice-dur", type=float, default=0.0, help="仅处理时长秒（0 表示全曲）")
    args = parser.parse_args()

    # 1. 读取干声并转为单声道
    wav, sr = sf.read(args.base_vocal, always_2d=True)
    mono = wav.mean(axis=1).astype(np.float32)

    events = build_word_events(Path(args.src_mid), transpose=args.transpose)

    if args.slice_dur > 0:
        s0 = int(round(args.slice_start * sr))
        s1 = min(len(mono), int(round((args.slice_start + args.slice_dur) * sr)))
        mono = mono[s0:s1]
        # 平移事件时间戳至切片局部坐标
        sliced_events = []
        for ev in events:
            if float(ev["t1"]) >= args.slice_start and float(ev["t0"]) <= args.slice_start + args.slice_dur:
                ev2 = dict(ev)
                ev2["t0"] = max(0.0, float(ev["t0"]) - args.slice_start)
                ev2["t1"] = min(args.slice_dur, float(ev["t1"]) - args.slice_start)
                sliced_events.append(ev2)
        events = sliced_events
        print(f"预览切片模式: {args.slice_start:.1f}s + {args.slice_dur:.1f}s (命中 {len(events)} 个音符)")

    # 2. 注入呆萌颗粒断句与诗歌剧唐感音高曲线
    print("步骤 1/3: 施加词组微气口断句与弹性起音...")
    bounced = apply_bouncy_phrasing(mono, sr, events, dip_ms=args.dip_ms)

    print("步骤 2/3: 使用 Praat PSOLA 注入憨萌起音上滑、直白化与尾音拐弯...")
    inflected = apply_tang_pitch_inflections(
        bounced,
        sr,
        events,
        scoop_semitones=args.scoop,
        tail_hook_semitones=args.tail_hook,
    )

    pre_path = Path(args.out_pre_rvc)
    pre_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(pre_path.as_posix(), inflected, sr, subtype="PCM_16")
    print(f"已写入 RVC 前修饰干声: {pre_path.as_posix()}")

    # 3. 调用当前 Python 环境中的 rvc_python 跑高 index_rate + 低 protect 待兼诗歌剧转换
    print("步骤 3/3: 运行 RTX 4060 RVC v2 待兼诗歌剧高索引转换 + 共振峰塑形...")
    rvc_raw = pre_path.with_name(pre_path.stem + "_rvc_raw.wav")
    from rvc_python.infer import RVCInference

    rvc = RVCInference(
        device="cuda:0",
        model_path=Path(args.rvc_model).as_posix(),
        index_path=Path(args.rvc_index).as_posix(),
        version="v2",
    )
    rvc.set_params(
        f0method="rmvpe",
        f0up_key=0,
        index_rate=args.index_rate,
        filter_radius=3,
        resample_sr=0,
        rms_mix_rate=0.20,
        protect=args.protect,
    )
    rvc.infer_file(pre_path.as_posix(), rvc_raw.as_posix())

    # 4. 读取 RVC 输出并应用 Praat 共振峰上移（塑造“修改版诗歌剧唐感”幼态扁亮腔）
    rvc_wav, rvc_sr = sf.read(rvc_raw.as_posix(), always_2d=True)
    rvc_mono = rvc_wav.mean(axis=1).astype(np.float32)
    shaped = apply_formant_shift(rvc_mono, rvc_sr, formant_ratio=args.formant_ratio)

    out_path = Path(args.out_final_vocal)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_path.as_posix(), shaped, rvc_sr, subtype="PCM_16")
    rvc_raw.unlink(missing_ok=True)
    print(f"唐感修改版诗歌剧干声完成: {out_path.as_posix()} (sr={rvc_sr}, formant={args.formant_ratio})")


if __name__ == "__main__":
    main()
