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
