# VN Studio · 视觉小说创作工作台

VN Studio 是一个用 Python 和 PySide6 开发的离线桌面写作工具。用章节树、场景卡片和剧情画布组织正文，打开写作大纲随时查看情节提示。创作时可试玩分支、定位剧本问题，也可将剧本导出为 Ren’Py 脚本或文档。

- 启动后进入项目首页，查看最近打开的项目和默认目录中的项目。右键项目卡片可打开所在文件夹、复制路径，或确认后移到回收站。
- 按 `Ctrl+R` 试玩当前章节或整部作品，按 `Ctrl+Shift+R` 检查剧情分支和素材引用。
- 按 `Ctrl+E` 导出 TXT、Markdown、Word 或 Ren’Py 脚本。项目以 JSON 保存，方便离线备份和迁移。
- Codex 和 Google Antigravity 可通过本地 MCP 编辑已保存的项目。打开项目后，在工具栏 **MCP** 查看工具列表和该项目最近的 Agent 写入。详见 [MCP 使用指南](vn_studio/MCP.md)。

## 从源码运行

建议使用 Python 3.13（与 Windows CI 一致）。在仓库根目录运行以下命令。

```powershell
cd vn_studio
python -m pip install -r requirements.txt
python main.py
```

首次使用可以在首页点击「打开分支示例」。完整操作、项目格式和 Windows 打包命令见 [使用指南](vn_studio/README.md)。路线模型、兼容性和验证方式见 [重构记录](vn_studio/REFACTOR.md)。

## 许可证

项目源码采用 [MIT 许可证](LICENSE)。第三方依赖及用户导入的媒体各自适用其许可证。
