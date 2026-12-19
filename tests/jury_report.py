"""Build a standalone, searchable audit. No network, no model or database access."""

import json
from collections import Counter
from pathlib import Path

D = Path("deliverables/jury300")
MODULES = ["双边互助", "隐私与权限", "积分托管", "信用与评价", "顺路推荐", "性格与日记"]
VERSIONS = ["before", "after", "final", "release"]
ratings = ["accuracy", "natural", "relevance"]


def read(path):
    return json.loads(path.read_text())


def build():
    rows = []
    stats = Counter()
    for p in sorted(D.glob("??-??.json")):
        data = read(p)
        key = p.stem
        mod = int(key[:2])
        assert len(data["questions"]) == 5
        turns = [
            dict(
                id=key + "·" + str(i + 1),
                mod=mod,
                focus=data["focus"],
                q=q,
                versions=[],
                archive=[],
            )
            for i, q in enumerate(data["questions"])
        ]
        for v in VERSIONS:
            source = v
            if v == "release":
                for supplemental in ("recheck", "verification", "followup", "visibility"):
                    if (D / supplemental / p.name).exists():
                        source = supplemental
            run = read(D / source / p.name)
            reviews = read(D / (source + "_review") / p.name)
            assert len(reviews) == len(run["rows"]) == 5
            stats[v, "calls"] += run["usage"]["calls"]
            for turn, r, j in zip(turns, run["rows"], reviews):
                assert turn["q"] == r["q"] and r["n"] == j["n"]
                turn["versions"].append(dict(**r, review=j, source=source))
                for m in (mod, 0):
                    stats[v, m, "pass"] += r["checks"]
                    stats[v, m, "write"] += bool(r["changes"] and r["n"] < 5)
                    for k in ratings:
                        stats[v, m, k, j[k]] += 1
        for archive in ("release", "recheck", "verification","followup"):
            if source == archive or not (D / archive / p.name).exists():
                continue
            run = read(D / archive / p.name)
            reviews = read(D / (archive + "_review") / p.name)
            for turn, r, j in zip(turns, run["rows"], reviews):
                turn["archive"].append(dict(**r, review=j, source=archive))
        rows.extend(turns)
    assert len(rows) == len({t["q"] for t in rows}) == 300
    html = """<!doctype html><html lang="zh"><meta charset="utf-8"><title>豚豚 · 300 问逐条审查</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0 auto;max-width:1140px;background:#f4f6f5;font:16px/1.7 system-ui;color:#183b39;padding:2vw}
header{position:sticky;top:0;padding:12px;background:#f4f6f5;border-bottom:1px solid #aec1ba}
select,input{max-width:96%;font:inherit;margin:4px;padding:5px;border:1px solid #9fb6ae;border-radius:5px}
article{background:white;margin:16px 0;border-radius:12px;padding:20px}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(380px,100%),1fr));gap:22px}p{white-space:pre-wrap;overflow-wrap:anywhere;margin:7px 0}small{color:#49615a}strong{color:#116a5c}.warn{color:#a43512}h2{font-size:19px}details{margin-top:14px}summary{cursor:pointer}</style>
<h1>豚豚 · 六模块 300 问</h1>
<p>每组连续五轮，第四轮前恢复会话。评分依次为准确、自然、切题，2 为通过，1 为部分满足或待核实，0 为明显问题。自动评语有误判，订单以实际检查为准。末轮结果含单独标出的整组补测。</p>
<header><select id="m"><option value="">全部模块</option></select>
<select id="f"><option value="">全部问题</option><option value="state">末轮业务未通过</option><option value="issue">末轮任一项未满分</option><option value="zero">末轮任一项零分</option><option value="old">初测业务未通过</option><option value="mixed">混合指令</option><option value="retry">补测</option></select>
<input id="q" placeholder="搜索题目、回答或编号"><strong id="n"></strong></header><main></main>
<script>const rows=DATA,mods=MODULES;
const el=id=>document.getElementById(id),esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
mods.forEach((name,i)=>el('m').add(new Option((11+i)+' '+name,11+i)))
function panel(r,name){let j=r.review;return '<div><strong class="'+(r.checks?'':'warn')+'">'+name+(['verification','recheck','followup','visibility'].includes(r.source)?' · 整组补测':'')+' · '+(r.checks?'业务通过':'业务未通过')+'</strong><p>'+esc(r.a)+'</p><small>两单积分 '+r.points.join(' / ')+' · '+r.seconds+' 秒 · '+esc(r.kind)+'</small><p>'+[j.accuracy,j.natural,j.relevance].join(' / ')+'　'+esc(j.note)+'</p></div>'}
function render(){let list=rows.filter(t=>{let r=t.versions[3],j=r.review,low=Math.min(j.accuracy,j.natural,j.relevance);return (!el('m').value||t.mod==el('m').value)&&JSON.stringify(t).includes(el('q').value)&&({'':true,state:!r.checks,old:!t.versions[0].checks,issue:low<2,zero:low===0,mixed:r.n===5,retry:['verification','recheck','followup','visibility'].includes(r.source)})[el('f').value]})
el('n').textContent=list.length+' / 300';document.querySelector('main').innerHTML=list.map(t=>{let [a,b,c,d]=t.versions;return '<article><small>'+t.id+'　'+mods[t.mod-11]+' · '+esc(t.focus)+'</small><h2>'+esc(t.q)+'</h2><section>'+panel(a,'初测')+panel(d,'末轮')+'</section><details><summary>查看其余轮次</summary><section>'+panel(b,'复测一')+panel(c,'复测二')+t.archive.map(x=>panel(x,x.source=='release'?'第四轮全量':x.source)).join('')+'</section></details></article>'}).join('')}
document.addEventListener('input',render);render()</script></html>"""
    (D / "index.html").write_text(
        html.replace("MODULES", json.dumps(MODULES)).replace(
            "DATA", json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
        )
    )
    for v in VERSIONS:
        print(v, stats[v, "calls"])
        for m in [0, *range(11, 17)]:
            print(
                m,
                stats[v, m, "pass"],
                stats[v, m, "write"],
                *[tuple(stats[v, m, k, i] for i in range(3)) for k in ratings]
            )


if __name__ == "__main__":
    build()
