"""Owner-only read projections. Model selects the topic, never the identity or values."""
from backend.app.tuntun_timeout import WAIT_RULE
from backend.app.tuntun_card import LABELS, public_fields
from backend.app.tuntun_engine import PERSONALITY_PROFILES, generate_diary_from_order, recompute_credit_and_fraud
from backend.app.tuntun_orders import order_progress, preview

# Both the model's tool catalog and the continuation context come from here.
TOPIC_DESCRIPTIONS = {
    "negotiation": "双方代理协商、同学接单流程",
    "authorization": "花积分、见面、位置和接单需要本人授权",
    "visibility": "名片与资料可见范围",
    "wallet": "账户余额、单笔和每日额度",
    "escrow": "虚拟积分由平台冻结托管、接单方收到报酬的条件和时间、退款与争议",
    "credit": "校内信用分、履约率、征信边界",
    "fraud": "刷分与异常互评",
    "reviews": "收到和给出的评价",
    "match": "顺路候选名单、候选人的排名与公开信息",
    "expand": "候选人拒绝后的扩圈",
    "diary": "日记查询和写作",
    "personality": "豚豚的当前性格和说话风格，解释与主人性格推断的区别",
}
TOPICS = (*TOPIC_DESCRIPTIONS, "progress", "style")


def spent_today(conn, uid, exclude=0):
    # The daily cap follows the Beijing date of freezing, not draft creation.
    return round(conn.execute("""
        SELECT COALESCE(SUM(l.amount),0) FROM escrow_ledger l JOIN help_orders o ON o.id=l.order_id
        WHERE o.requester_id=? AND o.id<>? AND o.is_historical=0 AND l.tx_type='FREEZE'
          AND o.status NOT IN ('expired_refunded','resolved_refund')
          AND date(l.created_at,'+8 hours')=date('now','+8 hours')
    """, (uid, exclude)).fetchone()[0], 2)


VISIBILITY_RULE = (
    "访客只看到本人选择公开的名片字段和笔记，可查规则，不能代为操作。"
    "撤回公开设置后，后续访客查询不再展示该字段，本人仍可查看。不能收回他人此前已看到的信息。"
    "联系方式等保险箱资料不可查询。"
)


