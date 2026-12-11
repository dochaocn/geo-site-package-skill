---
name: GEO 站点包制作
description: >-
  在制作或检查要上传到 GEO 平台的官网站点包时使用。引导做出可上传、可构建、之后还能通过 GEO
  发布文章的源码包，并检查站点包自带的文章有没有在构建中丢失。
---
# GEO 站点包制作

用这一份 skill 完成一整套：制作前引导 AI 做包，制作后检查，发现问题就改，再检查，直到站点包本身符合约定。

目标是：做好的站点包可以直接上传到 GEO，构建成功，之后通过 GEO 发布文章也能成功。

GEO 负责执行构建和发布。页面怎么生成，由站点包自己的构建脚本决定。GEO 不负责把 Markdown 转成 HTML，也不负责把站点包里原有的文章和 GEO 文章合并。

## 什么时候用

- 制作前：按下面的约定做站点包。
- 制作后：用同一套约定检查已有的包，不合格就改构建，再查。

## GEO 和站点包的分工

源码包在 ZIP 根目录放 `geo-site.json`。GEO 读取其中的 `image` 和 `command`，在发布构建时自己准备运行环境并执行这条命令。使用这份 skill 的人不需要在自己的电脑上事先创建下面这些路径。

构建时的目录。这些路径只存在于 GEO 为这一次构建准备的环境里，不是 Python 虚拟环境：

- `/geo/project`：站点包解压后的工程，只读。
- `/geo/input`：GEO 提供的输入，只读。里面有 `site.json`、`articles.json`，按需有 `assets/`。
- `/geo/output`：构建必须把结果写到这里。
- `/tmp`：临时文件只能写这里。这次构建的工程目录只读，不能联网。

`/geo/input` 和 `/geo/output` 是 GEO 约定的固定路径。站点包的构建脚本按这两个路径读写，GEO 正式构建时会把输入放到 `/geo/input`，并提供可写的 `/geo/output`。做包、检查包的电脑上没有这两个目录是正常的。本地检查时，在当前目录准备普通文件夹来代替它们，直接用本机的 `python3` 运行构建入口。

`site.json` 的内容是：

```json
{"origin": "https://example.com"}
```

`origin` 是正式站点地址。

## 两种包

- 静态包 `static`：ZIP 根目录有非空的 `index.html` 和完整站点资源。它不跑构建脚本。上传校验会把静态包的文章支持记为 false，所以后续要通过 GEO 发布文章时，不要用静态包。
- 源码包 `source`：ZIP 根目录有 `geo-site.json` 和构建入口，以及所需源码、模板和素材。要接入 GEO 文章，使用源码包，并且 `articles` 为 `true`。构建逻辑集中在构建入口这一个脚本里：Markdown 转换、文章合并、打包都写进它，不要再拆出多个 py 模块（详见「构建脚本要集中」）。

`geo-site.json`：

```json
{
  "image": "python-local",
  "command": ["python3", "build.py"],
  "articles": true
}
```

- `image` 是平台已登记的镜像标识，必须向平台方确认。不要使用文档示例里未登记的名字。
- `command` 是非空字符串数组，第一项是可执行命令。
- `articles` 默认 `true`。不接入 GEO 文章时才填 `false`。

## GEO 输入的 articles.json

`/geo/input/articles.json` 是这次构建的冻结快照。它包括这个官网目标上已经通过 GEO 上线的文章，加上本次要发布的那篇。本次这篇如果已经在线上，用这次指定的版本。它不是 GEO 里所有品牌的全部文章。

文件是数组。每篇的字段如下。字段名和数组结构要按这个来，内容可以很少。

```json
[
  {
    "article_id": "article_256334604535861248",
    "article_version_id": "version_example",
    "version": 1,
    "title": "示例标题",
    "body": "开头段落。\n\n## 模型矩阵与 Agent 底座\n\n正文。",
    "body_format": "markdown",
    "slug": "article-256334604535861248",
    "summary": "示例摘要",
    "metadata": {},
    "assets": []
  }
]
```

上面这篇的 `article_id`、`slug`、`body_format` 和正文里的 `## 模型矩阵与 Agent 底座` 来自一次真实发布。`article_version_id`、标题、摘要是示意。

