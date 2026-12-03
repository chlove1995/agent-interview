# 微信支付接入方案 · Agent 面试题库

> 项目路径：`C:\Users\Windows10\WorkBuddy\2026-11-26-15-40-18`
> 方案状态：**P0 Native 扫码已实现并通过测试**（2026-12-03），P1 / P2 待备案后实施
> 已落地代码：`backend/wechat_pay.py`、`backend/wechat_billing.py`、`frontend/src/components/modern/WechatCheckout.vue`，以及 `backend/app.py` / `AiUsage.vue` / 配置文件的接入改动。支付宝链路保持原样。
> 部署环境：Render（`render.yaml`：starter 付费实例、单 worker、`--proxy-headers`，不会休眠）
> 确认场景：PC / 微信内 / 手机浏览器三种都要覆盖；域名未备案；服务号 AppID 绑定情况待核实
> **重大约束**：微信官方要求 H5 支付域名、JSAPI 支付授权目录必须 ICP 备案；Render 为境外服务器无法完成备案。因此当前阶段**只有 Native 扫码可直接落地**，JSAPI / H5 被备案卡住，详见 3.3 与第 9 节。

---

## 0. 结论

能接。商户号已开通 JSAPI 支付和 Native 支付，服务号也已绑定，JSAPI 和 Native 没有资质障碍。H5 支付需要单独申请且要求已备案域名，只能等备案完成后上线。

现有项目走的是 OPCPay（一人付）聚合支付，且只放行支付宝。微信支付必须**并行新增一条商户直连通道**，不能塞进现有链路——现有 `Billing` 的额度来自 OPCPay 的 `access` 接口，钱进你自己的商户号后 OPCPay 不会认账，所以必须同时新建**本地额度账本**完成发货。

这是整个方案的核心，比调通支付接口更重要：**收款和发货必须在同一个幂等事务里闭环**。

---

## 1. 现状盘点（代码级）

| 位置 | 现状 | 对微信支付的影响 |
|---|---|---|
| `backend/billing.py` | `checkout_link()` 只允许 `alipay.com` / `alipays` 协议 | 微信回调链接会被判非法，不能复用 |
| `backend/billing.py` | `Billing.require_access()` 调 OPCPay `access` API 判断次数 | 微信支付成功后这里查不到额度，必须加本地额度优先分支 |
| `backend/billing.py` | `Billing.consume()` 调 OPCPay `consume` 核销 | 同上，需支持本地扣减 |
| `backend/app.py:48,62` | `billing_enabled = bool(opcpay_api_key)` | 微信支付需要独立的 `wechat_enabled`，不能共用 |
| `backend/app.py:229-235` | 中间件拦截所有 `/api/` 写请求，强制 `x-requested-with: InterviewBank` + Origin 校验 | **微信回调 POST 会被 403 拒绝，必须加白名单** |
| `backend/app.py:520-521` | `billing.router()` 注册到 `/api/billing` | 新路由挂 `/api/pay/wechat`，与现有路由并存 |
| `frontend/src/components/modern/AiUsage.vue:43-65` | `buy()` 只生成 OPCPay action 并跳支付宝 | 需加支付方式选择 / 自动场景识别 |
| `frontend/src/components/modern/AiUsage.vue:117-122` | 按钮文案写死"打开支付宝 App" | 需改为分场景展示 |
| `backend/billing.py` | `billing_operations` 表有 `UNIQUE(user_id, kind, action)` | 新订单用独立表，不往这张表塞微信订单 |

**不能动的东西**：现有 `sku_id`、`action`、`user.id` 是已锁定的标识，不改名、不批量改。微信支付只新增 `sku_id → 金额/次数` 的映射配置，保持前端 plan 列表不变。

---

## 2. 目标架构

