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

- 默认零登录墙直接进入学生端体验界面（`找豚豚帮忙` / `我的豚豚` / `积分与信用`）。
- 未配置模型 API Key 时默认全功能确定性离线运行；点击右上角 **「导师检验」** 可切换检验 6 大技术模块并支持在线热切换大模型（预填 `https://llm.markyin.com/v1` + `qwen4-max`，不保存任何硬编码密钥）。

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
