#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小可用源码包入口。

读取 /geo/input/site.json 和 /geo/input/articles.json。
把包内 content/stock/ 里自带的文章和 GEO 输入合并：相同 ID 用 GEO 输入覆盖，其余自带文章保留。
完整站点写到 /geo/output/site/，文章映射只写 GEO 输入里的 article_id，写到 /geo/output/articles.json。
工程目录只读，临时文件只写 /tmp。
"""
import html
import json
import os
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
            "body": str(item.get("body") or ""),
        })
    return articles


def page(title, body):
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>%s</title></head><body><h1>%s</h1><pre>%s</pre></body></html>\n"
        % (html.escape(title), html.escape(title), html.escape(body))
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
            page(str(article.get("title") or article["id"]), str(article.get("body") or "")),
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
