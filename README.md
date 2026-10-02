# 小行星命名研究库

这是一个完全独立的静态网站。页面和 26,519 条小行星记录均保存在本仓库中，运行时不连接外部查询 API。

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

## 名称来源与神话人物分类

在独立的数据增强步骤中，为每条记录写入名称来源、判定依据、置信度和复核状态，并把神话、传说或宗教叙事中具有身份的个体归入“神话人物”：

```powershell
python scripts/enrich_name_origins.py site/data/catalog.json
```

## 全库专家复核

当前目录中的静态数据已经过全库复核。两套独立规则只读取原始证据包，不读取旧分类；两者在命名对象、实体类型和类别上一致时直接通过，否则进入裁决。专项专家覆盖了 1,674 条有正式引文但旧分类器未理解的记录，以及 417 条 1–1000 号的早期无引文记录。

重新构建时使用：

```powershell
python scripts/expert_review_all_names.py `
  --catalog site/data/catalog.json `
  --override data/expert_citation_overrides.json `
  --override data/expert_historical_overrides.json
```

`cs` 是 20–99 的 Agent 判断可信度分，不是统计概率。低证据记录会显示“最佳推断”或“低置信度推测”，并保留备选解释；连候选命名对象也无法形成时才使用“来源未考证”。网站运行时仍只读取本地 JSON，不在线查询外部接口。
