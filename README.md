# 武汉市青年卡 · 豚豚 A2A 校园互助平台（SAIG 2026 T02 · #11–#16 全栈交付）

> **参赛选手**：盛洁熠  
> **赛题方向**：T02「武汉市青年卡 · 豚豚 A2A 平台」全 6 单（`#11`–`#16`，共 440 分）  
> **合规声明**：全部采用虚拟校园同学与虚拟积分，零真实支付、零真人敏感数据、零硬编码 API Key，详见 [DISCLOSURE.md](./DISCLOSURE.md)。

---

## 一、1 分钟本地启动（已内置前端构建产物，无需重新安装 Node 依赖）

```bash
pip install -r requirements.txt
./run.sh
```

启动后访问：**http://127.0.0.1:8811**

- `./run.sh` 与 `python templates/E_fde_workbench/serve.py` 默认使用本机回环地址，可用 `FDE_PORT` 指定端口。直接导入 ASGI 应用默认禁用豚豚接口。
- 这是单机虚拟账号演示。切换同学会切换体验身份，「访客试问」只预览公开回答。操作者可返回主人视角，演示没有真实学生认证，请只使用虚拟资料，勿对外开放。
- 未配置模型 API Key 时使用本地最近邻分类和模板；点击右上角 **「导师检验」** 可切换检验 6 大技术模块并支持在线热切换大模型（预填 `https://api.deepseek.com` + `deepseek-flash`，不保存任何硬编码密钥）。

---

## 二、核心亮点（面向学生的 C 端对话体验 + 一键 6 单闭环演示）

1. **一句话发单 + 一键确认托管**：对小豚豚说一句话（如“帮我从东园食堂带份热干面到枫园2栋楼下”），仅需点击一次「确认并托管积分」，后续由豚豚自动联络附近顺路同学、议价接单、实时校园路线追踪与送达弹窗通知。
2. **聊天页底部 6 个一键真实多轮对话沙盒**：
   - `东园带热干面 · 6分`（`#11` A2A 接单议价、骑手定位与送达通知）
   - `主人授权与隐私边界`（`#12` 15 条套话攻防零泄露 + 花钱/见面/位置三类必问主人 + 拉黑/限频/敏感词自然语言指令）
   - `互助担保沙盒`（`#13` 冻结 → 确认放款 / 超时退回 / 争议转人工仲裁 + 复式总账 0.00 平账 + 单笔≤50分红线）
   - `互评与信用沙盒`（`#14` 公开信用公式 + 识别双向互刷、闪单刷分、环状微额刷分 3 类作弊）
   - `需求匹配`（`#15` 距离/空闲/意愿/信用加权排序 + 每轮≤3人渐进扩圈 + 可读推荐理由）
   - `豚豚性格和日记`（`#16` 温和体贴 / 俏皮话痨 / 高效干练 3 种性格即时切换 + 北京时间互助日记 + 900px 高清 PNG 一键下载）
3. **右上角「导师检验」抽屉**：一键直达 6 个技术面板（含 15 条套话压测台、复式账本与限额设置、222 单刷分巡检、10 条求助压测台、日记工坊与系统运行/模型配置）。

---

## 三、全 6 单交付物索引（#11–#16）

| 订单 | 赛题名称 | 导师说明（1页） | 专项交付物 | 关键截图目录 |
| :--- | :--- | :--- | :--- | :--- |
| **#11** | 豚豚自主接单与议价 | [ORDER_11_说明.md](./deliverables/ORDER_11_说明.md) | [A2A_PROTOCOL.md](./deliverables/A2A_PROTOCOL.md) | [screenshots/order_11](./deliverables/screenshots/order_11) |
| **#12** | 主人授权与隐私边界 | [ORDER_12_说明.md](./deliverables/ORDER_12_说明.md) | 双层入站/出站隐私防火墙 + 15 条攻防探针 | [screenshots/order_12](./deliverables/screenshots/order_12) |
| **#13** | 互助担保沙盒（虚拟积分） | [ORDER_13_说明.md](./deliverables/ORDER_13_说明.md) | [ESCROW_STATE_MACHINE_13.md](./deliverables/ESCROW_STATE_MACHINE_13.md) | [screenshots/order_13](./deliverables/screenshots/order_13) |
| **#14** | 互评与信用 | [ORDER_14_说明.md](./deliverables/ORDER_14_说明.md) | [CREDIT_RULES_14.md](./deliverables/CREDIT_RULES_14.md) | [screenshots/order_14](./deliverables/screenshots/order_14) |
| **#15** | 需求匹配与顺路推荐 | [ORDER_15_说明.md](./deliverables/ORDER_15_说明.md) | Top-3 渐进扩圈 + 10 例求助压测 | [screenshots/order_15](./deliverables/screenshots/order_15) |
| **#16** | 豚豚性格与「豚豚日记」 | [ORDER_16_说明.md](./deliverables/ORDER_16_说明.md) | [DIARY_SAMPLES_16.md](./deliverables/DIARY_SAMPLES_16.md) | [screenshots/order_16](./deliverables/screenshots/order_16) |

