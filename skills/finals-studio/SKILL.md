---
name: finals-studio
description: 把用户提供的一门或多门大学课程资料整理成期末复习资料包。适合从零开始、继续未完课程、克隆后直接交给 Agent 或分阶段交付的请求。
---

# 接手一门课程

从仓库根目录读 [工作说明](../../AGENTS.md) 和 [开始指南](../../docs/START.md)。若只拷走此技能，请定位包含 `studio/__main__.py` 的完整仓库。

1. 从用户消息取出资料目录、课程名、课程范围、题型、现有成果、媒体要求。已说清的事无需再问。只有材料路径或必要授权完全缺失时，才请学生补充。用与原件分离的工作目录和新的交付目录。
2. 运行 `python -m studio doctor`。按需准备隔离依赖。做整套时默认计划两本 Word、每章两版 HTML 与 MP4、课程入口和单文件随身版。没有获准录音和音乐就分别用字幕与无声动画。
3. 依次读 [资料](../finals-intake/SKILL.md)、[范围](../finals-scope/SKILL.md)，运行 ingest。你负责阅读证据、合并章节和撰写 course.json。只交给用户一份空白模板不能完成任务。
4. 先完成一个代表章节。按 [两本书](../finals-books/SKILL.md) 写知识点、答案和易错处，按 [镜头](../finals-motion/SKILL.md) 做动作。有音乐再查 [卡点](../finals-beats/SKILL.md)。用 `python -m studio build ../work --proof 1 --out ../proof` 单独看第一章，若选其他章则替换序号。需要成片可加 `--video`。核对图文和引用风格，再覆盖其余章。
5. 每章结束存盘，保留稳定编号。在工作区记录已完成和待核实的范围。材料多时逐份读取 evidence.json 的相应条目，避免拿邻近章节的原文补空白。
6. 按 [输出](../finals-video/SKILL.md) 生成成品，再按 [复核](../finals-audit/SKILL.md) 检验。需要多科入口或压缩包再看 [随身版](../finals-pocket/SKILL.md)。
7. 若学生仅要文件中的一部分，保留工作区和检查记录，只交付所需项目。重新做某章时先确认新旧编号对应，不覆盖旧稿。

## 工作区里有什么

`intake.md` 用于快速排查，`evidence.json` 保存来源和定位，`course.json` 由你编辑。对照 [完整示范](../../example/course.json) 和 [字段约定](../../docs/FORMAT.md)。人工撰写与验证分开。检查器只能证明引用存在及结构符合约定。
