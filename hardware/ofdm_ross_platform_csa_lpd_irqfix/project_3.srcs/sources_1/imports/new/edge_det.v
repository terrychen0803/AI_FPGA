`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/06/19 11:07:17
// Design Name: 
// Module Name: edge_det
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


module edge_det(
    input clk,
    input rstn,
    input din,
    output dout
    );
    
reg din_d;
assign dout = ({din_d,din}==2'b01);

always @(posedge clk or negedge rstn) begin
    if (!rstn) begin
        din_d <= 32'd0;
    end
    else begin
        din_d <= din;
    end

end   

    
    
endmodule
