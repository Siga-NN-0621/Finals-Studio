---
name: finals-video
description: 在本地把每章的讲解与氛围动画渲染为 MP4，接入可选录音和字幕，选择分辨率、重做指定章节并恢复中断的任务。
---

# 渲染和恢复

从仓库根目录运行，先阅读 [媒体准备](../../docs/START.md)。输出到新目录。

1. 全课已编好时用 `python -m studio check ../work --source ../input`。其他章尚未写完时先用下一步样章命令。讲解版默认字幕。优先使用学生提供的自然录音，文件基名与知识点 ID 完全相同。学生确实要语音预览时可使用 speak。先试听术语、数字与停顿。
2. `python -m studio build ../work --out ../proof --video --proof 1 --width 960 --fps 24`。有配乐或旁白时接上对应参数。等比预览，检查字体、方向与阅读时间。时间不足也不能把预览说成全课成片。
3. 正式导出用另一个新目录，去掉 `--proof` 并检查全课，默认 1280×720、30 fps。需要更高清时加 `--width 1920`。程序使用临时离线浏览器环境和 FFmpeg，不需要学生登录任何媒体平台。
4. 如果目录里留有 render-plan.json，可用 `python -m studio resume ../out` 继续。先验证已完成的片段，保留原件。缺少 AVC 编码时可加 `--encoder ffmpeg`。若临时空间紧张，先核对空闲空间。
5. 已完成后改做指定章节，把修订版另存为新的工作区，用 `--chapters 2,4-5` 选择本次 MP4。文档和网页始终来自完整课程，未选章节不生成虚假的视频链接。
6. `python -m studio verify ../out --deep` 完整解码。对照录音检查开头、切换、结尾和静音。额外交叉检查课件最密集的一章。

参见 [导出细节](../../docs/MOTION.md)。
