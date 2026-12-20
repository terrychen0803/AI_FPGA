"""Public fixed OFDM data whitening. PAPR aid only; provides no confidentiality."""
# PRBS7: seed0x7f, x^7+x^6+1, MSB first, discard17 bits, then128 bits.
MASK=bytes.fromhex('30a3c8b3a9f438936b7b1a5dccabf810')
MODE='prbs7_fixed_v1'
def whiten(data):
    if len(data)!=16:raise ValueError('Whitening requires16 bytes')
    return bytes(a^b for a,b in zip(data,MASK))