输入为空时，这个文件是 `[]`。

## Markdown 正文必须自己转

GEO 新增文章都是 Markdown 格式：`body` 是 Markdown 文本，`body_format` 为 `"markdown"`。GEO 只做快照，不负责转换。把 Markdown 转成站点需要的 HTML，是站点包构建脚本自己的职责。这一步必须写进构建脚本，并在这里定下约定，否则站点包遇到 Markdown 文章只能原样输出或报错，发布就会失败。

转换约定：

- 构建脚本必须内置 Markdown 转 HTML 的实现，只用 Python 标准库。不能依赖 `markdown`、`mistune` 等第三方库：构建环境不联网、不能安装依赖。
- `body_format` 是 `"markdown"`（或缺省）时，先转换再写进 HTML。`body_format` 是 `"html"` 时，正文已是 HTML，原样嵌入，不再转换。
- 按行解析即可，至少要稳定支持这些语法：

| 语法 | 示例 | 输出 |
| --- | --- | --- |
| 标题 | `#`、`##`、`###`（最多到 `######`） | `<h1>`～`<h6>` |
| 段落 | 空行分隔的连续文本行 | `<p>` |
| 无序列表 | `- `、`* ` 开头 | `<ul><li>` |
| 有序列表 | `1. ` 开头 | `<ol><li>` |
| 粗体 / 斜体 | `**…**`、`*…*` | `<strong>`、`<em>` |
| 行内代码 | `` `…` `` | `<code>` |
| 链接 | `[文字](url)` | `<a href>` |
| 引用 | `> ` 开头 | `<blockquote>` |
| 分隔线 | 单独的 `---` | `<hr>` |
| 围栏代码块 | ` ``` ` 包裹 | `<pre><code>` |
| 表格 | `| a | b |` | `<table>`（不支持时按段落输出也可以，但不能报错） |

- 表格、任务列表等不支持的语法，按最接近的普通文本输出，不能抛错或中断构建。宁可降级，不能失败。
- 行内语法先做 HTML 转义再替换，正文里的 `<`、`&` 不能变成未转义的标签。
- 转换逻辑要写成独立函数，站点包自带文章（`content/stock/`）也走同一条转换路径，两种来源共用一套渲染。函数直接写进构建入口脚本，不另拆文件（见「构建脚本要集中」）。
- 摘要缺省时从正文首段提取，要先剥掉 Markdown 标记，只留纯文本。
- 本地检查的模拟输入要用 Markdown 正文，并带 `"body_format": "markdown"`，确认生成的 HTML 里是转换后的标签，而不是原文。

## 构建必须交出的结果

- `/geo/output/site/`：完整静态站，里面必须有非空的 `index.html`。
- `/geo/output/articles.json`：对象。键是输入里的 `article_id`，值是站内路径。例如 `{"article_256334604535861248": "/article-256334604535861248"}`。

映射规则：

- 必须覆盖输入里的每一个 `article_id`，不能多，不能少。
- 路径以单个 `/` 开头，不含域名、查询参数或片段。
- 路径不能重复，也不能是 `/`。
- `/example` 对应 `example.html`，`/example/` 对应 `example/index.html`。
- 每条路径都要能找到对应的 HTML 文件，而且不能和首页是同一个文件。
- 输入为空时，输出 `{}`。

站内资源用相对路径或根相对路径，引用的本地文件必须存在。

## 站点包自带的文章不能丢

站点包可能已经包含站方自己维护的文章。姜尧源码包的 `build/articles/` 里就有 79 篇。这些是站点包自带的存量，不是 GEO 输入。

合并是站点包构建自己做的。GEO 不会替它保留存量，也不会检查存量还在不在。GEO 只检查输出映射是否覆盖它给的文章。所以构建如果用 GEO 输入替换整个文章集合，存量会从生成的网站里消失，平台仍可能认为构建成功。

约定：

- 站点包里如果有自带文章，构建只能把 GEO 输入合并进去，不能清空原有文章。
- 相同 ID 可以用 GEO 输入覆盖那一篇。
- 其余自带文章必须还在 `/geo/output/site/` 里。
- 输出给 GEO 的 `/geo/output/articles.json` 只映射 GEO 输入里的 `article_id`，不要把自带存量塞进这份映射，除非那些 ID 也在输入里。
- 自带文章如果也是 Markdown 正文，和 GEO 文章走同一个转换函数。

如果检查发现自带文章不见了，先列出丢了哪些，再问用户：要保留并合并，还是确认可以去掉。用户确认之前，不要把这种结果当成通过，也不要让 AI 自行决定丢掉旧文章。

## ZIP 约定

- 必需文件直接放在 ZIP 根目录，不要再套一层文件夹。
- 单卷、未加密，存储方式为 Store 或 Deflate。
- ZIP 最大 128 MiB。解包内容和构建输出各最多 256 MiB、15000 项，文件和目录都计入。单文件最大 64 MiB。`geo-site.json` 和输出的 `articles.json` 各最大 2 MiB。
- 只包含普通文件和目录。路径用 `/` 分隔的相对路径。禁止重复条目、越界路径、符号链接和特殊文件。

## 构建脚本要集中

源码包的构建逻辑集中在**一个构建脚本**里（`geo-site.json` 的 `command` 指向它），不要拆成多个 py 文件：

- Markdown 转 HTML、文章合并、打包等全部函数都写进这个脚本内部，按顺序组织即可。
- 不要再为辅助功能单独建 py 文件（例如 `geo_md.py`、`make_geo_zip.py` 这类），它们会让包结构分散、增加遗漏风险。
- 唯一允许的例外：站点包本来就自带的大型构建体系（如已有的 `build/` 目录、模板与素材），构建入口可以调用它们，但**为 GEO 新增的逻辑**（转换、合并、打包）必须内联在构建入口里。
- 如果构建入口已经很长，宁可保持一个文件，也不要为了「整洁」拆出多个小模块——GEO 构建环境只看 `command` 那一条命令，单文件最不容易出错。

## 制作步骤

1. 判断要交付的是源码包。后续要靠 GEO 发文章，就做源码包，`articles` 为 `true`。
2. 在 ZIP 根目录放 `geo-site.json` 和构建入口。`image` 填平台已登记的镜像标识。
3. 构建入口读取 `/geo/input/site.json` 和 `/geo/input/articles.json`。
4. 在构建入口脚本里实现 Markdown 转 HTML 的函数（见「Markdown 正文必须自己转」），只用标准库，GEO 文章和自带文章共用。函数写进构建入口，不另拆 py 文件（见「构建脚本要集中」）。
5. 如果包里有自带文章，先保留它们，再按 ID 合并 GEO 输入。
6. 为合并后的每篇文章生成独立 HTML，写到 `/geo/output/site/`。GEO 输入的文章正文先转换再输出。
7. 写出 `/geo/output/articles.json`，只包含 GEO 输入的文章 ID。
8. 确认完整站点在 `/geo/output/site/`，且有非空 `index.html`。不要只写到工程自己的 `dist/`。
9. 临时文件写 `/tmp`。不要修改只读的工程目录，不要联网下载依赖。
10. 打包时让 `geo-site.json` 和构建入口位于 ZIP 根目录。

## 检查和纠错

按这个顺序循环，直到通过：

1. 检查 ZIP 根目录、压缩方式、链接、大小。
2. 检查 `geo-site.json` 的 `image`、`command`、`articles`。
3. 准备模拟输入：`site.json` 和一篇文章的 `articles.json`，字段名与上面的示例一致，正文用 Markdown 并带 `"body_format": "markdown"`。
4. 构建前，找出站点包自带的文章，记下它们生成后在站点根下的相对路径，例如 `stock-demo.html`。一行一个，存成清单。
5. 用本机的 `python3` 运行构建入口。在当前目录准备 `local-input` 和 `local-output`。把模拟输入的 `site.json` 和 `articles.json` 放进 `local-input`。构建入口默认读写 `/geo/input` 和 `/geo/output`；本地检查时用环境变量改到这两个普通文件夹：

```bash
GEO_INPUT="$PWD/local-input" GEO_OUTPUT="$PWD/local-output" python3 build.py
```

构建入口要支持这两个环境变量，未设置时仍使用 `/geo/input` 和 `/geo/output`，这样 GEO 正式构建不受影响。如果已有站点包把路径写死了，不要改要上传的包。把构建入口复制到临时目录，只在副本里把这两个路径换成 `local-input` 和 `local-output`，再运行副本。

6. 检查输出目录里的 `site/index.html` 非空，以及输出映射是否正好覆盖模拟输入的 `article_id`，路径是否对应 HTML。本地这次的输出目录是 `local-output`。GEO 正式构建时，这个输出目录是 `/geo/output`。
7. 用构建前的清单检查自带文章是否还在输出目录的 `site/` 里。
8. 检查 Markdown 转换是否生效：文章页 HTML 里应有 `<h2>`、`<p>`、`<ul>` 等转换后的标签，不应原样出现 `##`、`**` 这类 Markdown 记号。
9. 有问题就改构建，然后从第 4 步再查。
10. 自带文章丢失时，先问用户是否要保留。

