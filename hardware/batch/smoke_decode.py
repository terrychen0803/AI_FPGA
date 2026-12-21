"""Exercise consecutive framed records across arbitrary RX DMA capture phase."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from decode_ofdm import LEVELS, PILOT
from ofdm_batch_dma import decode_chunk
from payload import data_nibbles, encode
from whitening import whiten

def main():
    rng = np.random.default_rng(283)
    expected = [encode(None, index, 640, 640) for index in range(80)]
    bursts = []
    for record in expected:
        symbols = np.array(data_nibbles(whiten(record)))
        frame = np.r_[PILOT, LEVELS[symbols & 3] + 1j * LEVELS[symbols >> 2]]
        bursts.append(np.tile(frame, 24))
    samples = np.concatenate(bursts)[43:]
    samples += rng.normal(0,80,len(samples)) + 1j*rng.normal(0,80,len(samples))
    actual = decode_chunk(samples, True)
    assert set(actual) == {record.hex() for record in expected}
    print('PASS: recovered all 80 unique records from one continuous simulated stream')

if __name__ == '__main__':
    main()
