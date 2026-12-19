# #13 ｜ 虚拟积分担保状态图
盛洁熠 · T02 · 仅限沙盒 · 不接真实支付

```mermaid
stateDiagram-v2
    [*] --> awaiting_owner_confirm : 建单
    awaiting_owner_confirm --> negotiating : confirm 三项同意 / FREEZE
    negotiating --> negotiating : next-round 换候选
    negotiating --> frozen : accept 接单方主人同意
    negotiating --> expired_refunded : timeout-refund
    frozen --> expired_refunded : timeout-refund
    frozen --> released : release 确认收到
    frozen --> disputed : dispute 人工复核
    disputed --> resolved_refund : resolve refund
    disputed --> resolved_release : resolve release
    disputed --> resolved_split : resolve split
    released --> [*]
    expired_refunded --> [*]
    resolved_refund --> [*]
    resolved_release --> [*]
    resolved_split --> [*]
```

## 逐笔查账

以 `/api/tuntun` 为前缀。`POST /orders/{id}/confirm` 即冻结，`/orders/{id}/accept` 不重复扣款。以下结算均用 `POST /escrow/{id}/{动作}`，id 为数字订单 ID。设发起人 A、接单人 B、金额 X。

|动作|流水|账户变化|
|---|---|---|
|confirm（订单接口）|FREEZE|A 可用 −X，A 冻结 +X|
|release（已有 B）|RELEASE|A 冻结 −X，B 可用 +X|
|timeout-refund|REFUND_TIMEOUT|A 冻结 −X，A 可用 +X|
|dispute `{"reason":"包裹不符"}`|DISPUTE_HOLD|托管池标记转人工队列，余额不动|
|resolve `{"outcome":"refund"}`|ARBITRATION_REFUND|A 冻结 −X，A 可用 +X。无 B 时也走此路|
|resolve `{"outcome":"release"}`|ARBITRATION_RELEASE|A 冻结 −X，B 可用 +X|
|resolve `{"outcome":"split"}`|ARBITRATION_SPLIT 两笔|A 冻结 −X，A 可用 +Y，B 可用 +round(X−Y,2)，Y＝round(X/2,2)|

首次冻结并发出邀约后满 30 秒仍无人接单，后台自动将托管积分全额原路退回。以 FREEZE 流水时间为起点，扩圈不重置。服务每秒检查，停机期间到期的订单在下次启动时补退。接单和扩圈在事务中复核截止时间。已接单后，履约超时使用 request-refund 核验约定时间及到达记录。timeout-refund 仅供沙盒手动模拟。争议期间只能仲裁，`note` 可附裁决意见。终态不可重复结算。各分支请用独立订单。

**对账恒等式**　`total_issued == total_available + total_frozen`。每笔流水记录来源、去向、金额。托管池与仲裁队列不另计为新增资产。`GET /escrow/summary` 汇总学生余额，两项各舍入两位，再将发行额与两项之和的差舍入两位，绝对值 <0.01 为平衡。初始 24 笔 ISSUE 共 **4350＝4342＋8**。TT-2026-001 已放款 6，TT-2026-002 冻结 8，若拆分则各得 4，汇总变为 4350＝4350＋0。220 条历史模拟单用于信用计算，不重放入账。

## 上限与拒绝条件

`PUT /api/tuntun/escrow/limits` 提交 `{"student_id":1,"single_limit":50,"daily_limit":120}`（默认值）。单笔可设 1–50，每日 10–500。建单金额先 round 到两位，须 **0 < X ≤ min(个人单笔上限, 50)**，余额充足且当日累计加 X 不超日限，否则 HTTP 400。按 SQLite UTC 创建日统计该发起人全部非历史单，仅排除 `expired_refunded` 和 `resolved_refund`，含待确认及拆分全额。确认时复查余额。
