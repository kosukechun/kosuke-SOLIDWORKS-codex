"""Portable Windows launcher and safe interactive Codex MCP configuration."""
from __future__ import annotations
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from . import __version__
from .config import BridgeError

PROTOCOL=4
def root()->Path:
    return Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]

def worker_probe(worker:Path,workspace:Path,*,cad:bool=False)->dict:
    """Check actual worker launch, protocol, and optionally real CAD connection."""
    if not worker.is_file():raise BridgeError(f"Worker not found: {worker.name}")
    methods=["ping","status"] if cad else ["ping"]
    raw="".join(json.dumps({"id":i,"method":m,"args":{}})+"\n" for i,m in enumerate(methods,1))
    data=subprocess.run([str(worker)],input=raw,encoding="utf-8",capture_output=True,timeout=60,
                        env={**os.environ,"SWBRIDGE_WORKSPACE":str(workspace),"SWBRIDGE_ALLOW_WRITE":"0"},check=False)
    if data.returncode:raise BridgeError(f"C# worker exit={data.returncode}")
    try:responses=[json.loads(line) for line in data.stdout.splitlines() if line.strip()]
    except ValueError as exc:raise BridgeError("Worker stdout was not clean JSON") from exc
    if len(responses)!=len(methods) or responses[0].get("id")!=1 or not responses[0].get("ok") or responses[0]["result"].get("protocol")!=PROTOCOL:
        raise BridgeError("Worker protocol mismatch: update the entire portable package")
    if cad:
        if responses[1].get("id")!=2 or not responses[1].get("ok"):raise BridgeError("SOLIDWORKS connection failed: "+str(responses[1].get("error","unknown")))
        result=responses[1]["result"]
        if result.get("protocol")!=PROTOCOL or result.get("connected") is not True:raise BridgeError("CAD status verification failed")
        return result
    return responses[0]["result"]

