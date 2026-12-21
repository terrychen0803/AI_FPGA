`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/06/19 11:10:16
// Design Name: 
// Module Name: adc_to_memory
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


module adc_to_memory(

    input                   clk,
    input                   rstn,
    input                   capture_trigger,
    output     [10:0]        addr,
    input      [15:0]       din_I0,
    input      [15:0]       din_Q0,
    output     [31:0]       dout,
    output                  en,
    output     [3:0]        we
    );

reg [10:0] addr;    


reg capture_en;
assign en   = capture_en;
assign we     = 4'b1111;

assign dout ={din_Q0,din_I0};
   

always @(posedge clk or negedge rstn) begin
    if (!rstn) begin
        capture_en              <= 'd0;
    end
    else if (capture_en==1'd0 & capture_trigger=='d1) begin
        capture_en              <= 1'd1;
    end
    else if ((&addr)==1'd1) begin
        capture_en              <= 1'd0;         
    end
end   

  
always @(posedge clk or negedge rstn) begin
    if (!rstn) begin
        addr    <= 'd0;
    end
    else if (capture_en==1'd1) begin
        addr    <= addr + 1'd1;
    end
    else 
        addr    <= 'd0;
        
end   
  
    
endmodule
