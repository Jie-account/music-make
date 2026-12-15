# AI 音乐创作工作流（Antigravity + Google Flow Music）

## 1. 工具分工

- **Antigravity（制作主控台）**：负责立项企划、作词与押韵打磨、曲式结构编排、Style Prompt 设计、浏览器协作操作，以及按需进行本地音频后期处理。
- **Google Flow Music（生成与精修工作台）**：访问 [flowmusic.google](https://flowmusic.google)（自动跳转至 [flowmusic.app](https://www.flowmusic.app)，底层为 Google DeepMind **Lyria 3.5**），以 **AI 制作人对话 + 结构化附件** 模式完成歌曲生成、局部精修与导出。
  - **结构化输入**：通过输入框旁的 `+`（`Add audio or image`）菜单附加 **`Lyrics`**（歌词）、**`Style`**（风格词）、**`Remix`**、**`Record`**（录音）、**`Audio`**（参考音频）或 **`Image`**（参考图片）。
  - **创作与管理**：支持通过主对话或左侧 **`新建侧边对话`** 探索分支版本，在 **`Producer settings`** 中维护 `Instructions` 与 `Memories`，并在右侧 **`库`** 管理 `歌曲`、`歌单`、`素材`、`Spaces` 与 `MV`。
  - **精修与导出**：支持通过对话指令或曲目编辑菜单修改曲风、人声、语言、歌词与局部段落，调节音频效果（如磁带温暖度、空间感、混响、过载），以及进行 **Stems 分轨分离**（人声、鼓组、贝斯、键盘等）与高清音频导出（具体可选格式以成品曲目导出菜单为准）。

## 2. 浏览器协作接入

- **首选方式（本机原生 Chrome + Chrome DevTools MCP，当前已就绪）**：
  1. 本机已完成 `chrome-devtools` MCP（`--autoConnect`）配置；使用时保持 Google Chrome（版本 `144+`）运行并开启 `chrome://inspect/#remote-debugging` 远程调试即可。
  2. 新对话首次连接时，如 Chrome 顶部弹出调试授权提示，点击 **允许（Allow）** 后即可直接接管已登录的 [flowmusic.app](https://www.flowmusic.app) 标签页。
  3. 直接复用本机原生 Google 登录态与系统音频输出，便于实时试听与协同操作；创作结束后可随时在 `chrome://inspect/#remote-debugging` 关闭远程调试。
- **备选方式（Antigravity 内置浏览器）**：未开启本机 Chrome 远程调试时，回退由 Antigravity 内置浏览器打开并协作操作。

## 3. 额度说明

- **音乐生成额度**：当前账号已完成 Google One 订阅权益关联，Flow Music 按对应档位（页面显示为 `PLUS`）结合每日免费创作额度与账号积分余额计费，可在工作台左下角 `Settings menu` 查看实时 `credits` 余额（具体消耗与权益以页面实时显示为准）。
- **换号或重授权处理**：若切换账号后工作台顶部再次出现 `Grant access` 权益关联横幅，由用户本人在浏览器手动点击确认即可。
- **Antigravity 额度**：对话企划、脚本处理与浏览器协作正常消耗 Antigravity 代理额度。

## 4. 四步创作流程

1. **企划与词曲设计**
   - 在 Antigravity 对话中明确：主题情绪、使用场景、纯器乐或带人声（及语种）、大致时长与参考风格。
   - 对齐曲式结构（`[Intro]`、`[Verse]`、`[Pre-Chorus]`、`[Chorus]`、`[Bridge]`、`[Outro]`）、歌词内容与 Style Prompt。
2. **浏览器协作生成**
   - 接入本机 Chrome 中已打开的 [flowmusic.app](https://www.flowmusic.app) 工作台（首次登录、Google One 权益授权或验证码由用户本人完成）。
   - 由 Antigravity 协作通过 `+` 菜单填入 **`Style`** 与 **`Lyrics`**（按需附带参考音频/图片）并配合对话说明发送生成初稿；需要对比不同编曲方向时，可使用左侧 **`新建侧边对话`** 拆分分支。
3. **试听精修与导出归档**
   - 由你直接在 Chrome 中试听初稿，并指出需要优化的听感细节（如某时间段咬字不自然、副歌张力不足、乐器层次或节奏调整）。
   - 由 Antigravity 协助通过对话指令或曲目编辑功能完成局部替换、续写、重编或混音微调。
   - 定稿后优先导出无损 **WAV**（需进 DAW 精混时同步导出 **Stems** 分轨），按曲目归档到本地 `tracks/<曲目名>/`（同时保存企划与最终歌词文档）。
4. **本地后期（按需）**
   - 需要发布成品时，在 Antigravity 中编写脚本调用 **FFmpeg** 完成裁剪首尾空白、淡入淡出、响度标准化（常用约 `-14 LUFS`）与转码 MP3。
   - 若本机尚未安装 FFmpeg，可在使用前按需安装（如 `winget install Gyan.FFmpeg`）。

## 5. 注意事项

- Flow Music 生成的音频嵌入 Google **SynthID** 不可感知数字水印。
- 制作中文人声歌曲时，建议控制每句字数贴合节拍与换气口；若个别字咬字不自然，优先针对对应段落做局部替换或改词微调。
- 账号需满足年满 18 岁及所在地区可用条件（权益详情见 [Google One AI Plans](https://one.google.com/about/google-ai-plans)）。