def configure(config:Path,command:Path,args:list[str],workspace:Path,worker:Path,*,allow_write:bool=False,part_template:Path|None=None,assembly_template:Path|None=None,ffmpeg:Path|None=None)->Path|None:
    """Update only mcp_servers.solidworks; preserve every other TOML setting and keep byte-exact backup."""
    if not command.is_file() or not worker.is_file():raise BridgeError("Launcher/worker missing")
    if not workspace.is_dir():raise BridgeError("Workspace missing")
    if config.is_symlink():raise BridgeError("Config is a symbolic link; edit manually")
    old=config.read_bytes() if config.exists() else b""
    existing=tomllib.loads(old.decode("utf-8-sig"))
    env={"SWBRIDGE_WORKSPACE":str(workspace),"SWBRIDGE_BACKEND":"solidworks","SWBRIDGE_CAD_ENGINE":"csharp",
         "SWBRIDGE_CSHARP_TRANSPORT":"stdio","SWBRIDGE_CSHARP_WORKER":str(worker),"SWBRIDGE_ALLOW_WRITE":"1" if allow_write else "0",
         "SWBRIDGE_WORKER_TIMEOUT_SEC":"1200","PYTHONUTF8":"1"}
    for key,p,ext in (("SWBRIDGE_PART_TEMPLATE",part_template,".prtdot"),("SWBRIDGE_ASSEMBLY_TEMPLATE",assembly_template,".asmdot"),("SWBRIDGE_FFMPEG_EXE",ffmpeg,".exe")):
        if p is not None:
            if not p.is_file() or p.suffix.lower()!=ext:raise BridgeError("Invalid optional file: "+key)
            env[key]=str(p)
    # Preserve unrelated text. Support our plain [mcp_servers.solidworks(.env)] sections;
    # uncommon inline/dotted/quoted representations are rejected by semantic validation.
    retained=[];skip=False
    header=re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
    for line in old.decode("utf-8-sig").splitlines(keepends=True):
        match=header.fullmatch(line.rstrip("\r\n"))
        if match:
            name=match.group(1).strip()
            skip=name=="mcp_servers.solidworks" or name.startswith("mcp_servers.solidworks.")
        elif line.lstrip().startswith("[["):
            skip=False
        if not skip:retained.append(line)
    q=lambda value:json.dumps(value,ensure_ascii=False)
    block=["[mcp_servers.solidworks]",f"command = {q(str(command))}",f"args = {q(args)}",
           f"cwd = {q(str(root()))}","enabled = true","startup_timeout_sec = 60","tool_timeout_sec = 1230",
           "", "[mcp_servers.solidworks.env]",*[f"{key} = {q(value)}" for key,value in env.items()]]
    output="".join(retained).rstrip()+"\n\n"+"\n".join(block)+"\n"
    checked=tomllib.loads(output)
    # Assert semantic preservation of everything except our exact server.
    for data in (existing,checked):
        if isinstance(data.get("mcp_servers"),dict):
            data["mcp_servers"].pop("solidworks",None)
            if not data["mcp_servers"]:data.pop("mcp_servers")
    if existing!=checked:raise BridgeError("Config changes would affect other settings; stop")
    config.parent.mkdir(parents=True,exist_ok=True)
    backup=None
    if config.exists():
        stamp=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup=config.with_name(config.name+".swbridge-backup-"+stamp)
        with backup.open("xb") as f:f.write(old)
    # Re-check file state just before atomic replacement. No config edited while Codex is running.
    if (config.read_bytes() if config.exists() else b"")!=old:raise BridgeError("Config changed during setup; restart after closing Codex")
    fd,tmp=tempfile.mkstemp(prefix=".swbridge-",suffix=".toml",dir=config.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:f.write(output)
        if (config.read_bytes() if config.exists() else b"")!=old:raise BridgeError("Config changed during setup")
        os.replace(tmp,config)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return backup

def _pick(prompt:str,suffix:str)->Path|None:
    raw=input(prompt+" (空欄=自動/未設定): ").strip().strip('"')
    if not raw:return None
    p=Path(raw).expanduser().resolve()
    if not p.is_file() or p.suffix.lower()!=suffix:raise BridgeError("ファイルが見つかりません: "+str(p))
    return p

def setup_interactive()->int:
    if sys.platform!="win32":raise BridgeError("Windows x64 required")
    base=root();workspace=base/"work"; (workspace/"demo").mkdir(parents=True,exist_ok=True)
    exe=base/"dist"/"csharp"/"SolidWorksBridge.exe"
    print(f"Kosuke SOLIDWORKS Codex Bridge {__version__}\n作業用フォルダ: {workspace}")
    print("SOLIDWORKSを起動し、Codexを完全に終了してください。会社で承認された練習用コピーだけを使用します。")
    if input("承認済み環境で設定を続けるには YES と入力: ").strip()!="YES":return 1
    print("C# worker / SOLIDWORKS の確認中...")
    status=worker_probe(exe,workspace,cad=True)
    print("接続OK: protocol",status["protocol"],"SOLIDWORKS revision",status.get("revision"))
    part=None;assembly=None;ffmpeg=None
    if not status.get("part_template_configured"):
        print("部品テンプレート未設定。SOLIDWORKSの既定テンプレートを設定し再実行するか、.prtdotを指定してください。")
        part=_pick("部品テンプレートのフルパス",".prtdot")
        if part is None:raise BridgeError("初回箱の作成には部品テンプレートが必要です。")
    if not status.get("assembly_template_configured"):
        assembly=_pick("アセンブリテンプレート .asmdot のフルパス（後から設定可）",".asmdot")
    print("MP4変換には承認済みFFmpegが必要です（AVI保存のみならFFmpeg不要）。")
    ffmpeg=_pick("ffmpeg.exe のフルパス（任意）",".exe")
    if ffmpeg is not None and ffmpeg.name.lower()!="ffmpeg.exe":raise BridgeError("ffmpeg.exe を指定してください")
    write=input("練習用workフォルダの作成・編集を許可しますか？ YES / NO: ").strip()=="YES"
    command=Path(sys.executable).resolve()
    args=["mcp"] if getattr(sys,"frozen",False) else ["-m","swbridge.portable","mcp"]
    config=Path(os.getenv("CODEX_HOME",str(Path.home()/".codex"))).expanduser().resolve()/"config.toml"
    backup=configure(config,command,args,workspace,exe,allow_write=write,part_template=part,assembly_template=assembly,ffmpeg=ffmpeg)
    print(f"設定完了: {config}\nバックアップ: {backup or 'なし'}\n書込許可: {write}")
    print('Codexを起動し、このフォルダを開いて「solidworks MCP の status を実行して」と入力してください。')
    print('protocol=4、connected=true、allow_write=true を確認し「長方形の箱を作成して」と依頼します。')
    return 0

def main(argv=None)->int:
    argv=list(sys.argv[1:] if argv is None else argv)
    try:
        mode=argv.pop(0) if argv else "setup"
        if mode=="mcp":
            from .server import main as server
            server();return 0
        if mode=="cli":
            from .cli import main as cli
            return cli(argv)
        if mode=="setup":return setup_interactive()
        if mode=="verify":
            base=root();workspace=base/"work";workspace.mkdir(exist_ok=True)
            result=worker_probe(base/"dist"/"csharp"/"SolidWorksBridge.exe",workspace,cad="--cad" in argv)
            print(json.dumps({"version":__version__,**result},ensure_ascii=False))
            return 0
        raise BridgeError("Usage: swbridge.exe setup | verify [--cad] | mcp | cli")
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}",file=sys.stderr);return 1

if __name__=="__main__":raise SystemExit(main())
