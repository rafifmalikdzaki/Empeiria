"""Fixed runner text passed to the container. Never import or run draft code on the host."""

PROGRAM = r"""
import json, os, socket, sys, traceback


def read(path):
    with open(path, encoding="ascii") as f:
        return f.read().strip()


def confined():
    try:
        status = dict(line.split(":", 1) for line in read("/proc/self/status").splitlines())
        quota, period = map(int, read("/sys/fs/cgroup/cpu.max").split())
        return (
            os.getuid() == os.getgid() == 65534
            and int(status["NoNewPrivs"]) == 1
            and int(status["CapEff"], 16) == 0
            and int(status["Seccomp"]) == 2
            and os.statvfs("/").f_flag & os.ST_RDONLY
            and all(name == "lo" for _, name in socket.if_nameindex())
            and 0 < quota * 2 <= period
            and 0 < int(read("/sys/fs/cgroup/memory.max")) <= 96 * 1024 * 1024
            and 0 < int(read("/sys/fs/cgroup/pids.max")) <= 16
        )
    except (KeyError, ValueError, OSError):
        return False


if not confined():
    sys.exit(78)
payload = json.load(sys.stdin)
scope = {"__name__": "exercise"}
output = sys.stdout
sys.stdout = sys.stderr


def failure(exc):
    if isinstance(exc, SyntaxError):
        line = exc.lineno
    else:
        lines = [frame.lineno for frame in traceback.extract_tb(exc.__traceback__)
                 if frame.filename == "exercise.py"]
        line = lines[-1] if lines else None
    return {"error": type(exc).__name__, "line": line}


try:
    exec(compile(payload["source"], "exercise.py", "exec"), scope)
    if not callable(scope.get("solve")):
        raise NameError()
except Exception as exc:
    print(json.dumps(failure(exc)), file=output)
    sys.exit(1)

def serialize(value, depth=0):
    if type(value) in (list,dict):
        if depth >= 8:
            return False
        if type(value) is dict:
            if any(type(k) is not str for k in value):
                return False
            value = value.values()
        return all(serialize(x, depth+1) for x in value)
    return type(value) in (str, int, bool, float, type(None))


def returned(value):
    if not serialize(value):
        return {"error":"InvalidJSON", "line":None}
    try:
        text = json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",",":"))
        if len(text.encode()) <= 1024:
            # Freeze the value before the next call can mutate it.
            return {"value": json.loads(text)}
    except (TypeError,ValueError,OverflowError):
        pass
    return {"error":"InvalidJSON", "line":None}


results = []
for item in payload["inputs"]:
    try:
        value = scope["solve"](item)
        if payload.get("scratch"):
            value = returned(value)
        elif type(value) not in (bool, int) or abs(value) > 9999:
            value = {"error": "InvalidReturn", "line": None}
        results.append(value)
    except Exception as exc:
        results.append(failure(exc))
print(json.dumps(results, ensure_ascii=False), file=output)
"""
