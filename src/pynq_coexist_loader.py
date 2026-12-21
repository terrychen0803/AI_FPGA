"""Guarded PYNQ loader for the RFSoC4x2 DPU + OFDM full bitstream.

PYNQ 3.1.1's Overlay.download() changes all clocks described in the HWH and
EmbeddedDevice.download() calls the previous overlay's shutdown manager before
programming. The first full-overlay attempt stalled before any FPGA Manager
write. This loader reuses an already loaded target; otherwise it only programs
after verifying the current overlay identity, DAC-off state, and the exact
100 MHz PL clock-0 divider required by the target HWH. It calls the previous
overlay's normal shutdown manager and persists an attempt receipt before
reconfiguration. A failed or interrupted load is not
retried until the receipt has been inspected and cleared.
"""
import json
import builtins
import importlib
import os
import time
import warnings
from pathlib import Path

MARKER_BASE = 0xA0000000
MARKER_OFFSET = 0x100
MARKER_VALUE = 0x434F4558
EXPECTED_PL_CLK0_MHZ = 100.0  # XSA/HWH reports 99,999,985 Hz.


def stage(name, **values):
    event = {"stage": name, **values}
    print(json.dumps(event, sort_keys=True, default=str), flush=True)


def resolve_rfdc(overlay):
    """Resolve RFDC from HWH metadata; never guess an address or hierarchy."""
    matches = []
    for name, details in overlay.ip_dict.items():
        if "usp_rf_data_converter" in str(details.get("type", "")).lower():
            matches.append(str(details.get("fullpath") or name).strip("/"))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one RFDC IP from HWH metadata, found {matches!r}")
    obj = overlay
    for component in matches[0].split("/"):
        obj = getattr(obj, component)
    if not hasattr(obj, "dac_tiles") or not hasattr(obj, "IPStatus"):
        raise RuntimeError(f"Resolved RFDC object is not a usable RFdc driver: {matches[0]}")
    return obj, matches[0]


def power_down_all_dacs(rf, reason):
    before = rf.IPStatus["DACTileStatus"]
    for tile, status in enumerate(before):
        if status.get("PowerUpState", 0):
            rf.dac_tiles[tile].ShutDown()
    after = rf.IPStatus["DACTileStatus"]
    states = [int(item.get("PowerUpState", -1)) for item in after]
    stage("dac_tiles_powered_down", reason=reason, power_up_states=states)
    if any(states):
        raise RuntimeError(f"Could not confirm all DAC tiles are off: {states}")
    return states


def _instrument_embedded_download(device):
    """Add flushed checkpoints around PYNQ's opaque FPGA-manager/XRT steps."""
    module = importlib.import_module("pynq.pl_server.embedded_device")
    original_module_open = module.__dict__.get("open")
    open_fn = original_module_open or builtins.open
    split_diagnostics = os.environ.get("LAB7_SPLIT_LOAD_DIAGNOSTICS") == "1"

    def observe(checkpoint):
        if split_diagnostics:
            stage("load_observation_begin", after=checkpoint, seconds=15)
            time.sleep(15)
            stage("load_observation_end", after=checkpoint)

    tracked_paths = {
        os.fspath(device.BS_FPGA_MAN_FLAGS): "fpga_manager_flags",
        os.fspath(device.BS_FPGA_MAN): "fpga_manager_firmware",
    }

    class TracedFile:
        def __init__(self, handle, name):
            self.handle = handle
            self.name = name

        def __enter__(self):
            self.handle.__enter__()
            return self

        def __exit__(self, *args):
            result = self.handle.__exit__(*args)
            if args[0] is None and self.name == "fpga_manager_firmware":
                stage("fpga_manager_firmware_closed")
                observe("fpga_manager_firmware_closed")
            return result

        def write(self, value):
            stage(self.name + "_write_begin")
            result = self.handle.write(value)
            stage(self.name + "_write_returned")
            return result

        def __getattr__(self, name):
            return getattr(self.handle, name)

    def traced_open(file, *args, **kwargs):
        try:
            name = tracked_paths.get(os.fspath(file))
        except TypeError:
            name = None
        if name is None:
            return open_fn(file, *args, **kwargs)
        stage(name + "_open_begin")
        handle = open_fn(file, *args, **kwargs)
        stage(name + "_opened")
        return TracedFile(handle, name)

    originals = {
        "download": device.download,
        "set_axi_port_width": device.set_axi_port_width,
        "_xrt_download": device._xrt_download,
        "post_download": device.post_download,
    }

    def traced_download(*args, **kwargs):
        stage("embedded_device_download_begin")
        try:
            result = originals["download"](*args, **kwargs)
        except BaseException as exc:
            stage("embedded_device_download_error", error=type(exc).__name__,
                  message=str(exc)[:240])
            raise
        stage("embedded_device_download_returned")
        return result

    def traced_method(name):
        original = originals[name]

        def call(*args, **kwargs):
            stage(name + "_begin")
            result = original(*args, **kwargs)
            stage(name + "_returned")
            if name == "set_axi_port_width":
                observe("set_axi_port_width_returned")
            return result

        return call

    device.download = traced_download
    device.set_axi_port_width = traced_method("set_axi_port_width")
    device._xrt_download = traced_method("_xrt_download")
    device.post_download = traced_method("post_download")
    module.open = traced_open

    def restore():
        device.download = originals["download"]
        device.set_axi_port_width = originals["set_axi_port_width"]
        device._xrt_download = originals["_xrt_download"]
        device.post_download = originals["post_download"]
        if original_module_open is None:
            del module.open
        else:
            module.open = original_module_open

    return restore


