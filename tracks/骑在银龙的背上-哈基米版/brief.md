# 曲目企划：骑在银龙的背上（哈基米典雅版）

## 1. 创作定位与美学基调

- **底曲来源**：中岛美雪《銀の龍の背に乗って》（中文翻唱版为范玮琪《最初的梦想》）。
- **核心目标**：保留原曲**典雅、抒情、开阔、庄重**的旋律骨架与管弦/钢琴氛围，仅将歌词与声线替换为哈基米特性元素。
- **反差美学（非低俗恶搞）**：拒绝尖锐鬼畜、突兀咆哮或土味拼贴；通过**清亮灵动的萌系/二次元清透声线**与**自然融入的哈基米语料**，在庄严优美的旋律里带出轻盈、雀跃、治愈的欢乐反差。

## 2. 原曲音乐锚点

- **参考速度**：约 `82–84 BPM`（中慢板进行曲式推进，稳重而具向上张力）
- **参考拍号**：`4/4` 拍
- **参考调性**：原版 A 大调体系（具体以最终锁定的参考伴奏/音频为准）
- **标志性编曲质感**：
  - 前奏清澈而富有推进感的钢琴分解和弦
  - 主歌克制温暖的钢琴与低声部弦乐铺底
  - 副歌宽广抒情的大编制弦乐、平稳有力的鼓组与开阔混响空间

## 3. 零外设自动化生产方案

已检测本机环境：具备 `NVIDIA GeForce RTX 4060 Laptop GPU`、`Python 3.14.4`，本机原生 Chrome + `chrome-devtools` MCP 及 Google One（`PLUS`）Flow Music 权益已就绪。全程无需麦克风、乐器或人工演唱。

### 最终落地执行链路（路线一：100% 本地离线开源管线，完整全曲）

因 Google Flow Music 内容政策拦截第三方知名曲目参考音频上传，我们遵守平台政策并已全面切入本地离线开源管线（零外设、不受 4 分钟限制、100% 逐音忠于原曲旋律）：

1. **阶段一｜素材获取与全曲纯伴奏 BGM 渲染（已完成）**
   - 公开个人制作 14 轨 MIDI：[assets/ginno_ryuuno_seni_notte.mid](assets/ginno_ryuuno_seni_notte.mid)（实测 `81 BPM`，前导 1 小节 `120 BPM`，全曲 `558` 个主旋律音符）。
   - 使用 [scripts/render_bgm.py](../../scripts/render_bgm.py) 剥离第 0 轨主旋律，保留大钢琴、弦乐群、长笛、合唱铺底、贝斯与鼓组（`ch 1–13`），整体升调 **`+3` 半音**（对应清透抒情女高音音区 `G3–D5`），经 **FluidSynth v2.6.4 + GeneralUser-GS.sf2** 渲染为 48kHz 无损立体声典雅管弦伴奏：[assets/bgm_clean_t3.wav](assets/bgm_clean_t3.wav)（`6:37`）。
2. **阶段二｜全曲对拍 OpenUtau DiffSinger 工程生成（已完成 v3 精修版）**
   - 本地便携配置 **OpenUtau 0.1.576** + **绮萱 Qixuan v2.7.0 多语种 DiffSinger AI 声库** + **OpenVPI `pc_nsf_hifigan_44.1k_hop512_128bin_2025.02` 声码器**（位于工作区 `tools/`，已加入 `.gitignore`）。
   - 使用 [scripts/build_ustx.py](../../scripts/build_ustx.py) 将全曲 37 句、558 个主旋律音符逐音绑定 **版本 B v3**（遵循跨曲调研提炼的黄金对仗语块、宽元音落长音、三词清爽收尾、零硬凑助词、第二周期递增引入叮咚鸡彩蛋），自动闭合乐句内微间隙并为句尾装饰音与高音花腔绑定 `+` 丝滑连滑：[骑在银龙的背上-哈基米版.ustx](骑在银龙的背上-哈基米版.ustx)。
