`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/24 14:14:41
// Design Name: 
// Module Name: din_mux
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


module din_mux(
        din0,
        din1,
        sel,        
        dout

    );
    
input [31:0] din0;
input [31:0] din1;
input        sel;
output [31:0] dout;

assign dout=sel?din0:din1;

   
endmodule