def _global_state_identity(active_path):
    from pynq.pl_server.global_state import global_state_file_exists, load_global_state

    if not global_state_file_exists():
        raise RuntimeError("PYNQ global state is missing; active PL image cannot be proven")
    state = load_global_state()
    saved_path = Path(state.bitfile_name).resolve()
    if saved_path != active_path:
        raise RuntimeError(
            f"PYNQ state mismatch: device says {str(active_path)!r}, "
            f"global state says {str(saved_path)!r}"
        )
    return state


def load_coexist_overlay(bit_path, dpu_control_base, expected_fingerprint):
    """Reuse the exact image or load it with DAC/clock/readback guards."""
    bit_path = Path(bit_path).resolve()
    blocked = bit_path.parent.parent / "INCOMPLETE_DO_NOT_DEPLOY"
    if blocked.is_file():
        raise RuntimeError(f"Runtime deployment blocked: {blocked}")
    receipt = bit_path.parent.parent / "LOAD_ATTEMPT_PENDING.json"
    if receipt.exists():
        raise RuntimeError(f"A previous FPGA load has no successful readback: {receipt}")

    import xrfdc  # register the AMD RFDC driver before parsing HWH metadata
    import pynq
    from pynq import Bitstream, Clocks, MMIO, Overlay, PL

    if not bit_path.is_file() or not bit_path.with_suffix(".hwh").is_file():
        raise FileNotFoundError(f"Target BIT/HWH pair is incomplete: {bit_path}")

    active_name = PL.bitfile_name
    if not active_name:
        raise RuntimeError("PYNQ has no active bitfile identity")
    active_path = Path(active_name).resolve()
    stage("pynq_initialized", pynq_version=getattr(pynq, "__version__", "unknown"),
          active_bitfile=str(active_path), target_bitfile=str(bit_path))

    target = Overlay(str(bit_path), download=False)
    target_dpu_ips = [name for name in target.ip_dict if "DPUCZDX8G" in name.upper()]
    if len(target_dpu_ips) != 1:
        raise RuntimeError(f"Target HWH must describe exactly one DPU, found {target_dpu_ips!r}")
    target_clock = target.clock_dict.get(0)
    if not target_clock or not target_clock.get("enable"):
        raise RuntimeError("Target HWH does not enable the required PS PL clock 0")
    stage("target_metadata_parsed", dpu_ips=target_dpu_ips,
          target_clock0=target_clock, hwh=str(bit_path.with_suffix(".hwh")))

    clock_impl = Clocks._instance
    clock_reg = clock_impl.PL_CLK_CTRLS[0]
    actual_div0 = int(clock_reg.DIVISOR0)
    actual_div1 = int(clock_reg.DIVISOR1)
    actual_src = int(clock_reg.SRCSEL)
    actual_mhz = float(clock_impl.get_pl_clk(0))
    required_div0 = int(target_clock["divisor0"])
    required_div1 = int(target_clock["divisor1"])
    stage("clock0_precondition", current_overlay=str(active_path),
          actual_mhz=actual_mhz, actual_divisors=[actual_div0, actual_div1],
          actual_source=actual_src, target_divisors=[required_div0, required_div1],
          target_clock_mhz=EXPECTED_PL_CLK0_MHZ)
    if (actual_div0, actual_div1) != (required_div0, required_div1):
        raise RuntimeError("Current PL clock 0 divider differs from the target HWH; refusing to reprogram clocks")
    if actual_src != int(clock_impl.PLX_CTRL_SRC_DEFAULT):
        raise RuntimeError("Current PL clock 0 source differs from the target PYNQ source")
    if abs(actual_mhz - EXPECTED_PL_CLK0_MHZ) > 0.5:
        raise RuntimeError(f"PL clock 0 is {actual_mhz} MHz; expected approximately {EXPECTED_PL_CLK0_MHZ} MHz")

    if active_path != bit_path:
        current = Overlay(str(active_path), download=False)
        current_state = _global_state_identity(active_path)
        current_rf, current_rf_name = resolve_rfdc(current)
        power_down_all_dacs(current_rf, "before_full_bitstream_reconfiguration")

        managers = sorted(getattr(current_state, "shutdown_ips", {}).keys())
        # Persist the attempt before touching the PL, even across a board reboot.
        # A later invocation must inspect the interrupted attempt rather than retry it.
        with receipt.open("x") as pending:
            json.dump({"boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                       "previous_overlay": str(active_path), "target_overlay": str(bit_path),
                       "shutdown_managers": managers}, pending, indent=2)
            pending.write("\n")
            pending.flush()
            os.fsync(pending.fileno())
        directory_fd = os.open(receipt.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        stage("programming_begin", method="PYNQ Bitstream.download / EmbeddedDevice",
              clock_reprogrammed=False, previous_shutdown_managers=managers,
              previous_shutdown_manager_bypassed=False, receipt=str(receipt))
        device = target.device
        original_shutdown = device.shutdown
        original_gen_cache = device.gen_cache
        restore_download_instrumentation = _instrument_embedded_download(device)
        def traced_shutdown():
            stage("previous_overlay_shutdown_begin", managers=managers)
            with warnings.catch_warnings(record=True) as captured:
                warnings.simplefilter("always")
                result = original_shutdown()
            for warning in captured:
                if "timeout for shutdown manager" in str(warning.message).lower():
                    raise RuntimeError("AXI shutdown manager failed to confirm quiescence")
                warnings.warn(str(warning.message), warning.category)
            stage("previous_overlay_shutdown_returned", managers=managers)
            return result

        device.shutdown = traced_shutdown
        device.gen_cache = lambda *args, **kwargs: stage("global_state_commit_deferred_until_programming_succeeds")
        try:
            stage("fpga_manager_programming")
            Bitstream.download(target, target.parser)
        finally:
            device.shutdown = original_shutdown
            device.gen_cache = original_gen_cache
            restore_download_instrumentation()
        device.gen_cache(target, target.parser)
        stage("pynq_global_state_committed", bitfile=str(bit_path))
        stage("fpga_manager_programming_returned", reported_bitfile=str(PL.bitfile_name))
        action = "programmed"
    else:
        _global_state_identity(active_path)
        stage("target_overlay_reused", reason="PYNQ global state already names the requested target")
        action = "reused"

    reported_path = Path(PL.bitfile_name).resolve()
    if reported_path != bit_path:
        raise RuntimeError(f"PYNQ reports {str(reported_path)!r} after target load, expected {str(bit_path)!r}")

    rf, rf_name = resolve_rfdc(target)
    dac_states = power_down_all_dacs(rf, "post_load_no_rf_compatibility_gate")
    marker = MMIO(MARKER_BASE, 0x2000)
    marker.write(MARKER_OFFSET, MARKER_VALUE)
    marker_readback = int(marker.read(MARKER_OFFSET))
    if marker_readback != MARKER_VALUE:
        raise RuntimeError(f"PL marker readback mismatch: 0x{marker_readback:08x}")
    dpu = MMIO(int(dpu_control_base), 0x1000)
    fingerprint = int(dpu.read(0x1F0)) + (int(dpu.read(0x1F4)) << 32)
    stage("physical_register_readback", rfdc_ip=rf_name,
          active_bitfile=str(reported_path), fingerprint=hex(fingerprint),
          expected_fingerprint=hex(int(expected_fingerprint)), marker=hex(marker_readback),
          dac_power_up_states=dac_states)
    if fingerprint != int(expected_fingerprint):
        raise RuntimeError(f"Physical DPU fingerprint {hex(fingerprint)} does not match expected {hex(int(expected_fingerprint))}")

    if action == "programmed":
        receipt.unlink()
        directory_fd = os.open(receipt.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        stage("programming_receipt_cleared", reason="physical readback and fingerprint passed")

    return {
        "load_action": action,
        "active_bitfile": str(reported_path),
        "rfdc_ip": rf_name,
        "physical_fingerprint": hex(fingerprint),
        "expected_fingerprint": hex(int(expected_fingerprint)),
        "fingerprint_passed": True,
        "pl_marker": marker_readback,
        "dac_power_up_states": dac_states,
        "pl_clock0_mhz": actual_mhz,
        "clock_reprogrammed": False,
        "shutdown_manager_bypassed": False,
        "pynq_version": getattr(pynq, "__version__", "unknown"),
        "runtime_verified": False,
    }
