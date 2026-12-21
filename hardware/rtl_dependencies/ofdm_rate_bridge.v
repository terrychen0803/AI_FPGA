`timescale 1ns/1ps
// CIC3 rate conversion. No payload-dependent processing. TXunityDCgain;
// RXgain128 preserves weak-signal DSP precision after averaging.
module ofdm_rate_bridge #(parameter RATE=512,LOG_RATE=9,RX_GAIN_LOG=7)(
 input clk,input rstn,
 input [31:0] tx_din,input tx_valid,output tx_ready,
 output reg [31:0] tx_dout,input dac_ready,
 input [31:0] rx_din,input rx_valid,
 output reg [31:0] rx_dout,output reg rx_dout_valid,
 input raw_fullrate,output [15:0] monitor_i,output [15:0] monitor_q,output monitor_valid);
(* ASYNC_REG="TRUE" *) reg raw_meta,raw_sync;
always @(posedge clk or negedge rstn)
 if(!rstn) begin raw_meta<=0;raw_sync<=0;end
 else begin raw_meta<=raw_fullrate;raw_sync<=raw_meta;end
assign monitor_i=raw_sync?rx_din[15:0]:rx_dout[15:0];
assign monitor_q=raw_sync?rx_din[31:16]:rx_dout[31:16];
assign monitor_valid=raw_sync?rx_valid:rx_dout_valid;
reg [LOG_RATE-1:0] tx_phase,rx_phase;
assign tx_ready=(tx_phase==0)&&dac_ready;
reg signed [47:0] td1i,td2i,td3i,td1q,td2q,td3q;
reg signed [47:0] ti1i,ti2i,ti3i,ti1q,ti2q,ti3q;
wire signed [47:0] txi=tx_valid?{{32{tx_din[15]}},tx_din[15:0]}:48'sd0;
wire signed [47:0] txq=tx_valid?{{32{tx_din[31]}},tx_din[31:16]}:48'sd0;
wire signed [47:0] tc1i=txi-td1i,tc1q=txq-td1q;
wire signed [47:0] tc2i=tc1i-td2i,tc2q=tc1q-td2q;
wire signed [47:0] tc3i=tc2i-td3i,tc3q=tc2q-td3q;
reg signed [47:0] ri1i,ri2i,ri3i,ri1q,ri2q,ri3q;
reg signed [47:0] rd1i,rd2i,rd3i,rd1q,rd2q,rd3q;
wire signed [47:0] rxi={{32{rx_din[15]}},rx_din[15:0]};
wire signed [47:0] rxq={{32{rx_din[31]}},rx_din[31:16]};
wire signed [47:0] rc1i=ri3i-rd1i,rc1q=ri3q-rd1q;
wire signed [47:0] rc2i=rc1i-rd2i,rc2q=rc1q-rd2q;
wire signed [47:0] rc3i=rc2i-rd3i,rc3q=rc2q-rd3q;
function [15:0] narrow;
 input signed [47:0] x;input integer shift;
 reg signed [47:0] y;
 begin y=x >>> shift;
 if(y>32767)narrow=16'h7fff;
 else if(y< -32768)narrow=16'h8000;
 else narrow=y[15:0];end
endfunction
always @(posedge clk or negedge rstn) begin
 if(!rstn) begin
 tx_phase<=0;rx_phase<=0;
 td1i<=0;td2i<=0;td3i<=0;td1q<=0;td2q<=0;td3q<=0;
 ti1i<=0;ti2i<=0;ti3i<=0;ti1q<=0;ti2q<=0;ti3q<=0;
 ri1i<=0;ri2i<=0;ri3i<=0;ri1q<=0;ri2q<=0;ri3q<=0;
 rd1i<=0;rd2i<=0;rd3i<=0;rd1q<=0;rd2q<=0;rd3q<=0;
 tx_dout<=0;rx_dout<=0;rx_dout_valid<=0;
 end else begin
 rx_dout_valid<=0;
 if(dac_ready) begin
 tx_phase<=tx_phase+1'b1;
 if(tx_ready) begin
 td1i<=txi;td2i<=tc1i;td3i<=tc2i;td1q<=txq;td2q<=tc1q;td3q<=tc2q;
 ti1i<=ti1i+tc3i;ti1q<=ti1q+tc3q;
 end
 ti2i<=ti2i+ti1i;ti3i<=ti3i+ti2i;ti2q<=ti2q+ti1q;ti3q<=ti3q+ti2q;
 tx_dout<={narrow(ti3q,2*LOG_RATE),narrow(ti3i,2*LOG_RATE)};
 end
 if(rx_valid) begin
 rx_phase<=rx_phase+1'b1;
 ri1i<=ri1i+rxi;ri2i<=ri2i+ri1i;ri3i<=ri3i+ri2i;
 ri1q<=ri1q+rxq;ri2q<=ri2q+ri1q;ri3q<=ri3q+ri2q;
 if(rx_phase==RATE-1) begin
 rd1i<=ri3i;rd2i<=rc1i;rd3i<=rc2i;
 rd1q<=ri3q;rd2q<=rc1q;rd3q<=rc2q;
 rx_dout<={narrow(rc3q,3*LOG_RATE-RX_GAIN_LOG),narrow(rc3i,3*LOG_RATE-RX_GAIN_LOG)};
 rx_dout_valid<=1;
 end
 end
 end
end
endmodule