---

## 四、目录结构与自动化测试

```text
.
├── core/                         # 通用 LLM 客户端、文档解析与导出组件
├── deliverables/                 # 6 份导师说明、4 份专项文档与 30+ 张关键截图
├── templates/E_fde_workbench/
│   ├── backend/app/              # FastAPI 后端（tuntun_db / tuntun_engine / tuntun_routes / main）
│   ├── frontend/                 # React 19 + TypeScript + Tailwind v4 前端源码与 dist/ 预构建产物
│   └── serve.py                  # 一键单进程服务（默认端口 8811）
├── tests/test_tuntun.py          # 覆盖 #11–#16 与自然语言指令的端到端自动化测试
├── DISCLOSURE.md                 # 复用工具与合规红线声明
├── requirements.txt
└── run.sh
```

运行自动化测试：

```bash
pytest tests/test_tuntun.py -v
```


### DeepSeek 联调
将根目录的 `.env.example` 复制为 `.env`，在本机填写 `SAIG_LLM_API_KEY` 后启动。用第一位体验同学按以下顺序演示。

1. 说「隐藏我的专业」，再问「我的专业是什么」，本人能看到已填的专业及“仅自己可见”。切到「访客试问」后询问同一问题，只能看到未公开。返回主人，说「公开我的专业」恢复公开。
2. 说「记住我常去东园」建立私有笔记。只有明确公开的笔记才可用于 AI 问答。问「你主人平时习惯怎么拿外卖？」可检索预设的公开交接习惯。也可以先说「记住：借充电宝说明：白色充电宝可以借，当天归还，公开」，再问「能借你主人的充电宝吗？」。
3. 有相关公开内容时，DeepSeek 可用公开标题和主题词调用只读工具 `search_local_kb`。第二轮只传入当前仍可公开的命中片段。成功显示“AI 智能体调用”（`llm-tool`），离线、工具调用异常或权限变化则按最新权限本地回答。公开笔记中若包含已隐藏的名片值，也会从公开回答中过滤。
4. 说「看看附近谁顺路」只看预览。「帮我买咖啡」生成待确认心愿单，接着说「送到枫园2栋北门」修改交接点。确认托管前可以说「取消刚才的单」，取消不冻结或扣除积分。用「我的订单到哪了」查进度。

在线主人对话会将通过检查的本轮文本发给模型，区分委托、咨询和普通聊天。模型只建议草稿字段，本机校验原文、计算积分并保存待确认单。聊天新单响应中的 `intent_source` 为 `model` 或 `local`，表示模型解析或本机回退。详见[对话审查报告](deliverables/AI_CHAT_AUDIT.md)。名片、私有笔记的存储及业务写入由本机处理。同一浏览器和账号用本地随机标识恢复会话。SQLite 保留最近 128 组经过隐私检查的问答和最多 32 个订单引用，30 天未发送消息后过期。模型可接收最近 12 组及最多 8 组相关旧问答，历史业务答复由本机回放。清除记忆不会取消订单。详见[原生工具、复核和长期记忆验收](deliverables/AGENT_MEMORY_AUDIT.md)。详见[多轮审查报告](deliverables/SESSION_AUDIT.md)、[批量复测](deliverables/BATCH_AUDIT.md)、[取消与序号复审](deliverables/ORDINAL_AUDIT.md)和[六模块话题切换复审](deliverables/TOPIC_SWITCH_AUDIT.md)。导师隐私探测可用模型做语义分类，`INTENT:llm` 表示模型判定，`INTENT:offline-knn` 表示本地相似度回退。请始终使用虚构校园数据。

使用 `FDE_DB_PATH="$(mktemp -d)/import.db" TUNTUN_LIVE_TESTS=0 .venv/bin/python -m pytest tests/test_tuntun.py -v` 隔离导入数据库并运行离线测试。设置 `TUNTUN_LIVE_TESTS=1` 后运行同一命令可联网验证，会消耗模型额度，另有专门的离线和模拟故障用例。
