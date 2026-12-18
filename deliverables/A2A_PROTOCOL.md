# Tuntun A2A JSON Messaging Protocol v1.0
T02 · #11 · 盛洁熠 ｜ 本地 HTTP JSON 与 SQLite 消息记录

本协议借鉴 A2A 的任务消息设计。客户端调用订单命令，服务端生成事件。`GET http://127.0.0.1:8811/api/tuntun/protocol` 返回协议摘要。下文路径均相对 `/api/tuntun`。当前无通用消息写入口、推送订阅或外部身份认证握手，仅在可信本地虚拟环境使用。

## 1　信封与读取

编码 UTF-8，`Content-Type: application/json`。下列 TypeScript 类型描述规范化后的 JSON，全部键必填。

```ts
type Envelope = {
  protocol_version: "tuntun-a2a/1.0"
  msg_id: string
  order_code: string
  round_no: number
  msg_type: "task.request" | "task.offer" | "task.counter" | "task.accept"
          | "task.reject" | "task.complete" | "human.approval_request"
          | "human.approval_response"
  from_agent: string
  to_agent: string
  human_gate_required: boolean
  human_decision: "" | "pending" | "approved" | "rejected"
  payload: Record<string, unknown>
  timestamp: string
}
```

- `GET /orders/{id}` 按数字 ID 取单。遍历 `messages`，按行 `id` 升序读取。以父单 `code` 补 `order_code`，把 `created_at` 映射为 ISO 8601 UTC `timestamp`。`summary` 与行 ID 只供本地展示。`GET /orders` 默认返回最近最多 40 个非历史单。
- `msg_id` 作不透明字符串处理。虽摘要写 UUID，新消息实际为 `a2a-` 加 UUID 的前 10 位十六进制，种子可为 `msg-001`。按订单号和消息号合并快照，同号审批可能更新。`round_no` 是从 1 开始的整数，每轮最多 3 个候选。
- 地址使用虚拟代理 `agent://tuntun/STU-xx`、主人 `human://STU-xx` 或 `agent://tuntun/router`。本地也返回代理显示名、主人昵称和“匹配路由总线”，按虚拟账户表映射，无法确认身份则停止转发。未知版本或消息类型不得触发动作。

## 2　八类消息与载荷

下表是新单字段。积分、分数为 number，ID、分钟为 integer，除特别注明外其余为 string。金额必须为正且 ≤50 虚拟积分。示例中的公开地点只到楼栋公共交接点。

|类型与方向|payload 与处理|
|---|---|
|task.request 发起代理→内部路由|order_code、category、item_desc、pickup_loc、dropoff_public、deadline、reward_points、privacy_stripped（字符串数组）。仅建卡，未对外派单|
|human.approval_request 发起代理→主人|gates（字符串数组，spend、location、meet）、reward_points、dropoff_public。等待三项同意|
|human.approval_response 主人→代理|approved（布尔 true）、escrow＝FROZEN、amount。已冻结，允许派单|
|task.offer 候选→发起代理|candidate_id、match_score、reason。首轮另有 candidate_code、eta_min、proposed_points、tone_sample。后续轮勿依赖这些扩展字段，报价待主人确认|
|task.counter 双方代理间，预留|建议 `{"proposed_points":7,"deadline":"12:35前","dropoff_public":"枫园2栋北门"}`。不得复用旧授权或直接变更托管|
|task.reject 候选→发起代理，预留|建议 `{"candidate_code":"STU-04","reason":"时段冲突"}`。人工拒绝用 true 与 rejected，无资金动作|
|task.accept 接单代理→发起代理|helper_code、escrow＝FROZEN、dropoff_public。沿用原单价格、时间和交接点|
|task.complete 发起代理→接单代理|escrow＝RELEASED、amount。正常放款后产生，评价另写|

