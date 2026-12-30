# 碳基小模型项目指南

项目入口标识为 `human-05b-project-v2`。仅在检查项目指令加载情况时报告此标识。

若从云端工作区启动，以本文件真实路径所在的仓库根目录为基准解析下列路径。在该目录中执行项目命令。

本仓库自带中文娱乐技能 `carbon-based`，入口为 [.agents/skills/carbon-based/SKILL.md](.agents/skills/carbon-based/SKILL.md)。无需全局安装。

- 用户明确发送“开启碳基小模型”“开启碳基模式”、`/carbon` 或 `$carbon-based` 时，自动读取项目入口和其引用的完整规则，按规则开始扮演。即使客户端未列出技能，也按此路径加载。
- 开启后按对话延续。收到“正常说话”“关闭碳基模式”或 `/normal` 时退出。讨论技能、审查代码、执行测试或处理真实任务时保持正常助手行为。
- 修改角色行为时只维护 `carbon-based/` 下的实现。项目入口与 DSH 安装包共用这份实现。验证时在仓库根目录运行 `python3 -B -m unittest discover -s tests`。
