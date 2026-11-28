# data.schema.json

这里是 sherlock 官方 schema 的快照（`2026-11-28` 拉取），仅供离线测试使用。

真正的权威版本在上游：

```
https://raw.githubusercontent.com/sherlock-project/sherlock/master/sherlock_project/resources/data.schema.json
```

更新方式：

```bash
curl -fsSL -o schema/data.schema.json \
  https://raw.githubusercontent.com/sherlock-project/sherlock/master/sherlock_project/resources/data.schema.json
```

CI 里的 `schema-vs-upstream` job 会拉最新版做对比，防止 schema 悄悄改了字段而我们没跟上。
