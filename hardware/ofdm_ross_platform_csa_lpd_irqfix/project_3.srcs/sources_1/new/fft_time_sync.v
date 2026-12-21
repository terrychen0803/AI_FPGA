`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/18 11:46:51
// Design Name: 
// Module Name: fft_time_sync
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


module fft_time_sync(
        sys_clk,
        sys_rst_n,
        
        symbol_index,
        rf_din_start,
        rf_din,
        rf_din_valid,
        rf_din_ready,        

        fft_din,
        fft_din_valid,
        fft_din_ready,
        fft_din_last,
        fft_din_I_16bit,
        fft_din_Q_16bit,
                
        fft_dout_last,
        symbol_index_FD

        
    );
input               sys_clk;
input               sys_rst_n;

input      [4:0]    symbol_index;
input               rf_din_start;    
input      [31:0]   rf_din;
input               rf_din_valid;
output              rf_din_ready;
    
    
output  reg [31:0]  fft_din;
output  reg         fft_din_valid;
input               fft_din_ready;
output  reg         fft_din_last;
output  [15:0]      fft_din_I_16bit;
output  [15:0]      fft_din_Q_16bit;


input               fft_dout_last;
output reg [4:0]    symbol_index_FD;

assign              rf_din_ready = 1'd1;

reg [5:0]           fft_din_cnt;

reg                 fft_en;

assign              fft_din_I_16bit = fft_din[15:0];
assign              fft_din_Q_16bit = fft_din[31:16];


always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        fft_din         <= 'd0;
        fft_din_valid   <= 'd0;
        fft_din_last    <= 'd0;
        fft_en          <= 'd0;
    end
    else if (rf_din_valid & rf_din_ready & rf_din_start) begin
        fft_en <= 1'd1;
    end
    else if (rf_din_valid & rf_din_ready & fft_en) begin
        
        if (fft_din_cnt==6'd63) begin     
            fft_din_valid   <= 1'd0;
            fft_en          <= 1'd0;
            fft_din         <= 'd0;            
        end
        else begin
            fft_din_valid   <= 1'd1;
            fft_din         <= rf_din;
        end
        
        if (fft_din_cnt==6'd62)
            fft_din_last <=1'd1;
        else
            fft_din_last <=1'd0;
    end

end



always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        fft_din_cnt <= 32'd0;
    end
    else if (fft_din_valid & fft_din_valid) begin
        fft_din_cnt <= fft_din_cnt + 1'd1;
    end
end


//-----------------------------------------
// symbol sync
//-----------------------------------------
reg [2:0] TD_symbol_cnt;
reg [2:0] FD_symbol_cnt;

reg [4:0] reg_symbol_index[7:0];

always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        TD_symbol_cnt <= 'd0;
        FD_symbol_cnt <= 'd0;    
        symbol_index_FD <= 'd0;    
    end
    else begin
        if (fft_din_last)
            TD_symbol_cnt <= TD_symbol_cnt + 1'd1;
        if (rf_din_start)
            reg_symbol_index[TD_symbol_cnt] <= symbol_index;
            
        if (fft_dout_last)
            FD_symbol_cnt <= FD_symbol_cnt + 1'd1;
             
        symbol_index_FD <= reg_symbol_index[FD_symbol_cnt];                       
    end
end
    
endmodule

