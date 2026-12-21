"""BRAM TX queue and continuous EQ capture through the batch overlay's AXI DMA."""
import math
import struct
import time
from collections import defaultdict

import numpy as np

from decode_ofdm import LEVELS, PILOT
from payload import decode
from whitening import MASK

MODE_BIT = 1 << 15
APP_BIT = 1 << 12
QUEUE_BASE = 256 * 4
QUEUE_MASK = 127
PRODUCER = 7 * 4
CONSUMER = 8 * 4
RX_CONFIG = 9 * 4
# 66 EQ bins per 248 OFDM samples at 600 kS/s, with 10 ms per TX entry.
WORDS_PER_ENTRY = math.ceil(66 * 600_000 / 248 * .010)
WINDOW = 1024
HOP = 256


def capture_chunk(control, dma, entries, stop_file=None):
    """Capture until TLAST, verifying transfer length and TX consumption."""
    from pynq import allocate
    # The controller only rereads the mode bit between queue entries, so the first
    # entry goes out in reference mode. Spend a duplicate on that slot.
    entries = [entries[0], *entries] if entries else entries
    if not 0 < len(entries) <= QUEUE_MASK:
        raise ValueError('Invalid TX queue depth')
    producer = control.read(PRODUCER) & QUEUE_MASK
    if producer != control.read(CONSUMER) & QUEUE_MASK:
        raise RuntimeError('Previous TX queue still pending')
    for offset, (wire, shift) in enumerate(entries):
        slot = (producer + offset) & QUEUE_MASK
        address = QUEUE_BASE + slot * 32
        for index, word in enumerate(struct.unpack('>4I', wire)):
            control.write(address + index * 4, word)
        control.write(address + 16, shift)
    last = (producer + len(entries)) & QUEUE_MASK
    config = control.read(RX_CONFIG)
    count = WORDS_PER_ENTRY * len(entries) + 8192
    with allocate(shape=(count,), dtype=np.uint32) as buffer:
        channel = dma.recvchannel
        channel.transfer(buffer)
        try:
            # Arm RX while still sending the known reference. Commit FIFO
            # before switching application mode, minimizing stale records.
            control.write(0, (control.read(0) | MODE_BIT) & ~APP_BIT)
            # The count bits cross into the 307 MHz domain unsynchronized. Let
            # them settle under the old request bit before toggling it.
            request = config & (1 << 31)
            control.write(RX_CONFIG, request | count)
            time.sleep(.001)
            control.write(RX_CONFIG, (request ^ (1 << 31)) | count)
            control.write(PRODUCER, last)
            control.write(0, control.read(0) | APP_BIT)
            deadline = time.monotonic() + 4 + len(entries)*.020
            while not channel.idle or control.read(CONSUMER) & QUEUE_MASK != last:
                if stop_file and stop_file.exists():
                    raise InterruptedError('Batch stopped')
                if channel.error:
                    raise RuntimeError('RX DMA channel error')
                if time.monotonic() > deadline:
                    raise TimeoutError('Batch TX/RX completion timed out')
                time.sleep(.001)
            channel.wait()
            if channel.transferred != buffer.nbytes:
                raise RuntimeError(f'RX capture truncated: {channel.transferred}/{buffer.nbytes} bytes')
            packed = np.array(buffer)
        finally:
            control.write(0, control.read(0) & ~(MODE_BIT | APP_BIT))
            if not channel.idle:
                channel.stop()
    i = (packed & 65535).astype(np.uint16).view(np.int16)
    q = (packed >> 16).astype(np.uint16).view(np.int16)
    return i + 1j*q


