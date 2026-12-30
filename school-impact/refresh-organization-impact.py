import json, math, os, re, urllib.request
from pathlib import Path
def num(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0:
        raise ValueError("Invalid aggregate number")
    return v
def text(v,limit):
    if not isinstance(v,str) or len(v)>limit or '@' in v or '<' in v or '>' in v:
        raise ValueError("Invalid public display field")
    return v
def exact(v,keys):
    if not isinstance(v,dict) or set(v)!=set(keys): raise ValueError("Unexpected aggregate fields")
def period(p,calendar=False,version=1):
    exact(p, ["totalLbs","categories"] + (["year"] if calendar else []) + (["materialsByCategory"] if version==3 else []))
    if version==3:
        exact(p["materialsByCategory"], ["school","business","event","community"])
        for category,materials in p["materialsByCategory"].items():
            if not isinstance(materials,dict) or not set(materials)<=set(["GLASS","ALUMINUM","PET","HDPE","PP","PLASTIC","STYROFOAM","SPOONS & STRAWS","UNSPECIFIED"]): raise ValueError("Unexpected material breakdown")
            if abs(sum(num(x) for x in materials.values())-num(p["categories"][category]))>0.001: raise ValueError("Material weights do not reconcile")
    exact(p["categories"], ["school","business","event","community"])
    if abs(sum(num(v) for v in p["categories"].values())-num(p["totalLbs"]))>0.001:
        raise ValueError("Category totals do not reconcile")
    if calendar and (not isinstance(p["year"],int) or not 2026<=p["year"]<=2100): raise ValueError("Invalid year")
def validate(d):
    exact(d,["success","version","generatedAt","calendarYear","allTime","events","unlistedEventLbs"])
    if d["success"] is not True or d["version"] not in (1,2,3): raise ValueError("Export unavailable")
    text(d["generatedAt"],40)
    period(d["allTime"],version=d["version"]); period(d["calendarYear"],True,d["version"])
    if d["version"]==3:
        for c,materials in d["calendarYear"]["materialsByCategory"].items():
            for m,n in materials.items():
                if n>d["allTime"]["materialsByCategory"][c].get(m,0)+0.001: raise ValueError("Calendar material exceeds lifetime")
    if any(d["calendarYear"]["categories"][k]>d["allTime"]["categories"][k]+0.001 for k in d["allTime"]["categories"]): raise ValueError("Calendar exceeds lifetime")
    if not isinstance(d["events"],list) or len(d["events"])>500: raise ValueError("Invalid event list")
    eventtotal=0
    for e in d["events"]:
        exact(e,["name","venue","publicAddress","latitude","longitude","dateLabel","eventYear","participation","allTimeLbs","calendarYearLbs","materials"] + (["approximateLbs"] if d["version"]>=2 else []))
        if d["version"]>=2 and e["approximateLbs"] is not None:
            if num(e["approximateLbs"])<=0 or e["allTimeLbs"] is not None: raise ValueError("Approximate weight cannot count as measured")
        for f in ["name","venue","publicAddress","dateLabel"]: text(e[f],180)
        if not e["name"] or not isinstance(e["eventYear"],int) or not 2018<=e["eventYear"]<=d["calendarYear"]["year"]: raise ValueError("Invalid event")
        if e["participation"] not in ["completed","demo_confirmed","canonical_current"]: raise ValueError("Unconfirmed event")
        if (e["latitude"] is None)!=(e["longitude"] is None): raise ValueError("Incomplete coordinates")
        if e["latitude"] is not None:
            if not all(isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x) for x in [e["latitude"],e["longitude"]]) or abs(e["latitude"])>90 or abs(e["longitude"])>180: raise ValueError("Invalid coordinates")
        if e["allTimeLbs"] is None:
            if e["calendarYearLbs"] is not None or e["materials"] is not None: raise ValueError("Missing weight has details")
        else:
            eventtotal+=num(e["allTimeLbs"]); num(e["calendarYearLbs"])
            if e["calendarYearLbs"]>e["allTimeLbs"]+0.001: raise ValueError("Event period total invalid")
            exact(e["materials"],["allTime","calendarYear"])
            for mkey,wkey in [("allTime","allTimeLbs"),("calendarYear","calendarYearLbs")]:
                m=e["materials"][mkey]
                if not isinstance(m,dict) or not set(m)<=set(["GLASS","ALUMINUM","PET","HDPE","PP","PLASTIC","STYROFOAM","SPOONS & STRAWS","UNSPECIFIED"]): raise ValueError("Unexpected material")
                if abs(sum(num(v) for v in m.values())-e[wkey])>0.001: raise ValueError("Event materials do not reconcile")
    if abs(eventtotal+num(d["unlistedEventLbs"])-d["allTime"]["categories"]["event"])>0.001: raise ValueError("Event rollup does not reconcile")
    return d
def main():
    try:
        r=urllib.request.Request(os.environ["ORG_EXPORT_URL"],headers={"User-Agent":"1PlasticLifeImpact/3.0"})
        with urllib.request.urlopen(r,timeout=60) as response: data=validate(json.load(response))
        path=Path("school-impact/organization-impact.json")
        old=json.loads(path.read_text()) if path.exists() else {}
        if {k:v for k,v in old.items() if k!="generatedAt"}=={k:v for k,v in data.items() if k!="generatedAt"}: return
        tmp=path.with_suffix(".tmp"); tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n"); tmp.replace(path)
    except Exception as exc:
        # Keep last valid snapshot and allow the existing school and business refresh to continue.
        print("Verified organization impact feed unavailable; retaining last valid snapshot.")
if __name__=="__main__": main()
