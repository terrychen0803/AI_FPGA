# OFDM TX FIFO and RX DMA candidate

The current production hardware continues to use its existing control and snapshot path. The candidate keeps YOLO26 on the TX side and preserves the 16-byte object record, whitening, pilot alignment, and CRC. It stages records into a 128-slot BRAM-backed TX FIFO and streams continuous receiver EQ words to DDR through AXI DMA S2MM on HP1. DPU remains on HP0/HP2/HP3.

| Word in control BRAM | Operation |
|---|---|
| 0 | Legacy control; bit 15 selects the FIFO path, bit 12 enables application payload |
| 7 | Producer index modulo 128; written only after queue entries are staged |
| 8 | Acknowledged consumer index modulo 128 |
| 9 | RX DMA count in bits 23:0; bit 31 toggles the request |
| 256 onward | 128 slots × 8 words, first four words are payload and word 4 supplies IFFT shift |

One slot stays empty to distinguish full from empty. Each entry is held for 10 ms after TX acknowledgement so the RX decoder can extract homogeneous windows. The RX AXIS frontend checks backpressure via early TLAST, and the host rejects incomplete transfers. A CDC FIFO crosses the EQ domain to the DMA clock. CRC recovery from the DMA stream uses blind pilot alignment and independent payload decoding before comparisons with sent records.

```bash
BATCH_PLATFORM_SOURCE=/path/to/AI_FPGA/hardware bash hardware/batch/build.sh
bash hardware/batch/package.sh
```

Build from the archived portable extensible platform project and the original DPU XO. The packaging script requires routed timing/DRC and checks XSA/XCLBIN consistency, DPU memory and IRQ mapping, and the RX DMA memory port. Package into a separate runtime. Review CDC and confirm the actual DDR map before programming. The active board image must pass DAC-off loading and DPU fingerprint validation before enabling RF. In Live, `batch_dma` in a matching runtime's features manifest selects the DMA transport; legacy deployments continue using the prior verified path.

RTL simulation verifies TX producer/consumer ordering and RX I/Q packing/TLAST. Software simulation recovers 80 unique CRC-valid records from noisy synthetic continuous EQ data. These are simulation results, not physical RF performance.
