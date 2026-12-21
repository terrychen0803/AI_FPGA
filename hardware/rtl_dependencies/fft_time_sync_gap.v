`timescale 1ns/1ps
module fft_time_sync_gap(
 input sys_clk,input sys_rst_n,input [4:0] symbol_index,
 input rf_din_start,input [31:0] rf_din,input rf_din_valid,output rf_din_ready,
 output reg [31:0] fft_din,output reg fft_din_valid,input fft_din_ready,
 output reg fft_din_last,output [15:0] fft_din_I_16bit,output [15:0] fft_din_Q_16bit,
 input fft_dout_last,output reg [4:0] symbol_index_FD,output reg capture_overflow);
assign rf_din_ready=!fft_din_valid||fft_din_ready;
assign fft_din_I_16bit=fft_din[15:0];assign fft_din_Q_16bit=fft_din[31:16];
reg active;reg [5:0] count;
reg [4:0] tags[0:7];reg [2:0] write_tag,read_tag;
always @(posedge sys_clk or negedge sys_rst_n) begin
 if(!sys_rst_n) begin
 fft_din<=0;fft_din_valid<=0;fft_din_last<=0;active<=0;count<=0;
 write_tag<=0;read_tag<=0;symbol_index_FD<=0;capture_overflow<=0;
 end else begin
 if(fft_din_valid&&fft_din_ready) begin fft_din_valid<=0;fft_din_last<=0;end
 if(rf_din_valid&&(rf_din_start||active)) begin
  if(!rf_din_ready) capture_overflow<=1;
  else begin
   fft_din<=rf_din;fft_din_valid<=1;
   if(rf_din_start) begin
    active<=1;count<=1;fft_din_last<=0;
    tags[write_tag]<=symbol_index;write_tag<=write_tag+1;
   end else if(count==63) begin active<=0;count<=0;fft_din_last<=1;end
   else begin count<=count+1;fft_din_last<=0;end
  end
 end
 if(fft_dout_last) read_tag<=read_tag+1;
 symbol_index_FD<=tags[read_tag];
 end
end
endmodule
