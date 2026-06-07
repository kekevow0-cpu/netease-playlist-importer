# Netease Playlist Importer

把 Excel 歌单导入网易云音乐的本地网页工具。它会读取表格里的歌名和歌手，自动搜索网易云歌曲，创建或覆盖指定歌单，并按表格行顺序排列。

## 适合谁

- 有一份 Excel 歌单，想导入网易云音乐。
- 不想手动搜索、逐首添加、再拖动排序。
- 希望工具只在本机运行，不把表格或 Cookie 上传到第三方服务器。

## 功能

- 本地网页界面，默认运行在 `http://127.0.0.1:8765`
- 支持 `.xlsx` / `.xlsm` 表格
- 支持直接粘贴歌单文本，不需要 Excel
- 支持列名：`Artist` / `Song`，也支持 `歌手` / `歌名`
- 粘贴文本支持 `歌名 - 歌手`、`歌手 - 歌名`、Tab、竖线、逗号、两个以上空格分隔
- Excel 会自动扫描前 10 行寻找表头；没有标准表头时，会尝试从两列/多列文本内容推断歌手和歌名列
- 自动匹配网易云歌曲并列出未匹配项
- 创建新歌单，或覆盖同名歌单内容
- 自动保持 Excel 表格顺序
- 使用本机网易云音乐客户端的登录状态

## 重要说明

这个项目是非官方工具，不隶属于网易云音乐。它使用本机网易云音乐客户端保存的登录 Cookie 调用网易云接口。请只在你自己的账号和设备上使用。

隐私边界：

- 表格文件只在本机解析。
- Cookie 只在本机读取，用来请求网易云接口。
- 工具不会把 Cookie 打印到页面、日志或上传到外部服务器。
- 默认只监听 `127.0.0.1`，不会开放到局域网。

## 安装与运行

### Windows 快速启动

1. 确认电脑已经安装 Python 3.10 或更高版本。
2. 确认网易云音乐 Windows 客户端已经登录过。
3. 双击 `start_windows.cmd`。
4. 浏览器打开 `http://127.0.0.1:8765`。

### 命令行启动

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m netease_playlist_importer.server
```

## 输入格式

### Excel 表格

最小格式如下：

| Artist | Song |
| --- | --- |
| Yung Lean | Ginseng Strip 2002 |
| Yung Lean | Kyoto |

中文列名也可以：

| 歌手 | 歌名 |
| --- | --- |
| Yung Lean | Ginseng Strip 2002 |
| Yung Lean | Kyoto |

### 粘贴文本

每行一首歌。默认格式是：

```text
Ginseng Strip 2002 - Yung Lean
Kyoto - Yung Lean
Yoshi City - Yung Lean
```

也可以在页面里切换为 `歌手 - 歌名`：

```text
Yung Lean - Ginseng Strip 2002
Yung Lean - Kyoto
Yung Lean - Yoshi City
```

还支持 Tab、竖线、逗号、两个以上空格分隔：

```text
Ginseng Strip 2002	Yung Lean
Kyoto | Yung Lean
Yoshi City, Yung Lean
Agony  Yung Lean
```

Excel 表格不再要求表头必须在第一行。工具会扫描前 10 行寻找 `Artist` / `Song`、`歌手` / `歌名`、`Track Name` / `Artist Name` 等常见写法；如果找不到表头，会尝试从两列文本里推断歌手列和歌名列。

## 使用流程

1. 打开本地网页。
2. 输入歌单名称。
3. 选择 Excel 文件，或切换到“粘贴文本”并粘贴歌曲列表。
4. 点击“匹配歌曲”。
5. 查看未匹配列表。
6. 点击“导入网易云”。

如果开启“覆盖同名歌单内容”，工具会先清空同名歌单，再按表格顺序重新写入。这样最容易保证顺序一致。

## 项目介绍

Netease Playlist Importer 是一个面向音乐整理爱好者的本地歌单导入工具。很多歌单、榜单、音乐推荐清单最初都存在 Excel、网页、聊天记录或剪贴板文本里，但把这些内容迁移到网易云音乐通常需要大量重复操作：搜索歌曲、确认艺人、添加到歌单、再手动调整顺序。本项目把这些步骤压缩成一个可审查、可本地运行的工作流。

工具的核心设计原则是“本地优先”：网页界面、表格解析、Cookie 读取和网易云接口请求都发生在用户自己的电脑上。它不会要求用户把账号 Cookie 复制出来，也不会把歌单表格上传到远端服务。对开源项目来说，这让它更容易被审计，也更适合被社区改进。

## 限制

- 目前主要支持 Windows 网易云音乐客户端。
- 搜索匹配依赖网易云搜索结果，冷门歌曲可能匹配不到。
- 如果网易云接口变更，导入或排序逻辑可能需要更新。
- 项目不会绕过版权、地区、会员或下架限制。

## 开发

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m netease_playlist_importer.server
```

目录结构：

```text
netease-playlist-importer/
  netease_playlist_importer/
    server.py
    netease.py
    spreadsheet.py
    static/
  requirements.txt
  pyproject.toml
  README.md
  LICENSE
```

## License

MIT
