"""Measure the same player observation over real persistent pipes."""
import statistics
import subprocess
import sys
import time
from pathlib import Path
from engine import Engine
from referee import exchange


def run(cmd):
    e=Engine(dict(names=list("abc"),stride=4,rules=dict(seed=53,killers=1,safers=2)),0)
    msg=dict(type="turn",view=e.current["1"],mode="auto",seed=1,id=1)
    p=subprocess.Popen(cmd,stdin=-1,stdout=-1)
    try:
        exchange(p,msg)
        msg["view"]=e.advance({})["1"]
        times=[]
        for i in range(1050):
            msg["id"]=i+2
            start=time.perf_counter_ns()
            exchange(p,msg)
            times.append((time.perf_counter_ns()-start)/1000000)
        times=times[50:]
        print(cmd[-1], "median %.3f ms, p95 %.3f ms"%(statistics.median(times),sorted(times)[949]))
    finally:
        p.stdin.close()
        p.wait(3)
        p.stdout.close()


if __name__=="__main__":
    run([sys.executable,Path(__file__).with_name("bot.py")])
    if len(sys.argv)>1:
        run([Path(sys.argv[1]).resolve()])
