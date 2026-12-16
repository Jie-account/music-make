#!/usr/bin/env python3
"""B 站原味哈基米“纯净原声拼接调音（TD-PSOLA / WORLD）”全自动合成脚本。

核心特性：
1. 优先选用零底噪（-120 dB 静音本底）的原声切片，并对高码率东海帝皇原声先做频谱减法降噪，
   彻底消除动画环境风噪带来的“烟嗓/沙哑气噪”。
2. 默认采用与 Melodyne 同源的时域 Praat TD-PSOLA（overlap-add）引擎：
   直接重排原声周期波形，无声码器白噪发生器，元音纯净透亮且保留纯正 B 站哈基米非人声拼接质感；
   同时兼容提供频段强抑噪 WORLD 模式（--engine world）便于按需对比。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import parselmouth
from parselmouth.praat import call
import pyworld as pw
import scipy.signal as sig
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_ustx import FULL_LYRIC_LINES, extract_melody_and_tempos  # noqa: E402

# 经逐字点名与 Praat 浊音扫描校准的零底噪原声词素切分表：(源标识, 起始秒, 结束秒, 最小辅音保护秒)
# 全部词素均保证充足纯浊音核（vdur >= 70ms），彻底修复“阿西嘎”失真问题
SYLLABLE_SPEC: dict[str, tuple[str, float, float, float]] = {
    # 哈基米
    "ha":   ("vb",    0.99,  1.10, 0.020),
    "ji":   ("vb",    1.25,  1.50, 0.060),
    "mi":   ("vb",    1.56,  1.92, 0.030),
    # 南北绿豆 -> 原声“なめると (na-me-ru-to)”
    "nan":  ("vb",    2.26,  2.52, 0.035),
    "bei":  ("vb",    2.54,  2.73, 0.035),
    "lv":   ("vb",    4.38,  5.00, 0.030),
    "dou":  ("vb",    2.87,  3.38, 0.040),
    # 阿西嘎 -> 频谱降噪后的高码率东海帝皇原声“足が”（长浊音核，彻底消除失真与齿噪）
    "a":    ("teio",  7.11,  7.21, 0.015),
    "xi":   ("teio",  7.31,  7.47, 0.055),
    "ga":   ("teio",  7.63,  8.05, 0.035),
    # 哈呀库那路 -> 原声“速くなる (ha-ya-ku-na-ru)”
    "ya":   ("teio",  8.73,  8.98, 0.035),
    "ku":   ("vb",    5.56,  6.18, 0.040),
    "na":   ("vb",    2.26,  2.52, 0.035),
    "lu":   ("vb",    4.38,  5.00, 0.030),
    # 哦马自立曼波 -> 诗歌剧原声“お祭りマンボー”
    "o":    ("vb",    6.20,  6.42, 0.025),
    "ma":   ("vb",    6.42,  6.64, 0.035),
    "zi":   ("vb",    6.76,  7.04, 0.040),
    "li":   ("vb",    7.04,  7.39, 0.035),
    "man":  ("vb",   18.48, 18.69, 0.035),
    "bo":   ("vb",   18.69, 19.07, 0.035),
    # 耶哒耶哒 / 砸不砸不 -> 诗歌剧原声
    "ye":   ("vb",   14.20, 14.48, 0.035),
    "da":   ("vb",   14.48, 14.78, 0.035),
    "za":   ("vb",   13.68, 13.88, 0.035),
    "bu":   ("vb",   13.91, 14.20, 0.035),
    # 叮咚鸡 -> 经典原声
    "ding": ("vb",    7.39,  7.62, 0.040),
    "dong": ("vb",    7.64,  7.87, 0.040),
    # 椰果奶龙 -> 零底噪圆润音素映射
    "guo":  ("vb",   13.91, 14.20, 0.035),
    "nai":  ("vb",    2.26,  2.52, 0.035),
    "long": ("vb",    4.38,  5.00, 0.030),
}

# 词组首音匹配表，用于施加干净利落的鬼畜颗粒断句微气口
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


def midi_to_hz(midi_note: float) -> float:
    """MIDI 音高编号转频率 (Hz)。"""
    return 440.0 * (2.0 ** ((midi_note - 69.0) / 12.0))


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


def resample_to_sr(x: np.ndarray, src_sr: int, dst_sr: int) -> np.ndarray:
    """将音频重采样到目标采样率。"""
    if src_sr == dst_sr:
        return x.astype(np.float64)
    g = int(np.gcd(src_sr, dst_sr))
    return sig.resample_poly(x.astype(np.float64), dst_sr // g, src_sr // g)


def spectral_denoise(
    x: np.ndarray,
    noise_seg: np.ndarray,
    sr: int = 48000,
    oversub: float = 2.4,
    floor: float = 0.015,
) -> np.ndarray:
    """基于纯噪声样本段执行 STFT 频谱减法降噪，彻底剥离动画户外风噪。"""
    nperseg = 1024
    _, _, zn = sig.stft(noise_seg, fs=sr, nperseg=nperseg, noverlap=768)
    noise_mag = np.mean(np.abs(zn), axis=1, keepdims=True)
    _, _, z = sig.stft(x, fs=sr, nperseg=nperseg, noverlap=768)
    mag = np.abs(z)
    phase = np.angle(z)
    clean_mag = np.maximum(mag - oversub * noise_mag, floor * mag)
    _, y = sig.istft(clean_mag * np.exp(1j * phase), fs=sr, nperseg=nperseg, noverlap=768)
    return y[: len(x)]


def load_clean_sources(vb_wav: Path, teio_wav: Path, sr: int = 48000) -> dict[str, np.ndarray]:
    """加载、重采样、降噪并高通滤波两路原声干声源。"""
    vb_raw, sr_vb = sf.read(vb_wav.as_posix(), always_2d=True)
    teio_raw, sr_t = sf.read(teio_wav.as_posix(), always_2d=True)
    vb = resample_to_sr(vb_raw.mean(axis=1), sr_vb, sr)
    teio = resample_to_sr(teio_raw.mean(axis=1), sr_t, sr)
    # 使用帝皇原声 2.26–2.50s 纯背景段做频谱减法降噪，彻底消除烟嗓底噪
    teio_clean = spectral_denoise(teio, teio[int(2.26 * sr) : int(2.50 * sr)], sr=sr)

    sos_hp = sig.butter(3, 130.0, btype="highpass", fs=sr, output="sos")
    return {
        "vb": np.ascontiguousarray(sig.sosfiltfilt(sos_hp, vb), dtype=np.float64),
        "teio": np.ascontiguousarray(sig.sosfiltfilt(sos_hp, teio_clean), dtype=np.float64),
    }


def warp_spectral_envelope(sp: np.ndarray, ratio: float) -> np.ndarray:
    """对 WORLD 频谱包络沿频率轴做共振峰伸缩。"""
    if abs(ratio - 1.0) < 1e-3:
        return sp
    _, n_bins = sp.shape
    freqs = np.arange(n_bins, dtype=np.float64)
    src_coords = np.clip(freqs / ratio, 0.0, n_bins - 1.0)
    idx0 = np.floor(src_coords).astype(np.int64)
    idx1 = np.minimum(idx0 + 1, n_bins - 1)
    frac = (src_coords - idx0)[None, :]
    warped = sp[:, idx0] * (1.0 - frac) + sp[:, idx1] * frac
    return np.maximum(warped, 1e-16)


def build_merged_events(
    src_mid: Path,
    transpose: int = 3,
) -> list[dict[str, object]]:
    """解析 558 音符并合并连续 '+' 连滑音符，输出带分段目标音高的合成事件表。"""
    tpqn, tempos, raw_notes = extract_melody_and_tempos(src_mid, melody_channel=0)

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

    events: list[dict[str, object]] = []
    for m_line, l_line in zip(lines, FULL_LYRIC_LINES):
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

        i = 0
        while i < len(m_line):
            lyr = l_line[i]
            if lyr.startswith("+"):
                i += 1
                continue
            st_tick = m_line[i][0]
            t0 = tick_to_sec(st_tick, tpqn, tempos)

            pitch_segs: list[tuple[float, float, int]] = []
            j = i
            while j < len(m_line) and (j == i or l_line[j].startswith("+")):
                ns = tick_to_sec(m_line[j][0], tpqn, tempos) - t0
                ne = tick_to_sec(m_line[j][0] + m_line[j][1], tpqn, tempos) - t0
                pitch_segs.append((max(0.0, ns), max(ns + 0.02, ne), m_line[j][2] + transpose))
                j += 1

            total_dur = pitch_segs[-1][1]
            next_is_word = (j < len(m_line)) and (j in word_starts)
            # 计算与同乐句下一音节的间隙，用于词内丝滑连音叠化（提升圆润流畅度）
            if j < len(m_line):
                next_gap = tick_to_sec(m_line[j][0], tpqn, tempos) - (t0 + total_dur)
            else:
                next_gap = 1.0
            events.append({
                "t0": t0,
                "dur": total_dur,
                "lyric": lyr,
                "pitch_segs": pitch_segs,
                "is_word_start": i in word_starts,
                "next_is_word": next_is_word,
                "next_gap": next_gap,
            })
            i = j
    return events


def build_psola_bank(
    sources: dict[str, np.ndarray],
    bank_dir: Path,
    sr: int = 48000,
) -> dict[str, tuple[parselmouth.Sound, float, float, float, float]]:
    """切分、缓存并自动检测每个词素的纯浊音核心边界 (vt0, vt1)，彻底防止拉伸清辅音杂音。"""
    bank_dir.mkdir(parents=True, exist_ok=True)
    pad = np.zeros(int(sr * 0.02), dtype=np.float64)
    bank: dict[str, tuple[parselmouth.Sound, float, float, float, float]] = {}

    for sym, (sk, t0, t1, csec) in SYLLABLE_SPEC.items():
        seg = sources[sk][int(round(t0 * sr)) : int(round(t1 * sr))].copy()
        rms = float(np.sqrt(np.mean(seg**2) + 1e-12))
        seg = np.clip(seg * (0.16 / max(rms, 1e-4)), -0.95, 0.95)
        sf.write((bank_dir / f"{sym}.wav").as_posix(), seg.astype(np.float32), sr, subtype="PCM_16")

        # 精确检测该切片的纯浊音起止点，避免 DurationTier 误拉伸 sh/ch/h/k 清辅音摩擦噪
        raw_snd = parselmouth.Sound(seg, sampling_frequency=sr)
        pitch = raw_snd.to_pitch(time_step=0.005, pitch_floor=110.0, pitch_ceiling=1050.0)
        vals = pitch.selected_array["frequency"]
        ts = pitch.xs()
        v_idx = np.where(vals > 0)[0]
        src_dur = len(seg) / sr
        if len(v_idx) >= 3:
            vt0 = float(ts[v_idx[0]])
            vt1 = float(ts[v_idx[-1]])
        else:
            vt0, vt1 = min(csec, src_dur * 0.25), src_dur * 0.88

        seg_padded = np.concatenate([pad, seg, pad])
        snd = parselmouth.Sound(seg_padded, sampling_frequency=sr)
        bank[sym] = (snd, src_dur, csec, vt0, vt1)
    return bank


def synthesize_event_psola(
    entry: tuple[parselmouth.Sound, float, float, float, float],
    pitch_segs: list[tuple[float, float, int]],
    eff_dur: float,
    is_word_start: bool = False,
    legato_out: bool = False,
    sr: int = 48000,
) -> np.ndarray:
    """使用 Praat TD-PSOLA 无噪重合成单个音节，结合纯浊音核定位、S 曲线柔滑音与温润微光包络。"""
    snd, src_dur, csec, vt0, vt1 = entry
    manip = call(snd, "To Manipulation", 0.005, 110.0, 1050.0)

    # 1) DurationTier：严格锁定在纯浊音元音核心 [v0 .. v1]，清辅音保持 1.0x 原速绝不失真
    dt = call("Create DurationTier", "d", 0.0, snd.duration)
    core_start = max(csec, vt0 + 0.010)
    core_end = min(src_dur * 0.90, vt1 - 0.010)
    if core_end - core_start < 0.025:
        core_start = max(0.012, vt0 + 0.005)
        core_end = max(core_start + 0.025, min(src_dur - 0.008, vt1))
    v0 = 0.02 + core_start
    v1 = 0.02 + core_end
    v_src = max(0.020, v1 - v0)
    fixed_part = src_dur - v_src
    v_target = max(0.035, eff_dur - fixed_part)
    ratio = float(np.clip(v_target / v_src, 0.35, 18.0))

    call(dt, "Add point", max(0.0, v0 - 0.005), 1.0)
    call(dt, "Add point", v0, ratio)
    call(dt, "Add point", v1, ratio)
    call(dt, "Add point", min(snd.duration, v1 + 0.005), 1.0)
    call([manip, dt], "Replace duration tier")

    # 2) PitchTier：丝滑 S 曲线过渡 + 长音克制温润微波动（去除生硬机械电子棱角，提升圆润度）
    pt = call("Create PitchTier", "p", 0.0, snd.duration)

    def out_to_in(ot: float) -> float:
        ot_s = ot + 0.02
        if ot_s <= v0:
            return ot_s
        if ot_s <= v0 + v_src * ratio:
            return v0 + (ot_s - v0) / ratio
        return v1 + (ot_s - (v0 + v_src * ratio))

    # 以 8ms 细步长采样目标音高曲线，支持柔滑起音、S 曲线连滑与长音温润光泽
    sample_ts = np.arange(0.0, eff_dur + 0.008, 0.008)
    glide_sec = 0.028
    added_in_t: list[float] = []
    for ot in sample_ts:
        # 确定当前时刻所处的音高分段
        seg_idx = 0
        for k, (ps, pe, mp) in enumerate(pitch_segs):
            if ot >= ps:
                seg_idx = k
        ps, pe, mp = pitch_segs[seg_idx]
        hz = midi_to_hz(mp)

        # 连滑段落施加 28ms 余弦 S 曲线过渡，圆润无台阶咔哒感
        if seg_idx > 0 and ot < ps + glide_sec:
            prev_hz = midi_to_hz(pitch_segs[seg_idx - 1][2])
            prog = (ot - ps) / glide_sec
            smooth_p = 0.5 * (1.0 - np.cos(np.pi * prog))
            hz = prev_hz * ((hz / prev_hz) ** smooth_p)

        # 词组首音 22ms 极轻柔起音落位（-0.22 半音缓升至准音，消除生硬起音感）
        if is_word_start and eff_dur >= 0.16 and ot < 0.022:
            prog = ot / 0.022
            hz *= 2.0 ** ((-0.22 * ((1.0 - prog) ** 1.6)) / 12.0)

        # 超过 0.45s 的长音加入极克制温润微光泽（±0.10 半音，避免干涩嗡鸣）
        if eff_dur >= 0.45 and ot > 0.22:
            depth = min(1.0, (ot - 0.22) / 0.20) * 0.10
            hz *= 2.0 ** ((depth * np.sin(2.0 * np.pi * 5.0 * (ot - 0.22))) / 12.0)

        in_t = float(np.clip(out_to_in(ot), 0.002, snd.duration - 0.002))
        if not added_in_t or in_t > added_in_t[-1] + 0.0008:
            call(pt, "Add point", in_t, float(hz))
            added_in_t.append(in_t)

    call([manip, pt], "Replace pitch tier")

    res = call(manip, "Get resynthesis (overlap-add)")
    y = res.values[0].astype(np.float64)
    y = y[int(0.02 * sr) :]
    tgt_n = max(1, int(round(eff_dur * sr)))
    if len(y) > tgt_n:
        y = y[:tgt_n]
    elif len(y) < tgt_n:
        y = np.pad(y, (0, tgt_n - len(y)))

    # 丝滑余弦包络（词内连音采用平滑渐出叠化，消除字间生硬割裂）
    fi = min(int(sr * 0.009), tgt_n // 4)
    fo = min(int(sr * (0.024 if legato_out else 0.020)), tgt_n // 3)
    if fi > 1:
        y[:fi] *= 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fi)))
    if fo > 1:
        y[-fo:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fo)))

    # 轻度零相位低通（9.2kHz）与柔顺 tanh 温润化，磨平微观瞬态毛刺
    sos_lp = sig.butter(2, 9200.0, btype="lowpass", fs=sr, output="sos")
    if len(y) > 24:
        y = sig.sosfiltfilt(sos_lp, y)

    rms = float(np.sqrt(np.mean(y**2) + 1e-12))
    if rms > 1e-4:
        y *= 0.14 / rms
    y = np.tanh(y * 1.15) / 1.15
    return np.clip(y, -0.95, 0.95).astype(np.float32)


def build_world_bank(
    sources: dict[str, np.ndarray],
    bank_dir: Path,
    sr: int = 48000,
    frame_period: float = 5.0,
) -> tuple[dict[str, dict[str, object]], np.ndarray]:
    """预分析连续降噪源的 WORLD 特征并构建频段强抑噪权重（备用引擎）。"""
    bank_dir.mkdir(parents=True, exist_ok=True)
    analyzed: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}
    for sk, arr in sources.items():
        f0_all, t_all = pw.harvest(arr, sr, frame_period=frame_period, f0_floor=110.0, f0_ceil=1050.0)
        sp_all = pw.cheaptrick(arr, f0_all, t_all, sr)
        ap_all = pw.d4c(arr, f0_all, t_all, sr)
        analyzed[sk] = (arr, f0_all, sp_all, ap_all)

    n_bins = analyzed["vb"][2].shape[1]
    freqs = np.linspace(0.0, sr / 2.0, n_bins)
    band_ap_mult = np.where(freqs < 4200.0, 0.14, np.where(freqs < 6500.0, 0.30, 0.45))[None, :]

    bank: dict[str, dict[str, object]] = {}
    for sym, (sk, t0, t1, csec) in SYLLABLE_SPEC.items():
        arr, f0_a, sp_a, ap_a = analyzed[sk]
        seg = arr[int(round(t0 * sr)) : int(round(t1 * sr))].copy()
        rms = float(np.sqrt(np.mean(seg**2) + 1e-12))
        gain = 0.16 / max(rms, 1e-4)
        sf.write((bank_dir / f"{sym}.wav").as_posix(), np.clip(seg * gain, -0.95, 0.95).astype(np.float32), sr, subtype="PCM_16")

        fs = max(0, int(round(t0 * 1000.0 / frame_period)))
        fe = min(len(f0_a), max(fs + 6, int(round(t1 * 1000.0 / frame_period))))
        f0 = f0_a[fs:fe].copy()
        sp = np.maximum(sp_a[fs:fe] * (gain ** 2), 1e-16)
        ap = np.clip(ap_a[fs:fe].copy(), 0.0, 1.0)

        nf = len(f0)
        v_idx = np.where(f0 > 0)[0]
        med_f0 = float(np.median(f0[v_idx])) if len(v_idx) > 0 else 380.0
        cf = min(int(round(csec * 1000.0 / frame_period)), max(2, nf // 3))
        vs = max(cf, int(v_idx[0]) + 1) if len(v_idx) >= 4 else cf
        ve = max(vs + 2, int(v_idx[-1]) - 1) if len(v_idx) >= 4 else max(vs + 2, nf - 2)
        ve = min(ve, nf - 1)
        vs = min(vs, max(0, ve - 1))
        if ve - vs >= 5:
            for b_i in range(sp.shape[1]):
                sp[vs : ve + 1, b_i] = np.convolve(np.pad(sp[vs : ve + 1, b_i], 2, mode="edge"), np.ones(5) / 5.0, mode="valid")
        bank[sym] = {"f0": f0, "sp": sp, "ap": ap, "med_f0": med_f0, "v_start": vs, "v_end": ve, "n_frames": nf}
    return bank, band_ap_mult


def synthesize_event_world(
    item: dict[str, object],
    band_ap_mult: np.ndarray,
    pitch_segs: list[tuple[float, float, int]],
    eff_dur: float,
    sr: int = 48000,
    frame_period: float = 5.0,
) -> np.ndarray:
    """使用频段强抑噪 WORLD 声码器重合成单个音节。"""
    sf0: np.ndarray = item["f0"]  # type: ignore[assignment]
    ssp: np.ndarray = item["sp"]  # type: ignore[assignment]
    sap: np.ndarray = item["ap"]  # type: ignore[assignment]
    med_f0 = float(item["med_f0"])  # type: ignore[arg-type]
    vs = int(item["v_start"])  # type: ignore[arg-type]
    ve = int(item["v_end"])  # type: ignore[arg-type]
    slen = int(item["n_frames"])  # type: ignore[arg-type]

    n_out = max(6, int(round(eff_dur * 1000.0 / frame_period)))
    cons_out = min(vs, max(2, int(n_out * 0.28)))
    tail_out = min(max(0, slen - 1 - ve), max(1, int(n_out * 0.08)))
    body_out = max(1, n_out - cons_out - tail_out)

    idx_c = np.linspace(0.0, max(0.0, float(vs - 1)), cons_out) if cons_out > 0 else np.array([])
    idx_b = np.linspace(float(vs), float(ve), body_out)
    idx_t = np.linspace(float(ve), float(slen - 1), tail_out) if tail_out > 0 else np.array([])
    sidx = np.concatenate([idx_c, idx_b, idx_t])[:n_out]
    i0 = np.floor(sidx).astype(np.int64)
    i1 = np.minimum(i0 + 1, slen - 1)
    fr = (sidx - i0)[:, None]
    osp = ssp[i0] * (1.0 - fr) + ssp[i1] * fr
    oap_raw = sap[i0] * (1.0 - fr) + sap[i1] * fr

    tf = np.arange(n_out, dtype=np.float64) * (frame_period / 1000.0)
    of0 = np.full(n_out, midi_to_hz(pitch_segs[0][2]), dtype=np.float64)
    for k, (ps, pe, mp) in enumerate(pitch_segs):
        hz = midi_to_hz(mp)
        of0[tf >= ps] = hz
        if k > 0:
            phz = midi_to_hz(pitch_segs[k - 1][2])
            gm = (tf >= ps) & (tf <= ps + 0.016)
            if np.any(gm):
                of0[gm] = phz * ((hz / phz) ** ((tf[gm] - ps) / 0.016))
    unv = (sf0[i0] <= 0.0) & (np.arange(n_out) < cons_out)
    of0[unv] = 0.0

    oap = oap_raw.copy()
    oap[~unv] = (oap_raw[~unv] ** 2.2) * band_ap_mult

    main_hz = midi_to_hz(pitch_segs[0][2])
    pr = np.clip(main_hz / max(med_f0, 120.0), 0.65, 1.65)
    osp = warp_spectral_envelope(osp, float(np.clip(1.03 * (pr ** 0.06), 0.96, 1.12)))

    y = pw.synthesize(np.ascontiguousarray(of0), np.ascontiguousarray(osp), np.ascontiguousarray(oap), sr, frame_period=frame_period)
    tgt_n = max(1, int(round(eff_dur * sr)))
    if len(y) > tgt_n:
        y = y[:tgt_n]
    elif len(y) < tgt_n:
        y = np.pad(y, (0, tgt_n - len(y)))
    fi = min(int(sr * 0.006), tgt_n // 4)
    fo = min(int(sr * 0.018), tgt_n // 3)
    if fi > 1:
        y[:fi] *= np.linspace(0.0, 1.0, fi)
    if fo > 1:
        y[-fo:] *= np.linspace(1.0, 0.0, fo)
    rms = float(np.sqrt(np.mean(y**2) + 1e-12))
    if rms > 1e-4:
        y *= 0.14 / rms
    return np.clip(y, -0.95, 0.95).astype(np.float32)


def main() -> None:
    parser = argparse.ArgumentParser(description="B 站纯净原声切片拼接调音（默认无噪 TD-PSOLA）")
    parser.add_argument("--src-mid", required=True, help="原始完整 MIDI 路径")
    parser.add_argument("--vb-wav", required=True, help="零底噪语音盒原声 WAV")
    parser.add_argument("--teio-wav", required=True, help="原版东海帝皇干声 WAV")
    parser.add_argument("--bank-dir", required=True, help="切分词素库保存目录")
    parser.add_argument("--bgm-ref", required=True, help="伴奏 WAV 路径（用于严格对齐总采样数）")
    parser.add_argument("--out-vocal", required=True, help="输出的纯净原声拼接干声 WAV")
    parser.add_argument("--engine", choices=("psola", "world"), default="psola", help="合成引擎：psola（默认无噪纯净）或 world（抑噪频谱）")
    parser.add_argument("--transpose", type=int, default=3, help="与伴奏一致的移调半音数，默认 3")
    parser.add_argument("--word-gap-ms", type=float, default=22.0, help="词组间鬼畜断句微气口（毫秒）")
    parser.add_argument("--slice-start", type=float, default=0.0, help="试听切片起始秒")
    parser.add_argument("--slice-dur", type=float, default=0.0, help="试听切片时长秒（0 表示全曲）")
    args = parser.parse_args()

    sr = 48000
    info = sf.info(args.bgm_ref)
    total_sec = info.frames / info.samplerate

    print(f"步骤 1/3: 加载并频谱降噪原声词素库 (engine={args.engine})...")
    sources = load_clean_sources(Path(args.vb_wav), Path(args.teio_wav), sr=sr)
    if args.engine == "psola":
        psola_bank = build_psola_bank(sources, Path(args.bank_dir), sr=sr)
        world_bank, band_ap_mult = {}, np.ones((1, 1))
        print(f"TD-PSOLA 纯净词素库就绪: 共 {len(psola_bank)} 个原声切片")
    else:
        psola_bank = {}
        world_bank, band_ap_mult = build_world_bank(sources, Path(args.bank_dir), sr=sr)
        print(f"抑噪 WORLD 词素库就绪: 共 {len(world_bank)} 个原声切片")

    print("步骤 2/3: 解析全曲 558 音符并合并连滑事件...")
    events = build_merged_events(Path(args.src_mid), transpose=args.transpose)

    if args.slice_dur > 0:
        out_samples = int(round(args.slice_dur * sr))
        t_offset = args.slice_start
        active_events = [
            ev for ev in events
            if float(ev["t0"]) + float(ev["dur"]) >= args.slice_start
            and float(ev["t0"]) <= args.slice_start + args.slice_dur
        ]
    else:
        out_samples = int(round(total_sec * sr))
        t_offset = 0.0
        active_events = events
    print(f"待合成事件数: {len(active_events)} (总时长 {out_samples/sr:.2f}s)")

    print(f"步骤 3/3: 逐音 {args.engine.upper()} 无噪拼接调音渲染...")
    canvas = np.zeros(out_samples, dtype=np.float64)
    gap_sec = args.word_gap_ms / 1000.0

    for ev in active_events:
        lyr = str(ev["lyric"])
        t0 = float(ev["t0"]) - t_offset
        dur = float(ev["dur"])
        next_gap = float(ev.get("next_gap", 1.0))
        legato_out = (not bool(ev["next_is_word"])) and (next_gap < 0.040)

        if ev["next_is_word"] and dur > 0.22:
            eff_dur = max(0.12, dur - min(gap_sec, dur * 0.13))
        elif legato_out:
            # 词内相邻音节轻延展 14ms 做余弦交叉叠化，让“阿西嘎/哈基米/哦马自立”圆润顺滑
            eff_dur = dur + 0.014
        else:
            eff_dur = dur

        if args.engine == "psola":
            seg_audio = synthesize_event_psola(
                psola_bank[lyr],
                ev["pitch_segs"],  # type: ignore[arg-type]
                eff_dur,
                is_word_start=bool(ev["is_word_start"]),
                legato_out=legato_out,
                sr=sr,
            )
        else:
            seg_audio = synthesize_event_world(world_bank[lyr], band_ap_mult, ev["pitch_segs"], eff_dur, sr=sr)  # type: ignore[arg-type]

        st = int(round(t0 * sr))
        ed = st + len(seg_audio)
        src_st = 0
        if st < 0:
            src_st = -st
            st = 0
        if ed > out_samples:
            ed = out_samples
        copy_len = ed - st
        if copy_len > 0 and src_st < len(seg_audio):
            canvas[st:ed] += seg_audio[src_st : src_st + copy_len]

    peak = float(np.max(np.abs(canvas)))
    if peak > 0.92:
        canvas *= 0.92 / peak
    out_path = Path(args.out_vocal)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_path.as_posix(), canvas.astype(np.float32), sr, subtype="PCM_16")
    print(f"纯净原声拼接干声完成: {out_path.as_posix()} (dur={out_samples/sr:.2f}s)")


if __name__ == "__main__":
    main()
