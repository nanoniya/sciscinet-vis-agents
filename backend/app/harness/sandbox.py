"""Bounded pipe protocol. The child never writes into the artifact directory."""
import asyncio
import json
import sys
from pathlib import Path

import psutil


MAX_BYTES = 6 * 1024 * 1024
WORKER = Path(__file__).with_name("_worker.py").resolve()


class IsolationError(RuntimeError):
    """A setup failure must never fall back to host execution."""


class AnalysisError(ValueError):
    """Diagnostics suitable for the data agent."""


async def _read(stream, limit):
    buf = bytearray()
    while chunk := await stream.read(65536):
        buf.extend(chunk)
        if len(buf) > limit:
            raise AnalysisError(f"Output exceeds {limit} bytes. Aggregate or filter more.")
    return bytes(buf)


async def _watch(process):
    try:
        child = psutil.Process(process.pid)
        while process.returncode is None:
            if child.memory_info().rss > 1536 * 1024 * 1024:
                raise AnalysisError("Analysis exceeded 1.5 GiB of resident memory")
            await asyncio.sleep(0.1)
    except psutil.NoSuchProcess:
        return


async def _execute(path, source, previous, timeout):
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-B", str(WORKER), str(path.resolve()),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, cwd="/", start_new_session=True,
        env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
             "VECLIB_MAXIMUM_THREADS": "1", "NUMEXPR_NUM_THREADS": "1", "LC_ALL": "C"},
    )
    diagnostics = asyncio.create_task(_read(process.stderr, 65536))
    tasks = [diagnostics]
    try:
        try:
            async with asyncio.timeout(60):
                if await process.stdout.readline() != b"isolated\n":
                    message = (await diagnostics).decode(errors="replace").strip().splitlines()
                    reason = message[-1] if message else "No handshake"
                    raise IsolationError("Worker setup failed. " + reason)
        except (TimeoutError, ValueError) as exc:
            raise IsolationError("Worker setup did not complete") from exc
        async with asyncio.timeout(timeout):
            process.stdin.write(json.dumps({"python": source, "previous": previous}).encode())
            process.stdin.close()
            tasks.extend([asyncio.create_task(_read(process.stdout, MAX_BYTES)),
                          asyncio.create_task(_watch(process)), asyncio.create_task(process.wait())])
            errors, raw, _, status = await asyncio.gather(*tasks)
        if status:
            raise AnalysisError(errors.decode(errors="replace")[-3500:] or f"Worker exited {status}")
        try:
            result = json.loads(raw)
            # Reject non-finite numbers (including overflow), invalid Unicode and deep nesting.
            json.dumps(result, allow_nan=False, ensure_ascii=False).encode()
        except (ValueError, RecursionError) as exc:
            raise AnalysisError("Emit finite, valid JSON as data") from exc
        if not isinstance(result, (dict, list)) or not result:
            raise AnalysisError("Assign a nonempty JSON object or array to data")
        return result
    except TimeoutError as exc:
        raise AnalysisError("Python worker timed out") from exc
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        # Release both pipe readers before draining. Either one can hit its
        # limit while the other still owns a pending StreamReader.read().
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(process.stdout.read(), process.stderr.read())
        await process.wait()


def execute(path: Path, source: str, previous=None, timeout=40):
    return asyncio.run(_execute(path, source, previous, timeout))
