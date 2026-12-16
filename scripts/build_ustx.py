#!/usr/bin/env python3
"""将《骑在银龙的背上》完整 MIDI 主旋律精确映射为 OpenUtau DiffSinger 工程 (.ustx)。"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

# 37 个乐句对应的版本 B v3（基于《蓝莲哈》《基米说》等跨曲规律精修）：
# 1) 固定黄金对仗语块（哈基米+南北绿豆 ↔ 阿西嘎+椰果奶龙/哈呀库奶龙）
# 2) 宽元音（豆ou / 龙ong / 嘎a / 波o）落长音与句尾，三词清爽收束，零硬凑助词
# 3) 克制使用曼波与闹腾梗，副歌一纯正圣语铺垫、副歌二引入叮咚鸡制造递进层次
FULL_LYRIC_LINES: list[list[str]] = [
    # === 第一周期：主歌 1A（L01-L04，各 15 音：减少句中曼波堆砌，融入《蓝莲哈》"基米-阿西嘎"对仗）===
    # L01: 哈基米曼波 | 南北绿豆 | 基米 | 阿西~嘎
    ["ha", "ji", "mi", "man", "bo", "nan", "bei", "lv", "dou", "ji", "mi", "a", "xi", "+", "ga"],
    # L02: 哈呀库奶龙 | 椰果奶龙 | 曼波 | 阿西嘎~
    ["ha", "ya", "ku", "nai", "long", "ye", "guo", "nai", "long", "man", "bo", "a", "xi", "ga", "+"],
    # L03: 哦马自立~ | 南北绿豆 | 基米 | 阿西~嘎
    ["o", "ma", "zi", "li", "+", "nan", "bei", "lv", "dou", "ji", "mi", "a", "xi", "+", "ga"],
    # L04: 哈呀库那路 | 椰果奶龙 | 曼波 | 哈基~米
    ["ha", "ya", "ku", "na", "lu", "ye", "guo", "nai", "long", "man", "bo", "ha", "ji", "+", "mi"],
    # === 主歌 1B（L05: 7+7+7+8+15=44 音，采用经典 A-B-A-C 圣咏对称；L06: 15 音）===
    [
        "ha", "ji", "mi", "nan", "bei", "lv", "dou",          # A1: 哈基米 南北绿豆 (7)
        "a", "xi", "ga", "ye", "guo", "nai", "long",          # B1: 阿西嘎 椰果奶龙 (7)
        "ha", "ji", "mi", "nan", "bei", "lv", "dou",          # A2: 哈基米 南北绿豆 (7)
        "o", "ma", "zi", "li", "man", "+", "bo", "+",         # C : 哦马自立 曼~波~ (8，宽元音拉腔)
        "o", "ma", "zi", "li", "+", "nan", "bei", "lv", "dou", "ji", "mi", "a", "xi", "+", "ga",
    ],
    ["ha", "ya", "ku", "na", "lu", "ye", "guo", "nai", "long", "man", "bo", "a", "xi", "+", "ga"],
    # === 副歌前蓄力 Pre-Chorus 1（L07:15, L08:7, L09:25, L10-L12:3+3+3）===
    # L07: 哈基米 | 哦马自立 | 阿西嘎 | 曼波 | 哈基米
    ["ha", "ji", "mi", "o", "ma", "zi", "li", "a", "xi", "ga", "man", "bo", "ha", "ji", "mi"],
    # L08: 砸不砸不 哈基米（经典“砸不砸不→耶哒耶哒”成对衔接）
    ["za", "bu", "za", "bu", "ha", "ji", "mi"],
    # L09: 耶哒耶哒 哦马自立~~ | 椰果奶龙 | 哈基米 | 南北绿豆~ 阿西嘎
    [
        "ye", "da", "ye", "da", "o", "ma", "zi", "li", "+", "+",
        "ye", "guo", "nai", "long",
        "ha", "ji", "mi",
        "nan", "bei", "lv", "dou", "+", "a", "xi", "ga",
    ],
    ["ha", "ji", "mi"],
    ["a", "xi", "ga"],
    ["ha", "ji", "mi"],
    # === 副歌 1 Chorus 1（纯正典雅圣语核心，宽元音收束：豆 / 波 / 豆 / 嘎~~~~）===
    # L13: 哈呀库奶龙 | 哈基米 哈基米 南北绿豆~
    [
        "ha", "ya", "ku", "nai", "long",
        "ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+",
    ],
    # L14: 阿西嘎 椰果奶龙 | 哦马自立 曼~波~ | 哈基米 哈基米 南北绿豆~
    [
        "a", "xi", "ga", "ye", "guo", "nai", "long",
        "o", "ma", "zi", "li", "man", "+", "bo", "+",
        "ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+",
    ],
    # L15: 哈基米 椰果奶龙 | 曼波 阿西嘎~~~~（清爽三词宽元音收尾）
    [
        "ha", "ji", "mi", "ye", "guo", "nai", "long",
        "man", "bo", "a", "xi", "ga", "+", "+", "+", "+", "+",
    ],
    # === 第二周期：主歌 2A（L16-L18 各 15 音；L19 含 1 处连音共 16 音）===
    ["ye", "guo", "nai", "long", "+", "nan", "bei", "lv", "dou", "ji", "mi", "a", "xi", "+", "ga"],
    ["ha", "ya", "ku", "nai", "long", "nan", "bei", "lv", "dou", "man", "bo", "a", "xi", "ga", "+"],
    ["o", "ma", "zi", "li", "+", "ye", "guo", "nai", "long", "ji", "mi", "a", "xi", "+", "ga"],
    ["ha", "ya", "ku", "na", "lu", "nan", "bei", "lv", "dou", "man", "bo", "ha", "ji", "+", "+", "mi"],
    # === 主歌 2B（L20:44，第二遍起势融入叮咚鸡制造情绪递进；L21:15）===
    [
        "ha", "ji", "mi", "nan", "bei", "lv", "dou",
        "a", "xi", "ga", "ye", "guo", "nai", "long",
        "ding", "dong", "ji", "nan", "bei", "lv", "dou",
        "o", "ma", "zi", "li", "man", "+", "bo", "+",
        "o", "ma", "zi", "li", "+", "nan", "bei", "lv", "dou", "ji", "mi", "a", "xi", "+", "ga",
    ],
    ["ha", "ya", "ku", "na", "lu", "ye", "guo", "nai", "long", "man", "bo", "a", "xi", "+", "ga"],
    # === 副歌前蓄力 Pre-Chorus 2（L22:15, L23:7, L24:25, L25-L27:3+3+3）===
    ["ha", "ji", "mi", "o", "ma", "zi", "li", "a", "xi", "ga", "man", "bo", "ha", "ji", "mi"],
    ["za", "bu", "za", "bu", "ha", "ji", "mi"],
    [
        "ye", "da", "ye", "da", "o", "ma", "zi", "li", "+", "+",
        "ye", "guo", "nai", "long",
        "ha", "ji", "mi",
        "nan", "bei", "lv", "dou", "+", "a", "xi", "ga",
    ],
    ["ha", "ji", "mi"],
    ["a", "xi", "ga"],
    ["ha", "ji", "mi"],
    # === 副歌 2 Chorus 2（情绪升级：副歌尾句融入叮咚鸡彩蛋，依然三词清爽收尾）===
    [
        "ha", "ya", "ku", "nai", "long",
        "ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+",
    ],
    [
        "a", "xi", "ga", "ye", "guo", "nai", "long",
        "o", "ma", "zi", "li", "man", "+", "bo", "+",
        "ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+",
    ],
    [
        "ding", "dong", "ji", "ye", "guo", "nai", "long",
        "man", "bo", "a", "xi", "ga", "+", "+", "+", "+", "+",
    ],
    # === 终段大副歌与高音吟唱高潮（L31:11, L32:23）===
    ["ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+"],
    [
        "a", "xi", "ga", "ye", "guo", "nai", "long",
        "man", "bo", "a", "xi", "ga", "+", "+", "+",
        "o", "+", "+", "+", "+", "+", "+", "+",
    ],
    # === 升半音转调尾声五连咏叹（L33-L37，宽元音圣咏收官：豆 / 龙 / 豆 / 嘎 / 豆）===
    ["ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+"],
    ["ha", "ji", "mi", "ha", "ji", "mi", "ye", "guo", "nai", "long", "+"],
    ["ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+"],
    ["ha", "ji", "mi", "ha", "ji", "mi", "man", "bo", "a", "xi", "ga"],
    ["ha", "ji", "mi", "ha", "ji", "mi", "nan", "bei", "lv", "dou", "+"],
]


def _read_vlq(buf: bytes, pos: int) -> tuple[int, int]:
    """读取 MIDI 可变长度整数。"""
    val = 0
    while True:
        b = buf[pos]
        pos += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            return val, pos


def extract_melody_and_tempos(
    mid_path: Path,
    melody_channel: int = 0,
) -> tuple[int, list[tuple[int, float]], list[list[int]]]:
    """解析 MIDI，提取 TPQN、速度表与主旋律音符列表 [start_tick, dur_tick, pitch]。"""
    data = mid_path.read_bytes()
    hdr_id, hdr_len, _, ntracks, tpqn = struct.unpack(">4sIHHH", data[:14])
    if hdr_id != b"MThd":
        raise ValueError(f"无效 MIDI 文件: {mid_path.as_posix()}")

    pos = 8 + hdr_len
    tempos: list[tuple[int, float]] = []
    notes: list[list[int]] = []

    for _ in range(ntracks):
        _, tlen = struct.unpack(">4sI", data[pos : pos + 8])
        pos += 8
        end = pos + tlen
        tick = 0
        running = 0
        active: dict[int, int] = {}

        while pos < end:
            dt, pos = _read_vlq(data, pos)
            tick += dt
            st = data[pos]
            if st < 0x80:
                st = running
            else:
                pos += 1
                if st < 0xF0:
                    running = st

            if st == 0xFF:
                mt = data[pos]
                pos += 1
                ml, pos = _read_vlq(data, pos)
                md = data[pos : pos + ml]
                pos += ml
                if mt == 0x51 and ml == 3:
                    us = (md[0] << 16) | (md[1] << 8) | md[2]
                    tempos.append((tick, round(60_000_000.0 / us, 3)))
            elif st in (0xF0, 0xF7):
                sl, pos = _read_vlq(data, pos)
                pos += sl
            else:
                ev = st & 0xF0
                ch = st & 0x0F
                if ev in (0xC0, 0xD0):
                    pos += 1
                else:
                    d1, d2 = data[pos], data[pos + 1]
                    pos += 2
                    if ch != melody_channel:
                        continue
                    if ev == 0x90 and d2 > 0:
                        if d1 in active:
                            st_t = active.pop(d1)
                            notes.append([st_t, max(30, tick - st_t), d1])
                        active[d1] = tick
                    elif ev == 0x80 or (ev == 0x90 and d2 == 0):
                        if d1 in active:
                            st_t = active.pop(d1)
                            notes.append([st_t, max(30, tick - st_t), d1])

    notes.sort(key=lambda x: (x[0], x[2]))
    if not tempos:
        tempos = [(0, 120.0)]
    return tpqn, tempos, notes


def assign_lyrics_and_legato(
    notes: list[list[int]],
    transpose: int = 3,
    legato_gap_ticks: int = 96,
) -> list[dict[str, int | str]]:
    """按乐句分组校验音符数，绑定哈基米歌词，并平滑闭合乐句内 MIDI 门控微间隙。"""
    # 按休止 >= 216 tick（0.45 拍）切分 37 个乐句
    lines: list[list[list[int]]] = []
    cur = [notes[0]]
    for n in notes[1:]:
        if n[0] - (cur[-1][0] + cur[-1][1]) >= 216:
            lines.append(cur)
            cur = [n]
        else:
            cur.append(n)
    lines.append(cur)

    if len(lines) != len(FULL_LYRIC_LINES):
        raise ValueError(f"乐句数量不匹配: MIDI={len(lines)}, 歌词表={len(FULL_LYRIC_LINES)}")

    mapped: list[dict[str, int | str]] = []
    for idx, (m_line, l_line) in enumerate(zip(lines, FULL_LYRIC_LINES), 1):
        if len(m_line) != len(l_line):
            raise ValueError(f"第 {idx} 句音符数不匹配: MIDI={len(m_line)}, 歌词={len(l_line)}")
        for (st, dur, pitch), lyr in zip(m_line, l_line):
            mapped.append({
                "position": st,
                "duration": max(30, dur),
                "tone": max(36, min(96, pitch + transpose)),
                "lyric": lyr,
            })

    # 消除重叠，并闭合句内微间隙与所有 "+" 连滑前的间隙
    for i in range(len(mapped) - 1):
        cur_n = mapped[i]
        nxt_n = mapped[i + 1]
        cur_pos = int(cur_n["position"])
        cur_dur = int(cur_n["duration"])
        nxt_pos = int(nxt_n["position"])
        gap = nxt_pos - (cur_pos + cur_dur)

        if gap < 0:
            # 截断极微小的 MIDI 音符重叠，避免 OpenUtau 报 OverlapError
            cur_n["duration"] = max(15, nxt_pos - cur_pos)
        elif str(nxt_n["lyric"]).startswith("+"):
            # OpenUtau 要求 "+" 连滑音符与前一音符无缝首尾相接（Prev.End == position）
            cur_n["duration"] = max(15, nxt_pos - cur_pos)
        elif 0 < gap <= legato_gap_ticks:
            # 闭合乐句内 MIDI 门控间隙，让 DiffSinger 演唱更流畅自然
            cur_n["duration"] = nxt_pos - cur_pos

    return mapped


def format_ustx_yaml(
    project_name: str,
    singer_name: str,
    phonemizer: str,
    tempos: list[tuple[int, float]],
    notes: list[dict[str, int | str]],
    bgm_rel_path: str | None = None,
    bgm_duration_ms: float = 0.0,
) -> str:
    """生成符合 OpenUtau 0.1.576（ustx v0.7）规范的完整 YAML 工程文本。"""
    last_end = max(int(n["position"]) + int(n["duration"]) for n in notes) + 1920
    lines: list[str] = [
        f'name: "{project_name}"',
        'comment: "骑在银龙的背上（哈基米典雅圣咏完整版）— 由 scripts/build_ustx.py 自动对拍生成"',
        'output_dir: "exports"',
        'cache_dir: "UCache"',
        'ustx_version: "0.7"',
        "resolution: 480",
        "bpm: 81",
        "beat_per_bar: 4",
        "beat_unit: 4",
        "key: 0",
        "time_signatures:",
        "  - bar_position: 0",
        "    beat_per_bar: 4",
        "    beat_unit: 4",
        "tempos:",
    ]
    for pos, bpm in tempos:
        lines.append(f"  - position: {pos}")
        lines.append(f"    bpm: {bpm}")

    lines.extend([
        "tracks:",
        f'  - singer: "{singer_name}"',
        f'    phonemizer: "{phonemizer}"',
        "    renderer_settings:",
        '      renderer: "DIFFSINGER"',
        '    track_name: "哈基米主唱 (绮萱)"',
        '    track_color: "Blue"',
        "    mute: false",
        "    solo: false",
        "    volume: 0",
        "    pan: 0",
    ])

    if bgm_rel_path:
        lines.extend([
            '  - singer: ""',
            '    phonemizer: "OpenUtau.Core.DefaultPhonemizer"',
            "    renderer_settings: {}",
            '    track_name: "典雅管弦伴奏 BGM（试听参考，导出纯干声时可静音）"',
            '    track_color: "Teal"',
            "    mute: false",
            "    solo: false",
            "    volume: -4",
            "    pan: 0",
        ])

    lines.extend([
        "voice_parts:",
        f"  - duration: {last_end}",
        '    name: "骑在银龙的背上-哈基米全曲主唱"',
        '    comment: ""',
        "    track_no: 0",
        "    position: 0",
        "    notes:",
    ])

    for n in notes:
        lyr = str(n["lyric"])
        dur = int(n["duration"])
        # 对超过 1 拍的长音启用柔和典雅的轻颤音，避免生硬平直
        vib_len = 55 if (dur >= 480 and not lyr.startswith("+")) else 0
        lines.extend([
            f"      - position: {int(n['position'])}",
            f"        duration: {dur}",
            f"        tone: {int(n['tone'])}",
            f'        lyric: "{lyr}"',
            "        pitch:",
            "          data:",
            "            - {x: -40, y: 0, shape: io}",
            "            - {x: 40, y: 0, shape: io}",
            "          snap_first: true",
            "        vibrato:",
            f"          length: {vib_len}",
            "          period: 185",
            "          depth: 22",
            "          in: 20",
            "          out: 25",
            "          shift: 0",
            "          drift: 0",
            "          vol_link: 0",
        ])

    if bgm_rel_path:
        lines.extend([
            "wave_parts:",
            f'  - name: "{Path(bgm_rel_path).name}"',
            '    comment: ""',
            "    track_no: 1",
            "    position: 0",
            f'    relative_path: "{bgm_rel_path}"',
            f"    file_duration_ms: {bgm_duration_ms:.2f}",
            "    skip: 0",
            "    trim: 0",
            "    fadein: 0",
            "    fadeout: 0",
        ])
    else:
        lines.append("wave_parts: []")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="从完整 MIDI 生成 OpenUtau DiffSinger 工程 (.ustx)")
    parser.add_argument("--src-mid", required=True, help="原始完整 MIDI 路径")
    parser.add_argument("--out-ustx", required=True, help="输出 .ustx 工程路径")
    parser.add_argument(
        "--singer",
        default="Qixuan_v2.7.0_DiffSinger_OpenUtau",
        help="OpenUtau 声库目录 ID（相对于 Singers 根目录）",
    )
    parser.add_argument(
        "--phonemizer",
        default="OpenUtau.Core.DiffSinger.DiffSingerChinesePhonemizer",
        help="OpenUtau 音素器类名",
    )
    parser.add_argument("--transpose", type=int, default=3, help="移调半音数（需与伴奏一致）")
    parser.add_argument("--bgm-rel-path", default="assets/bgm_clean_t3.wav", help="伴奏相对路径")
    parser.add_argument("--bgm-duration-ms", type=float, default=397034.67, help="伴奏时长（毫秒）")
    args = parser.parse_args()

    tpqn, tempos, raw_notes = extract_melody_and_tempos(Path(args.src_mid), melody_channel=0)
    if tpqn != 480:
        raise ValueError(f"当前脚本预期 TPQN=480，实测为 {tpqn}")

    mapped_notes = assign_lyrics_and_legato(raw_notes, transpose=args.transpose)
    yaml_text = format_ustx_yaml(
        project_name="骑在银龙的背上-哈基米典雅版",
        singer_name=args.singer,
        phonemizer=args.phonemizer,
        tempos=tempos,
        notes=mapped_notes,
        bgm_rel_path=args.bgm_rel_path,
        bgm_duration_ms=args.bgm_duration_ms,
    )

    out_path = Path(args.out_ustx)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml_text, encoding="utf-8")
    print(f"已生成 OpenUtau 工程: {out_path.as_posix()} (共 {len(mapped_notes)} 个音符, 移调 {args.transpose:+d} 半音)")


if __name__ == "__main__":
    main()
