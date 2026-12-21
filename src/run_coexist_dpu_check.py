#!/usr/bin/env python3
"""DAC-off board check for the packaged DPU + OFDM overlay.

The load-only phase proves full-bitstream programming, the physical DPU
fingerprint, AXI marker readback, and DAC-off state. The full phase additionally
checks VART execution and that VART leaves the PL marker intact. Neither phase
starts RF transmission.
"""
import argparse
import fcntl
import hashlib
import json
import os
import selectors
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYNQ = "/usr/local/share/pynq-venv/bin/python"
MARKER_VALUE = 0x434F4558


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_logged(command, env, log_path, timeout):
    """Run one board Python step while preserving and streaming flushed stages."""
    with Path(log_path).open("x") as log:
        process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, bufsize=0)
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + timeout
        returncode = None
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=8)
                    raise TimeoutError(f"Board Python step exceeded {timeout:g}s: {log_path.name}")
                events = selector.select(min(0.5, remaining))
                if events:
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    decoded = chunk.decode("utf-8", errors="replace")
                    log.write(decoded)
                    log.flush()
                    sys.stdout.write(decoded)
                    sys.stdout.flush()
                elif process.poll() is not None:
                    # The pipe will become readable once all remaining bytes/EOF are ready.
                    continue
            returncode = process.wait(timeout=8)
        finally:
            selector.close()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        if returncode:
            raise subprocess.CalledProcessError(returncode, command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=6)
    parser.add_argument("--phase", choices=("load-only", "full"), default="full")
    parser.add_argument("--load-timeout", type=float, default=180)
    parser.add_argument("--trace-load", action="store_true")
    args = parser.parse_args()
    tracer = shutil.which("strace") if args.trace_load else None
    if args.trace_load and tracer is None:
        parser.error("--trace-load requires strace on the board")

    runtime = args.runtime.resolve()
    if (runtime / "INCOMPLETE_DO_NOT_DEPLOY").exists():
        raise RuntimeError("Incomplete package")
    features = json.loads((runtime / "features.json").read_text())
    coexist = features.get("dpu_coexist", {})
    if coexist.get("compute_units") != 1:
        raise RuntimeError("Validated single-CU coexist package required")
    expected_fp = int(coexist["expected_fingerprint"], 0)
    dpu_base = int(coexist["control_base"], 0)
    manifest = json.loads((runtime / "manifest.json").read_text())
    for name in ("lab7.bit", "lab7.hwh", "lab7.xclbin"):
        if manifest.get(name) != sha(runtime / "overlay" / name):
            raise RuntimeError("Package checksum mismatch: " + name)
    if not 1 <= args.repeats <= 65535 or not 30 <= args.load_timeout <= 600:
        raise ValueError("Invalid workload or load timeout")

    args.out.mkdir(parents=True, exist_ok=False)
    lock = open("/tmp/lab7-sd.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    Path("/run/lab7-verified-overlay").unlink(missing_ok=True)
    system_files = [Path("/etc/vart.conf"), Path("/usr/lib/dpu.xclbin")]
    before = {str(path): sha(path) if path.exists() else None for path in system_files}
    env = dict(os.environ, BOARD="RFSoC4x2", XILINX_XRT="/usr")
    env.pop("LD_LIBRARY_PATH", None)
    env.pop("XLNX_VART_FIRMWARE", None)

    bit_path = runtime / "overlay" / "lab7.bit"
    load = f'''import json,sys
sys.path.insert(0,{str(ROOT / "src")!r})
from pynq_coexist_loader import load_coexist_overlay
state=load_coexist_overlay({str(bit_path)!r},{dpu_base},{expected_fp})
print(json.dumps(state,sort_keys=True),flush=True)
'''
    stop = f'''import json,sys
from pathlib import Path
sys.path.insert(0,{str(ROOT / "src")!r})
import xrfdc
from pynq import PL,Overlay,MMIO
from pynq_coexist_loader import resolve_rfdc,power_down_all_dacs
active=Path(PL.bitfile_name).resolve()
o=Overlay(str(active),download=False)
rf,name=resolve_rfdc(o)
states=power_down_all_dacs(rf,"compatibility_cleanup")
marker=None
target=Path({str(bit_path)!r}).resolve()
if active==target:
 marker=MMIO(0xA0000000,0x2000).read(0x100)
print(json.dumps({{"active_bitfile":str(active),"rfdc_ip":name,"dac_power_up_states":states,"marker":marker}},sort_keys=True),flush=True)
'''

    load_state = None
    dpu_completed = None if args.phase == "load-only" else False
    inference_error = None
    try:
        print(json.dumps({"event": "coexist_check_begin", "phase": args.phase,
                          "rf_transmission": False}), flush=True)
        load_command = [PYNQ, "-u", "-c", load]
        if tracer:
            trace_path = args.out.resolve() / "overlay_load.strace"
            load_command = [tracer, "-f", "-ttt", "-T", "-y", "-e",
                            "trace=ioctl,openat,close,mmap,munmap",
                            "-o", str(trace_path), *load_command]
        run_logged(load_command, env, args.out / "overlay_load.log", args.load_timeout)
        lines = (args.out / "overlay_load.log").read_text().splitlines()
        load_state = json.loads(lines[-1])
        if args.phase == "full":
            legacy = Path("/home/xilinx/fpga_class/edge_ai_xrt213_build/runtime_src/core")
            child = dict(env, XLNX_ENABLE_FINGERPRINT_CHECK="1", DEBUG_DPU_RUNNER_DRY_RUN="0",
                         LD_LIBRARY_PATH=str(legacy / "edge/user") + ":" + str(legacy / "common"),
                         XLNX_VART_FIRMWARE=str(runtime / "overlay/lab7.xclbin"))
            for key in list(child):
                if key.endswith(".fingerprint"):
                    child.pop(key)
            command = [str(ROOT.parent / "edge_ai_traffic_venv/bin/python"),
                       str(ROOT / "src/infer_dpu.py"),
                       "--model", str(ROOT / "models/course_compiled/yolo26_person.xmodel"),
                       "--manifest", str(ROOT / "models/course_model_manifest.json"),
                       "--images", str(ROOT / "images/bus.jpg")]
            command += [str(ROOT / "images" / ("traffic_%02d.jpg" % i)) for i in range(1, 6)]
            command += ["--out", str(args.out / "dpu"), "--warmup", "3",
                        "--repeats", str(args.repeats)]
            with (args.out / "inference.log").open("x") as log:
                subprocess.run(command, env=child, stdout=log, stderr=subprocess.STDOUT,
                               check=True, timeout=300)
            dpu_completed = True
    except BaseException as exc:
        inference_error = exc

    cleanup_error = None
    try:
        result = subprocess.run([PYNQ, "-u", "-c", stop], env=env,
                                capture_output=True, text=True, timeout=45)
        (args.out / "shutdown.log").write_text(result.stdout + result.stderr)
        if result.returncode:
            cleanup_error = f"PYNQ cleanup returned {result.returncode}"
            final_state = None
        else:
            final_state = json.loads(result.stdout.splitlines()[-1])
    except BaseException as exc:
        (args.out / "shutdown.log").write_text(repr(exc) + "\n")
        cleanup_error = type(exc).__name__ + ": " + str(exc)
        final_state = None

    after = {str(path): sha(path) if path.exists() else None for path in system_files}
    load_passed = bool(load_state and load_state.get("fingerprint_passed") and
                       load_state.get("physical_fingerprint") == hex(expected_fp))
    dac_off = bool(final_state and final_state.get("dac_power_up_states") and
                   all(value == 0 for value in final_state["dac_power_up_states"]))
    marker_preserved = bool(final_state and final_state.get("marker") == MARKER_VALUE)
    report = {
        "phase": args.phase,
        "load_passed": load_passed,
        "dpu_process_completed": dpu_completed,
        "global_reference_firmware_unchanged": before == after,
        "global_hashes_before": before,
        "global_hashes_after": after,
        "physical_fingerprint": None if not load_state else load_state.get("physical_fingerprint"),
        "expected_physical_fingerprint": hex(expected_fp),
        "fingerprint_check_required": True,
        "firmware_binding": "XLNX_VART_FIRMWARE is set only for the isolated VART child",
        "manifest": manifest,
        "scope": "DAC-off DPU + OFDM image check; RF transmission is never started",
        "final_state": final_state,
        "dac_off": dac_off,
        "pl_state_preserved_across_vart": marker_preserved if args.phase == "full" else None,
        "shutdown_manager_bypassed": bool(load_state and load_state.get("shutdown_manager_bypassed")),
        "clock_reprogrammed": bool(load_state and load_state.get("clock_reprogrammed")),
        "cleanup_error": cleanup_error,
        "failure": None if inference_error is None else type(inference_error).__name__ + ": " + str(inference_error),
    }
    report["passed"] = (load_passed and dac_off and before == after and cleanup_error is None and
                        (args.phase == "load-only" or
                         (dpu_completed and marker_preserved)))
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    if inference_error is not None:
        raise inference_error
    if not report["passed"]:
        raise RuntimeError("DAC-off coexist compatibility gate failed; evidence retained")
    # /run is emptied by a reboot, so this proves the image was verified in the current boot.
    Path("/run/lab7-verified-overlay").write_text(str(bit_path.resolve()))


if __name__ == "__main__":
    main()
