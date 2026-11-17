import subprocess, time, re, sys, json
from pathlib import Path
P="/tmp/pandoc/pandoc"; O=Path("/shared/langsci_refactor/test_input/odt"); W=Path("/tmp/work/pandoc")
names=["gregersen","Mily Crevels (LSP)","nesset","Bhattacharya","Algorithmische Übersetzung_MW_CzO_16112024","9. Renner & Renwick revised version","02","Mithun Placeholders and beyond 31 August 2024"]
def run(name, extra, tag):
    b=re.sub(r"[^A-Za-z0-9]","_",name)[:20]
    out=W/f"{b}.{tag}.tex"
    t=time.time()
    r=subprocess.run([P,"-f","odt","-t","latex","--wrap=none",f"--extract-media={W}/m_{b}",*extra,str(O/f"{name}.odt"),"-o",str(out)],capture_output=True,text=True)
    dt=time.time()-t
    s=out.read_text() if out.exists() else ""
    return dict(doc=b,rc=r.returncode,sec=round(dt,2),lines=s.count("\n"),longtable=s.count("\\begin{longtable}"),footnote=s.count("\\footnote"),
        img=s.count("\\includegraphics"),ul=s.count("\\ul{"),emph=s.count("\\emph{"),bf=s.count("\\textbf{"),quote=s.count("\\begin{quote}"),
        labels=s.count("\\label{"),href=s.count("\\href{"),err=r.stderr.strip()[:80])
if __name__=="__main__":
    tag=sys.argv[1]; extra=sys.argv[2:]
    for n in names: print(run(n,extra,tag))
