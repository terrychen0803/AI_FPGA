`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/24 21:41:50
// Design Name: 
// Module Name: channelEst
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




module channelEst_robust_candidate
#(parameter SIM= 1'h0)
(

        sys_clk,
        sys_rst_n,

        din_valid,
        din_I,
        din_Q,
        din_cnt,
        tx_pattern0,
        symbol_index,        
        
        dout_valid,
        dout_I,
        dout_Q,
        dout_I_ch,
        dout_Q_ch,
        dout_cnt,
        symbol_index_det
                               
    );
    
input  sys_clk;
input  sys_rst_n;    

input              din_valid;
input      [15:0]  din_I;
input      [15:0]  din_Q;
input      [5:0]   din_cnt;
input      [63:0]  tx_pattern0;
input      [4:0]   symbol_index;

output reg [15:0]  dout_I;
output reg [15:0]  dout_Q;
output reg [15:0]  dout_I_ch;
output reg [15:0]  dout_Q_ch;
output reg [5:0]   dout_cnt;
output reg         dout_valid;
output reg         symbol_index_det;

reg [15:0] reg_ch_I[63:0];
reg [15:0] reg_ch_Q[63:0];


wire [15:0] ch_I = tx_pattern0[din_cnt]?din_I:-din_I;
wire [15:0] ch_Q = tx_pattern0[din_cnt]?din_Q:-din_Q;   

// EMA alpha=1/4 on raw pilot channel estimates. Reset each carrier on first observation.
reg [63:0] channel_initialized;
wire signed [16:0] channel_delta_I = $signed({ch_I[15],ch_I}) - $signed({reg_ch_I[din_cnt][15],reg_ch_I[din_cnt]});
wire signed [16:0] channel_delta_Q = $signed({ch_Q[15],ch_Q}) - $signed({reg_ch_Q[din_cnt][15],reg_ch_Q[din_cnt]});
wire signed [16:0] channel_next_I = $signed({reg_ch_I[din_cnt][15],reg_ch_I[din_cnt]}) + (channel_delta_I >>> 2);
wire signed [16:0] channel_next_Q = $signed({reg_ch_Q[din_cnt][15],reg_ch_Q[din_cnt]}) + (channel_delta_Q >>> 2);
wire [15:0] filtered_ch_I = channel_initialized[din_cnt] ? channel_next_I[15:0] : ch_I;
wire [15:0] filtered_ch_Q = channel_initialized[din_cnt] ? channel_next_Q[15:0] : ch_Q;
wire        symbol_index_sel;

assign     symbol_index_sel = symbol_index_det ;


always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        dout_I      <='d0;
        dout_Q      <='d0;
        dout_I_ch   <='d0;
        dout_Q_ch   <='d0; 
        dout_cnt    <='d0;    
        channel_initialized <= 64'd0;
        dout_valid  <='d0;                   
    end
    else if (din_valid) begin
        
         if((symbol_index_sel==1'd0 & SIM==1'd1) || (symbol_index_sel==1'd1 & SIM==1'd0)) begin        
         //if(symbol_index[0]==1'd1) begin
            // pilot symbol 
            reg_ch_I[din_cnt]  <= filtered_ch_I;
            channel_initialized[din_cnt] <= 1'b1;
            reg_ch_Q[din_cnt]  <= filtered_ch_Q;    
             
            dout_I                  <= din_I;
            dout_Q                  <= din_Q;
            dout_I_ch               <= filtered_ch_I;
            dout_Q_ch               <= filtered_ch_Q;   
            dout_cnt                <= din_cnt;  
        end
        else begin
            // data symbol
            
            dout_I                  <= din_I;
            dout_Q                  <= din_Q;
            dout_I_ch               <= reg_ch_I[din_cnt];
            dout_Q_ch               <= reg_ch_Q[din_cnt];   
            dout_cnt                <= din_cnt;        
        end
        if (din_cnt>16 && din_cnt<48)        
            dout_valid <= 1'd0; 
        else 
            dout_valid <= din_valid;                    
    end
    else begin
        dout_valid <= din_valid;    
    end
end    



// pilot symbol det.
reg        symbol1_flag;
reg [17:0] symbol0_energy;
reg [17:0] symbol1_energy;
function [16:0] guard_abs;
 input [15:0] value;
 begin guard_abs = value[15] ? ({1'b0,~value}+17'd1) : {1'b0,value}; end
endfunction
wire [17:0] guard_energy = {1'b0,guard_abs(din_I)} + {1'b0,guard_abs(din_Q)};
// Candidate: accept a parity reversal only after two consecutive full-pair votes.
reg pair0_is_pilot;
reg opposite_vote_pending;
wire pair_vote_valid = symbol0_energy != symbol1_energy;
wire pair_vote = symbol0_energy > symbol1_energy;
wire pair_flip = pair_vote_valid && (pair_vote != pair0_is_pilot) && opposite_vote_pending;
wire next_pair0_is_pilot = pair_flip ? pair_vote : pair0_is_pilot;




always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        pair0_is_pilot <= 1'b1;opposite_vote_pending <= 1'b0;
        symbol1_flag      <='d0;  
        symbol0_energy    <='d0;
        symbol1_energy    <='d0;    
        symbol_index_det <='d0;             
    end
    else if (din_valid) begin
    
        if (din_cnt==6'd17) begin
            if (symbol1_flag==1'd0)
                symbol0_energy <= guard_energy;
            else
                symbol1_energy <= guard_energy;        
        end
        else if (din_cnt==6'd47) begin
            if (symbol1_flag==1'd0)
                symbol0_energy <= symbol0_energy+ guard_energy;
            else
                symbol1_energy <= symbol1_energy+ guard_energy;        
        end 
    
    
    
    
        if (din_cnt==6'd63) begin
            symbol1_flag    <= ~symbol1_flag;
            
            if (!symbol1_flag) begin
                symbol_index_det <= pair0_is_pilot ? 1'b1 : 1'b0;
            end else begin
                pair0_is_pilot <= next_pair0_is_pilot;
                opposite_vote_pending <= pair_vote_valid && (pair_vote != pair0_is_pilot) && !pair_flip;
                symbol_index_det <= next_pair0_is_pilot ? 1'b0 : 1'b1;
            end

        end
                          
    end

end    
endmodule