```
用户点击购买
    │
    ├─ 前端检测 UA
    │     MicroMessenger → jsapi
    │     其他移动端     → h5（备案前降级为 native）
    │     桌面浏览器     → native
    │
    ▼
POST /api/pay/wechat/orders        后端按 sku_id 取配置金额（不信前端）
    │  写入 wechat_orders(state=NOTPAY)
    │  调用微信 V3 下单
    ▼
返回 scene 对应凭证
    ├─ native → code_url        → 前端二维码
    ├─ jsapi  → prepay_id + 签名参数 → WeixinJSBridge
    └─ h5     → h5_url          → 前端跳转
    │
    ▼
微信服务器 POST /api/pay/wechat/notify  （中间件白名单 + V3 验签 + 解密）
    │  事务：置订单 PAID + 加本地额度 + 写流水（幂等）
    ▼
前端轮询 /api/pay/wechat/orders/{id} → 看到 PAID → 刷新额度
```

关键点：金额由后端 `WECHAT_PLANS` 配置决定，前端只传 `sku_id`；订单号 `out_trade_no` 由后端生成并做唯一约束，重复回调只发货一次。

---

## 3. 前置条件与商户平台操作

### 3.1 必须准备的材料

| 材料 | 获取位置 | 用途 |
|---|---|---|
| 商户号 mchid | 截图里已有 | 下单、签名 |
| 服务号 AppID | 商户平台 → 产品中心 → AppID账号管理 → 查看「已绑定AppID」。**网页本身不需要 AppID，但 JSAPI / H5 支付必须借用商户号绑定的服务号 AppID**；如列表为空，需先去公众平台申请服务号并认证后绑定 | JSAPI / H5 必需，Native 不需要 |
| APIv3 密钥 | 商户平台 → 账户中心 → API安全 → 设置APIv3密钥（32位，自己设） | 回调解密 |
| 商户 API 证书 | 同页 → 申请API证书，下载 `apiclient_cert.pem` / `apiclient_key.pem` | 请求签名 |
| 商户证书序列号 | 证书下载页显示 serial_no | 请求头 `serial_no` |
| 微信支付平台证书 | 通过 `/v3/certificates` 下载并缓存 | 回调验签 |
| 支付回调 URL | 你自己定，如 `https://你的域名/api/pay/wechat/notify` | 微信通知 |

### 3.2 商户平台配置清单

1. **Native 支付**：你截图里已开通，无需额外配置。回调地址 `notify_url` 填 Render 服务的 HTTPS 地址即可，官方文档明确「境外服务器虽无需备案，但需确保域名解析正常」。
2. **API 安全**：设置 APIv3 密钥、申请商户 API 证书，私钥文件不要提交 git。
3. **JSAPI 支付授权目录（当前做不了）**：产品中心 → 开发配置 → JSAPI支付 → 添加支付授权目录。目录必须是发支付请求的页面路径的**上一级目录**并以 `/` 结尾，如 `https://域名/account/`。官方文档明确**域名须已完成 ICP 备案**，Render 的 `onrender.com` 或自建境外域名都过不了这一关。
4. **H5 支付（当前做不了）**：产品中心 → 产品大全 → H5支付 → 申请开通。官方文档明确**域名必须通过 ICP 备案**，未备案无法申请也无法配置支付域名。
5. **AppID 绑定**：网页本身没有 AppID，微信支付用的是商户号绑定的那个**服务号 AppID**。去「AppID账号管理」看列表。即使绑了 AppID，JSAPI / H5 仍被备案卡住；Native 不需要 AppID。

### 3.3 域名与联调的现实约束（Render 场景）

| 场景 | 备案要求 | Render 上能否落地 |
|---|---|---|
| Native 扫码 | 回调仅要求公网 HTTPS；官方明示境外服务器无需备案 | ✅ 可直接做 |
| JSAPI 微信内 | 支付授权目录 + 网页授权域名均要求 ICP 备案 | ❌ 卡备案 |
| H5 手机浏览器 | 支付域名强制 ICP 备案 | ❌ 卡备案 |

