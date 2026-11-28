# 怎样把站点加进 sherlock

这份文档只讲一件事：**你写的一条规则，要经过什么才会被 merge。**

---

## 一、唯一的入口是 data.json

```
sherlock_project/resources/data.json          ← 站点表，481 条
sherlock_project/resources/data.schema.json   ← 格式约束，改字段先改这里
```

没有别的注册机制。`sites.mdx`（文档站那个 400+ 列表）是 `devel/site-list.py` 从 data.json 生成的，
**不要手改**。

一条规则最小形态：

```json
"Cnblogs": {
  "errorType": "status_code",
  "url": "https://www.cnblogs.com/{}/",
  "urlMain": "https://www.cnblogs.com/",
  "username_claimed": "dudu"
}
```

四个字段全必填，缺一个 schema 直接红。

---

## 二、字段怎么选

| 字段 | 什么时候用 |
|---|---|
| `errorType: "status_code"` | 存在和不存在返回**不同状态码**。90% 的站点用这个 |
| `errorType: "message"` | 状态码一样，但正文里有一句固定的错误提示 |
| `errorType: "response_url"` | 不存在时会 302 到某个特定地址 |
| `errorCode` | 不存在返回的不是 404（酷安是 400），必须写，可以是数组 |
| `errorMsg` | `message` 型必填，就是那句话。可以是数组，任一命中即判不存在 |
| `errorUrl` | `response_url` 型必填 |
| `urlProbe` | 展示给用户的页面判不出来，但有个接口能判（bilibili 就是这样） |
| `regexCheck` | 用户名有格式约束时写，**F+ 校验会用这个正则生成随机名** |
| `request_method` | 默认按 errorType 自动选（status_code→HEAD，其他→GET）。服务端对 HEAD 返 405 时才需要显式指定 |
| `headers` | 需要特定 UA / Referer 才正常返回时 |
| `request_payload` | POST 型站点，JSON body，里面可以用 `{}` 占位 |
| `isNSFW` | 成人站点，标 true |
| `__comment__` | 只给人看的说明，sherlock 不解析。**建议写，维护者很看这个** |

### 怎么确定 errorType

```bash
UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

# 真号 vs 假号，先看状态码
curl -sS -o /dev/null -w '%{http_code}\n' -A "$UA" -I "https://www.cnblogs.com/dudu/"
curl -sS -o /dev/null -w '%{http_code}\n' -A "$UA" -I "https://www.cnblogs.com/xk9mzq7t2p/"
```

状态码不同 → 收工，用 `status_code`。

状态码相同 → 比对正文：

```bash
curl -sS -A "$UA" "https://bbs.nga.cn/nuke.php?func=ucp&username=laofanqie"  > /tmp/a
curl -sS -A "$UA" "https://bbs.nga.cn/nuke.php?func=ucp&username=xk9mzq7t2p" > /tmp/b
diff <(sed 's/<[^>]*>//g' /tmp/a) <(sed 's/<[^>]*>//g' /tmp/b)
```

差异里有句「找不到用户」→ 用 `message` + `errorMsg`。
逐字节相同 → **这个站收录不了**，别浪费时间。

---

## 三、两道自动校验

提 PR 后 CI 会跑 `tests/test_validate_targets.py`，对你改的站点做两件事：

### F− 校验（false negative）

拿 `username_claimed` 去查，必须判成 `CLAIMED`。
**所以 `username_claimed` 必须是一个真实存在、长期存在的账号。**
别填自己的小号（可能被删），也别填官方号（豆瓣官方 `douban` 自己就是 404）。

### F+ 校验（false positive）

用 `rstr.xeger(regexCheck or r'^[a-zA-Z0-9]{7,20}$')` 随机生成用户名，跑 **2 次**，
每次都必须是 `AVAILABLE`。

这一条是国内站点最难过的关：

