# 参与改进

欢迎改进章节识别、题型适配、无障碍播放、移动端阅读与导出质量。请先阅读 [许可](LICENSE)。

1. 用你编写的虚构材料复现问题。请勿提交真实课件、账号、学号、录音、配乐、课堂影像或购买的资料。
2. 解释原行为、预期结果、运行平台、Python 版本和最小复现步骤。避免在日志和截图暴露完整个人路径。
3. 数据格式变化要同步更新校验器、示例、技能和文档。增加一个能捕获相同行为的测试。
4. 运行 `python -m unittest discover -s tests -v` 与 `python -m studio check example --source example/inputs`。影响画面或声音时，再做一次视频构建与 `verify --deep`。参考 [核验清单](docs/CHECKS.md)。
5. 修改模板后用虚构课程重新生成 Start.html 并复核公开预览，保持它不含音轨和真实课程数据。
