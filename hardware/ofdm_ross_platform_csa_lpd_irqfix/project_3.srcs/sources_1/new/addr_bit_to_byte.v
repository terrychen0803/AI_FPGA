`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/06/18 17:55:38
// Design Name: 
// Module Name: addr_bit_to_byte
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



module addr_bit_to_byte
    #(parameter ADD_IN = 16,
                ADD_OUT = 10)
(
    input  [ADD_IN-1:0] din,
    output [ADD_OUT-1:0] dout    
    );
    
    
    
assign dout = din[ADD_IN-1:(ADD_IN-ADD_OUT)];
endmodule