"""Build one self-contained page that lists every exhibit.

Usage: python -m belege.page data/exhibits.json data/results.json out/index.html

Privacy: the page has no fonts, scripts, images or trackers from elsewhere. A
content security policy blocks every connection except the three video/post
embeds, and those load only after a click. Links send no referrer. The file
holds no author, machine name, path, time or time zone.
"""
import json
import os
import re
import sys

KEEP = ("id", "collection", "nr", "pages", "citation", "platform", "kind", "published", "accessed", "channel",
        "title", "author")

TEMPLATE = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-src https://www.youtube-nocookie.com https://t.me; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex, nofollow, noarchive">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Belege</title>
<style>
:root{--bg:#f6f7f8;--card:#fff;--ink:#1b1f24;--dim:#5b6570;--line:#d5dade;--acc:#0b5cad;--ok:#176b3a;--warn:#8a5200;color-scheme:light dark}
@media(prefers-color-scheme:dark){:root{--bg:#14171a;--card:#1d2125;--ink:#e8eaed;--dim:#a3acb5;--line:#353b42;--acc:#7db8f5;--ok:#77d09b;--warn:#eeb765}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:980px;margin:auto;padding:20px 16px 60px}h1{font-size:1.5rem;margin:0 0 4px}p{margin:.4em 0}
.dim{color:var(--dim);font-size:.9rem}.bar{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 8px}
input,select,button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:8px 10px;min-height:42px}
input{flex:1 1 260px;min-width:0}select{max-width:100%}button{cursor:pointer}:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
details{background:var(--card);border:1px solid var(--line);border-radius:8px;margin:8px 0}
summary{cursor:pointer;padding:12px 14px;display:grid;grid-template-columns:1fr auto;gap:2px 12px;list-style:none}
summary::-webkit-details-marker{display:none}summary b{overflow-wrap:anywhere}.in{padding:0 14px 14px;overflow-wrap:anywhere}
.st{font-size:.85rem;font-weight:600;color:var(--dim);white-space:nowrap}.st.confirmed{color:var(--ok)}.st.needs_check{color:var(--warn)}
blockquote{margin:10px 0;padding:2px 0 2px 12px;border-left:3px solid var(--line);white-space:pre-line}
a{color:var(--acc)}ul{padding-left:20px;margin:.4em 0}iframe{width:100%;aspect-ratio:16/9;border:0;margin-top:10px;background:#000}
iframe.post{aspect-ratio:auto;height:560px;background:#fff}.act{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0}
</style></head><body><main>
<h1>Belege aus der Klageerwiderung vom 04.12.2026</h1>
<p class="dim">VG Köln, 13 K 3895/25. Zitate und Quellenangaben sind maschinell aus dem Schriftsatz gelesen und können Lesefehler enthalten. Maßgeblich ist die genannte Seite im PDF.</p>
<p class="dim">Ein Link steht nur dort, wo Quelle, Datum und Inhalt geprüft sind. Erst ein Klick stellt eine Verbindung zu einer fremden Seite her; diese sieht dann Ihre IP-Adresse.</p>
<div class="bar"><input id="q" type="search" placeholder="Person, Wort, Nummer, Datum …" aria-label="Suchen">
<select id="s" aria-label="Status"></select><select id="p" aria-label="Plattform"></select><select id="c" aria-label="Sammlung"></select></div>
<p id="n" class="dim" role="status"></p><div id="list"></div><button id="more" hidden>Weitere anzeigen</button>
</main><script type="application/json" id="data">__DATA__</script><script>
"use strict";
const D=JSON.parse(document.getElementById("data").textContent),$=i=>document.getElementById(i),STEP=60;
const ST={confirmed:"Bestätigt",needs_check:"Selbst prüfen",ambiguous:"Mehrdeutig",not_found:"Nicht gefunden",not_searched:"Kein Kandidat gefunden",unreachable:"Nicht abrufbar",login_needed:"Nur mit Anmeldung",conflict:"Nummer doppelt vergeben",not_enough_info:"Angaben reichen nicht",unchecked:"Noch nicht geprüft"};
const PL={web:"Webseite",youtube:"YouTube",telegram:"Telegram",x:"X",facebook:"Facebook",instagram:"Instagram",tiktok:"TikTok",other:"Sonstige"};
const RU={source:"Quelle",date:"Datum",content:"Inhalt",exhibit:"Nummer"};
const el=(t,txt,cls)=>{const e=document.createElement(t);if(txt!=null)e.textContent=txt;if(cls)e.className=cls;return e};
const fold=s=>s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g,"");
D.forEach(d=>{d.f=fold([d.id,d.citation,...d.quotes.map(q=>q.text)].join(" "))});
function fill(id,all,vals,name){const s=$(id);s.add(new Option(all,""));vals.forEach(v=>s.add(new Option(`${name(v)} (${D.filter(d=>d[{s:"status",p:"platform",c:"collection"}[id]]===v).length})`,v)))}
const uniq=k=>[...new Set(D.map(d=>d[k]))];
fill("s","Jeder Status",Object.keys(ST).filter(k=>D.some(d=>d.status===k)),v=>ST[v]);
fill("p","Jede Plattform",Object.keys(PL).filter(k=>D.some(d=>d.platform===k)),v=>PL[v]);
fill("c","Jede Sammlung",uniq("collection"),v=>v);
function link(u,t){const a=el("a",t);a.href=u;a.target="_blank";a.rel="noopener noreferrer nofollow";a.referrerPolicy="no-referrer";return a}
function embed(u,at){let m=u.match(/[?&]v=([\w-]{11})/);if(m&&location.protocol==="file:")return null;if(m)return["https://www.youtube-nocookie.com/embed/"+m[1]+(at?"?start="+Math.max(0,at-5):""),"Video hier abspielen",""];
 m=u.match(/^https:\/\/t\.me\/(\w+\/\d+)$/);return m?["https://t.me/"+m[1]+"?embed=1","Beitrag hier anzeigen","post"]:null}
function source(box,u,at,txt){const r=el("div",null,"act"),y=/youtube/.test(u);r.append(link(u+(y&&at?"&t="+at+"s":""),txt+(at?` (ab ${Math.floor(at/3600)}:${String(Math.floor(at/60)%60).padStart(2,"0")}:${String(at%60).padStart(2,"0")})`:"")));
 const e=embed(u,at);if(e){const b=el("button",e[1]);b.onclick=()=>{const f=el("iframe",null,e[2]);f.referrerPolicy=y?"strict-origin-when-cross-origin":"no-referrer";f.allow="fullscreen; encrypted-media";f.title=e[1];f.src=e[0];b.remove();r.after(f)};r.append(b)}box.append(r)}
function body(d){const b=el("div",null,"in");
 d.quotes.forEach(q=>{const k=el("blockquote",q.text);b.append(k);if(q.at)b.append(el("p","Zeitangabe im Schriftsatz: "+q.at,"dim"))});
 b.append(el("p",d.citation),el("p","Beleg Nr. "+d.nr+", "+d.collection+" · Seite "+d.pages.join(", ")+" im PDF","dim"));
 if(d.url){source(b,d.url,d.at,"Original öffnen");const u=el("ul");Object.entries(d.proof).forEach(([k,v])=>u.append(el("li",RU[k]+": "+v[1])));b.append(el("p","Warum das der richtige Beleg ist:","dim"),u)}
 else{b.append(el("p",ST[d.status]+(d.reason?": "+d.reason:"")));(d.look_at||[]).forEach(u=>source(b,u,0,"Möglicher Beitrag, nicht bestätigt"))}
 return b}
let hits=[],shown=0;
function more(){hits.slice(shown,shown+STEP).forEach(d=>{const x=el("details"),s=el("summary");s.append(el("b",d.author||d.channel||d.title||"Ohne Verfasser"),el("span",ST[d.status],"st "+d.status),el("span",[PL[d.platform],d.published,d.title&&d.author?d.title:null].filter(Boolean).join(" · "),"dim"));x.append(s);
 x.addEventListener("toggle",()=>{if(x.open&&!x.querySelector(".in"))x.append(body(d))});$("list").append(x)});shown=Math.min(hits.length,shown+STEP);$("more").hidden=shown>=hits.length}
function run(){const w=fold($("q").value).split(/\s+/).filter(Boolean),s=$("s").value,p=$("p").value,c=$("c").value;
 hits=D.filter(d=>(!s||d.status===s)&&(!p||d.platform===p)&&(!c||d.collection===c)&&w.every(x=>d.f.includes(x)));shown=0;$("list").replaceChildren();$("n").textContent=hits.length+" von "+D.length+" Belegen";more()}
$("more").onclick=more;$("q").oninput=run;["s","p","c"].forEach(i=>$(i).onchange=run);run();
</script></body></html>
"""

GERMAN = [
    (r"cited channel '(.*?)', found ['\"](.*?)['\"]$", r"genannter Kanal „\1“, gefunden „\2“"),
    (r"account ['\"](.*?)['\"], proof: (.*)", r"Konto „\1“, belegt durch \2"),
    (r"cited (.*?), found none", r"genannt \1, auf der Seite steht kein Datum"),
    (r"cited (.*?), found (.*)", r"genannt \1, gefunden \2"),
    (r"quote found in captions \((\d+)% of words\) at \d+s", r"Zitat in den Untertiteln gefunden (\1 % der Wörter)"),
    (r"quote found word for word", "Zitat wörtlich gefunden"),
    (r"captions contain only (\d+)% of the quote", r"Untertitel enthalten nur \1 % des Zitats"),
    (r"no captions to check the quote", "keine Untertitel zum Prüfen des Zitats"),
    (r"quote too short to prove anything, not checked", "Zitat ist zu kurz für einen Nachweis und wurde nicht geprüft"),
    (r"the quote is not on the page word for word", "das Zitat steht so nicht im Text der Seite (z. B. Video, Lesefehler oder leicht abweichendes Zitat)"),
    (r"title matches", "Titel stimmt überein"),
    (r"title differs: \[['\"](.*)['\"]\]", r"Titel lautet dort „\1“"),
    (r"this exact address is printed in the brief", "genau diese Adresse steht im Schriftsatz"),
    (r"undated page: its content may have changed since it was cited", "Seite ohne Datum, Inhalt kann sich geändert haben"),
    (r"the brief gives no publication date", "der Schriftsatz nennt kein Veröffentlichungsdatum"),
    (r"no opened page passed every rule", "keine geöffnete Seite erfüllt alle Regeln"),
    (r"no candidate page could be opened yet", "noch keine passende Seite zum Prüfen gefunden"),
    (r"right account and day, but the quote could not be proven automatically",
     "Konto und Tag stimmen, das Zitat ließ sich nicht automatisch nachweisen"),
    (r"the platform shows no searchable posts without login", "die Plattform zeigt Beiträge ohne Anmeldung nicht durchsuchbar an"),
    (r"source type not covered yet", "diese Art von Quelle wird noch nicht unterstützt"),
    (r"HTTP 403", "die Seite lehnt automatische Abrufe ab"),
    (r"ConnectionError", "die Seite antwortet nicht"),
    (r"robots.txt disallows automated access", "die Seite erlaubt keine automatischen Abrufe"),
    (r"LookupError: no channel with this exact name found", "kein Kanal mit genau diesem Namen gefunden"),
]


def german(s):
    for a, b in GERMAN:
        s = re.sub(a, b, s)
    return s


def main():
    rows = json.load(open(sys.argv[1], encoding="utf-8"))
    res = json.load(open(sys.argv[2], encoding="utf-8")) if os.path.exists(sys.argv[2]) else {}
    fixes = os.path.join(os.path.dirname(sys.argv[1]), "corrections.json")
    fixes = json.load(open(fixes, encoding="utf-8")) if os.path.exists(fixes) else {}
    out = []
    for r in rows:
        r = {**r, **fixes.get(r["id"], {})}
        x = res.get(r["id"], {"status": "unchecked"})
        d = {k: r.get(k) for k in KEEP}
        d["quotes"] = [{"text": q["text"], "at": q.get("at")} for q in r["quotes"]]
        d["status"] = x["status"]
        if x["status"] == "confirmed":
            d.update(url=x["url"], at=x.get("at") or 0, proof={k: [v[0], german(v[1])] for k, v in x["proof"].items()})
        elif x.get("reason"):
            d["reason"] = german(x["reason"])
            if x.get("look_at"):
                d["look_at"] = x["look_at"]
        out.append(d)
    data = json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    os.makedirs(os.path.dirname(sys.argv[3]) or ".", exist_ok=True)
    with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
        f.write(TEMPLATE.replace("__DATA__", data))
    print(len(out), "exhibits,", sum(d["status"] == "confirmed" for d in out), "with a confirmed link")


if __name__ == "__main__":
    main()
