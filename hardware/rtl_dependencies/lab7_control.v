`timescale 1ns/1ps
// PS writes control BRAM word 0. Read-only port B exports a stable timing control.
module lab7_control(input clk,input rst_n,input [31:0] din,
 output [10:0] addr,output [31:0] dout,output en,output [3:0] we,
 output reg [7:0] advance);
 assign addr=0;assign dout=0;assign en=1'b1;assign we=4'b0000;
 always @(posedge clk or negedge rst_n)
  if(!rst_n) advance<=0;else advance<=din[7:0];
endmodule
