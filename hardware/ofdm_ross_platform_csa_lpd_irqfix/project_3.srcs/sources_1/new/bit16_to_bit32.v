`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/22 17:25:25
// Design Name: 
// Module Name: bit16_to_bit32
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


module bit16_to_bit32(

        din_I,
        din_Q,
    
        dout
    );
    
input [15:0] din_I;
input [15:0] din_Q;

output [31:0] dout;

assign  dout ={din_Q,din_I};
endmodule
