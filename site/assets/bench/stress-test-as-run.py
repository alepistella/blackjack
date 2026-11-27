# Blackjack Stress Test v0.1.0
# Loads the CPU cores and the NPU of the Arduino VENTUNO Q in timed phases.
# Start and stop it with the Run and Stop buttons of App Lab. The console
# prints one status line every few seconds, so a power or thermal recording
# can be aligned with the phases.

import hashlib
import os
import threading
import time

from arduino.app_bricks.llm import LargeLanguageModel
from arduino.app_utils import App

# ---- settings --------------------------------------------------------
# Each phase: (name, seconds, CPU load on, NPU load on).
# With LOOP_LAST_PHASE the last phase goes on until the app is stopped.
PHASES = [
    ("IDLE", 30, False, False),
    ("CPU", 120, True, False),
    ("NPU", 120, False, True),
    ("CPU+NPU", 300, True, True),
]
LOOP_LAST_PHASE = True
CPU_THREADS = os.cpu_count() or 8
STATUS_EVERY_S = 5
MAX_TOKENS = 1024
PROMPT = "Write a very long and detailed technical essay about the history of robotics, from the first industrial arms to autonomous rovers. Do not stop early."
# ----------------------------------------------------------------------

cpu_on = threading.Event()
npu_on = threading.Event()
state = {"chunks": 0, "started": False, "t0": 0.0, "phase": -1, "phase_end": 0.0, "last_status": 0.0, "last_chunks": 0, "last_cpu": None}

llm = LargeLanguageModel(system_prompt="You are a tireless technical writer.", max_tokens=MAX_TOKENS)


def log(msg):
    print("[STRESS] " + msg, flush=True)


def cpu_worker():
    # sha256 on a large buffer releases the GIL, so each thread fills one core
    buf = os.urandom(4 * 1024 * 1024)
    while True:
        if cpu_on.is_set():
            hashlib.sha256(buf).digest()
        else:
            cpu_on.wait(0.2)


def npu_worker():
    # the LLM brick runs the model on the NPU: keep it generating
    while True:
        npu_on.wait()
        try:
            llm.clear_memory()
            for _ in llm.chat_stream(PROMPT):
                state["chunks"] += 1
                if not npu_on.is_set():
                    llm.stop_stream()
                    break
        except Exception as e:
            log("LLM error: %s" % e)
            time.sleep(2)


def cpu_times():
    try:
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        return sum(v), v[3] + v[4]
    except Exception:
        return None


def max_temp():
    best = None
    base = "/sys/class/thermal"
    try:
        for z in os.listdir(base):
            if z.startswith("thermal_zone"):
                try:
                    with open(base + "/" + z + "/temp") as f:
                        t = int(f.read().strip()) / 1000.0
                    if best is None or t > best:
                        best = t
                except Exception:
                    pass
    except Exception:
        pass
    return best


def enter_phase(i, now):
    name, secs, c, n = PHASES[i]
    state["phase"] = i
    state["phase_end"] = now + secs
    if c:
        cpu_on.set()
    else:
        cpu_on.clear()
    if n:
        npu_on.set()
    else:
        npu_on.clear()
    log("=== PHASE %s for %d s (cpu=%s npu=%s) at t=%d s ===" % (name, secs, c, n, now - state["t0"]))


def status(now):
    dt = now - state["last_status"]
    rate = (state["chunks"] - state["last_chunks"]) / dt if dt > 0 else 0.0
    cur = cpu_times()
    cpu = "n/a"
    if cur and state["last_cpu"] and cur[0] > state["last_cpu"][0]:
        cpu = "%.0f%%" % (100.0 * (1 - (cur[1] - state["last_cpu"][1]) / (cur[0] - state["last_cpu"][0])))
    t = max_temp()
    temp = "%.1f C" % t if t is not None else "n/a"
    log("t=%4d s  phase=%-8s cpu=%s  temp_max=%s  llm=%.1f chunks/s" % (now - state["t0"], PHASES[state["phase"]][0], cpu, temp, rate))
    state["last_status"] = now
    state["last_chunks"] = state["chunks"]
    state["last_cpu"] = cur


def loop():
    now = time.time()
    if not state["started"]:
        state["started"] = True
        state["t0"] = now
        state["last_status"] = now
        state["last_cpu"] = cpu_times()
        for _ in range(CPU_THREADS):
            threading.Thread(target=cpu_worker, daemon=True).start()
        threading.Thread(target=npu_worker, daemon=True).start()
        log("Blackjack Stress Test v0.1.0, %d CPU threads" % CPU_THREADS)
        enter_phase(0, now)
    if now >= state["phase_end"]:
        nxt = state["phase"] + 1
        if nxt < len(PHASES):
            enter_phase(nxt, now)
        elif LOOP_LAST_PHASE:
            state["phase_end"] = now + PHASES[-1][1]
        else:
            cpu_on.clear()
            npu_on.clear()
            state["phase_end"] = now + 3600
            log("=== ALL PHASES DONE, idle ===")
    if now - state["last_status"] >= STATUS_EVERY_S:
        status(now)
    time.sleep(0.5)


App.run(loop)