- URL 里是**自增数字 UID** 的站（AcFun、斗鱼、B站）—— 随机数字大概率命中真人，F+ 必挂
- `regexCheck` 写得太宽 —— 生成的随机名会落到真实用户
- 站点对不存在账号返回 200 —— 直接判成 CLAIMED

F+ 挂了不会被自动拒绝，但**维护者会要求你解释**。解释不了就别提。

---

## 四、提交前自查

仓库自带脚本，比眼过一遍可靠：

```bash
git clone --depth 1 https://github.com/sherlock-project/sherlock.git /tmp/sherlock
python scripts/merge_into_sherlock.py --sherlock /tmp/sherlock
```

它会：
1. 把你的规则合进 `data.json`（保持 key 排序）
2. 跑 `jsonschema` 校验
3. 跑 `devel/site-list.py` 重新生成站点列表
4. 用 sherlock 引擎对你的站点跑 F−/F+，打印每一项

四项全绿再提 PR。

---

## 五、PR 怎么写

标题：

```
Add 7 Chinese sites (Cnblogs, Coolapk, Douban, LOFTER, NGA, Yuque, Dev.to)
```

正文模板：

```markdown
## Added sites

| Site | Method | Claimed | Notes |
|---|---|---|---|
| Cnblogs | status_code | `dudu` | 200 / 404 |
| Coolapk | status_code | `coolapk` | 200 / **400** — 不存在返回 400，已设 errorCode |
| Douban  | status_code | `ahbei`  | 200 / 404，需要结尾斜杠 |
| LOFTER  | status_code | `laofanqie` | 走 front/blog/home-page 入口，子域会跳登录墙 |
| NGA     | message     | `laofanqie` | GBK 页面，errorMsg = 找不到用户 |
| Yuque   | status_code | `yuque`  | 200 / 404 |
| Dev.to  | status_code | `ben`    | 200 / 404 |

## Validation

- [x] `pytest tests/test_manifest.py` — 本地 + 远端 schema 通过
- [x] F− 校验：claimed 账号全部判 CLAIMED
- [x] F+ 校验：每个站 4 个随机名，全部判 AVAILABLE
- [x] `devel/site-list.py` 已重新生成，无 diff 冲突

## Not included (with reasons)

- **AcFun / Douyu / Bilibili** — URL 用数字 UID，随机数字会命中真实用户，F+ 无法通过
- **Tieba** — 不存在时返回 200 + 空正文，sherlock 没有「空响应」判据
- **Zhihu** — 已在 removed-sites.md 中注明页面混淆导致误判
- **Juejin / Jianshu / CSDN / Weibo** — SPA 或风控，真假账号返回逐字节相同的壳
```

---

## 六、维护者会拒绝的写法

这些在 sherlock 的 issue / PR 历史里反复出现：

| 写法 | 为什么不行 |
|---|---|
| `username_claimed` 填官方号 | 官方号经常被改路径 / 注销，F− 会突然挂 |
| 判定靠「页面里有用户名」 | 搜索引擎 / 推荐位也会带用户名，假阳性 |
| `errorMsg` 填一句通用文案（如 `404`、`Not Found`） | 页面别处也会出现，必然误判 |
| 一个站点写多条规则 | data.json 的 key 是站点名，不能重复 |
| 加了站却不更新 `devel/site-list.py` 的产物 | CI 会报 diff |
| 提交前没跑 F+/F− | 大概率被打回，白跑一轮 |
| 提已在 `docs/removed-sites.md` 里的站 | 先读那份文件 |

---

## 七、`removed-sites.md` 是什么

`sherlock-project/sherlock/docs/removed-sites.md`（约 2000 行）记录**曾经收录、后来判不出来**的站点，
每条带移除日期和原因。知乎就在里面：

> As of 24.06.2024, Zhihu returns false positives as they obfuscate the code thats returned.

提 PR 前先 `grep` 一下，避免重复劳动。如果站点修好了，可以在 PR 里同时从该文件删掉对应条目。
