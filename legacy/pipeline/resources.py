"""Process-local scheduling for the native renderer and companion video encoders."""
import math
import os
from pathlib import Path
import platform

from .timeline import need
from .format import dimensions, sampling

MIB=1024*1024
CGROUP=Path("/sys/fs/cgroup")


def read_number(path):
    try:
        return int(path.read_text().strip())
    except (ValueError,OSError):
        return None


def cpus():
    sizes=[os.cpu_count() or 1]
    try:
        sizes.append(len(os.sched_getaffinity(0)))
    except (AttributeError,OSError):
        pass
    try:
        limit,period=(CGROUP/"cpu.max").read_text().split()
        sizes.append(int(limit)//int(period))
    except (ValueError,OSError,ZeroDivisionError):
        pass
    return max(1,min(sizes))


def memory():
    limits=[]
    try:
        limits.append(os.sysconf("SC_AVPHYS_PAGES")*os.sysconf("SC_PAGE_SIZE"))
    except (AttributeError,ValueError,OSError):
        pass
    if platform.system()=="Linux":
        try:
            line=next(s for s in Path("/proc/meminfo").read_text().splitlines()
                      if s.startswith("MemAvailable:"))
            limits=[int(line.split()[1])*1024]
        except (OSError,StopIteration,ValueError,IndexError):
            pass
    limit=read_number(CGROUP/"memory.max")
    used=read_number(CGROUP/"memory.current")
    if limit is not None and used is not None:
        limits.append(max(0,limit-used))
    # Leave room for the parent application and other processes. Unknown
    # hosts start at one GiB of scheduling headroom.
    return int(.75*min(limits)/MIB) if limits else 1024


def devices():
    # A device node alone cannot prove a working compute runtime.
    nodes = ["/dev/nvidia0", *map(str,Path("/dev/dri").glob("renderD*"))]
    return dict(backend="cpu",cpu_slots=cpus(),available_render_mb=memory(),
                gpu_device_hint=any(os.path.exists(x) for x in nodes),
                gpu_backend=False)


def worker_mb(project, edge, sid):
    w,h=dimensions(project,edge)
    ss=1 if edge<720 else sampling(project,edge)
    pixels=w*h*ss**2
    short=edge*ss
    shadow=384 if short<=360 else 2048 if short>=1440 else 1536 if short>=1000 else 1024
    stats=project.profile[sid]
    # Native frame/depth buffers, 2 shadow maps, optional exposure accumulator,
    # box + projected face capacity, packet data, x264 lookahead and runtime.
    size=(pixels*(44+12*(stats["temporal_samples"]>1)) + shadow*shadow*8
          + 800*stats["peak_boxes"] + stats["packet_bytes"]*2 + w*h*40)
    return 160+math.ceil(size/MIB)


def schedule(project,rows,edge,workers,cap=None):
    need(type(workers) is int and 1<=workers<=16,"workers must be in 1..16")
    need(cap is None or (type(cap) is int and cap>0),"memory-mb must be positive")
    cpu=cpus()
    available=memory()
    budget=min(available,cap) if cap is not None else available
    requests={row[0]:worker_mb(project,edge,row[0]) for row in rows if not row[-1]}
    peak=max(requests.values(),default=0)
    parallel=min(workers,len(requests),cpu,budget//peak) if peak else 0
    lanes=min(8,cpu//parallel) if parallel else 0
    return dict(backend="cpu",cpu_slots=cpu,requested_workers=workers,workers=parallel,
                threads_per_worker=lanes,memory_budget_mb=budget,per_shot_mb=requests,
                peak_worker_mb=peak,concurrent_estimate_mb=parallel*peak,
                fits=not peak or parallel>0)
