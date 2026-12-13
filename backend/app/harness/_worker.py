"""One-shot isolated interpreter. No generated input is read before lockdown."""
import ctypes
import errno
import json
import linecache
import math
import os
import resource
import socket
import sys
import traceback


def lockdown():
    if sys.platform == "darwin":
        sandbox = ctypes.CDLL("/usr/lib/libsandbox.dylib")
        init = sandbox.sandbox_init
        init.argtypes = [ctypes.c_char_p, ctypes.c_uint64, ctypes.POINTER(ctypes.c_char_p)]
        error = ctypes.c_char_p()
        if init(b"(version 1)(deny default)", 0, ctypes.byref(error)) != 0:
            raise RuntimeError(f"macOS sandbox unavailable: {error.value!r}")
    elif sys.platform == "linux":
        import pyseccomp as seccomp

        policy = seccomp.SyscallFilter(defaction=seccomp.ERRNO(errno.EPERM))
        policy.set_attr(seccomp.Attr.CTL_TSYNC, 1)
        # Existing pipes, read-only DB, memory, clocks and in-process synchronization.
        # No path lookup, sockets, exec, fork/clone, signals to peers or IPC.
        for call in """
            read write readv writev close pread64 lseek fstat
            mmap munmap mremap mprotect madvise brk
            clock_gettime clock_getres clock_nanosleep gettimeofday getrusage
            getpid gettid getrandom futex sched_yield sched_getaffinity
            rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack
            exit exit_group
        """.split():
            policy.add_rule(seccomp.ALLOW, call)
        policy.load()
    else:
        raise RuntimeError("No supported kernel sandbox")

    # Fail closed even if a platform silently ignores the requested policy.
    # macOS restricts network operations, but may permit allocating a socket.
    def outbound():
        with socket.socket() as sock:
            sock.connect(("127.0.0.1", 1))
    for probe in (lambda: os.open(__file__, os.O_RDONLY), outbound):
        try:
            probe()
        except PermissionError:
            continue
        raise RuntimeError("Sandbox self-check failed")


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (35, 35))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (4 << 30, 4 << 30))

    # Preload before denying all new file opens, including lazy imports.
    import collections, datetime, functools, itertools, random, re, statistics
    import duckdb
    import networkx as nx
    import numpy as np
    import pandas as pd
    import scipy
    from scipy import sparse, spatial, stats, optimize, cluster
    from networkx.algorithms import community

    con = duckdb.connect(sys.argv[1], read_only=True, config={
        "threads": 1, "memory_limit": "768MB", "enable_external_access": False,
        "autoload_known_extensions": False, "autoinstall_known_extensions": False,
        "temp_directory": "",
    })
    con.execute("SET lock_configuration = true")
    con.execute("SELECT 1 AS n").df().to_dict("records")
    scope = {"con": con, "pd": pd, "np": np, "nx": nx, "scipy": scipy, "math": math,
             "duckdb": duckdb, "json": json, "__name__": "__main__"}
    lockdown()
    print("isolated", flush=True)
    request = json.load(sys.stdin)
    scope["previous"] = request["previous"]
    source = request["python"]
    linecache.cache["<analysis>"] = (len(source), None, source.splitlines(True), "<analysis>")
    sys.stdout = sys.stderr
    try:
        exec(compile(source, "<analysis>", "exec"), scope)
        payload = json.dumps(scope["data"], allow_nan=False, separators=(",", ":"))
    except BaseException:
        traceback.print_exc(limit=10)
        return 1
    sys.__stdout__.write(payload)
    sys.__stdout__.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
