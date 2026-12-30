import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

out = Path("result").resolve()
out.mkdir()
project = Path(os.environ["RUNNER_TEMP"]) / "orders"
shutil.copytree("fixture", project)
os.chdir(project)
stats = {"version": "0.1.19", "files": {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(project.iterdir())}}

def run(*args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, timeout=300)

def measured(name, *args):
    start = time.monotonic()
    run("spannercg", *args)
    stats[name] = round(1000*(time.monotonic()-start))

def commit():
    run("git","add",".")
    run("git","-c","user.name=Synthetic","-c","user.email=fixture@example.invalid","commit","-qm","test")

run("git","init","-q")
run("git","remote","add","origin","https://example.invalid/abb/synthetic.git")
commit()
for attempt in range(12):
    try:
        measured("setup_ms","setup","--backend","omni")
        break
    except subprocess.CalledProcessError:
        if attempt == 11:raise
        time.sleep(5)
measured("index_ms","index","--store-source","--no-local-state")
server = subprocess.Popen(["spannercg","serve","--mcp","--path",str(project)], stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def rpc(method,params,seq=None):
    request=dict(jsonrpc="2.0",method=method,params=params)
    if seq:request["id"]=seq
    print(json.dumps(request),file=server.stdin,flush=True)
    if not seq:return
    for line in server.stdout:
        try:response=json.loads(line)
        except ValueError:continue
        if response.get("id")!=seq:continue
        if "error" in response:raise RuntimeError(response["error"])
        return response["result"]
    raise RuntimeError("MCP closed")

try:
    t=time.monotonic()
    rpc("initialize",dict(protocolVersion="2025-03-26",capabilities={},clientInfo=dict(name="trial",version="1")),1)
    rpc("notifications/initialized",{})
    stats["startup_ms"]=round((time.monotonic()-t)*1000)
    print(rpc("tools/call",dict(name="spannercg_list_repos",arguments={}),9))
    for i,(task,query) in enumerate([("T03","submit discount"),("T08","submit invoice")],2):
        t=time.monotonic()
        res=rpc("tools/call",dict(name="spannercg_explore",arguments=dict(query=query,repo="abb-synthetic")),i)
        body="\n".join(item["text"] for item in res["content"] if item["type"]=="text")
        if res.get("isError") or "submit" not in body or "def " not in body:raise RuntimeError(body[:700])
        stats[task]=dict(ms=round((time.monotonic()-t)*1000),chars=len(body),query=query)
        (out/(task+".txt")).write_text(body)
        print(task,stats[task])
finally:
    server.terminate()
    server.wait(timeout=20)
with open("preview.py","a") as f:f.write("\ndef trial_marker():\n    return 1\n")
commit()
measured("sync_ms","sync","--no-local-state","--store-source")
print(stats)
(out/"stats.json").write_text(json.dumps(stats))

