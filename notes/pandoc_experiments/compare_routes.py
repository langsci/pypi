import csv, json, re, subprocess, sys, time, zlib
from pathlib import Path
P="/tmp/pandoc/pandoc"; ROOT=Path("/shared/langsci_refactor/test_input"); W=Path("/tmp/work/cmp"); W.mkdir(exist_ok=True)
env={"HOME":"/home/agent","PATH":"/home/agent/.local/bin:/usr/bin:/bin"}
def words(t): return re.findall(r"[^\W_]+", t.lower())
def grams(ws,n=5): return [" ".join(ws[i:i+n]) for i in range(len(ws)-n+1)]
def tex_plain(s):
    s=re.sub(r"(?<!\\)%.*","",s); s=re.sub(r"\\(?:begin|end|label|ref|REF|cite[a-z]*|includegraphics)\*?(?:\[[^\]]*\])?(?:\{[^}]*\})?"," ",s); return re.sub(r"\\[a-zA-Z]+\*?"," ",s)
def walk(o,c):
    if isinstance(o,dict):
        t=o.get("t")
        if t: c[t]+=1
        if t=="Div" or t=="Span":
            for k,v in o["c"][0][2]:
                if k=="custom-style": c["style:"+v]+=1
        for v in o.values(): walk(v,c)
    elif isinstance(o,list):
        for v in o: walk(v,c)
import collections
def native_counts(path, fmt):
    r=subprocess.run([P,"-f",fmt,"-t","json",str(path)],capture_output=True,text=True)
    c=collections.Counter(); walk(json.loads(r.stdout) if r.stdout else {},c); return c
def plain(path, fmt):
    return subprocess.run([P,"-f",fmt,"-t","plain","--wrap=none",str(path)],capture_output=True,text=True).stdout
rows=list(csv.DictReader(open("/shared/langsci_refactor/new/tests/corpus/odt_tex_mapping.csv")))
pairs=[(r["odt"],r["tex"]) for r in rows if r["rank"]=="1" and r["match"]=="strong" and r["tex_kind"]=="postprocessed"]
names=sys.argv[1:]
out=[]
for odt,tex in pairs:
    if names and Path(odt).stem not in names: continue
    src=ROOT/"odt"/odt; stem=re.sub(r"[^A-Za-z0-9]","_",Path(odt).stem)[:30]
    tx=(ROOT/"tex"/tex).read_text(encoding="utf-8",errors="replace")
    tg=set(grams(words(tex_plain(tx))))
    res={"odt":odt,"tex":tex}
    for label,(path,fmt) in {"odt":(src,"odt")}.items():
        pass
    # option A: direct odt
    t=time.time(); pa=plain(src,"odt"); ta=time.time()-t
    # option B: soffice -> docx -> pandoc docx+styles
    docx=W/f"{stem}.docx"
    t=time.time()
    subprocess.run(["soffice","-env:UserInstallation=file:///tmp/work/lo-profile","--headless","--convert-to","docx","--outdir",str(W),str(src)],capture_output=True,env=env)
    produced=W/f"{Path(odt).stem}.docx"
    if produced.exists() and produced!=docx: produced.rename(docx)
    pb=plain(docx,"docx+styles") if docx.exists() else ""; tb=time.time()-t
    for tag,txt,tt in (("A_odt",pa,ta),("B_docx",pb,tb)):
        og=set(grams(words(txt)))
        res[tag+"_recall"]=round(len(tg&og)/max(1,len(tg)),3); res[tag+"_precision"]=round(len(tg&og)/max(1,len(og)),3); res[tag+"_s"]=round(tt,1)
    ca=native_counts(src,"odt"); cb=native_counts(docx,"docx+styles") if docx.exists() else collections.Counter()
    ex={"footnote":len(re.findall(r"\\footnote\{",tx)),"table":len(re.findall(r"\\begin\{tabular",tx)),"img":len(re.findall(r"\\includegraphics",tx)),"sect":len(re.findall(r"\\(?:sub)*section\{",tx)),"ex":len(re.findall(r"\\ea\b",tx))}
    for k,nodes in (("footnote",("Note",)),("table",("Table",)),("img",("Image",)),("sect",("Header",))):
        res["tex_"+k]=ex[k]; res["A_"+k]=sum(ca[n] for n in nodes); res["B_"+k]=sum(cb[n] for n in nodes)
    res["tex_ex"]=ex["ex"]; res["A_underline"]=ca["Underline"]; res["B_underline"]=cb["Underline"]; res["B_smallcaps"]=cb["SmallCaps"]
    res["B_styles"]=";".join(f"{k[6:]}:{v}" for k,v in cb.most_common(40) if k.startswith("style:") and k[6:] not in ("Normal","Default","Body Text","footnote text","Footnote Characters","Hyperlink","Internet link"))[:120]
    out.append(res); print(json.dumps(res,ensure_ascii=False),flush=True)
json.dump(out,open("/tmp/work/compare.json","w"),ensure_ascii=False,indent=1)
