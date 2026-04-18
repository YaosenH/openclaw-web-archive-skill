# Web Archive Skill for OpenClaw

English | [中文](#中文版本)

---

An OpenClaw skill that archives webpages locally, capturing the complete page content including HTML, extracted text, links, images, and resources.

## 📋 Features

- **Complete Page Capture**: Saves raw HTML, extracted text, and all page resources
- **Link Inventory**: Discovers and catalogs all unique links on the page
- **Image Download**: Downloads all images referenced by the page (including lazy-loaded and data URIs)
- **Structured Output**: Organizes everything in a clear, documented format
- **Metadata Tracking**: Records page title, timestamps, and statistics

## 📦 What Gets Saved

For each archived URL, you'll get:

| File | Description |
|------|-------------|
| `page.html` | Raw HTML source |
| `page.txt` | Extracted visible text |
| `links.json` | All discovered links (with types) |
| `images.json` | Image inventory + download results |
| `resources.json` | Scripts, stylesheets, icons, canonical URLs |
| `metadata.json` | Page metadata and summary counts |
| `assets/images/` | Downloaded image files |

## 🚀 Quick Start

### Installation

```bash
# Copy the skill to your OpenClaw skills directory
cp -r /path/to/web-archive ~/.openclaw/skills/
```

### Usage

Ask Claw to save a webpage:

```
save this page: https://example.com
```

Or use the script directly:

```bash
# Archive to default location (artifacts/web-archive/)
python3 scripts/save_webpage.py "https://example.com"

# Specify custom output directory
python3 scripts/save_webpage.py "https://example.com" --out /my/custom/path
```

## 📁 Output Structure

```
artifacts/web-archive/
└── example.com/
    └── 20260418-141717-example/
        ├── page.html
        ├── page.txt
        ├── metadata.json
        ├── links.json
        ├── images.json
        ├── resources.json
        ├── summary.md
        └── assets/
            └── images/
                ├── banner.png
                ├── logo.svg
                └── ...
```

## ⚠️ Limitations

- **Non-rendered HTML**: Saves the fetched HTML response, not a browser-rendered DOM. JavaScript-heavy sites may have incomplete content in `page.txt`.
- **Single Page**: Designed for single-page archiving, not recursive site crawling (unless you extend the script).
- **Relative URLs**: All links and images are resolved to absolute URLs before saving.

## 🛠️ Technical Details

### Script: `save_webpage.py`

**Arguments:**
- `URL` (required): The webpage URL to archive
- `--out` (optional): Custom output directory path
- `--force` (optional): Force overwrite existing directory

**Environment:**
- Python 3.9+
- No external dependencies (uses standard library only)

## 📜 License

MIT License

---

<a name="中文版本"></a>

# Web Archive Skill for OpenClaw（中文版本）

[English](#web-archive-skill-for-openclaw) | 中文

---

一个用于 OpenClaw 的技能，可以本地归档网页，捕获完整的页面内容，包括 HTML、提取的文本、链接、图片和资源。

## 📋 功能特点

- **完整页面捕获**: 保存原始 HTML、提取的文本和所有页面资源
- **链接目录**: 发现并编目页面上的所有唯一链接
- **图片下载**: 下载页面引用的所有图片（包括懒加载和数据 URI）
- **结构化输出**: 以清晰、有文档的格式组织所有内容
- **元数据追踪**: 记录页面标题、时间戳和统计信息

## 📦 保存内容

每个归档的 URL 都会生成以下内容：

| 文件 | 描述 |
|------|------|
| `page.html` | 原始 HTML 源码 |
| `page.txt` | 提取的可见文本 |
| `links.json` | 所有发现的链接（带类型） |
| `images.json` | 图片清单 + 下载结果 |
| `resources.json` | 脚本、样式表、图标、规范 URL |
| `metadata.json` | 页面元数据和统计计数 |
| `assets/images/` | 下载的图片文件 |

## 🚀 快速开始

### 安装

```bash
# 将技能复制到你的 OpenClaw 技能目录
cp -r /path/to/web-archive ~/.openclaw/skills/
```

### 使用

告诉 Claw 保存一个网页：

```
保存这个页面：https://example.com
```

或者直接运行脚本：

```bash
# 归档到默认位置 (artifacts/web-archive/)
python3 scripts/save_webpage.py "https://example.com"

# 指定自定义输出目录
python3 scripts/save_webpage.py "https://example.com" --out /my/custom/path
```

## 📁 输出结构

```
artifacts/web-archive/
└── example.com/
    └── 20260418-141717-example/
        ├── page.html
        ├── page.txt
        ├── metadata.json
        ├── links.json
        ├── images.json
        ├── resources.json
        ├── summary.md
        └── assets/
            └── images/
                ├── banner.png
                ├── logo.svg
                └── ...
```

## ⚠️ 限制说明

- **非渲染 HTML**: 保存的是获取的 HTML 响应，而不是浏览器渲染的 DOM。重度 JavaScript 网站在 `page.txt` 中可能内容不完整。
- **单页归档**: 设计用于单页归档，不递归爬取整个网站（除非你扩展脚本）。
- **相对 URL**: 所有链接和图片在保存前都会解析为绝对 URL。

## 🛠️ 技术细节

### 脚本：`save_webpage.py`

**参数：**
- `URL` (必需): 要归档的网页 URL
- `--out` (可选): 自定义输出目录路径
- `--force` (可选): 强制覆盖已存在的目录

**环境要求：**
- Python 3.9+
- 无外部依赖（仅使用标准库）

## 📜 许可证

MIT License

---

## 🤝 Contributing / 贡献

Contributions are welcome! Please feel free to submit a Pull Request.

欢迎贡献！请随时提交 Pull Request。

## 📮 Support / 支持

If you have any questions or issues, please [open an issue](https://github.com/YaosenH/openclaw-web-archive-skill/issues).

如有任何问题，请 [提交 issue](https://github.com/YaosenH/openclaw-web-archive-skill/issues)。
