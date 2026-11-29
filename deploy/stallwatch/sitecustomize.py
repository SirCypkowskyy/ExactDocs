"""Temporary diagnostic (#647/#672, not for merge): log GC pauses and GIL starvation per process."""
import os
if os.environ.get("STALLWATCH_DIR"):
    import faulthandler, gc, sys, threading, time
    os.makedirs(os.environ["STALLWATCH_DIR"], exist_ok=True)
    _name = os.path.basename(sys.argv[0]) if sys.argv and sys.argv[0] else "python"
    _log = open(os.path.join(os.environ["STALLWATCH_DIR"], f"{_name}-{os.getpid()}.log"), "a", buffering=1)
    def _now():
        return time.strftime("%H:%M:%S", time.gmtime()) + f".{int(time.time() * 1000) % 1000:03d}"
    _start = [0.0]
    def _gc(phase, info):
        if phase == "start":
            _start[0] = time.perf_counter()
            return
        took = time.perf_counter() - _start[0]
        if took > 0.1:
            import traceback
            where = "between" if any(f.name == "between_tests" for f in traceback.extract_stack()) else "auto"
            _log.write(f"{_now()} gc gen{info['generation']} {where} {took:.3f}s collected={info['collected']} tracked={len(gc.get_objects()) if took > 0.5 else '-'}\n")
    gc.callbacks.append(_gc)
    def _watch():
        while True:
            faulthandler.dump_traceback_later(3.0, file=_log)  # from C, when this thread cannot run for 3 s
            t = time.perf_counter()
            time.sleep(0.02)
            late = time.perf_counter() - t - 0.02
            faulthandler.cancel_dump_traceback_later()
            if late > 0.2:
                _log.write(f"{_now()} starved {late:.3f}s\n")
    threading.Thread(target=_watch, daemon=True, name="stallwatch").start()
