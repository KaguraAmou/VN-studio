# VN Studio MCP

Codex 与 Google Antigravity 使用同一个本地 `stdio` 服务。服务读写 VN Studio 项目 JSON，可以同时在桌面端打开项目。写入后，桌面端会自动刷新未编辑的项目。如果桌面有未保存草稿，界面保留草稿并提示发生冲突。可先另存草稿，再通过「文件 → 从磁盘重新加载」刷新原项目。

## 在 VN Studio 中查看

打开项目后，点击工具栏 **MCP**，也可从 **视图 → MCP** 打开面板。

- **项目活动** 自动显示当前项目最近 30 条成功写入。选择一条关联了章节的记录，点「定位章节」即可跳到正文。磁盘有更新且桌面仍有未保存草稿时，面板会提示。
- **可用工具** 列出 Agent 可以调用的 10 个工具及各自的工具名和读写类型。Agent 仍通过 Codex 或 Antigravity 发起调用。

记录从新服务启动后开始生成。更新源码后，可重启 MCP 服务或启动它的客户端以载入新版。活动记录保存在当前操作系统用户的本地数据目录中（Windows 为 `%LOCALAPPDATA%/VNStudio/mcp-activity.sqlite3`）。记录包含项目路径的哈希、时间、操作类型，以及适用时的章节 ID 或素材数量。项目移动或另存后会按新路径展示活动。

## 安装

在源码的 `vn_studio` 目录，用 Python 3.10 或更高版本创建环境。

```powershell
python -m venv .venv-mcp
.\.venv-mcp\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv-mcp\Scripts\python.exe smoke_mcp.py
```

MCP 的 `command` 填该环境下 `python.exe` 的绝对路径。第一个 `args` 填 `vnstudio_mcp.py` 的绝对路径。默认项目目录是用户的 `Documents/VNStudioProjects`，与 VN Studio 默认保存位置一致。若项目放在别处，给 `args` 追加 `--project-root` 和项目目录的绝对路径。可重复此参数授权多个目录。

## Codex

在设置的 **MCP servers** 中新增 `vnstudio`，传输类型选 **STDIO**。也可以添加到 `~/.codex/config.toml`，把示例路径换成实际路径。

```toml
[mcp_servers.vnstudio]
command = 'C:\path\to\vn_studio\.venv-mcp\Scripts\python.exe'
args = ['C:\path\to\vn_studio\vnstudio_mcp.py']
```

## Google Antigravity

在 Antigravity 的 **插件 → 已安装 → MCP 服务器** 中复制配置文件路径。编辑该文件，将 `vnstudio` 条目合并到已有 `mcpServers` 中，把示例路径换成实际路径。完全退出并重新打开 Antigravity，然后在同一位置确认 `vnstudio` 显示为就绪。

```json
{
  "mcpServers": {
    "vnstudio": {
      "command": "C:\\path\\to\\vn_studio\\.venv-mcp\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\vn_studio\\vnstudio_mcp.py"]
    }
  }
}
```

## 工具与数据

| 用途 | 工具 |
| --- | --- |
| 找项目与读取结构 | `list_projects`、`get_project` |
| 编辑剧本 | `read_chapter`、`create_chapter`、`write_chapter` 支持追加、精确替换一处或替换整章 |
| 素材库 | `import_materials` 批量登记并绑定背景、音乐和音效，可按已有名称补绑文件。素材留在原位置。返回 `[bg:名称]` 等正文标记 |
| 章节与思维导图 | `move_chapter` 调整章节树的父子关系和思维导图的层级边。`connect_chapters`、`disconnect_chapters` 管理画布上的有向自由连线。项目启用「画布连线作为剧情流」时，相关自由连线会参与分支 |
| 写作大纲 | `edit_outline` 新建、编辑、排序并将提示关联到章节，可将关联置空以设为全局 |

先在 VN Studio 保存项目，再在客户端发起请求，例如「用 VNStudio MCP 列出我的项目」。开始写入前调用 `get_project` 或 `read_chapter`，随后用返回的 `revision` 写入。成功写入会返回新版本。收到版本冲突时，应重新读取并核对正文，再决定如何修改。项目写入沿用 VN Studio 的原子保存和 `.bak` 备份。

新版将「章节」用于存放实际剧本及其结构。打开写作大纲后，可用「＋ 新条目」快速记录情节点，它默认关联当前章节。把关联改为「全局」即可在所有章节显示。顶部开关可以在当前章节提示和完整大纲之间切换，双编辑区可通过「小窗 / 停靠」变换布局。
