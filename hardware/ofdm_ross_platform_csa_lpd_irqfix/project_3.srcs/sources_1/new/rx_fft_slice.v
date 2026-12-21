`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/18 13:47:05
// Design Name: 
// Module Name: rx_fft_slice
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


module rx_fft_slice(

        sys_clk,
        sys_rst_n,
    
        fft_dout,
        fft_dout_valid,        
        fft_dout_ready,
        
        fft_dout_slice_I_16bit,
        fft_dout_slice_Q_16bit,
        fft_dout_cnt    
    );
    
input  sys_clk;
input  sys_rst_n;
        
input       [31:0]  fft_dout;
input               fft_dout_valid;        
output              fft_dout_ready;

output [15:0]       fft_dout_slice_I_16bit;
output [15:0]       fft_dout_slice_Q_16bit;
output reg   [5:0]  fft_dout_cnt;
assign              fft_dout_ready = 1'd1;
  
assign         fft_dout_slice_I_16bit = fft_dout[15:0];     // need  Saturation Protection
assign         fft_dout_slice_Q_16bit = fft_dout[31:16];  
 
 

always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        fft_dout_cnt <= 32'd0;
    end
    else if (fft_dout_valid & fft_dout_ready) begin
        fft_dout_cnt <=fft_dout_cnt + 1'd1;
    end
end 
             
endmodule
