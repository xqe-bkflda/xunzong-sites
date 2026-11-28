# sherlock-sites-cn

给 [sherlock](https://github.com/sherlock-project/sherlock) 补中国站点用的数据 + 验证工具。

> **PR 已提交**：[sherlock#3259](https://github.com/sherlock-project/sherlock/pull/3259)
> — Add 7 Chinese sites（+51/−0 行）

仓库里所有内容都实测过：每条规则都跑了「3 个真实账号 + 4 个随机名」，
并且用 sherlock 自己的引擎跑过官方的 **F− / F+ 双校验**。

---

## 这个仓库是什么

sherlock 收录一个站点只有一个条件：**一次 GET/HEAD 请求，不执行 JS，就能判出账号存不存在**。
它不认「我能搜到」，只认「这个 URL 返回的状态码 / 正文里有没有那句错误提示」。

国内站点大部分做不到这一点（SPA、签名、极验、风控跳转），所以 sherlock 现在 481 个站里
中文站只有 `Gitee` 和 `Steam Community`。这个仓库把「哪些能做到、怎么做到的、哪些做不到以及为什么」
整理成可直接提交的数据。

| 目录 | 内容 |
|---|---|
| `sherlock/sites.json` | **可直接合并进 sherlock `data.json` 的 7 条**，已通过官方双校验 |
| `data/probes.json` | 12 条探测规则（比上面宽，含 message 型 / 数字 ID 型），App 与脚本共用 |
| `data/api-cn.json` | 24 条国内接口实测（13 条免签名可用 / 4 条需签名 / 5 条要浏览器或验证码 / 1 条本机连不上） |
| `scripts/verify.py` | 对任意规则跑 F−/F+ 校验，不依赖 sherlock |
| `scripts/merge_into_sherlock.py` | 把 `sites.json` 合并进 sherlock 源码树并跑官方 pytest |
| `docs/contributing.md` | 怎么提 PR、维护者会看什么、常见拒绝理由 |
| `docs/verification.md` | 每个站点的实测记录，含**被剔除的站点和剔除原因** |
| `docs/sherlock-model.md` | sherlock 的判定模型：为什么国内站点大多收不进去 |
| `docs/pr.md` | **已跑通的 PR 说明 + 操作步骤**，可直接粘 |
| `docs/0001-add-cn-sites.patch` | 51 行新增 / 0 行删除的 patch，`git apply` 即用 |
| `tests/test_schema.py` | 17 项离线校验（不联网就能跑） |

---

## 快速开始

```bash
# 离线校验数据格式（不需要网络）
python -m pytest tests/ -v

# 联网跑 F-/F+ 双校验（需要网络，约 2 分钟）
python scripts/verify.py --file sherlock/sites.json

# 生成一份 sherlock PR（自动做 schema + 官方 F-/F+ 校验）
git clone --depth 1 https://github.com/sherlock-project/sherlock.git /tmp/sherlock
python scripts/merge_into_sherlock.py --sherlock /tmp/sherlock
# 或者直接打现成的 patch
cd /tmp/sherlock && git apply <本仓库>/docs/0001-add-cn-sites.patch
```

合并用的是**文本级插入**，不是 `json.load` + `json.dump`：上游 data.json 有手改痕迹
（未转义的 `’`、单行数组、一处缩进错位），重新序列化会产出 +424/−366 行的
无关 diff。实测文本插入是 +51/−0。

完整的 PR 说明（标题、正文、可能被问到的问题）见 [`docs/pr.md`](docs/pr.md)。

---

## 已通过的 7 个站点

全部是 `status_code` 或 `message` 型，不执行 JS，不需要登录。

| 站点 | 判定方式 | 存在 | 不存在 |
|---|---|---|---|
| `Cnblogs` 博客园 | status_code | 200 | 404 |
| `Coolapk` 酷安 | status_code | 200 | **400** |
| `Dev.to` | status_code | 200 | 404 |
| `Douban` 豆瓣 | status_code | 200 | 404 |
| `LOFTER` 乐乎 | status_code | 200 | 404 |
| `NGA` | message | 页面无 `找不到用户` | 页面含 `找不到用户` |
| `Yuque` 语雀 | status_code | 200 | 404 |

两个坑值得单独记一下：

- **酷安不存在时返回 400 而不是 404**。sherlock 的 `status_code` 逻辑是「>=300 或 <200 都算不存在」，
  所以 400 本来也能判对，但显式写 `errorCode: 400` 更清楚，也避免以后它改成别的码。
- **豆瓣风控**。高频请求会 302 到 `sec.douban.com/c?r=...&_s=...`，sherlock 默认跟随重定向，
  落到风控页后状态码不是 200，判断依然正确。但**别拿它做批量扫描**，会进黑名单。

---

## 为什么另外 5 个没提交

这些都实测过、也都能用，但过不了 sherlock 的 F+ 校验（随机名生成后打到真实用户），
或者判定方式 sherlock 不支持。详细记录在 [`docs/verification.md`](docs/verification.md)。

| 站点 | 情况 |
|---|---|
| `AcFun` / `Douyu` / `Bilibili` | URL 用的是**数字 UID**，不是昵称。随机数字会命中真实用户 → F+ 必挂 |
| `Tieba` 贴吧 | 存在返回 200 带 JSON，不存在返回 200 + **空正文**，状态码相同；sherlock 没有「空响应」判据 |
| `Zhihu` 知乎 | 官方已在 `removed-sites.md` 里注明「页面混淆导致误判」。API 端点 200/500 能判，但 403 风控频繁 |
| `Juejin` / `Jianshu` / `CSDN` / `SegmentFault` / `Weibo` | 全部 SPA 或整站风控，真假账号返回**逐字节相同**的壳 |

---

## 想自己加站点

一个 URL 能不能被收录，按这个顺序问三个问题：

1. **不执行 JS 能拿到账号信息吗？** 打开页面 `curl -s URL | wc -c`，
   真号假号长度一样基本就没戏。
2. **真假账号的差异在哪？** 依次试：
   - 状态码不同 → `errorType: "status_code"`
   - 正文里有固定一句「用户不存在」→ `errorType: "message"` + `errorMsg`
   - 不存在时跳到别的 URL → `errorType: "response_url"` + `errorUrl`
3. **随机名会不会命真号？** 这是 F+ 校验，也是国内站点最主要的拒绝理由。
   URL 里是**自增数字 ID** 的站点基本都要放弃。

具体流程见 [`docs/contributing.md`](docs/contributing.md)。

---

## 数据来源

`sherlock/sites.json` 与 `data/probes.json` 的结论来自对一个跨平台用户名检索 App 的
接口逆向（26 个国内平台，含签名算法还原）以及逐站 HTTP 实测。
`sherlock/sites.json` 每条都是**从零实测**的，没有从别处抄。

## License

MIT