def decode_chunk(samples, whitening):
    """Find CRC-valid records across continuous EQ data without TX labels.

    Batched equivalent of decode_snapshot() on every window: pilot-only phase
    and gain, hard 16-QAM decisions, then CRC.
    """
    count = (len(samples)-WINDOW)//HOP + 1
    if count <= 0:
        return {}
    starts = np.arange(count)*HOP
    training = 132
    head = samples[starts[:, None] + np.arange(training)]
    ids = (np.arange(training)[:, None] + np.arange(66)) % 66
    pilot = ids < 33
    expected = np.where(pilot, PILOT[np.minimum(ids, 32)], 0.)
    power = np.sum(expected**2, axis=0)
    gains = (head.real @ expected + 1j*(head.imag @ expected))/power
    energy = (head.real**2 + head.imag**2) @ pilot.astype(float)
    costs = (energy - (gains.real**2 + gains.imag**2)*power)/np.maximum(energy, 1)
    order = np.argsort(costs, axis=1, kind='stable')[:, :2]
    rows = np.arange(count)
    phases, gain = order[:, 0], gains[rows, order[:, 0]]
    cost, second = costs[rows, order[:, 0]], costs[rows, order[:, 1]]
    locked = (cost < .1) & (abs(gain) >= 1e-9)

    # Data symbols start where (index + phase) % 66 == 33.
    first = (33 - phases) % 66
    first += 66*((training - first + 65)//66)
    slots = (WINDOW - 33 - training)//66 + 1
    offsets = first[:, None] + 66*np.arange(slots)
    usable = (offsets + 33 <= WINDOW) & locked[:, None]
    window_id, slot_id = np.nonzero(usable)
    begin = offsets[window_id, slot_id]
    symbols = samples[(starts[window_id] + begin)[:, None] + np.arange(33)]
    symbols = symbols/gain[window_id][:, None]
    # Same nearest-level decisions as LEVELS = [outer, inner, -outer, -inner].
    middle = (LEVELS[0] + LEVELS[1])/2
    i = (abs(symbols.real) < middle) + 2*(symbols.real < 0)
    q = (abs(symbols.imag) < middle) + 2*(symbols.imag < 0)
    nibbles = (i + 4*q).astype(np.uint8)
    padded = nibbles[:, 32] == 0
    wire = (nibbles[:, 0:32:2] << 4) | nibbles[:, 1:32:2]
    if whitening:
        wire = wire ^ np.frombuffer(MASK, np.uint8)
    blob = wire.tobytes()
    cache = {}
    symbols_by_window = defaultdict(list)
    for n, (window, offset, valid) in enumerate(zip(window_id.tolist(), begin.tolist(), padded.tolist())):
        symbols_by_window[window].append((offset, blob[16*n:16*n+16] if valid else None))

    # Locate each record from its CRC-valid symbols, then take the most central
    # window inside that span. Selection ignores symbol errors, so failed
    # symbols inside the window still count in EVM/BER.
    span = {}
    for window, entries in symbols_by_window.items():
        for offset, data in entries:
            if data is None:
                continue
            if data not in cache:
                try:
                    cache[data] = decode(data)
                except ValueError:
                    cache[data] = None
            if cache[data] is not None:
                position = window*HOP + offset
                low, high = span.get(data, (position, position))
                span[data] = min(low, position), max(high, position)
    best = {}
    for data, (low, high) in span.items():
        middle_start = (low + high + 33 - WINDOW)/2
        inside = [w for w in symbols_by_window if low <= w*HOP and w*HOP + WINDOW <= high + 66
                  and any(value == data for _, value in symbols_by_window[w])]
        if inside:
            best[data] = min(inside, key=lambda w: abs(w*HOP - middle_start))

    result = {}
    for data, window in best.items():
        records, raw, failures = [], [], []
        entries = symbols_by_window[window]
        for offset, value in entries:
            if value is None:
                failures.append({'sample_start': offset, 'reason': 'Invalid OFDM 33-nibble record or padding'})
                continue
            item = {'sample_start': offset, 'payload_hex': value.hex()}
            raw.append(item)
            if cache[value] is None:
                failures.append({'sample_start': offset, 'reason': 'CRC16 mismatch or invalid fields'})
            else:
                records.append({**item, **cache[value]})
        decoded = {
            'phase': int(phases[window]), 'training_pilot_nmse': float(cost[window]),
            'second_best_nmse': float(second[window]), 'gain_real': float(gain[window].real),
            'gain_imag': float(gain[window].imag), 'attempted_data_symbols': len(entries),
            'records': records, 'raw_records': raw, 'failures': failures}
        start = window*HOP
        result[data.hex()] = [(samples[start:start+WINDOW], decoded)]
    return result