**要在 Render 上把三种都覆盖，必须先解决备案**。三条可选路径：

- **路径 A（推荐）**：另备一个**已备案域名**（可买现成带备案的域名，或用国内主体的已有备案域名），DNS 解析指向 Render 服务。备案本身不要求服务器在国内，但备案时需提供国内接入商信息，实际操作中多数情况需要国内云主机。若你已有备案域名，这条路最省事。
- **路径 B**：把支付相关页面单独部署到国内云服务（腾讯云 CloudBase / 阿里云），Render 只做后端 API。跨站回调和会话打通会多一层工作量。
- **路径 C**：放弃 JSAPI / H5，全场景统一用 Native 二维码——手机上也显示二维码，用户长按识别或截屏扫码支付。体验差一点，但零备案成本，最快上线。

**联调补充**：微信支付 V3 没有沙箱环境，最终验收用 0.01 元真实订单。开发期 Native 回调可用内网穿透（cpolar / ngrok），但注意 Render 的 starter 实例一直在线，部署后可直接用真实地址联调，不需要穿透。回调地址不要带查询参数。

---

## 3.4 Render 部署对支付的具体影响（已核对配置）

- `render.yaml` 用的是 **starter 付费实例**，不是免费实例，**不会休眠**，微信回调不会因为冷启动超时丢失。
- `Dockerfile` 用 `--workers 1`，进程内 `sessions` dict 不会跨 worker 丢失；但 Render  redeploy / 扩缩容仍会重置会话，用户需重新登录（这是现有问题，不是支付引入的）。
- `--proxy-headers --forwarded-allow-ips='*'` 已配置，`request.url.scheme` 在 Render 反代后能正确得到 `https`，来源校验和回调 URL 拼接不会因 scheme 错误失败。
- `COOKIE_SECURE=true` 已配置，HTTPS 下会话 Cookie 正常。
- **支付回调 URL 建议直接用 `WECHAT_NOTIFY_URL` 环境变量写死 Render 域名**，不要在运行时根据 request 拼 host——反代场景下拼错 host 会导致微信回调发到错误地址。
- Render 免费层有冷启动问题，若将来降级到免费实例，回调必须加兜底：前端轮询超时后主动查单（`GET /api/pay/wechat/orders/{id}`），后端同时提供「按订单号主动同步微信订单状态」的补单接口。

---

## 4. 配置项与依赖

`.env.example` 新增（只放服务端，不进前端）：

```ini
# 微信支付（商户直连）
WECHAT_MCHID=
WECHAT_APPID=
WECHAT_API_V3_KEY=
WECHAT_SERIAL_NO=
WECHAT_PRIVATE_KEY_PATH=backend/certs/apiclient_key.pem
WECHAT_PLATFORM_CERT_PATH=backend/certs/wechatpay_platform_cert.pem
WECHAT_NOTIFY_URL=https://你的域名/api/pay/wechat/notify
WECHAT_PLANS={"10次包":{"fen":100,"credits":10},"50次包":{"fen":500,"credits":50}}
```

`WECHAT_PLANS` 的 key 用现有 OPCPay 返回的 `sku_id`，这样前端 plan 列表不用改。**这是新增映射，不是改已有 sku_id。**

Python 依赖（`requirements.txt` / `requirements.lock.txt` 同步）：

```txt
cryptography>=43.0.0
```

`httpx==0.28.1` 项目里已有，直接复用。`backend/certs/` 加入 `.gitignore`。

前端二维码库（Vant 没有二维码组件）：

```bash
npm.cmd --prefix frontend install qrcode
```

---

## 5. 数据库设计

三张新表，不改动现有 `billing_operations` / `users` 结构：