3. **阶段三｜干声导出与赛马娘“小马”声线转换（已完成）**
   - 已从 OpenUtau 独奏导出零串音干声：[exports/vocals_base.wav](exports/vocals_base.wav)（`6:37`，与伴奏时长误差 `< 0.01ms`）。
   - 通过 [scripts/convert_uma_voice.py](../../scripts/convert_uma_voice.py) 在本机 `RTX 4060`（CUDA FP16 + `rmvpe`）完成两版 48kHz 原味赛马娘声线转换：
     - **东海帝皇（Tokai Teio，哈基米本尊）**：[exports/vocals_tokai_teio.wav](exports/vocals_tokai_teio.wav)
     - **待兼诗歌剧（Matikanetannhauser，原版声线）**：[exports/vocals_matikane_tannhauser.wav](exports/vocals_matikane_tannhauser.wav)
   - 通过 [scripts/apply_tang_style.py](../../scripts/apply_tang_style.py) 模仿 B 站常见“修改版诗歌剧唐感”调教风格，结合全曲 MIDI 词组边界施加自适应微气口弹跳断句、Praat PSOLA 起音上滑/呆萌直音化/句尾招牌轻拐弯、高索引特征检索（`uma-Matikane_Tannhauser.index`，`index_rate=0.82`，`protect=0.15`）与 Praat 共振峰上移（`formant_ratio=1.09`），生成对比版干声：
     - **待兼诗歌剧（唐感修改版）**：[exports/vocals_matikane_tannhauser_tang.wav](exports/vocals_matikane_tannhauser_tang.wav)
   - 通过 [scripts/synth_hakimi_utau.py](../../scripts/synth_hakimi_utau.py) 还原 B 站《蓝莲哈》《哈得太逼真》等代表作的**原声切片鬼畜拼接调音（人力 VOCALOID / Melodyne 同源时域 TD-PSOLA）**路线：全量采用 `-120 dB` 零底噪原声切片并对高码率东海帝皇原声先做 STFT 频谱减法降噪（彻底消除户外风噪导致的烟嗓气噪），再经 Praat TD-PSOLA 时域波形叠加按全曲 558 音符做无噪硬量化变调与元音平滑拉伸（保留纯正非人声卡通拼接质感且元音清澈透亮）：
     - **原声拼接鬼畜版（纯净 TD-PSOLA）**：[exports/vocals_hakimi_utau_concat.wav](exports/vocals_hakimi_utau_concat.wav)
4. **阶段四｜FFmpeg 空间混响融合与母带收尾（已完成）**
   - 运行 [scripts/mix_master.py](../../scripts/mix_master.py) 对人声施加静音段底噪门（`-48 dB`）、风格化 EQ（原版 `elegant` / 唐感版 `tang` / 原声拼接版 `utau`）、轻度压缩与典雅音乐厅早反射混响，按实测电平精确配平伴奏与人声，并完成两遍 EBU R128 `-14 LUFS` 线性响度标准化，产出四版本无损 `.wav`（48kHz 24-bit）与 `320kbps .mp3` 成品供对比：
     - **原声拼接鬼畜版（B 站《蓝莲哈》同款非人声拼接质感）**：[exports/骑在银龙的背上-哈基米版-原声拼接鬼畜版.mp3](exports/骑在银龙的背上-哈基米版-原声拼接鬼畜版.mp3) / [WAV](exports/骑在银龙的背上-哈基米版-原声拼接鬼畜版.wav)
     - **待兼诗歌剧版（唐感修改版）**：[exports/骑在银龙的背上-哈基米版-待兼诗歌剧-唐感修改版.mp3](exports/骑在银龙的背上-哈基米版-待兼诗歌剧-唐感修改版.mp3) / [WAV](exports/骑在银龙的背上-哈基米版-待兼诗歌剧-唐感修改版.wav)
     - **待兼诗歌剧版（原版声线）**：[exports/骑在银龙的背上-哈基米版-待兼诗歌剧.mp3](exports/骑在银龙的背上-哈基米版-待兼诗歌剧.mp3) / [WAV](exports/骑在银龙的背上-哈基米版-待兼诗歌剧.wav)
     - **东海帝皇版（原版声线）**：[exports/骑在银龙的背上-哈基米版-东海帝皇.mp3](exports/骑在银龙的背上-哈基米版-东海帝皇.mp3) / [WAV](exports/骑在银龙的背上-哈基米版-东海帝皇.wav)

## 4. Flow Music `Style Prompt` 草案（典雅 × 欢快反差）

> **Style（英文提示词，供 Flow Music `+ Style` 使用）**
>
> `Elegant Japanese orchestral pop ballad, 83 BPM, 4/4 time, crisp emotional grand piano arpeggio intro, warm sweeping cinematic strings, steady uplifting acoustic drums, lush concert hall reverb, graceful and noble atmosphere. Lead vocal: crystal-clear, bright, sweet and agile anime-style female soprano voice with delicate vibrato, singing joyful whimsical lyrics with sincere elegance and radiant warmth, subtle playful lightness in the chorus, no harsh distortion, no chaotic comedy sound effects, polished studio mix.`

> **Producer 对话指令补充（中文/英文皆可）**
>
> 严格保留参考音频的旋律走向、速度与典雅抒情的钢琴弦乐氛围；人声采用清澈、甜润、灵动的二次元清亮女声，用认真、优雅、略带笑意的声线自然唱出哈基米歌词，副歌高音明亮舒展，保持整体的高雅质感与温暖欢乐的反差。

## 5. 目录规划

```text
tracks/骑在银龙的背上-哈基米版/
├── brief.md     # 本企划书与自动化流程方案
├── lyrics.md    # A/B 两版对拍歌词草案
├── assets/      # 参考音频、伴奏或旋律引导轨（按需放入）
└── exports/     # Flow Music 导出成品、Stems 分轨与最终母带
```
