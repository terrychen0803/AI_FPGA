`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/08/04 17:09:01
// Design Name: 
// Module Name: delay_correlation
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


module delay_correlation_precise(
        sys_clk,
        sys_rst_n,
        cp_len,
        
        reSync,
        
        rf_din,
        rf_din_valid,
        
        frame_start,
        moving_avg_acc_abs_appr,
        max_peak,
        max_index,
        state_out,
        window_advance
    
    );
    
input               sys_clk;
input               sys_rst_n;

input               reSync;
input signed [7:0] window_advance;
(* ASYNC_REG = "TRUE" *) reg signed [7:0] advance_meta, advance_sync;
reg signed [7:0] advance_seen;
always @(posedge sys_clk or negedge sys_rst_n) begin
 if(!sys_rst_n) begin advance_meta<=0;advance_sync<=0;end
 else begin advance_meta<=window_advance;advance_sync<=advance_meta;end
end
input       [5:0]   cp_len; 
input      [31:0]   rf_din;
input               rf_din_valid;

output              frame_start;
output      [31:0]  moving_avg_acc_abs_appr;
output reg [31:0] max_peak;
output reg [31:0] max_index;
output      [3:0] state_out;

reg     [31:0]      reference_cnt;

wire signed [15:0]      rf_din_I    = rf_din[15:0];
wire signed [15:0]      rf_din_Q    = rf_din[31:16];



always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
    end
    else if (rf_din_valid) begin
        //$display("%d %d", rf_din_I,rf_din_Q );                 
    end
end





reg [31:0]  din_buffer[63:0];

reg [5:0]   din_buffer_index;

wire [31:0] din_delay_out   =  din_buffer[din_buffer_index];  

wire signed [15:0]      din_delay_out_I    = din_delay_out[15:0];
wire signed [15:0]      din_delay_out_Q    = din_delay_out[31:16];


localparam  ST_IDLE     = 4'd0;
localparam  ST_RESET    = 4'd1;
localparam  ST_DET      = 4'd2;
localparam  ST_DONE     = 4'd3;

reg [3:0] state,state_n;
assign state_out = state;


wire reset_done = (din_buffer_index==6'd63);
wire det_done;

wire reSync_det;

always @(posedge sys_clk or negedge sys_rst_n) begin
    if (!sys_rst_n) begin
        state   <= ST_IDLE;
    end
    else  begin
        state   <= state_n;
    end
end

always @(*) begin
    case (state)
            ST_IDLE:                                    state_n = ST_RESET;

                            
            ST_RESET:       if (reset_done==1'd1)       state_n = ST_DET;
                            else                        state_n = ST_RESET;
                            
            ST_DET:         if (det_done==1'd1)         state_n = ST_DONE;
                            else                        state_n = ST_DET;     
                               
            ST_DONE:        if (reSync_det)             state_n = ST_DET;
                            else                        state_n = ST_DONE;

    endcase
end

always @(posedge sys_clk) begin

    if (state==ST_RESET) begin
        din_buffer[din_buffer_index]      <= 'd0;    
    end
    else if (rf_din_valid) begin
        din_buffer[din_buffer_index]      <= rf_din; 
    end
end

// step 0 : reset memory
// step 1 : get delay part
// step 2 : do delya correlation 


// (I0+jQ0)*(I1-jQ1) =I0*I1+ Q0*Q1 + j* (Q0*I1-Q1*I0)
// Pipeline multiplication separately from complex addition. Preserve all bits.
reg signed [31:0] mul_ii,mul_qq,mul_qi,mul_iq;
always @(posedge sys_clk) begin
 if(!sys_rst_n || state==ST_RESET) begin mul_ii<=0;mul_qq<=0;mul_qi<=0;mul_iq<=0;end
 else if(rf_din_valid && state!=ST_IDLE) begin
  mul_ii <= rf_din_I*din_delay_out_I;
  mul_qq <= rf_din_Q*din_delay_out_Q;
  mul_qi <= rf_din_Q*din_delay_out_I;
  mul_iq <= rf_din_I*din_delay_out_Q;
 end
end
wire signed [32:0] delay_correlation_I_n=$signed(mul_ii)+$signed(mul_qq);
wire signed [32:0] delay_correlation_Q_n=$signed(mul_qi)-$signed(mul_iq);

reg signed [32:0] delay_correlation_I_r;
reg signed [32:0] delay_correlation_Q_r;
 


// step 3 : moving ave.

reg signed [32:0] moving_avg_buffer_I[63:0];
reg signed [32:0] moving_avg_buffer_Q[63:0];
reg [5:0]         moving_avg_index;


wire signed [32:0] moving_avg_buffer_dout_I =moving_avg_buffer_I[moving_avg_index];
wire signed [32:0] moving_avg_buffer_dout_Q =moving_avg_buffer_Q[moving_avg_index];

reg  signed [39:0] moving_avg_acc_I_r;
reg  signed [39:0] moving_avg_acc_Q_r;

wire signed [39:0] moving_avg_acc_I_n = moving_avg_acc_I_r+delay_correlation_I_r- moving_avg_buffer_dout_I;
wire signed [39:0] moving_avg_acc_Q_n = moving_avg_acc_Q_r+delay_correlation_Q_r- moving_avg_buffer_dout_Q;


wire [40:0] correlation_magnitude={1'b0,(moving_avg_acc_I_r[39]?-moving_avg_acc_I_r:moving_avg_acc_I_r)}+
 {1'b0,(moving_avg_acc_Q_r[39]?-moving_avg_acc_Q_r:moving_avg_acc_Q_r)};
assign moving_avg_acc_abs_appr=(|correlation_magnitude[40:32])?32'hffffffff:correlation_magnitude[31:0];
reg [40:0] max_peak_full;

// step 4 : find max peak

//reg [31:0] max_peak;
//reg [31:0] max_index;
reg [31:0] survival_cnt;
assign det_done = (survival_cnt==32'd1024);
wire [31:0] kickoff_time_first =  max_index + (32'd64 + {26'd0,cp_len})*11 + {27'd0,cp_len[5:1]} - {{24{advance_sync[7]}},advance_sync};   // +60/2=CP_len/2 
wire [31:0] peak_threshold = 32'd30000000; 

always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        max_peak            <= 32'd0;
        max_peak_full       <= 0;
        max_index           <= 'd0;
        survival_cnt        <= 'd0;
    end
    else if ((state==ST_RESET || reSync_det) && rf_din_valid) begin
        max_peak            <= 32'd0;
        max_peak_full       <= 0;
        max_index           <= 'd0;
        survival_cnt        <= 'd0;        
    end
    else if (state==ST_DET && rf_din_valid) begin
        if (max_peak_full<correlation_magnitude) begin
            max_peak        <= moving_avg_acc_abs_appr;
            max_peak_full   <= correlation_magnitude;
            max_index       <= reference_cnt;
            survival_cnt    <='d0;
        end 
        else 
            survival_cnt    <= survival_cnt + 1'd1;                 
    end
end

//  step 5 : gen. frame start

reg [31:0] kickoff_time_r;
wire signed [31:0] advance_delta = {{24{advance_sync[7]}},advance_sync} - {{24{advance_seen[7]}},advance_seen};
wire [31:0] symbol_period = 32'd64 + cp_len;
wire [31:0] candidate_kickoff = kickoff_time_r + symbol_period - advance_delta;
assign frame_start = (kickoff_time_r==reference_cnt) && (state==ST_DONE);
always @(posedge sys_clk or negedge sys_rst_n) begin
 if(!sys_rst_n) begin kickoff_time_r<=0;advance_seen<=0;end
 else if(rf_din_valid) begin
  if(state==ST_DET) begin
   kickoff_time_r<=kickoff_time_first;
   advance_seen<=advance_sync;
  end else if(state==ST_DONE && frame_start) begin
   // Change timing only between complete 64-sample FFT windows.
   if($signed(candidate_kickoff-kickoff_time_r)<64)
    kickoff_time_r<=candidate_kickoff+symbol_period;
   else kickoff_time_r<=candidate_kickoff;
   advance_seen<=advance_sync;
  end
 end
end

always @(posedge sys_clk) begin
    if (state==ST_RESET) begin
        moving_avg_buffer_I[moving_avg_index]      <= 'd0;
        moving_avg_buffer_Q[moving_avg_index]      <= 'd0;        
    end    
    else if (rf_din_valid) begin
        moving_avg_buffer_I[moving_avg_index]      <= delay_correlation_I_r;
        moving_avg_buffer_Q[moving_avg_index]      <= delay_correlation_Q_r;        
    end
end



reg     reSync_r;
assign  reSync_det = ({reSync_r,reSync}==2'b10);
reg     reSync_det_r;


always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        reference_cnt           <= 32'd0;
        din_buffer_index        <= 'd0;
        delay_correlation_I_r   <= 'd0;
        delay_correlation_Q_r   <= 'd0;
                
        moving_avg_index        <= 'd0;
        moving_avg_acc_I_r      <= 'd0;
        moving_avg_acc_Q_r      <= 'd0;   
        reSync_r                <= 'd0;   
        reSync_det_r            <= 'd0;  
    end
    else if (state==ST_RESET && rf_din_valid) begin
        moving_avg_acc_I_r <= 0;moving_avg_acc_Q_r <= 0;
        delay_correlation_I_r <= 0;delay_correlation_Q_r <= 0;
        reference_cnt       <= 'd0;
        din_buffer_index    <= din_buffer_index + 1'd1;
        moving_avg_index    <= moving_avg_index + 1'd1;     
        reSync_r            <= 'd0;
        reSync_det_r            <= 'd0;                       
    end    
    else if (rf_din_valid && state!=ST_IDLE) begin
        reSync_r            <= reSync;
        reSync_det_r        <= reSync_det;        
        reference_cnt       <= reference_cnt + 1'd1;
        din_buffer_index    <= din_buffer_index + 1'd1;
        if (moving_avg_index==(cp_len-1'd1))
            moving_avg_index    <= 'd0;        
        else 
            moving_avg_index    <= moving_avg_index + 1'd1;
            
        delay_correlation_I_r       <= delay_correlation_I_n;
        delay_correlation_Q_r       <= delay_correlation_Q_n;            
        moving_avg_acc_I_r          <= moving_avg_acc_I_n;
        moving_avg_acc_Q_r          <= moving_avg_acc_Q_n;     
        //$display("%d %d", delay_correlation_I_n,delay_correlation_Q_n );
        //$display("%d %d", moving_avg_acc_I_r,moving_avg_acc_Q_r );                             
    end
end




        
endmodule