```sql
CREATE TABLE IF NOT EXISTS wechat_orders (
    id TEXT PRIMARY KEY,                -- out_trade_no，32 位 hex
    user_id TEXT NOT NULL REFERENCES users(id),
    sku_id TEXT NOT NULL,
    trade_type TEXT NOT NULL,           -- native | jsapi | h5
    amount_fen INTEGER NOT NULL,
    credits INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'NOTPAY', -- NOTPAY | PAID | CLOSED | REFUNDED
    prepay_id TEXT,
    code_url TEXT,
    h5_url TEXT,
    transaction_id TEXT,
    paid_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS wechat_orders_user ON wechat_orders(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS user_credits (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    balance INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS credit_ledger (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    order_id TEXT NOT NULL REFERENCES wechat_orders(id),
    delta INTEGER NOT NULL,
    balance_after INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(order_id)
);
```

`credit_ledger.order_id` 的唯一约束是第二道幂等锁：即使回调重复投递，流水也只会写入一条。

---

## 6. 接口契约

### 6.1 创建订单

```
POST /api/pay/wechat/orders
Content-Type: application/json
X-Requested-With: InterviewBank

{ "sku_id": "xxx", "scene": "native" }   // scene 可省略，后端按 UA 自动判断
```

成功响应（按 scene 返回不同字段）：

```json
{
  "id": "a1b2...",
  "scene": "native",
  "state": "NOTPAY",
  "amount_fen": 100,
  "credits": 10,
  "code_url": "weixin://wxpay/bizpayurl?pr=xxxx",
  "pay_params": null,
  "h5_url": null,
  "expires_in": 900
}
```

JSAPI 的 `pay_params`：

```json
{ "appId": "...", "timeStamp": "1234567890", "nonceStr": "...", "package": "prepay_id=wx...", "signType": "RSA", "paySign": "..." }
```

### 6.2 查询订单状态

```
GET /api/pay/wechat/orders/{id}
→ { "id": "...", "state": "PAID", "paid_at": "...", "credits": 10 }
```

前端轮询间隔 3 秒，最多 5 分钟；页面切后台暂停轮询。

### 6.3 支付回调（重点）

```
POST /api/pay/wechat/notify
Wechatpay-Signature / Wechatpay-Timestamp / Wechatpay-Nonce / Wechatpay-Serial
```

返回必须是 HTTP 200 且 body：

```json
{ "code": "SUCCESS", "message": "成功" }
```

任何验签失败、金额不符、订单不存在都返回 `401` / `400`，让微信重试；业务幂等冲突（订单已 PAID）返回 SUCCESS，避免无意义重试。

**必须在 `backend/app.py:229-235` 的中间件加白名单**，否则回调请求在到达路由前就被 403：

```python
WX_NOTIFY = '/api/pay/wechat/notify'
if request.url.path.startswith('/api/') and request.url.path != WX_NOTIFY and request.method in {...}:
    ...
```

白名单只绕过 Origin / X-Requested-With 校验，微信的鉴权由 V3 验签独立完成，不会降低安全性。

---

## 7. 微信支付 V3 调用细节

### 7.1 请求签名

签名串（每行以 `\n` 结尾，最后一行也要有）：

```
HTTP方法\n
URL路径（含查询串）\n
时间戳\n
随机串\n
请求体\n
```

用商户私钥 `apiclient_key.pem` 做 RSA-SHA256 签名，base64 后放入请求头：

```txt
Authorization: WECHATPAY2-SHA256-RSA2048 mchid="...",nonce_str="...",signature="...",timestamp="...",serial_no="..."
```

### 7.2 下单接口

| 场景 | 地址 | 关键返回 |
|---|---|---|
| Native | `POST https://api.mch.weixin.qq.com/v3/pay/transactions/native` | `code_url` |
| JSAPI | `POST /v3/pay/transactions/jsapi` | `prepay_id` |
| H5 | `POST /v3/pay/transactions/mweb` | `h5_url` |

请求体公共字段：

```json
{
  "appid": "服务号AppID",
  "mchid": "商户号",
  "description": "AI面试点评次数包",
  "out_trade_no": "本地订单ID",
  "notify_url": "https://域名/api/pay/wechat/notify",
  "amount": { "total": 100, "currency": "CNY" }
}
```

