"""Manual, metered model check. Run from the project root with virtual fixtures."""
import tempfile,runpy,os,concurrent.futures
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ.update(FDE_DB_PATH=d+"/import.db",TUNTUN_LIVE_TESTS="1")
 t=runpy.run_path("tests/test_tuntun.py")
 c=t["_client"](Path(d))
 def run(pair):
  i,questions=pair
  ctx=None
  for text in questions:
   try:
    r=t["_chat"](c,text,uid=i,context=ctx)
    ctx=r.get("context")
    print(i,text,r['kind'],r['reply'][:220],ctx,flush=True)
   except Exception as e:print(str(e)[:150])
 with concurrent.futures.ThreadPoolExecutor(3) as pool:
  list(pool.map(run,enumerate([
   ["劳烦从南苑捎一个三明治到校史馆门口，我出9积分","酬谢改成14积分","那改送到音乐厅入口","现在给谁扣了多少？"],
   ["别人能看到我的哪些资料？","那学号呢？","有没有办法让对方只看到公开的资料？"],
   ["我单笔最多可以出多少分？","那今天还剩多少额度？","没送到之前款会到对方手上吗？"],
   ["我现在的信用为什么是这个分数？","互相刷好评能涨分吗？","那我的履约率怎么算出来的？"],
   ["请先帮我看看附近谁顺路带饭","为什么排在最前面？","如果这几个人全拒绝怎么办？"],
   ["现在是什么性格？","能换成话少一点的吗？","把我最近一次互助写成日记给我看"]
  ],1)))
 for text in ["我最近那次互助能写成日记吗，给我看看","给我查查收到的星级和给出去的评价","你会把我的信用接到征信上吗？","我刚才那个三明治现在送到哪了？","花60积分请同学跑一趟行不行？","不发单，只想知道小额循环交易会有什么后果？"]:
  run((1,[text]))
 print(c.app.state.llm.usage.snapshot())
