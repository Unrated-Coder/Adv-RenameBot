"""Diagnostics: if the asyncio loop stalls > LOOP_LAG_WARN seconds, log the stack that is blocking it."""
import asyncio, logging, os, sys, threading, time, traceback

log = logging.getLogger("looplag")
WARN = float(os.environ.get("LOOP_LAG_WARN", "1.5"))


def start(loop):
    beat = [time.monotonic()]

    async def ticker():
        while True:
            beat[0] = time.monotonic()
            await asyncio.sleep(0.25)

    loop.create_task(ticker())
    main_id = threading.main_thread().ident

    def watcher():
        reported = 0.0
        while True:
            time.sleep(0.5)
            lag = time.monotonic() - beat[0]
            if lag > WARN and time.monotonic() - reported > 5:
                reported = time.monotonic()
                frame = sys._current_frames().get(main_id)
                stack = "".join(traceback.format_stack(frame)[-6:]) if frame else "?"
                log.warning("event loop blocked for %.1fs - blocking code:\n%s", lag, stack)

    threading.Thread(target=watcher, daemon=True, name="looplag").start()