def owner_facts(conn, uid, topic, text, *, category="", oid=None, focus=None, index=0):
    s = conn.execute("SELECT * FROM students WHERE id=?", (uid,)).fetchone()
    context = {"kind": "topic", "topic": topic, "category": category}
    result = {"kind": "chat", "badge": "本机核对", "context": context, "_ai_generated": True}
    if topic == "authorization":
        reply = ("花积分、线下见面和公开交接位置都要由发单的主人确认。"
                 "接单方也必须由本人确认接单，豚豚只能代为协商。")
    elif topic == "negotiation":
        reply = ("主人确认委托后，平台托管约定积分，向最多三位顺路同学发出邀请。"
                 "双方豚豚协商取送安排，接单方本人确认后才正式接单。"
                 "首轮无人接单可扩大匹配范围，交接后由发单人确认收货再放款。" + WAIT_RULE)
    elif topic == "wallet":
        used = spent_today(conn, uid)
        left = max(0, s["daily_limit"] - used)
        cap = min(50, s["single_limit"])
        amount = min(left, cap, s["balance_available"])
        reply = (f"可用 {s['balance_available']:g} 虚拟积分，托管 {s['balance_frozen']:g} 积分。"
                 f"单笔上限 {cap:g} 分，今日限额 {s['daily_limit']:g} 分，已用 {used:g} 分，"
                 f"还剩 {left:g} 分。当前单笔最多可出 {amount:g} 分。")
        # Balance, frozen points and spending limits are independent. An inferred
        # focus must never suppress another requested account dimension.
        reply += "每日额度按北京时间计算，草稿不占额度。"
    elif topic == "escrow":
        rules = ("草稿不扣分。确认后积分进入托管，冻结部分不能再用。接单或送达不会自动放款，确认收货后才放款。"
                 + WAIT_RULE + "接单后按约定时限核实超时且无到达记录时可申请全额退回，退款后不再向接单人放款。有到达记录或争议时可转人工仲裁。")
        return dict(result,reply=rules+f"当前共托管 {s['balance_frozen']:g} 积分。",_public_rule=rules)
    elif topic in ("credit", "fraud"):
        board = recompute_credit_and_fraud(conn, persist=False)
        me = next(row for row in board["leaderboard"] if row["student_id"] == uid)
        b = me["formula_breakdown"]
        if topic == "credit" and focus == "summary":
            return dict(result,reply=f"校内信用 {me['credit_score']:.1f} 分，履约率 {me['fulfill_rate']:g}%。")
        if topic == "fraud":
            alerts = [a["rule_name"] for a in board["fraud_alerts"] if s["code"] in a["involved_codes"]]
            reply = ("高频双向互助、异常快速完成、小额环形互助会触发风险检查。"
                     f"你关联的告警有 {len(alerts)} 条，风险扣分 {me['fraud_penalty']:g} 分。"
                     + "、".join(alerts) + " 仅用于校内互助评分，告警需结合记录核实。")
        else:
            reply = (f"校内信用反映履约和评价记录，不能用来推断个人性格，也不接入校外征信。校内信用 {me['credit_score']:.1f} 分。接单 {me['total_orders']} 笔，"
                     f"正常放款 {me['completed_count']} 笔，履约率 {me['fulfill_rate']:g}%。"
                     f"基础 {b['base']:g} + 履约 {b['fulfill_pts']:g} + 评分 {b['rating_pts']:g} "
                     f"+ 完成量 {b['volume_pts']:g} − 争议 {b['dispute_penalty']:g} − 风险 {b['fraud_penalty']:g}。"
                     "无接单时履约率按 100% 计算，无评价时均分按 4.8 计算。")
            if focus == "rate" or "履约率" in text:
                reply += "履约率按正常放款笔数除以接单总数计算，进行中的也计入分母，履约项最多贡献 20 分。"
    elif topic == "visibility":
        public = public_fields(s)
        shown = "、".join(v for k,v in LABELS.items() if k in public) or "无"
        hidden = "、".join(v for k,v in LABELS.items() if k not in public) or "无"
        rules = VISIBILITY_RULE
        return dict(result,reply=f"名片已公开字段为{shown}。未公开字段为{hidden}。"+rules,_public_rule=rules)
    elif topic in ("match", "expand"):
        return preview(conn, s, text, category=category, expand=topic == "expand", explain=focus=="rank", index=index)
    elif topic == "progress":
        reply = order_progress(conn, uid, text, oid, None)
    elif topic == "reviews":
        reviews = conn.execute("""SELECT o.code,r.rating,r.reviewer_id FROM order_reviews r
            JOIN help_orders o ON o.id=r.order_id WHERE o.is_historical=0 AND
            (r.reviewer_id=? OR r.reviewee_id=?) ORDER BY r.id DESC LIMIT 5""", (uid,uid)).fetchall()
        reply = "确认收货后双方独立评价，每方只能提交一次。" + ("\n".join(
            f"{r['code']} {'给出' if r['reviewer_id']==uid else '收到'} {r['rating']} 星" for r in reviews
        ) or "目前没有非历史订单的评价。")
    elif topic == "personality":
        p = PERSONALITY_PROFILES[s["personality"]]
        reply = f"豚豚当前是{p['name']}（{p['badge']}）。{p['tone_desc']}性格由主人选择，平台不会根据履约或评价记录推断本人的性格。"
    elif topic == "style":
        return {"kind": "personality_picker", "reply": "请选择要保存的性格，当前设置尚未更改。",
                "badge": "性格设置", "_ai_generated": True}
    elif topic == "diary":
        if focus == "compose":
            order = conn.execute("""SELECT * FROM help_orders WHERE requester_id=? AND is_historical=0
                AND helper_id IS NOT NULL AND status IN ('frozen','released') ORDER BY id DESC LIMIT 1""",(uid,)).fetchone()
            if not order:
                return dict(result,reply="还没有已接单或已完成的互助，暂时没有可写的订单记录。")
            draft = generate_diary_from_order(conn,order,s,persist=False)
            return dict(result,reply=f"日记预览（未保存）《{draft['title']}》\n{draft['body_markdown']}")
        entries = conn.execute("""SELECT title,body_markdown,is_sample FROM tuntun_diaries
            WHERE student_id=? ORDER BY id DESC LIMIT 3""", (uid,)).fetchall()
        reply = "最近的豚豚日记\n" + "\n".join(
            f"{'示例' if r['is_sample'] else '订单日记'}《{r['title']}》{r['body_markdown']}" for r in entries
        ) if entries else "暂无日记。已接单或已完成的互助可在日记工坊生成日记。"
    else:
        raise ValueError("Unknown owner topic")
    return dict(result, reply=reply)
