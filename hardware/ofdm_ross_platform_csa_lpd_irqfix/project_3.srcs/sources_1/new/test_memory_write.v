`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/06/18 16:22:15
// Design Name: 
// Module Name: test_memory_write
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


module test_memory_write(
    input clk,
    input rst_n,
    output [10:0]    addr,
    output [31:0]   dout,
    output          en,
    output [3:0]    we    
    );
    
wire en     =1'd1;
wire we     = 4'b1111;
reg [10:0]    addr;

wire [31:0]   word0 = addr+32'd200;
wire [31:0]   word1 = addr+32'd100;

wire [31:0]   dout = {word0};
 
always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
        addr    <= 'd0;
    end
    else begin
        addr    <= addr + 1'd1;
    end

end   
    
    
endmodule