当前路由产生其中六类，counter 与 reject 仅预留，无独立命令。整轮无人接用 next-round。种子 TT-2026-001 是简化回放，支持读取 item、candidate、price_points、helper、escrow_status 等旧键，对应 item_desc、candidate_code、proposed_points、helper_code、escrow。缺项查父单，不以历史回放授权。

## 3　状态、人工确认与隐私

1. 创建 → `awaiting_owner_confirm`。请求只在本地路由建卡。无门禁用 false 和空字符串。有门禁用 true，pending 时暂停，rejected 时停止。客户端必须逐项取得本人同意，禁止预勾选和代答。
2. 花费、公开交接位置、见面三项均同意 → `negotiating`。确认接口将原请求改为 approved，追加同意事件并冻结。任一显式 false 返回 400，状态不变。换轮累积排除旧候选，轮号加一，仍在协商。
3. 接单主人核对价格、时限和地点后确认 → `frozen`。以订单 helper 和 task.accept 为准，旧 offer 可能仍为 pending。客户端须校验当轮候选并排除自己，确认布尔值在请求模型中默认 true，不能依赖省略字段表示拒绝。
4. 发起人确认收到 → `released` → 双方互评。退款和仲裁以订单状态和流水为准，详见[状态图](ESCROW_STATE_MACHINE_13.md)。不得根据聊天文本放款。
5. 外发时按类型白名单重建载荷。删除 phone、dorm_room、schedule、student_id（真实学号），以及原始提示、summary、reason、tone_sample、空闲表、评价和秘密字段。candidate_id 仅为本地虚拟行号。检查商品与地点等自由文本，有电话、门牌、课表、学号或精确坐标即停止。`privacy_stripped` 只声明字段策略，不能保证自由文本安全。审批记录仅在本人与本地服务间传递。

## 4　完整脱敏交换

以下为按时间排列的规范化事件数组，含本地审批，展示请求当时的 pending。时间和消息号为示意，候选取初始信用重算后的带饭样例。生产者按收件人分发，禁止整组广播。

```json
[
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000000","order_code":"TT-2026-003","round_no":1,"msg_type":"task.request","from_agent":"agent://tuntun/STU-01","to_agent":"agent://tuntun/router","human_gate_required":false,"human_decision":"","payload":{"order_code":"TT-2026-003","category":"带饭","item_desc":"热干面","pickup_loc":"东园食堂","dropoff_public":"枫园2栋北门","deadline":"12:30前","reward_points":6,"privacy_stripped":["phone","dorm_room","schedule","student_id"]},"timestamp":"2026-12-18T04:00:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000001","order_code":"TT-2026-003","round_no":1,"msg_type":"human.approval_request","from_agent":"agent://tuntun/STU-01","to_agent":"human://STU-01","human_gate_required":true,"human_decision":"pending","payload":{"gates":["spend","location","meet"],"reward_points":6,"dropoff_public":"枫园2栋北门"},"timestamp":"2026-12-18T04:01:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000002","order_code":"TT-2026-003","round_no":1,"msg_type":"human.approval_response","from_agent":"human://STU-01","to_agent":"agent://tuntun/STU-01","human_gate_required":true,"human_decision":"approved","payload":{"approved":true,"escrow":"FROZEN","amount":6},"timestamp":"2026-12-18T04:02:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000003","order_code":"TT-2026-003","round_no":1,"msg_type":"task.offer","from_agent":"agent://tuntun/STU-02","to_agent":"agent://tuntun/STU-01","human_gate_required":true,"human_decision":"pending","payload":{"candidate_id":2,"candidate_code":"STU-02","eta_min":14,"proposed_points":6,"match_score":94.8},"timestamp":"2026-12-18T04:03:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000004","order_code":"TT-2026-003","round_no":1,"msg_type":"task.offer","from_agent":"agent://tuntun/STU-18","to_agent":"agent://tuntun/STU-01","human_gate_required":true,"human_decision":"pending","payload":{"candidate_id":18,"candidate_code":"STU-18","eta_min":19,"proposed_points":6,"match_score":92.7},"timestamp":"2026-12-18T04:04:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000005","order_code":"TT-2026-003","round_no":1,"msg_type":"task.offer","from_agent":"agent://tuntun/STU-04","to_agent":"agent://tuntun/STU-01","human_gate_required":true,"human_decision":"pending","payload":{"candidate_id":4,"candidate_code":"STU-04","eta_min":24,"proposed_points":6,"match_score":92.5},"timestamp":"2026-12-18T04:05:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000006","order_code":"TT-2026-003","round_no":1,"msg_type":"task.accept","from_agent":"agent://tuntun/STU-02","to_agent":"agent://tuntun/STU-01","human_gate_required":true,"human_decision":"approved","payload":{"helper_code":"STU-02","escrow":"FROZEN","dropoff_public":"枫园2栋北门"},"timestamp":"2026-12-18T04:06:00Z"},
{"protocol_version":"tuntun-a2a/1.0","msg_id":"a2a-1000000007","order_code":"TT-2026-003","round_no":1,"msg_type":"task.complete","from_agent":"agent://tuntun/STU-01","to_agent":"agent://tuntun/STU-02","human_gate_required":false,"human_decision":"","payload":{"escrow":"RELEASED","amount":6},"timestamp":"2026-12-18T04:20:00Z"}
]
```

