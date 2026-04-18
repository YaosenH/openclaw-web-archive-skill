#!/usr/bin/env python3
"""Archive a single webpage to local files, including images and link manifests."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote_to_bytes, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

try:
    import requests
except Exception:  # pragma: no cover - fallback path
    requests = None


DEFAULT_TIMEOUT = 20
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; OpenClaw-WebArchive/1.0; +https://github.com/openclaw)"
)
BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "br",
    "div",
    "dl",
    "dt",
    "dd",
    "fieldset",
    "figcaption",
    "figure",
    "footer",
    "form",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "tr",
    "ul",
}
SKIP_TEXT_TAGS = {"script", "style", "svg", "template"}
IMAGE_SOURCE_ATTRS = (
    "src",
    "data-src",
    "data-original",
    "data-lazy-src",
    "data-actualsrc",
)
IMAGE_SRCSET_ATTRS = ("srcset", "data-srcset")


@dataclass
class FetchResult:
    url: str
    status_code: int
    headers: dict[str, str]
    content: bytes
    text: str


def slugify(value: str, fallback: str = "item", max_length: int = 80) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    value = re.sub(r"-{2,}", "-", value).strip("-._")
    if not value:
        value = fallback
    return value[:max_length].strip("-._") or fallback


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return now_utc().isoformat(timespec="seconds")


def default_output_dir(url: str) -> Path:
    parsed = urlparse(url)
    host = slugify(parsed.netloc or "site", fallback="site")
    path_part = slugify(parsed.path.strip("/") or "index", fallback="index")
    stamp = now_utc().strftime("%Y%m%d-%H%M%S")
    return Path("artifacts") / "web-archive" / host / f"{stamp}-{path_part}"


def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalize_http_url(url: str, keep_fragment: bool = False) -> str:
    parsed = urlparse(url)
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path or "/",
            parsed.params,
            parsed.query,
            parsed.fragment if keep_fragment else "",
        )
    )


def resolve_url(raw_url: str | None, base_url: str) -> str:
    if not raw_url:
        return ""
    raw_url = raw_url.strip()
    if not raw_url:
        return ""
    if raw_url.startswith(("mailto:", "tel:", "javascript:", "data:")):
        return raw_url
    if raw_url.startswith("//"):
        scheme = urlparse(base_url).scheme or "https"
        return f"{scheme}:{raw_url}"
    return urljoin(base_url, raw_url)


def parse_srcset(value: str | None, base_url: str) -> list[str]:
    if not value:
        return []
    urls: list[str] = []
    for candidate in value.split(","):
        token = candidate.strip().split()[0] if candidate.strip() else ""
        if token:
            urls.append(resolve_url(token, base_url))
    return urls


def guess_extension(url: str, content_type: str | None = None, fallback: str = ".bin") -> str:
    if content_type:
        guessed = mimetypes.guess_extension(content_type.split(";")[0].strip())
        if guessed:
            return guessed
    suffix = Path(urlparse(url).path).suffix
    if suffix and len(suffix) <= 10:
        return suffix
    return fallback


def decode_data_uri(uri: str) -> tuple[bytes, str]:
    header, encoded = uri.split(",", 1)
    mime = "application/octet-stream"
    if header.startswith("data:"):
        mime = header[5:].split(";")[0] or mime
    if ";base64" in header:
        return base64.b64decode(encoded), mime
    return unquote_to_bytes(encoded), mime


def fetch_url(url: str, timeout: int, user_agent: str) -> FetchResult:
    headers = {"User-Agent": user_agent}
    if requests is not None:
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        return FetchResult(
            url=response.url,
            status_code=response.status_code,
            headers=dict(response.headers),
            content=response.content,
            text=response.text,
        )

    request = Request(url, headers=headers)
    with urlopen(request, timeout=timeout) as response:  # nosec B310
        content = response.read()
        headers_map = dict(response.headers.items())
        content_type = headers_map.get("Content-Type", "")
        charset_match = re.search(r"charset=([^\s;]+)", content_type, re.I)
        charset = charset_match.group(1) if charset_match else "utf-8"
        text = content.decode(charset, errors="replace")
        return FetchResult(
            url=response.geturl(),
            status_code=getattr(response, "status", 200),
            headers=headers_map,
            content=content,
            text=text,
        )


class WebpageParser(HTMLParser):
    def __init__(self, document_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.document_url = document_url
        self.base_url = document_url
        self.title_chunks: list[str] = []
        self.text_chunks: list[str] = []
        self.meta: list[dict[str, str]] = []
        self.link_events: list[dict[str, Any]] = []
        self.image_events: list[dict[str, Any]] = []
        self.script_urls: list[str] = []
        self.stylesheet_urls: list[str] = []
        self.icon_urls: list[str] = []
        self.canonical_urls: list[str] = []
        self.other_resource_urls: list[str] = []
        self._anchor_stack: list[dict[str, Any]] = []
        self._skip_depth = 0
        self._title_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {name.lower(): value or "" for name, value in attrs}
        tag = tag.lower()

        if tag in {"br", "hr"}:
            self.text_chunks.append("\n")

        if tag in SKIP_TEXT_TAGS:
            self._skip_depth += 1

        if tag == "title":
            self._title_depth += 1

        if tag == "base" and attr_map.get("href"):
            self.base_url = resolve_url(attr_map["href"], self.document_url) or self.base_url

        if tag == "meta":
            key = (
                attr_map.get("name")
                or attr_map.get("property")
                or attr_map.get("http-equiv")
                or attr_map.get("itemprop")
            )
            content = attr_map.get("content", "")
            if key or content:
                self.meta.append({"key": key, "content": content})
            og_image = attr_map.get("property", "").lower() == "og:image" and attr_map.get("content")
            twitter_image = attr_map.get("name", "").lower() in {"twitter:image", "twitter:image:src"} and attr_map.get("content")
            if og_image or twitter_image:
                resolved = resolve_url(attr_map.get("content"), self.base_url)
                if resolved:
                    self.image_events.append(
                        {
                            "url": resolved,
                            "kind": "meta",
                            "alt": "",
                            "title": "",
                            "occurrence_text": attr_map.get("property") or attr_map.get("name", ""),
                        }
                    )

        if tag == "a":
            self._anchor_stack.append(
                {
                    "href": attr_map.get("href", ""),
                    "title": attr_map.get("title", ""),
                    "rel": attr_map.get("rel", ""),
                    "text_chunks": [],
                }
            )

        if tag == "img":
            self._collect_image_event(attr_map, tag_kind="img")

        if tag == "source":
            self._collect_image_event(attr_map, tag_kind="source")

        if tag == "script" and attr_map.get("src"):
            resolved = resolve_url(attr_map.get("src"), self.base_url)
            if resolved:
                self.script_urls.append(resolved)

        if tag == "link":
            href = resolve_url(attr_map.get("href"), self.base_url)
            rel_tokens = {token.strip().lower() for token in attr_map.get("rel", "").split()}
            if href:
                if "stylesheet" in rel_tokens:
                    self.stylesheet_urls.append(href)
                elif "icon" in rel_tokens or "apple-touch-icon" in rel_tokens:
                    self.icon_urls.append(href)
                elif "canonical" in rel_tokens:
                    self.canonical_urls.append(href)
                else:
                    self.other_resource_urls.append(href)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() in BLOCK_TAGS:
            self.text_chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in BLOCK_TAGS:
            self.text_chunks.append("\n")

        if tag == "a" and self._anchor_stack:
            anchor = self._anchor_stack.pop()
            resolved = resolve_url(anchor["href"], self.base_url)
            if resolved:
                text = collapse_whitespace(" ".join(anchor["text_chunks"]))
                self.link_events.append(
                    {
                        "url": resolved,
                        "text": text,
                        "title": anchor["title"],
                        "rel": anchor["rel"],
                    }
                )

        if tag == "title" and self._title_depth > 0:
            self._title_depth -= 1

        if tag in SKIP_TEXT_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._title_depth > 0:
            self.title_chunks.append(data)
            return
        if self._skip_depth > 0:
            return
        text = collapse_whitespace(data)
        if not text:
            return
        self.text_chunks.append(text)
        if self._anchor_stack:
            self._anchor_stack[-1]["text_chunks"].append(text)

    def _collect_image_event(self, attr_map: dict[str, str], tag_kind: str) -> None:
        urls: list[str] = []
        for key in IMAGE_SOURCE_ATTRS:
            if attr_map.get(key):
                urls.append(resolve_url(attr_map.get(key), self.base_url))
                break
        for key in IMAGE_SRCSET_ATTRS:
            urls.extend(parse_srcset(attr_map.get(key), self.base_url))

        alt = attr_map.get("alt", "")
        title = attr_map.get("title", "")

        seen: set[str] = set()
        for image_url in urls:
            if not image_url or image_url in seen:
                continue
            seen.add(image_url)
            self.image_events.append(
                {
                    "url": image_url,
                    "kind": tag_kind,
                    "alt": alt,
                    "title": title,
                    "occurrence_text": attr_map.get("class", "") or attr_map.get("id", ""),
                }
            )


def aggregate_links(link_events: list[dict[str, Any]], page_url: str) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    page_host = urlparse(page_url).netloc
    for event in link_events:
        url = event["url"]
        key = (
            normalize_http_url(url, keep_fragment=True)
            if url.startswith(("http://", "https://"))
            else url
        )
        if key not in grouped:
            grouped[key] = {
                "url": key,
                "occurrences": 0,
                "texts": [],
                "titles": [],
                "rels": [],
                "is_same_host": urlparse(key).netloc == page_host if key.startswith(("http://", "https://")) else False,
            }
        item = grouped[key]
        item["occurrences"] += 1
        if event.get("text") and event["text"] not in item["texts"]:
            item["texts"].append(event["text"])
        if event.get("title") and event["title"] not in item["titles"]:
            item["titles"].append(event["title"])
        if event.get("rel") and event["rel"] not in item["rels"]:
            item["rels"].append(event["rel"])
    return list(grouped.values())


def aggregate_images(image_events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for event in image_events:
        url = event["url"]
        if not url:
            continue
        if url.startswith(("http://", "https://")):
            key = normalize_http_url(url)
        elif url.startswith("data:"):
            key = f"data:{hashlib.sha256(url.encode('utf-8')).hexdigest()}"
        else:
            key = url
        if key not in grouped:
            grouped[key] = {
                "url": url,
                "occurrences": 0,
                "kinds": [],
                "alts": [],
                "titles": [],
                "local_path": None,
                "downloaded": False,
                "content_type": None,
                "size_bytes": None,
                "error": None,
            }
        item = grouped[key]
        item["occurrences"] += 1
        if event.get("kind") and event["kind"] not in item["kinds"]:
            item["kinds"].append(event["kind"])
        if event.get("alt") and event["alt"] not in item["alts"]:
            item["alts"].append(event["alt"])
        if event.get("title") and event["title"] not in item["titles"]:
            item["titles"].append(event["title"])
    return list(grouped.values())


def download_binary(url: str, timeout: int, user_agent: str) -> tuple[bytes, str | None]:
    headers = {"User-Agent": user_agent}
    if requests is not None:
        response = requests.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response.content, response.headers.get("Content-Type")

    request = Request(url, headers=headers)
    with urlopen(request, timeout=timeout) as response:  # nosec B310
        return response.read(), response.headers.get("Content-Type")


def download_images(
    images: list[dict[str, Any]],
    assets_dir: Path,
    timeout: int,
    user_agent: str,
) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    for index, image in enumerate(images, start=1):
        url = image["url"]
        try:
            if url.startswith("data:"):
                content, content_type = decode_data_uri(url)
            elif url.startswith(("http://", "https://")):
                content, content_type = download_binary(url, timeout=timeout, user_agent=user_agent)
            else:
                image["error"] = f"Unsupported image URL scheme: {urlparse(url).scheme or 'unknown'}"
                continue

            extension = guess_extension(url, content_type=content_type, fallback=".img")
            stem_source = Path(urlparse(url).path).stem or f"image-{index:03d}"
            stem = slugify(stem_source, fallback=f"image-{index:03d}", max_length=50)
            filename = f"{index:03d}-{stem}{extension}"
            target = assets_dir / filename
            target.write_bytes(content)

            image["local_path"] = target.as_posix()
            image["downloaded"] = True
            image["content_type"] = content_type or mimetypes.guess_type(target.name)[0]
            image["size_bytes"] = len(content)
        except Exception as exc:  # pragma: no cover - network variability
            image["error"] = str(exc)


def extract_text(chunks: list[str]) -> str:
    raw = "\n".join(chunks)
    lines = [collapse_whitespace(line) for line in raw.splitlines()]
    cleaned = [line for line in lines if line]
    return "\n".join(cleaned)


def build_resources(parser: WebpageParser) -> dict[str, Any]:
    def unique(values: list[str]) -> list[str]:
        seen: set[str] = set()
        ordered: list[str] = []
        for value in values:
            normalized = normalize_http_url(value) if value.startswith(("http://", "https://")) else value
            if normalized and normalized not in seen:
                seen.add(normalized)
                ordered.append(normalized)
        return ordered

    return {
        "canonical": unique(parser.canonical_urls),
        "scripts": unique(parser.script_urls),
        "stylesheets": unique(parser.stylesheet_urls),
        "icons": unique(parser.icon_urls),
        "other": unique(parser.other_resource_urls),
        "meta_tags": parser.meta,
    }


def choose_title(parser: WebpageParser, page_url: str) -> str:
    title = collapse_whitespace(" ".join(parser.title_chunks))
    if title:
        return title
    parsed = urlparse(page_url)
    fallback = parsed.path.strip("/") or parsed.netloc or page_url
    return fallback


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_summary(
    title: str,
    output_dir: Path,
    metadata: dict[str, Any],
    links: list[dict[str, Any]],
    images: list[dict[str, Any]],
) -> str:
    lines = [
        f"# {title}",
        "",
        f"- Source URL: {metadata['source_url']}",
        f"- Final URL: {metadata['final_url']}",
        f"- Saved at: {metadata['saved_at']}",
        f"- Output directory: {output_dir.as_posix()}",
        f"- Unique links: {metadata['counts']['unique_links']}",
        f"- Unique images: {metadata['counts']['unique_images']}",
        f"- Downloaded images: {metadata['counts']['downloaded_images']}",
        f"- Failed images: {metadata['counts']['failed_images']}",
        "",
        "## Files",
        "",
        f"- HTML: {metadata['files']['html']}",
        f"- Text: {metadata['files']['text']}",
        f"- Metadata: {metadata['files']['metadata']}",
        f"- Links: {metadata['files']['links']}",
        f"- Images: {metadata['files']['images']}",
        f"- Resources: {metadata['files']['resources']}",
        f"- Archive: {metadata['files']['archive']}",
        "",
        "## Sample Links",
        "",
    ]

    for link in links[:10]:
        label = ", ".join(link["texts"][:2]) if link["texts"] else "(no anchor text)"
        lines.append(f"- {label}: {link['url']}")

    lines.extend(["", "## Sample Images", ""])
    for image in images[:10]:
        label = image["alts"][0] if image["alts"] else "(no alt text)"
        lines.append(f"- {label}: {image['url']}")

    return "\n".join(lines).rstrip() + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Save a webpage to local files, including HTML, text, links, and images."
    )
    parser.add_argument("url", help="The webpage URL to archive.")
    parser.add_argument(
        "--out",
        help="Output directory. Defaults to artifacts/web-archive/<host>/<timestamp>-<path>/",
    )
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="HTTP timeout in seconds.")
    parser.add_argument(
        "--user-agent",
        default=DEFAULT_USER_AGENT,
        help="Custom User-Agent string for page and image downloads.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    target_url = args.url.strip()
    parsed = urlparse(target_url)
    if parsed.scheme not in {"http", "https"}:
        print("URL must start with http:// or https://", file=sys.stderr)
        return 2

    page = fetch_url(target_url, timeout=args.timeout, user_agent=args.user_agent)
    output_dir = Path(args.out) if args.out else default_output_dir(page.url)
    output_dir.mkdir(parents=True, exist_ok=True)

    parser = WebpageParser(page.url)
    parser.feed(page.text)
    parser.close()

    title = choose_title(parser, page.url)
    text_content = extract_text(parser.text_chunks)
    links = aggregate_links(parser.link_events, page.url)
    images = aggregate_images(parser.image_events)
    resources = build_resources(parser)

    page_html_path = output_dir / "page.html"
    page_text_path = output_dir / "page.txt"
    metadata_path = output_dir / "metadata.json"
    links_path = output_dir / "links.json"
    images_path = output_dir / "images.json"
    resources_path = output_dir / "resources.json"
    archive_path = output_dir / "archive.json"
    summary_path = output_dir / "summary.md"
    assets_dir = output_dir / "assets" / "images"

    page_html_path.write_bytes(page.content)
    page_text_path.write_text(text_content + ("\n" if text_content else ""), encoding="utf-8")

    download_images(images, assets_dir=assets_dir, timeout=args.timeout, user_agent=args.user_agent)

    failed_images = sum(1 for image in images if not image["downloaded"])
    downloaded_images = sum(1 for image in images if image["downloaded"])
    metadata = {
        "source_url": target_url,
        "final_url": page.url,
        "title": title,
        "saved_at": iso_now(),
        "status_code": page.status_code,
        "content_type": page.headers.get("Content-Type"),
        "content_length_bytes": len(page.content),
        "text_length_chars": len(text_content),
        "counts": {
            "unique_links": len(links),
            "unique_images": len(images),
            "downloaded_images": downloaded_images,
            "failed_images": failed_images,
            "scripts": len(resources["scripts"]),
            "stylesheets": len(resources["stylesheets"]),
            "icons": len(resources["icons"]),
        },
        "files": {
            "html": page_html_path.as_posix(),
            "text": page_text_path.as_posix(),
            "metadata": metadata_path.as_posix(),
            "links": links_path.as_posix(),
            "images": images_path.as_posix(),
            "resources": resources_path.as_posix(),
            "archive": archive_path.as_posix(),
            "summary": summary_path.as_posix(),
            "assets_dir": assets_dir.as_posix(),
        },
        "notes": [
            "This archive stores the fetched HTML response, not a browser-rendered DOM snapshot.",
            "Relative URLs were resolved against the page base URL before writing JSON manifests.",
        ],
    }

    write_json(links_path, links)
    write_json(images_path, images)
    write_json(resources_path, resources)
    write_json(
        archive_path,
        {
            "metadata": metadata,
            "links": links,
            "images": images,
            "resources": resources,
        },
    )
    write_json(metadata_path, metadata)
    summary_path.write_text(
        build_summary(title, output_dir, metadata, links, images),
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "ok": True,
                "title": title,
                "output_dir": output_dir.as_posix(),
                "final_url": page.url,
                "unique_links": len(links),
                "unique_images": len(images),
                "downloaded_images": downloaded_images,
                "failed_images": failed_images,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
