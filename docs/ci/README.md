# CI 配置

这个目录放的是 GitHub Actions 工作流模板。

**没有直接放在 `.github/workflows/` 里**，因为推送用的 token 没有 `workflow` scope，
GitHub 会拒绝包含工作流文件的推送。需要启用 CI 时：

```bash
mkdir -p .github/workflows
cp docs/ci/test.yml .github/workflows/test.yml
git add .github/workflows/test.yml
git commit -m "ci: 启用测试工作流"
git push
```

前提是推送凭据有 `workflow` scope（`gh auth refresh -s workflow`）。

## 三个 job

| job | 触发 | 做什么 |
|---|---|---|
| `offline` | push / PR | 跑 `tests/` 里 17 项离线校验 |
| `schema-vs-upstream` | push / PR | 拉 sherlock 最新 schema，校验我们的数据还能不能过 |
| `online` | 手动 `workflow_dispatch` | 发真实请求跑 F+/F−，约 2 分钟 |

`online` 故意不挂在 push 上——每次提交都发几十个请求到国内站点，容易被限流。
