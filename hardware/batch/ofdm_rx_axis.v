`timescale 1ns/1ps
// EQ output cannot be backpressured. Flag overflow and terminate the DMA packet.
module ofdm_rx_axis (
    input wire clk, input wire resetn,
    input wire [15:0] i_data, input wire [15:0] q_data, input wire eq_valid,
    input wire [31:0] config_word,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TDATA" *) output reg [31:0] m_axis_tdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TVALID" *) output reg m_axis_tvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TREADY" *) input wire m_axis_tready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TLAST" *) output reg m_axis_tlast
);
    (* ASYNC_REG = "TRUE" *) reg request_meta, request_sync;
    reg request_seen;
    reg [23:0] remaining;
    reg abort_pending;
    always @(posedge clk) begin
        if (!resetn) begin
            request_meta <= 0;
            request_sync <= 0;
            request_seen <= 0;
            remaining <= 0;
            abort_pending <= 0;
            m_axis_tvalid <= 0;
            m_axis_tlast <= 0;
            m_axis_tdata <= 0;
        end else begin
            request_meta <= config_word[31];
            request_sync <= request_meta;
            if (m_axis_tready) begin
                m_axis_tvalid <= 0;
                m_axis_tlast <= 0;
            end
            if (request_sync != request_seen && remaining == 0 &&
                !m_axis_tvalid && !abort_pending) begin
                request_seen <= request_sync;
                remaining <= config_word[23:0];
            end
            if (abort_pending && (!m_axis_tvalid || m_axis_tready)) begin
                // A shortened packet fails the host byte-count check.
                m_axis_tdata <= 0;
                m_axis_tlast <= 1;
                m_axis_tvalid <= 1;
                abort_pending <= 0;
            end else if (remaining != 0 && eq_valid) begin
                if (!m_axis_tvalid || m_axis_tready) begin
                    m_axis_tdata <= {q_data, i_data};
                    m_axis_tvalid <= 1;
                    m_axis_tlast <= remaining == 1;
                    remaining <= remaining - 1'b1;
                end else begin
                    remaining <= 0;
                    abort_pending <= 1;
                end
            end
        end
    end
endmodule