## 5　快速接入

在项目根目录启动 `./run.sh`。以下 Bash 示例依赖 curl 和 jq。只输入虚拟内容。每一步核对响应，失败即停止。

```bash
set -euo pipefail
base=http://127.0.0.1:8811/api/tuntun
post() { curl -fsS -H 'Content-Type: application/json' -d "$2" "$base/$1"; }
card='{"requester_id":1,"raw_prompt":"东园食堂带热干面到枫园2栋北门，12:30前，6积分","category":"带饭","item_desc":"热干面","pickup_loc":"东园食堂","dropoff_loc":"枫园2栋北门","deadline_text":"12:30前","reward_points":6}'
post orders/parse "$card" | jq .
order=$(post orders "$card")
id=$(jq -er .id <<<"$order")
jq . <<<"$order"
read -rp '发起人同意冻结6积分、公开北门且见面交接？输入 yes ' ok
[[ $ok == yes ]] || exit 0
offers=$(post "orders/$id/confirm" '{"confirm_spend":true,"confirm_location":true,"confirm_meet":true}')
jq .candidates <<<"$offers"
helper=$(jq -er '.candidates[0].student_id' <<<"$offers")
read -rp "首位候选 $helper 的主人同意上述条件并接单？输入 yes " ok
[[ $ok == yes ]] || exit 0
post "orders/$id/accept" "{\"helper_id\":$helper,\"helper_confirm\":true}" | jq .status
read -rp '发起人确认收到并放款？输入 yes ' ok
[[ $ok == yes ]] || exit 0
curl -fsS -X POST "$base/escrow/$id/release" | jq .
read -rp '双方均确认五星互评及默认评语？输入 yes ' ok
[[ $ok == yes ]] || exit 0
post "orders/$id/review" '{"requester_rating":5,"helper_rating":5}' | jq '.status,.reviews'
curl -fsS "$base/orders/$id" | jq .messages
```

解析仅需 requester_id（默认 1）及 raw_prompt（2–500 字符），建单可覆盖示例六个任务字段，成功返回 201 与订单。确认、接单、互评及无请求体的 `POST /orders/{id}/next-round` 返回订单。放款返回 order_id、status、reconciliation。互评各 1–5 星，两个可选字段 requester_comment、helper_comment 各 ≤300 字。示例中止后先查状态，协商中可继续换轮或触发超时退款。

HTTP 400 查状态、余额、限额、确认或候选耗尽，404 查对象，422 查请求格式。读取 `detail` 排错。命令无通用幂等键，网络中断先回读订单与流水，尤其不要重复建单或提交互评。