本地检验脚本 `check_site_package.py` 做第 1、2、6、7、8 步。它不调用平台上传接口。平台的 `POST /geo/website/upload` 需要登录、品牌和官网目标，会登记站点包并创建任务；对源码包，上传时只检查 ZIP 和 `geo-site.json`，构建在正式发布时才运行。

```bash
python3 check_site_package.py site.zip
python3 check_site_package.py site.zip \
  --output local-output \
  --input-articles local-input/articles.json \
  --stock-before stock-before.txt
```

`--output` 指向本地这次构建写出的目录，里面应有 `site/` 和 `articles.json`。它不必是 `/geo/output`。

脚本对 `body_format` 为 `"markdown"` 的输入文章，会检查映射到的 HTML 文件里已有转换后的标签且没有残留的 Markdown 标题记号；正文已是 `"html"` 的文章不做这项检查。

没有提供构建输出时，脚本只检查包结构，并注明构建尚未验证。本地没有跑通构建时，同样要标明构建未验证，不能据此说发布一定成功。

## 这份 skill 管不到的

下面这些是平台和服务器侧的配置。站点包合规了，发布仍可能卡在这里。需要向平台方确认：

- `image` 是否已登记，并且固定了镜像摘要。
- 部署引用是否对应该品牌、目标和正式域名。
- 服务器 Nginx 是否能切换到新的发布目录。

