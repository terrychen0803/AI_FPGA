`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/17 19:50:20
// Design Name: 
// Module Name: tb_top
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


module tb_top(
        sys_clk,
        sys_rst_n,
        reSync
    
                
    );
  
output sys_clk;
output sys_rst_n;
output reg reSync;

reg sys_clk;
reg sys_rst_n;

initial begin
	sys_clk        = 1'b0;
	sys_rst_n      = 1'b0;
    reSync         = 1'b0;
	#200
	sys_rst_n = 1'b1;

	#100000
	reSync = 1'd1;  
	#100
	reSync = 1'd0;	
end 




reg [31:0] debug_cnt;

always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        debug_cnt <= 32'd0;
    end
    else  begin
        debug_cnt <= debug_cnt + 1'd1;
    end
end
always #10 sys_clk = ~sys_clk;     
    
    
    
    
endmodule

