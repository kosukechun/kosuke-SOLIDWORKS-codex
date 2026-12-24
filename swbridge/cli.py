"""Local non-AI CLI; same validated operations as MCP. No external API calls."""
import argparse
import json
import sys
from pathlib import Path
from .config import Settings, BridgeError
from .service import Service,TOOLS
from .analysis import run_comsol

def json_dict(raw):
    value=json.loads(raw)
    if not isinstance(value,dict):
        raise BridgeError("Arguments must be a JSON object")
    return value

def invoke(service,name,args):
    if name not in TOOLS:
        raise BridgeError(f"Unknown operation: {name}")
    return getattr(service,name)(**args)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    call=sub.add_parser("call",help="Run one CAD operation")
    call.add_argument("operation",choices=TOOLS)
    arg=call.add_mutually_exclusive_group()
    arg.add_argument("--json",default="{}")
    arg.add_argument("--file",type=Path,help="Read argument JSON file")
    flow=sub.add_parser("workflow",help="Run ordered local operations; stops at first failure, no automatic transaction")
    flow.add_argument("file",type=Path)
    batch=sub.add_parser("comsol-run",help="Run a prepared local MPH model using configured COMSOL executable")
    batch.add_argument("input_mph")
    batch.add_argument("output_mph")
    batch.add_argument("--study")
    batch.add_argument("--timeout",type=int,default=3600)
    ns=parser.parse_args(argv)
    service=None
    try:
        settings=Settings.from_env()
        if ns.command=="comsol-run":
            output=run_comsol(settings,ns.input_mph,ns.output_mph,ns.study,ns.timeout)
        else:
            service=Service(settings)
            if ns.command=="call":
                output=invoke(service,ns.operation,json_dict(ns.file.read_text(encoding="utf-8-sig") if ns.file else ns.json))
            else:
                steps=json.loads(ns.file.read_text(encoding="utf-8-sig"))
                if not isinstance(steps,list) or not 1<=len(steps)<=200:
                    raise BridgeError("Workflow must contain 1..200 operation objects")
                for i,step in enumerate(steps,1):
                    if not isinstance(step,dict) or set(step)!={"operation","arguments"} or step["operation"] not in TOOLS or not isinstance(step["arguments"],dict):
                        raise BridgeError(f"Invalid workflow step {i}")
                output=[]
                for i,step in enumerate(steps,1):
                    try:
                        result=invoke(service,step["operation"],step["arguments"])
                    except Exception:
                        print(json.dumps({"completed_steps":output,"failed_step":i},ensure_ascii=False,default=str),file=sys.stderr)
                        raise
                    output.append({"step":i,"operation":step["operation"],"result":result})
        print(json.dumps(output,ensure_ascii=False,indent=2,allow_nan=False,default=str))
        return 0
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}",file=sys.stderr)
        return 1
    finally:
        if service is not None:
            service.close()

if __name__=="__main__":
    sys.exit(main())
