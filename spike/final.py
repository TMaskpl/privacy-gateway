import re
from spike import *
from hard import H
STOP={"Hermes","Proxmox","Grafana","Loki","Prometheus","Pani","Pan","Dec","Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov"}
def norm(text, sp):
    out=[]
    for c,a,b in sorted(sp,key=lambda x:x[1]):
        while a<b and text[a].isspace(): a+=1
        while b>a and text[b-1].isspace(): b-=1
        if a>=b: continue
        if out and out[-1][0]==c and text[out[-1][2]:a].strip(" ,")=="" and a-out[-1][2]<=2: out[-1][2]=b
        else: out.append([c,a,b])
    return [tuple(x) for x in out]
def stop(text, sp): return [s for s in sp if text[s[1]:s[2]] not in STOP]
class W:
    def __init__(s,ms,mode,flt=False): s.ms,s.mode,s.flt=ms,mode,flt; s.name=mode+("+stop" if flt else "")
    def spans(s,t):
        r=[x for m in s.ms for x in m.spans(t)]
        r=norm(t,r)
        return stop(t,r) if s.flt else r
mp={"IMIE":"PERSON","NAZWISKO":"PERSON","OSOBA":"PERSON","ADRES":"ADDRESS","KOD_POCZTOWY":"ADDRESS","MIEJSCOWOSC":"ADDRESS"}
pi=Model("piitier","models/piitier/model_int8.onnx","models/piitier/tokenizer.json","models/piitier/config.json",mp)
he=Model("herbert","models/pczarnik-herbert-ner-polish-pii/onnx/model_quantized.onnx","models/pczarnik-herbert-ner-polish-pii/tokenizer.json","models/pczarnik-herbert-ner-polish-pii/config.json",{"PER":"PERSON","LOC":"ADDRESS"})
corp=build()+H
for m in [W([pi],"piitier"),W([he],"herbert"),W([he],"herbert",True),W([pi,he],"unia",True)]:
    r,fp,dt,miss=evaluate(m,corp)
    print(f"{m.name:14} PERSON rec={r['PERSON'][0]:.3f} prec={r['PERSON'][1]:.3f} | ADDRESS rec={r['ADDRESS'][0]:.3f} prec={r['ADDRESS'][1]:.3f} | FP na negatywach={fp}/{sum(1 for _,g in corp if not g)} | niepełne trafienia={sum(1 for x in miss if x[0]=='MISS')}")
