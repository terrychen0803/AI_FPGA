`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/25 01:09:12
// Design Name: 
// Module Name: prbs7_generator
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


module prbs7_generator
#(parameter SEED = 7'h7F)
(
        sys_clk,
        sys_rst_n,      
        prbs_out    
);

input  sys_clk;
input  sys_rst_n;    

output  prbs_out;    
    
reg [6:0] lfsr;

    
wire feedback = lfsr[6] ^ lfsr[5];

always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
            lfsr <= SEED;
    end 
    else
        lfsr <= {lfsr[5:0], feedback}; 
end

assign prbs_out = lfsr[6];

endmodule