# music-make

基于 Antigravity 与 Google Flow Music 的 AI 音乐创作工作区。

- 完整工作流说明：[WORKFLOW.md](WORKFLOW.md)

## 项目约定

1. **创作方式**：在 Antigravity 中完成企划、作词、Style Prompt 设计与后期收尾，优先通过 `chrome-devtools` MCP 直连本机原生 Chrome（未连接时回退至内置浏览器）协作操作 [flowmusic.google](https://flowmusic.google)（自动跳转至 [flowmusic.app](https://www.flowmusic.app)，底层 Lyria 3.5）完成音频生成与精修。
2. **浏览器协作边界**：账号登录、Google One 权益授权（`Grant access`）、验证码与付费确认由用户本人在浏览器完成，随后在原标签页继续协作。
3. **按需归档**：正式创作单曲时，在 `tracks/<曲目名>/` 下保存该曲的企划/歌词与导出的音频文件（支持中文目录名）。
4. **脚本编码**：若涉及后期处理脚本，读写文本显式使用 `UTF-8` 编码，路径统一按 POSIX 斜杠（`/`）处理。
