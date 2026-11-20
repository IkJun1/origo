"""이 프로세스가 쓰는 GPU 메모리(MiB)를 nvidia-smi 프로세스 표에서 읽는다(그래픽 G·연산 C 모두). 두 엔진 스크립트가 같이 쓴다."""
import os, re, subprocess


def used_mib(pid=None):
    pid = pid or os.getpid()
    out = subprocess.run(['nvidia-smi'], capture_output=True, text=True).stdout
    per = 0
    for l in out.splitlines():
        mm = re.match(r'\|\s+\d+\s+\S+\s+\S+\s+(\d+)\s+[CG+]+\s+.*?(\d+)MiB\s*\|', l)
        if mm and int(mm.group(1)) == pid: per += int(mm.group(2))
    tot = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout
    return per, int(tot.strip().splitlines()[0])
