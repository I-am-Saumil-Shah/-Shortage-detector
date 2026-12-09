import http.server, threading, json, os, subprocess, sys, tempfile, time
root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class H(http.server.BaseHTTPRequestHandler):
    def log_message(*a): pass
    def do_GET(s):
        if "/v8/finance/chart/" in s.path:
            if "BADSYM" in s.path: s.send_response(404); s.end_headers(); return
            ts=[1700000000+86400*i for i in range(250)]; cl=[100+i*0.2 for i in range(250)]
            b=json.dumps({"chart":{"result":[{"timestamp":ts,"indicators":{"quote":[{"close":cl}]}}]}})
        elif "api/v2/doc" in s.path:
            b=json.dumps({"timeline":[{"data":[{"value":1.0}]*90+[{"value":2.0}]*30}]})
        else:
            b=json.dumps({"data":[{"primaryValue":150}]}) if "period=" in s.path else "{}"
        s.send_response(200); s.end_headers(); s.wfile.write(b.encode())
srv=http.server.HTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
u=f"http://127.0.0.1:{srv.server_port}"
out=tempfile.mktemp(suffix=".json")
env={**os.environ,"YAHOO_BASE":u,"GDELT_BASE":u,"COMTRADE_BASE":u,"GDELT_SLEEP":"0","OUT":out,"COMTRADE_KEY":"x"}
r=subprocess.run([sys.executable,root+"/scripts/update.py"],env=env,capture_output=True,text=True);print(r.stdout,r.stderr)
d=json.load(open(out)); m=d["meta"]
assert r.returncode==0 and m["pricesOk"]==m["pricesTotal"]==42 and m["newsOk"]==15 and m["tradeOk"]==len(json.load(open(root+"/scripts/config.json"))["hs"]),m
assert d["signals"]["mag"]["news"]==100.0 and d["signals"]["mag"]["imp"]==0.0
p=list(d["prices"].values())[0]; assert p["px"]==149.8 and p["y1"]>0
# soft-fail keeps previous; total failure exits 1
env2={**env,"YAHOO_BASE":"http://127.0.0.1:1","GDELT_BASE":"http://127.0.0.1:1","COMTRADE_BASE":"http://127.0.0.1:1"}
r=subprocess.run([sys.executable,root+"/scripts/update.py"],env=env2,capture_output=True,text=True)
assert r.returncode==1,r.stdout; d2=json.load(open(out)); assert d2["prices"]==d["prices"]
print("OK")
