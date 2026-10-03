# 小行星命名研究库

这是一个完全独立的静态网站。页面和 26,522 条小行星记录均保存在本仓库中，运行时不连接外部查询 API。

## 发布到自己的 GitHub

1. 在自己的 GitHub 账户中新建一个空仓库，例如 `asteroid-naming`。不要勾选自动创建 README、许可证或 `.gitignore`。
2. 把本地仓库连接到新仓库：

```powershell
git remote add origin https://github.com/你的用户名/asteroid-naming.git
git push -u origin main
```

3. 在 GitHub 仓库中打开 **Settings → Pages**，把 **Source** 设置为 **GitHub Actions**。
4. 打开 **Actions**，等待“发布静态网站到 GitHub Pages”完成。

网站地址通常为：

```text
https://你的用户名.github.io/asteroid-naming/
```

## 本地预览

不要直接双击 `site/index.html`，浏览器通常会阻止 `file://` 页面读取 JSON。使用本地静态服务器：

```powershell
python -m http.server 8000 --directory site
```

然后访问 <http://127.0.0.1:8000>。

## 更新静态数据

```powershell
python scripts/export_static_catalog.py path\to\asteroids.sqlite3 --output site/data/catalog.json
```

## 名称来源语言重分类

语言字段按“小行星名称本身源自哪种语言”归类，人名、姓氏、地名、机构名和普通词均纳入。正式引文明示语言时优先采用；否则可依据神话传统或命名对象的文化语言作带置信度的推定。引文本身使用英语并不代表名称源自英语，证据不足的记录明确标为“无法确定”。

```powershell
python scripts/reclassify_name_languages.py
```

## 名称来源与神话人物分类

在独立的数据增强步骤中，为每条记录写入名称来源、判定依据、置信度和复核状态，并把神话、传说或宗教叙事中具有身份的个体归入“神话人物”：

```powershell
python scripts/enrich_name_origins.py site/data/catalog.json
```

## 分类流程状态与验收

当前目录中的全库分类是旧版结果，**不能视为已经完成全库语义研究**。历史脚本
`expert_review_all_names.py` 中的两个 profile 都是关键词/正则规则函数，不是专家或独立
Agent；脚本还可能继承旧类别，并曾由启发式分数自动生成“已证实”状态。该脚本现在默认
拒绝运行，只能显式确认后用于候选生成或回归比较。

改进流程先建立 60 条盲审评测（40 条开发集、20 条留出集），分别验收命名对象、类别、
语言以及“无直接依据却标为已证实”的情况。详细协议见
[`docs/classification-review-protocol.md`](docs/classification-review-protocol.md)。

```powershell
python scripts/build_blind_evaluation.py
python scripts/build_reference_answers.py
python scripts/audit_classification_pipeline.py
python scripts/compare_evaluation.py
```

评测新结果位于 `data/evaluation/`，不会覆盖 `site/data/catalog.json`。旧字段 `cs` 仅是历史
启发式分数，不是统计概率，也不能单独推出“已证实”。

## 中国相关名称交叉复核

孙国佑整理的[“和中国有关的小行星命名”](https://sunguoyou.lamost.org/chinaname.html)仅作为中文辅助索引。构建脚本动态发现 Ninja Tables 数据地址，再按永久编号用 JPL SBDB 核对名称、SPK-ID 与正式命名引文；缓存和网页快照保存在已忽略的 `.china-cache` 目录。

```powershell
python scripts/review_china_names.py
python scripts/apply_china_review.py
```

交叉核对结果保存在 `data/china_name_overrides.json`。它是人工整理的覆盖层，不因写入文件
就自动成为独立证据。正式 MPC/WGSBN/JPL 引文优先决定命名对象与类别；辅助网页只提供
中文名称和中国关联线索。人物的职业、任职机构和研究领域不会替代人物本身。

## 未证实记录的单次人工式判读

当前基线中 `fs != 已证实` 的 2,149 条记录由一名命名史专家逐条阅读原始证据后直接判读。单次判读可以给出类别和 20–99 的判断可信度，不再要求两名专家一致；低证据结论继续明确显示为推测，无法形成候选对象时允许弃权。

两个批次完成后，以显式输出路径应用结果：

```powershell
python scripts/apply_single_reviews.py `
  --catalog site/data/catalog.json `
  --batch data/single_review_batch_a.json `
  --batch data/single_review_batch_b.json `
  --output site/data/catalog.json
```

应用脚本会校验 2,149 条目标的完整覆盖、编号唯一性、证据摘录、HTTP/HTTPS 来源、证据等级与分数上限，并用固定哈希保证起始的 24,373 条“已证实”记录完全不变。新结论写入 `single_review`，旧 `a1d/a2d/a3d` 只作为历史复核记录保留。
