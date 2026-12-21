`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/18 13:08:09
// Design Name: 
// Module Name: tx_gen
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


module tx_gen_tunable(
        sys_clk,
        sys_rst_n,
    
        cfg_fft,
        cfg_ifft,        
        cfg_valid,
        
        rand_in0,
        rand_in1,
        rand_in2,
        rand_in3,                        
        
        ifft_din,
        ifft_din_valid,
        ifft_din_ready,
        ifft_din_last,
        cp_len,
        
        tx_pattern0,
        known_payload, app_enable, app_payload, app_toggle, app_ack, app_shift
        
    );
    
input  sys_clk;
input known_payload;
input app_enable;
input [127:0] app_payload;
input app_toggle;
input [1:0] app_shift;
reg [1:0] shift_meta,shift_sync,shift_active;
output reg app_ack;
(* ASYNC_REG = "TRUE" *) reg app_mode_meta,app_mode_sync,token_meta,token_sync;
reg [127:0] payload_active;
reg app_mode_active;
always @(posedge sys_clk or negedge sys_rst_n)
 if(!sys_rst_n) begin
  app_mode_meta<=0;app_mode_sync<=0;token_meta<=0;token_sync<=0;shift_meta<=0;shift_sync<=0;
 end else begin
  app_mode_meta<=app_enable;app_mode_sync<=app_mode_meta;
  token_meta<=app_toggle;token_sync<=token_meta;shift_meta<=app_shift;shift_sync<=shift_meta;
 end
(* ASYNC_REG = "TRUE" *) reg mode_meta, mode_sync;
always @(posedge sys_clk or negedge sys_rst_n)
 if(!sys_rst_n) begin mode_meta<=0;mode_sync<=0;end
 else begin mode_meta<=known_payload;mode_sync<=mode_meta;end
input  sys_rst_n;
    
output  reg [15:0]  cfg_fft;
output  reg [15:0]  cfg_ifft;
output  reg         cfg_valid;

input               rand_in0;
input               rand_in1;
input               rand_in2;
input               rand_in3; 

output      [31:0]  ifft_din;
output  reg         ifft_din_valid;
input               ifft_din_ready;
output  reg         ifft_din_last;
output  [63:0]      tx_pattern0;
output  [5:0]       cp_len;

//assign  cp_len = 6'd32;
assign  cp_len = 6'd60;

always @(*) begin
    cfg_fft        = 'd0;
    cfg_ifft       = 'd0;    	
    cfg_valid      = 1'd1;
    	
    	
    cfg_fft[14:9]  = {2'd1,2'd1,2'd1};
    cfg_fft[8]     = 1'd1; // 1:FFT, 0:IFFT
    cfg_fft[5:0]   = 0;

    cfg_ifft[14:9] = {2'd0,2'd1,2'd1};
    cfg_ifft[8]    = 1'd0; // 1:FFT, 0:IFFT
    cfg_ifft[5:0]  = cp_len;    
end


reg [5:0]   ifft_din_cnt_next;
reg [5:0]   ifft_din_cnt;
reg [15:0]  ifft_din_I;
reg [15:0]  ifft_din_Q;
assign      ifft_din = {ifft_din_Q,ifft_din_I};

assign      ifft_din_valid_nxt = 1'd1;




reg [15:0]  ifft_din_I_next;
reg [15:0]  ifft_din_Q_next;
reg         ifft_din_last_next;

//--------------------------------------------------
// prepare data for next output
//--------------------------------------------------

// Verification payload: deterministic 16-QAM, indexed by active subcarrier.
// Active bins 0..16,48..63 map to slots 0..32.
wire [5:0] verify_slot = (ifft_din_cnt_next <= 16) ? ifft_din_cnt_next : ifft_din_cnt_next - 31;
wire [3:0] app_nibble = verify_slot<32 ? payload_active[127-(verify_slot*4) -: 4] : 4'b0;
wire [3:0] rand_in = app_mode_active ? app_nibble :
 (mode_sync ? verify_slot[3:0] : {rand_in3,rand_in2,rand_in1,rand_in0});

assign tx_pattern0 = {64'b0001011011110101111111011010011001111101101000011100110010111011};

wire [3:0] tx_pattern[63:0];
                                                                                                                                                                                          
//  -2591 - 7772i   2591 - 7772i   7772 - 7772i  -7772 - 2591i  -2591 - 2591i   2591 - 2591i   7772 - 2591i  -7772 + 2591i  -2591 + 2591i   2591 + 2591i

reg [4:0]   symbol_cnt;

always @(*) begin



    
    if (symbol_cnt[0]==1'd0) begin
        if (ifft_din_cnt_next>17 && ifft_din_cnt_next<47) begin   // add two pilot for pilot symbol det      
            ifft_din_Q_next   = 'd0;    
            ifft_din_I_next   = 'd0;
        end
        else begin    
            ifft_din_Q_next   = 'd0;    
            ifft_din_I_next = tx_pattern0[ifft_din_cnt_next]?16'd8192:-16'd8192;
        end        
    end
    else begin
        if (ifft_din_cnt_next>16 && ifft_din_cnt_next<48) begin
            ifft_din_Q_next   = 'd0;    
            ifft_din_I_next   = 'd0;
        end
        else begin    
    
            if (1) begin
            ifft_din_Q_next   = ((rand_in[3:2]==2'd0)? 16'd7772:'d0)|
                                ((rand_in[3:2]==2'd1)? 16'd2591:'d0)|
                                ((rand_in[3:2]==2'd2)?-16'd7772:'d0)|
                                ((rand_in[3:2]==2'd3)?-16'd2591:'d0);    
            ifft_din_I_next   = ((rand_in[1:0]==2'd0)? 16'd7772:'d0)|
                                ((rand_in[1:0]==2'd1)? 16'd2591:'d0)|
                                ((rand_in[1:0]==2'd2)?-16'd7772:'d0)|
                                ((rand_in[1:0]==2'd3)?-16'd2591:'d0);
            end
            else begin
            ifft_din_Q_next   = ((rand_in[3:2]==2'd0)? 16'd17772:'d0)|
                                ((rand_in[3:2]==2'd1)? 16'd12591:'d0)|
                                ((rand_in[3:2]==2'd2)?-16'd17772:'d0)|
                                ((rand_in[3:2]==2'd3)?-16'd12591:'d0);    
            ifft_din_I_next   = ((rand_in[1:0]==2'd0)? 16'd17772:'d0)|
                                ((rand_in[1:0]==2'd1)? 16'd12591:'d0)|
                                ((rand_in[1:0]==2'd2)?-16'd17772:'d0)|
                                ((rand_in[1:0]==2'd3)?-16'd12591:'d0);
            end
        end
    end      
/*      

    if (ifft_din_cnt_next==6'd1) begin   // output 8192 when subcarrier index == 1
        ifft_din_Q_next   = 'd0;
        ifft_din_I_next   = 'd8192;            
    end
    else begin
        ifft_din_Q_next   = 'd0;
        ifft_din_I_next   = 'd0;            
    end
*/
            
    if (ifft_din_cnt_next==6'd63)
        ifft_din_last_next =1'd1;
    else
        ifft_din_last_next =1'd0;    
    
// Application-only pre-IFFT scaling, selected by bit-accurate host preflight.
// Both pilot and data use the same shift for each pilot/data pair.
// shift=2 provides conservative headroom; no shift is assumed safe for all data.
if(app_mode_active)begin
 ifft_din_I_next=$signed(ifft_din_I_next)>>>shift_active;
 ifft_din_Q_next=$signed(ifft_din_Q_next)>>>shift_active;
end
end

// for special case
wire first_output_flag = (ifft_din_valid==1'd0 & ifft_din_valid_nxt==1'd1);


always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        ifft_din_valid <= 'd0;
        ifft_din_last  <= 'd0;
        ifft_din_Q     <= 'd0;
        ifft_din_I     <= 'd0;  
        ifft_din_cnt   <= 'd0;    
        symbol_cnt     <= 'd0;     
    end
    else begin
        ifft_din_valid <= ifft_din_valid_nxt;
        
        if (first_output_flag) begin
            // first subcarier indxe ==0
            ifft_din_Q     <= ifft_din_Q_next;
            ifft_din_I     <= ifft_din_I_next;
            ifft_din_cnt   <= ifft_din_cnt_next;
   
        end  
        else if (ifft_din_valid & ifft_din_ready) begin  // when next module get data (ifft_din_ready==1'd1), update reg. for next ouput 
            ifft_din_Q     <= ifft_din_Q_next;
            ifft_din_I     <= ifft_din_I_next;            
            ifft_din_last  <= ifft_din_last_next;
            ifft_din_cnt   <= ifft_din_cnt_next;
            
        end
        
        if (ifft_din_last_next && ifft_din_valid && ifft_din_ready) 
            symbol_cnt     <= symbol_cnt + 1'd1;
                       
    end
end    

always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        ifft_din_cnt_next <= 32'd0;
    end
    else if (first_output_flag) begin
        // for first output
        ifft_din_cnt_next <= ifft_din_cnt_next + 1'd1;    
    end
    else if (ifft_din_valid & ifft_din_ready) begin
        ifft_din_cnt_next <= ifft_din_cnt_next + 1'd1;
    end
end



// Bundled-data CDC: producer holds all 128 bits until ack returns.
// Latch while constructing the last OLD data carrier, before the next pilot.
// Its registered output retains the old record, including under backpressure.
// Keep the active record unchanged
// throughout all 64 accepted subcarriers, including under backpressure.
always @(posedge sys_clk or negedge sys_rst_n)
 if(!sys_rst_n)begin payload_active<=0;app_mode_active<=0;app_ack<=0;shift_active<=0;end
 else if(ifft_din_valid && ifft_din_ready && ifft_din_cnt_next==63 && symbol_cnt[0]==1)begin
  app_mode_active<=app_mode_sync;shift_active<=shift_sync;
  if(token_sync!=app_ack)begin payload_active<=app_payload;app_ack<=token_sync;end
 end

endmodule
