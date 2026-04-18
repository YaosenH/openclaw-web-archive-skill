---
name: web-archive
description: Save a webpage from a URL to local files, including original HTML, extracted text, discovered links, resource URLs, and downloaded images. Trigger when the user asks to save/archive/snapshot/capture a webpage or page content from a URL, or says 保存网页, 抓取页面, 网页归档, 保存图片和链接.
user-invocable: true
---

# Web Archive

Use this skill when the user gives one or more `http://` or `https://` URLs and wants a local copy of the page content.

This skill is designed for **single-page archiving**. It saves the page itself, extracts the important structured information, and downloads the page images. It does **not** recursively crawl the whole website unless the user explicitly asks for that and you extend the workflow.

## What to Save

For each URL, save these artifacts:

- Raw HTML as `page.html`
- Visible text as `page.txt`
- Page metadata and summary counts as `metadata.json`
- Unique link inventory as `links.json`
- Unique image inventory plus download results as `images.json`
- Script, stylesheet, icon, and canonical resource URLs as `resources.json`
- Downloaded image files under `assets/images/`

## Default Workflow

1. Choose an output directory under `artifacts/web-archive/` unless the user gave a different destination.
2. Run the bundled script:

```bash
python3 mem0/openclaw/skills/web-archive/scripts/save_webpage.py "<URL>"
```

3. If the user wants a specific output directory:

```bash
python3 mem0/openclaw/skills/web-archive/scripts/save_webpage.py "<URL>" --out "<OUTPUT_DIR>"
```

4. After the script finishes, inspect `metadata.json` and report:
   - Final saved path
   - Page title
   - Total unique links
   - Total unique images
   - Any download failures

## Multi-URL Usage

Archive multiple pages by invoking the script once per URL. Keep each page in its own output directory.

## Important Limits

- This workflow saves the fetched HTML response, not a browser-rendered DOM snapshot.
- JavaScript-heavy sites may hide content until a browser executes scripts. If the saved `page.txt` is sparse, tell the user the page likely requires browser rendering and that a Playwright-based follow-up may be needed.
- Relative links and image URLs are resolved to absolute URLs before being written to JSON manifests.
- The script downloads image assets referenced by the page, including common lazy-load attributes and data URI images.

## Output Expectations

When you finish, tell the user exactly where the archive was written and summarize the saved artifacts in one short paragraph.