JSAPI 额外需要 `payer: { openid }`。**问题来了**：当前项目账号体系是用户名 + 密码，没有微信 openid。解决方案二选一：

- **方案 A（推荐）**：JSAPI 下单前先走微信网页授权（`snsapi_base` 静默授权）拿 openid，绑定到本地账号，前端把 code 换来的 openid 传给下单接口。需要服务号配置网页授权域名。
- **方案 B**：在用户表里加 `wx_openid` 字段，首次微信内打开时授权并写入，之后复用。

这一项是 JSAPI 阶段的主要工作量，Native 不需要。

H5 的 `scene_info` 必填：

```json
{ "scene_info": { "payer_client_ip": "用户IP", "h5_info": { "type": "Wap", "wap_url": "https://域名", "wap_name": "AI面试题库" } } }
```

### 7.3 回调验签与解密

1. 验签串：`timestamp + "\n" + nonce + "\n" + body + "\n"`，用**微信支付平台证书公钥**验 `Wechatpay-Signature`（base64 解码）。
2. 用 APIv3 密钥 AES-256-GCM 解密 `resource.ciphertext`，参数来自 `resource.nonce` / `resource.associated_data`。
3. 解密后校验：`trade_state == SUCCESS`、`amount.total == 订单 amount_fen`、`out_trade_no` 存在且 `state == NOTPAY`。
4. 事务内三步：`UPDATE wechat_orders SET state='PAID', transaction_id=?, paid_at=? WHERE id=? AND state='NOTPAY'` → 检查 rowcount == 1 → `INSERT credit_ledger` + `UPDATE user_credits SET balance = balance + ?`。
5. 返回 SUCCESS。任何一步失败返回错误让微信重试。

### 7.4 本地额度接入发货

修改 `backend/billing.py`，保持对外契约不变：

- `require_access()`：先查 `user_credits.balance > 0` → 放行；否则走原 OPCPay 逻辑。
- `consume()`：先查本地余额 → 大于 0 则本地事务扣减并写流水，返回结构与 OPCPay 一致（`status=SUCCEEDED`、`confirmed=true`、`consumed=1`）；否则走原 OPCPay `consume`。
- `overview()` 的 `remaining`：优先展示本地余额，OPCPay 余额作为补充展示，避免用户看到两个数字混淆。

---

## 8. 前端改造

新增 `frontend/src/components/modern/WechatCheckout.vue`，三种场景共用：

| 场景 | 交互 |
|---|---|
| native | 用 `qrcode` 把 `code_url` 渲染成二维码，显示「请用微信扫码」，同时轮询订单状态 |
| jsapi | 拿到 `pay_params` 后调 `WeixinJSBridge.invoke('getBrandWCPayRequest', params, cb)`，回调里 `get_brand_wcpay_request:ok` 视为成功 |
| h5 | `window.location.href = h5_url`，支付完成后微信会跳回 `return_url`，页面回来先查一次订单状态 |

`AiUsage.vue` 的改动：

- 每个 plan 行增加「微信支付」按钮（支付宝按钮保留）。
- 购买成功后 `load()` 刷新额度，本地余额来自 `overview.remaining`。
- 购买记录区合并展示微信订单和 OPCPay 订单，用 `provider` 字段区分。

场景识别工具函数：

```js
export function detectScene() {
  const ua = navigator.userAgent.toLowerCase()
  if (ua.includes('micromessenger')) return 'jsapi'
  if (/android|iphone|ipad|ipod/.test(ua)) return 'h5'
  return 'native'
}
```

注意 H5 在备案前不可用时，前端要降级到 native，并给出明确提示，不要点完按钮没反应。

---

## 9. 分阶段实施

