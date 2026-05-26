# 每次改完代码后要做什么

这份清单用于每次修改代码、文档、数据库脚本或部署配置之后。目标是保证 GitHub 上的代码、版本日志、Render 部署和 Supabase 数据结构始终对得上。

## 标准流程

1. 先看当前改了什么

```bash
git status --short --branch
git diff --stat
```

确认没有误改文件，尤其不要提交 `.env.local`、`env.txt`、密钥、数据库密码或临时日志。

2. 跑本地验证

如果只是纯文档改动，可以不跑三条命令，但提交前要明确说明“本次为文档改动，未运行测试/构建”。只要改了 `src`、`supabase`、`package.json`、`render.yaml`，就必须跑。

3. 检查改动内容

```bash
git diff
```

重点看：

* 有没有把无关改动带进去。
* 有没有把密钥、token、数据库密码写进代码或文档。
* UI 文案、接口字段、数据库字段是否前后一致。
* 新增 API 是否有错误处理。
* 新增功能是否有测试或手动验证方式。
4. 更新相关文档
5. 提交代码

```bash
git add <改过的文件>
git commit -m "type: 简短说明"
```

常用提交类型：

* `feat:` 新功能
* `fix:` 修复问题
* `docs:` 文档变化
* `chore:` 配置、依赖、构建相关变化
* `test:` 测试变化
6. 推送到 GitHub

推送前先确认远端地址：

```bash
git remote -v
再推送：

```bash
git push origin main
```

如果提示没有登录、认证失败、需要浏览器授权，可以用 Git Credential Manager 重新登录：

```powershell
\& "C:\\Program Files\\Git\\mingw64\\bin\\git-credential-manager.exe" github login
```

执行后按提示在浏览器里登录 GitHub，授权完成后再运行：

```bash
git push origin main
```

如果提示 `src refspec main does not match any`，通常是当前分支不是 `main`，先看分支：

```bash
git branch --show-current
```

如果提示远端有新提交，先不要强推，先拉取：

```bash
git pull --rebase origin main
```

有冲突时先解决冲突、重新跑验证，再推送。

如果这是一个明确版本，可以打 tag：

```bash
git tag -a v0.1.3 -m "v0.1.3"
git push origin main --tags
```

## 第一次或换电脑后的 GitHub 登录

如果电脑重启、换机器、清理过凭据，推送时可能需要重新登录 GitHub。

1. 检查 Git 是否能看到远端：

```bash
git remote -v
```

2. 登录 GitHub：

```powershell
\& "C:\\Program Files\\Git\\mingw64\\bin\\git-credential-manager.exe" github login
```

3. 在弹出的浏览器里完成 GitHub 登录和授权。
4. 回到终端推送：

```bash
git push origin main
```

5. 推送成功后，看 GitHub 仓库页面是否出现最新 commit。

## 不要做的事

* 不要提交密钥文件或把密钥写进 README。
* 不要在测试失败、类型检查失败或 build 失败时推送功能代码。

