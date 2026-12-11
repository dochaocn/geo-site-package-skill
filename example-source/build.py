#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小可用源码包入口。

读取 /geo/input/site.json 和 /geo/input/articles.json。
把包内 content/stock/ 里自带的文章和 GEO 输入合并：相同 ID 用 GEO 输入覆盖，其余自带文章保留。
GEO 新增文章是 Markdown：body_format 为 "markdown"（或缺省）时先用内置函数转成 HTML，
"html" 时原样嵌入。转换只用标准库，不联网装依赖。
完整站点写到 /geo/output/site/，文章映射只写 GEO 输入里的 article_id，写到 /geo/output/articles.json。
工程目录只读，临时文件只写 /tmp。
"""
import html
import json
import os
import re
import shutil
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
# GEO 正式构建时使用 /geo/input 和 /geo/output。
# 本地检查时可用环境变量改到普通文件夹。
INPUT = Path(os.environ.get("GEO_INPUT", "/geo/input"))
OUTPUT = Path(os.environ.get("GEO_OUTPUT", "/geo/output"))
STOCK = PROJECT / "content" / "stock"


def read_json(path, default):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_stock():
    articles = {}
    if not STOCK.is_dir():
        return articles
    for path in sorted(STOCK.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("id"):
            articles[str(data["id"])] = data
    return articles


def load_input_articles():
    data = read_json(INPUT / "articles.json", [])
    if isinstance(data, dict):
        data = data.get("articles") or []
    if not isinstance(data, list):
        raise SystemExit("articles.json 必须是数组")
    articles = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            raise SystemExit("文章条目必须是对象")
        article_id = str(item.get("article_id") or "").strip()
        if not article_id:
            raise SystemExit("输入文章缺少 article_id")
        if article_id in seen:
            raise SystemExit("输入文章 ID 重复：%s" % article_id)
        seen.add(article_id)
        slug = str(item.get("slug") or article_id).strip().strip("/")
        articles.append({
            "id": article_id,
            "slug": slug or article_id,
            "title": str(item.get("title") or article_id),
            "summary": str(item.get("summary") or ""),
            "body": str(item.get("body") or ""),
            "body_format": str(item.get("body_format") or "markdown"),
        })
    return articles


def inline(text):
    """极简行内 Markdown：链接、行内代码、粗体、斜体。先转义再替换。"""
    text = html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    return text


def markdown_to_html(text):
    """极简 Markdown 转 HTML：标题、段落、列表、引用、分隔线、围栏代码块、表格。

    按行解析，只用标准库。不支持的语法按普通文本输出，不抛错。
    """
    out = []
    list_tag = None  # "ul" 或 "ol"
    in_code = False
    code_lines = []
    quote_lines = []
    table_rows = []

    def close_list():
        nonlocal list_tag
        if list_tag:
            out.append("</%s>" % list_tag)
            list_tag = None

    def close_quote():
        if quote_lines:
            out.append("<blockquote>%s</blockquote>" % "<br>".join(inline(q) for q in quote_lines))
            quote_lines.clear()

    def close_table():
        if table_rows:
            out.append(render_table(table_rows))
            table_rows.clear()

    for line in str(text).split("\n"):
        stripped = line.strip()
        # 围栏代码块
        if stripped.startswith("```"):
            if in_code:
                out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(code_lines)))
                code_lines.clear()
                in_code = False
            else:
                close_list()
                close_quote()
                close_table()
                in_code = True
            continue
        if in_code:
            code_lines.append(line)
            continue
        # 表格：连续的 | 行
        if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1:
            close_list()
            close_quote()
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                continue  # 分隔行
            table_rows.append(cells)
            continue
        close_table()
        if not stripped:
            close_list()
            close_quote()
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            close_list()
            close_quote()
            level = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (level, inline(m.group(2)), level))
            continue
        if stripped in ("---", "***", "___"):
            close_list()
            close_quote()
            out.append("<hr>")
            continue
        if stripped.startswith(">"):
            close_list()
            quote_lines.append(stripped.lstrip("> ").strip())
            continue
        m = re.match(r"^[-*]\s+(.*)$", stripped)
        if m:
            close_quote()
            if list_tag != "ul":
                close_list()
                out.append("<ul>")
                list_tag = "ul"
            out.append("<li>%s</li>" % inline(m.group(1)))
            continue
        m = re.match(r"^\d+\.\s+(.*)$", stripped)
        if m:
            close_quote()
            if list_tag != "ol":
                close_list()
                out.append("<ol>")
                list_tag = "ol"
            out.append("<li>%s</li>" % inline(m.group(1)))
            continue
        close_list()
        close_quote()
        out.append("<p>%s</p>" % inline(stripped))
    close_list()
    close_quote()
    close_table()
    if in_code and code_lines:
        out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(code_lines)))
    return "\n".join(out)


def render_table(rows):
    """把连续的 | 行渲染成 <table>。第一行是表头。"""
    head, *body = rows
    parts = ["<table><thead><tr>"]
    parts.extend("<th>%s</th>" % inline(c) for c in head)
    parts.append("</tr></thead><tbody>")
    for row in body:
        parts.append("<tr>")
        parts.extend("<td>%s</td>" % inline(c) for c in row)
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def render_body(article):
    """按 body_format 输出正文 HTML。markdown（或缺省）转换，html 原样。"""
    body = str(article.get("body") or "")
    fmt = str(article.get("body_format") or "markdown").lower()
    if fmt == "html":
        return body
    return markdown_to_html(body)


def summary_of(article):
    summary = str(article.get("summary") or "").strip()
    if summary:
        return summary
    # 取正文首段，剥掉 Markdown 标记只留纯文本
    for line in str(article.get("body") or "").split("\n"):
        s = re.sub(r"^#{1,6}\s+", "", line.strip())
        s = re.sub(r"^[-*]\s+", "", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = s.replace("`", "").replace("**", "")
        if s:
            return s[:60] + ("…" if len(s) > 60 else "")
    return ""


def page(title, body_html, summary=""):
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>%s</title></head><body><h1>%s</h1>%s%s</body></html>\n"
        % (html.escape(title), html.escape(title),
           ("<p><em>%s</em></p>" % html.escape(summary)) if summary else "",
           body_html)
    )


def main():
    site_conf = read_json(INPUT / "site.json", {})
    origin = str(site_conf.get("origin") or "").rstrip("/")

    merged = load_stock()
    mapping = {}
    for article in load_input_articles():
        merged[article["id"]] = article
        mapping[article["id"]] = "/" + article["slug"]

    site = OUTPUT / "site"
    if site.exists():
        shutil.rmtree(site)
    site.mkdir(parents=True)

    links = []
    for article in merged.values():
        slug = str(article.get("slug") or article["id"]).strip().strip("/")
        filename = slug + ".html"
        (site / filename).write_text(
            page(str(article.get("title") or article["id"]),
                 render_body(article),
                 summary_of(article)),
            encoding="utf-8",
        )
        links.append('<li><a href="%s">%s</a></li>' % (html.escape(filename), html.escape(str(article.get("title") or article["id"]))))

    index = (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>首页</title></head><body><h1>首页</h1>"
        "<p>%s</p><ul>%s</ul></body></html>\n"
        % (html.escape(origin), "".join(links))
    )
    (site / "index.html").write_text(index, encoding="utf-8")
    (OUTPUT / "articles.json").write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()