| 阶段 | 内容 | 依赖 | 验收标准 |
|---|---|---|---|
| P0 | Native 扫码 + 本地额度闭环 + 回调幂等 | 商户证书、APIv3 密钥、Render HTTPS 地址 | 0.01 元订单扫码成功，额度到账，重复回调不重复加 |
| P1 | JSAPI 微信内支付 + openid 获取/绑定 | **已备案域名** + 服务号绑定 + 网页授权域名 + JSAPI 授权目录 | 微信内打开可一键支付 |
| P2 | H5 支付 | **已备案域名** + H5 产品开通 | 手机浏览器可拉起微信支付 |
| P3 | 订单查询、退款、对账、失败补偿 | P0 完成后即可做 | 异常订单可人工处理 |

先交付 P0 最小闭环，跑通一笔真实支付后再考虑 P1 / P2。P1 / P2 的前提是拿到已备案域名（3.3 三条路径），没有备案之前**不要写 JSAPI / H5 代码**，写了也联调不了。

补充：P0 的 Native 二维码在手机浏览器里也能用——显示二维码让用户用微信扫，体验不如一键支付但可用。前端 `detectScene()` 在备案完成前，一律返回 `native`。

---

## 10. 验收与测试

必须覆盖的正反用例（校验规则本身也要测，别让检查变成永远不报警的摆设）：

- [ ] 请求签名：固定向量验证 RSA-SHA256 结果正确
- [ ] 回调验签：正确签名通过；错签名 / 空签名 / 过期时间戳全部 401
- [ ] 回调解密：正确 APIv3 密钥解出明文；错误密钥失败
- [ ] 金额校验：回调金额与订单不符 → 拒绝发货
- [ ] 幂等：同一 `out_trade_no` 连续回调 3 次，`user_credits` 只加一次，`credit_ledger` 只有一条
- [ ] 越权：查别人的订单 ID → 404
- [ ] 场景降级：未备案时所有端统一切 native（包括微信内和手机浏览器）
- [ ] 本地额度扣减：余额 10 次，连扣 10 次成功，第 11 次走 OPCPay 或提示不足
- [ ] 构建：`npm.cmd --prefix frontend run build` 通过
- [ ] 后端测试：`python -m pytest backend/tests -q -p no:cacheprovider` 通过

---

## 11. 风险与已知限制

- **Render + 备案**：JSAPI / H5 被备案卡死，当前只能做 Native。备案不是"服务器要不要备案"，而是微信支付要求**支付域名/授权目录必须是已备案域名**，Render 的境外域名拿不到备案。
- **AppID 误区**：网页本身没有也不需要 AppID，但 JSAPI / H5 借用的是商户号绑定的服务号 AppID。若商户平台「AppID账号管理」为空，这两种支付都做不了；Native 不需要 AppID。
- **回调中间件拦截**：`app.py:229-235` 不加白名单，支付成功但永远不到账。这是最容易踩的坑。
- **回调地址写死**：`WECHAT_NOTIFY_URL` 用环境变量写完整 Render HTTPS 地址，不要在运行时拼 request host，避免反代场景下 host 错误。
- **会话存储**：`sessions` 是进程内 dict（README 已说明），当前 starter + 单 worker 没问题；扩缩容或 redeploy 会重置会话，用户需重新登录。微信支付回调本身不依赖会话，但前端轮询依赖。
- **本地开发回调**：开发期 Native 回调可用内网穿透，且穿透地址要写进 `WECHAT_NOTIFY_URL`；部署到 Render 后换成真实地址。
- **openid 缺失**：JSAPI 必须补网页授权，这是 P1 的主要工作量，且 dependent on 已备案域名。
- **私钥安全**：`apiclient_key.pem` 和 APIv3 密钥绝不进 git，部署时通过 Render 环境变量或挂载文件提供。
- **金额配置**：`WECHAT_PLANS` 改金额后，已创建未支付的订单仍按旧金额，不要复用旧订单号重新下单。
- **双额度来源**：本地额度与 OPCPay 额度并存期间，`remaining` 展示口径要统一，否则用户会以为重复扣费。
