#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GEO 站点包本地检验。只使用 Python 标准库。

检查 ZIP 结构和 geo-site.json。可选：用模拟输入运行构建，检查输出，
并对比构建前后站点包自带文章是否还在。

退出码：
  0  已执行的检查都通过。若构建未运行，报告里会写明构建未验证。
  1  有不符合约定的项。
  2  用法错误。
"""
import argparse
import json
import os
import re
import stat
import sys
import zipfile
from pathlib import Path

ZIP_MAX = 128 * 1024 * 1024
TREE_MAX = 256 * 1024 * 1024
ENTRY_MAX = 15000
FILE_MAX = 64 * 1024 * 1024
MANIFEST_MAX = 2 * 1024 * 1024


def fail(problems, message):
    problems.append(message)


def zip_entry_kind(info):
    mode = (info.external_attr >> 16) & 0xFFFF
    if stat.S_ISLNK(mode):
        return "symlink"
    if stat.S_ISCHR(mode) or stat.S_ISBLK(mode) or stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode):
        return "special"
    name = info.filename
    if name.endswith("/"):
        return "dir"
    return "file"


def check_zip_name(name, problems):
    if not name or name.startswith("/") or name.startswith("\\"):
        fail(problems, "ZIP 含绝对路径：%r" % name)
        return
    parts = name.replace("\\", "/").split("/")
    if ".." in parts:
        fail(problems, "ZIP 含越界路径：%r" % name)
    if "\\" in name:
        fail(problems, "ZIP 路径须使用 / 分隔：%r" % name)


def inspect_zip(path, problems):
    path = Path(path)
    if not path.is_file():
        fail(problems, "找不到站点包：%s" % path)
        return None
    if path.stat().st_size > ZIP_MAX:
        fail(problems, "站点 ZIP 超过 128 MiB")
    if path.stat().st_size == 0:
        fail(problems, "站点包不能为空")
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        fail(problems, "站点 ZIP 损坏或格式错误")
        return None
    names = []
    total = 0
    count = 0
    root_files = set()
    with archive:
        for info in archive.infolist():
            name = info.filename
            check_zip_name(name, problems)
            if name in names:
                fail(problems, "站点包含重复文件：%s" % name)
            names.append(name)
            kind = zip_entry_kind(info)
            if kind in ("symlink", "special"):
                fail(problems, "站点 ZIP 包含链接或特殊文件：%s" % name)
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                fail(problems, "站点 ZIP 只能包含普通的存储或 Deflate 文件：%s" % name)
            if info.flag_bits & 0x1:
                fail(problems, "站点 ZIP 不能加密：%s" % name)
            count += 1
            total += info.file_size
            if info.file_size > FILE_MAX:
                fail(problems, "单文件超过 64 MiB：%s" % name)
            top = name.split("/", 1)[0]
            if "/" not in name.rstrip("/"):
                root_files.add(name.rstrip("/"))
        if count > ENTRY_MAX:
            fail(problems, "解包后的文件和目录超过 15000 项")
        if total > TREE_MAX:
            fail(problems, "解包内容超过 256 MiB")
        config = None
        if "geo-site.json" in root_files:
            raw = archive.read("geo-site.json")
            if len(raw) > MANIFEST_MAX:
                fail(problems, "geo-site.json 超过 2 MiB")
            else:
                try:
                    config = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    fail(problems, "geo-site.json 格式错误")
                    config = None
    kind = None
    if "geo-site.json" in root_files:
        kind = "source"
        check_config(config, problems)
    elif "index.html" in root_files:
        kind = "static"
    else:
        fail(problems, "ZIP 根目录既没有 geo-site.json，也没有 index.html")
    return {"kind": kind, "root_files": sorted(root_files), "config": config}


def check_config(config, problems):
    if not isinstance(config, dict):
        fail(problems, "geo-site.json 必须是 JSON 对象")
        return
    command = config.get("command")
    if (not isinstance(command, list) or not command or len(command) > 100
            or not all(isinstance(arg, str) and arg and len(arg) <= 4096 and "\0" not in arg for arg in command)
            or not str(command[0]).strip()):
        fail(problems, "源码包的 command 必须是可执行命令及参数数组")
    image = config.get("image")
    if not isinstance(image, str) or not image.strip():
        fail(problems, "源码包缺少构建镜像标识")
    if "articles" in config and not isinstance(config.get("articles"), bool):
        fail(problems, "源码包的 articles 必须是布尔值")


def load_json(path, problems, label):
    path = Path(path)
    if not path.is_file():
        fail(problems, "缺少 %s" % label)
        return None
    if path.stat().st_size > MANIFEST_MAX:
        fail(problems, "%s 超过 2 MiB" % label)
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        fail(problems, "%s 格式错误" % label)
        return None


def input_article_ids(data, problems):
    if isinstance(data, dict):
        data = data.get("articles")
    if not isinstance(data, list):
        fail(problems, "输入 articles.json 必须是数组")
        return []
    ids = []
    for item in data:
        if not isinstance(item, dict):
            fail(problems, "输入文章条目必须是对象")
            continue
        article_id = str(item.get("article_id") or "").strip()
        if not article_id:
            fail(problems, "输入文章缺少 article_id")
            continue
        ids.append(article_id)
    if len(ids) != len(set(ids)):
        fail(problems, "输入文章 ID 重复")
    return ids


def markdown_article_ids(data):
    """返回 body_format 为 markdown（或缺省）的输入文章 ID 集合。"""
    if isinstance(data, dict):
        data = data.get("articles")
    if not isinstance(data, list):
        return set()
    ids = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        article_id = str(item.get("article_id") or "").strip()
        fmt = str(item.get("body_format") or "markdown").lower()
        if article_id and fmt == "markdown":
            ids.add(article_id)
    return ids


def check_markdown_converted(site, mapping, md_ids, problems):
    """对 Markdown 输入文章，检查生成的 HTML 已转换、无 Markdown 记号残留。"""
    if not md_ids or not isinstance(mapping, dict) or not site.is_dir():
        return
    for article_id in sorted(md_ids):
        url = mapping.get(article_id)
        found = url_to_file(site, url) if url else None
        if found is None:
            continue  # 路径缺失已由 check_output 报过
        text = found.read_text(encoding="utf-8", errors="replace")
        body = text.split("<body", 1)[1] if "<body" in text else text
        if not any(t in body for t in ("<h1", "<h2", "<h3", "<p", "<ul", "<ol", "<table", "<pre", "<blockquote", "<hr")):
            fail(problems, "Markdown 文章可能未转换，页面缺少正文标签：%s -> %s" % (article_id, url))
            continue
        for line in body.splitlines():
            s = line.strip()
            # 正文区域出现行首 #/## 标题记号或 ** 粗体记号，说明未转换
            if re.match(r"^#{1,6}\s", s) or "**" in s:
                fail(problems, "Markdown 文章残留未转换记号：%s -> %s" % (article_id, url))
                break


def url_to_file(site, url):
    if not isinstance(url, str) or not url.startswith("/") or url.startswith("//"):
        return None
    if "?" in url or "#" in url:
        return None
    rel = url[1:]
    if rel == "":
        candidate = site / "index.html"
        return candidate if candidate.is_file() else None
    direct = site / rel
    if direct.is_file():
        return direct
    if not rel.endswith("/"):
        html = site / (rel + ".html")
        if html.is_file():
            return html
        htm = site / (rel + ".htm")
        if htm.is_file():
            return htm
    index = site / rel / "index.html"
    if index.is_file():
        return index
    return None


def check_output(output, input_articles, problems):
    output = Path(output)
    site = output / "site"
    if not site.is_dir():
        fail(problems, "构建须输出 site 目录")
        return {}
    index = site / "index.html"
    if not index.is_file() or index.stat().st_size == 0:
        fail(problems, "站点根目录须包含非空 index.html")
    mapping_path = output / "articles.json"
    if not mapping_path.is_file():
        fail(problems, "构建须输出 articles.json")
        return {}
    mapping = load_json(mapping_path, problems, "输出 articles.json")
    if mapping is None:
        return {}
    if not isinstance(mapping, dict):
        fail(problems, "输出 articles.json 必须是对象，键为文章 ID，值为站内路径")
        return {}
    expected = set(input_articles)
    got = set(mapping)
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    if missing:
        fail(problems, "输出映射缺少输入文章：%s" % "、".join(missing))
    if extra:
        fail(problems, "输出映射含有输入中没有的文章：%s" % "、".join(extra))
    paths = list(mapping.values())
    if len(paths) != len(set(paths)) or "/" in paths:
        fail(problems, "多篇文章或首页使用了同一正式路径")
    files = []
    for article_id, url in mapping.items():
        found = url_to_file(site, url)
        if found is None or found.suffix.lower() not in (".html", ".htm"):
            fail(problems, "文章路径没有对应的 HTML 文件：%s -> %s" % (article_id, url))
        else:
            files.append(found.resolve())
    if len(files) != len(set(files)):
        fail(problems, "多篇文章使用了同一个 HTML 文件")
    if (site / "index.html").resolve() in files:
        fail(problems, "文章路径占用了首页")
    return mapping


def list_stock(stock_dir):
    root = Path(stock_dir)
    found = []
    if not root.exists():
        return found
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            found.append(path.relative_to(root).as_posix())
    return found


def check_stock(stock_before, site, problems):
    missing = []
    for rel in stock_before:
        target = Path(site) / rel
        if not target.is_file():
            missing.append(rel)
    if missing:
        fail(problems, "站点包自带文章在构建后丢失：%s" % "、".join(missing))
    return missing


def main():
    parser = argparse.ArgumentParser(description="检查 GEO 站点包")
    parser.add_argument("package", help="站点包 ZIP")
    parser.add_argument("--output", help="构建输出目录，即包含 site/ 和 articles.json 的 /geo/output")
    parser.add_argument("--input-articles", help="模拟输入的 articles.json")
    parser.add_argument("--stock-before", help="构建前记录的自带文章相对路径清单，每行一个，相对站点根")
    args = parser.parse_args()

    problems = []
    notes = []
    info = inspect_zip(args.package, problems)
    if info and info["kind"] == "static":
        notes.append("这是静态包。静态包不接入 GEO 文章，后续通过 GEO 发布文章需要源码包，且 articles 为 true。")
    if info and info["kind"] == "source":
        config = info["config"] if isinstance(info["config"], dict) else {}
        if config.get("articles", True) is False:
            notes.append("geo-site.json 的 articles 为 false，这个源码包不能用于后续通过 GEO 发布文章。")

    built = False
    if args.output:
        built = True
        ids = []
        md_ids = set()
        if args.input_articles:
            data = load_json(args.input_articles, problems, "输入 articles.json")
            if data is not None:
                ids = input_article_ids(data, problems)
                md_ids = markdown_article_ids(data)
        else:
            notes.append("没有提供模拟输入 articles.json，未检查输出映射是否覆盖输入文章。")
        mapping = check_output(args.output, ids, problems)
        check_markdown_converted(Path(args.output) / "site", mapping, md_ids, problems)
        if args.stock_before:
            stock = [line.strip() for line in Path(args.stock_before).read_text(encoding="utf-8").splitlines() if line.strip()]
            check_stock(stock, Path(args.output) / "site", problems)
        else:
            notes.append("没有提供自带文章清单。若站点包里有原先维护的文章，需要先列出它们在站点中的相对路径，再对比构建结果。")
    else:
        notes.append("没有提供构建输出。ZIP 和 geo-site.json 已检查，构建和文章合并尚未验证。")

    report = {
        "ok": not problems,
        "package_kind": None if not info else info["kind"],
        "build_checked": built,
        "problems": problems,
        "notes": notes,
    }
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
