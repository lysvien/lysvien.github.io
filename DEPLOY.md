# 部署到 lysvien.github.io

1. 在 GitHub 上新建公开仓库 **`lysvien.github.io`**，将压缩包内全部文件（包含隐藏目录 `.github/`）推到 `main` 分支根目录。
2. 开启 Pages：进入仓库 **Settings → Pages → Build and deployment**，Source 选 **Deploy from a branch**，分支选 **`main` / `/ (root)`** 并保存。
3. 开启 Actions 写入权限：进入 **Settings → Actions → General → Workflow permissions**，选 **Read and write permissions** 并保存，然后在 **Actions → Ocean Pages Sync** 手动点一次 **Run workflow** 即可拉取你的真实置顶仓库和 52 周提交绿方块。

可选联动：
- 在 GitHub 个人资料的 **Website** 栏填上 `https://lysvien.github.io`；
- 把 `Lysvien/Lysvien` 仓库 `README.md` 里的跳转链接也改成 `https://lysvien.github.io`，这样从 GitHub 个人页点一下水面就能直接进入全屏海面。
