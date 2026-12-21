`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/18 13:37:33
// Design Name: 
// Module Name: tx_ifft_slice
// Project Name: 
// Target Devices: 
// Tool Versions: 
// Description: 
// 
// Dependencies: 
// 
// Revision:
// Revision 0.01 - File Created
// Additional Comments:
// 
//////////////////////////////////////////////////////////////////////////////////


module tx_ifft_slice(

        tx_gain_shift,
        sys_clk,
        sys_rst_n,
    
        cp_len,
        ifft_dout,
        ifft_dout_valid,
        ifft_dout_ready,
        ifft_dout_last,
        ifft_dout_slice,
        
        fft_start,
        ifft_dout_I_16bit,
        ifft_dout_Q_16bit,        
        ifft_dout_cnt,
        ifft_symbol_index
    );
    
input [1:0] tx_gain_shift;
(* ASYNC_REG="TRUE" *) reg [1:0] gain_meta,gain_sync;
always @(posedge sys_clk or negedge sys_rst_n)
 if(!sys_rst_n) begin gain_meta<=0;gain_sync<=0;end
 else begin gain_meta<=tx_gain_shift;gain_sync<=gain_meta;end
input  sys_clk;
input  sys_rst_n;
    
input       [5:0]   cp_len;
input       [31:0]  ifft_dout;
input               ifft_dout_valid;
input               ifft_dout_ready;
input               ifft_dout_last;
output      [31:0]  ifft_dout_slice;
output  reg         fft_start;

output      [15:0]  ifft_dout_I_16bit;
output      [15:0]  ifft_dout_Q_16bit;       
output  reg [15:0]  ifft_dout_cnt;
output  reg [4:0]   ifft_symbol_index;





//wire [22:0]         ifft_dout_slice_I_23bit = ifft_dout[22:0];
//wire [22:0]         ifft_dout_slice_Q_23bit = ifft_dout[46:24];

// Saturating gain: 0=1x, 1=2x, 2=4x, 3=8x. No wraparound.
function [15:0] gain_sat;
 input signed [15:0] value;
 input [1:0] shift;
 reg signed [19:0] wide;
 begin
  wide={{4{value[15]}},value};wide=wide <<< shift;
  if(wide>32767) gain_sat=16'h7fff;
  else if(wide< -32768) gain_sat=16'h8000;
  else gain_sat=wide[15:0];
 end
endfunction
wire [15:0] ifft_dout_slice_I=gain_sat($signed(ifft_dout[15:0]),gain_sync);
wire [15:0] ifft_dout_slice_Q=gain_sat($signed(ifft_dout[31:16]),gain_sync);

assign              ifft_dout_slice = {ifft_dout_slice_Q,ifft_dout_slice_I};

assign ifft_dout_I_16bit = ifft_dout_slice_I;
assign ifft_dout_Q_16bit = ifft_dout_slice_Q;



always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        ifft_dout_cnt <= 32'd0;
        fft_start     <= 'd0;
        ifft_symbol_index  <= 'd0;
    end
    else if (ifft_dout_valid & ifft_dout_ready) begin
        if (ifft_dout_last==1'd1)
            ifft_dout_cnt <= 32'd0;
        else 
            ifft_dout_cnt <=ifft_dout_cnt + 1'd1;
            
        if (ifft_dout_last==1'd1)
            ifft_symbol_index    <= ifft_symbol_index+1'd1;
            
        if (ifft_dout_cnt==(cp_len-6'd2)) begin
            fft_start <= 1'd1;

        end
        else
            fft_start <= 1'd0;         
    end
end

endmodule
