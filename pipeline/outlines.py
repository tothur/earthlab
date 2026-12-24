"""Ice sheet outlines of Batchelor et al. 2019 from OSF (7jen3): the drawn reconstructions, not the evidence behind them.  python -I pipeline/outlines.py DIR"""
import json, os, sys, time, urllib.request as u
R = "https://api.osf.io/v2/nodes/7jen3/files/osfstorage/"; out = sys.argv[1]
def get(a):
    for k in range(6):
        try: return u.urlopen(a, timeout=60).read()
        except Exception as e: err = e; time.sleep(6 * (k + 1))
    raise err
def ls(a):
    o = []
    while a: d = json.loads(get(a)); o += d["data"]; a = d["links"].get("next"); time.sleep(.5)
    return o
sub = lambda i: i["relationships"]["files"]["links"]["related"]["href"]
WANT = {"MIS 6", "MIS 5d", "MIS 5c", "MIS 5b", "MIS 5a", "MIS 4", "45 ka", "40 ka", "35 ka", "30 ka"}; got = 0
for i in ls(R):
    if i["attributes"]["name"] not in WANT: continue
    for j in ls(sub(i)):
        if j["attributes"]["name"].lower() == "data" or j["attributes"]["kind"] != "folder": continue
        for f in ls(sub(j)):
            n, s = f["attributes"]["name"], f["attributes"]["size"]; q = os.path.join(out, n)
            if not n.lower().endswith((".shp", ".prj")) or not ("best" in n.lower() or n.startswith("MIS6")): continue
            assert "/" not in n
            if not (os.path.exists(q) and os.path.getsize(q) == s):
                b = get(f["links"]["download"]); assert len(b) == s, n; open(q, "wb").write(b); time.sleep(.5)
            got += 1; print("have", q, s, flush=True)
print(got, "files")