## 最小可用源码包

ZIP 根目录（一个 `geo-site.json` + 一个构建脚本，构建逻辑不拆散）：

```text
geo-site.json
build.py
content/stock/stock-demo.json
```

`content/stock/stock-demo.json` 代表站点包自带的一篇文章：

```json
{
  "id": "stock-demo",
  "slug": "stock-demo",
  "title": "站点自带文章",
  "body": "这是站点包里原先维护的一篇文章。"
}
```

`build.py` 的做法：

1. 读取包内 `content/stock/`。
2. 读取输入目录里的 `articles.json`。默认是 `/geo/input/articles.json`。本地检查时，若设置了 `GEO_INPUT`，就读那个普通文件夹。
3. 按 ID 合并，GEO 输入覆盖相同 ID。
4. 按 `body_format` 转换正文：`"markdown"` 或缺省时用内置函数转成 HTML；`"html"` 原样嵌入。转换只用标准库，不联网装依赖。
5. 为合并后的每篇文章写一个 HTML 到输出目录的 `site/`。默认输出目录是 `/geo/output`。本地检查时，若设置了 `GEO_OUTPUT`，就写到那个普通文件夹。
6. 写输出目录下的 `site/index.html`。
7. 输出映射只写 GEO 输入的 `article_id`。

用上面的模拟输入构建后，GEO 正式构建时的期望输出是：

```text
/geo/output/site/index.html
/geo/output/site/stock-demo.html
/geo/output/site/article-256334604535861248.html
/geo/output/articles.json
```

本地检查时，同样的文件出现在 `local-output/` 下，例如 `local-output/site/index.html` 和 `local-output/articles.json`。

```json
{"article_256334604535861248": "/article-256334604535861248"}
```

`stock-demo.html` 必须在。它不出现在输出映射里。