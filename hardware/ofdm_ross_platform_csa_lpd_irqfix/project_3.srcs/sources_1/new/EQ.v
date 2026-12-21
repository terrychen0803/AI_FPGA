`timescale 1ns / 1ps
//////////////////////////////////////////////////////////////////////////////////
// Company: 
// Engineer: 
// 
// Create Date: 2025/07/24 22:48:10
// Design Name: 
// Module Name: EQ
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


module EQ(


        sys_clk,
        sys_rst_n,



        din_valid,
        din_I,
        din_Q,
        din_I_ch,
        din_Q_ch,
        din_cnt,
        
        mul_din_valid,
        mul_dout_valid,        
        
        mul_din0_A,
        mul_din0_B,
        mul_dout0,
        
        mul_din1_A,
        mul_din1_B,                
        mul_dout1,

        div_din_valid,
        div_dout_valid,
        
        div_din0_dividend,
        div_din0_divisor,
        div_dout0,        

        div_din1_dividend,
        div_din1_divisor,
        div_dout1,    
          
        dout_valid,      
        dout_I,
        dout_Q,
        dout_cnt,
    );
    
    
input  sys_clk;
input  sys_rst_n;    
    
    
input              din_valid;    
input      [15:0]  din_I;
input      [15:0]  din_Q;
input      [15:0]  din_I_ch;
input      [15:0]  din_Q_ch;
input      [5:0]   din_cnt;
    
output             mul_din_valid;
input              mul_dout_valid;
output      [31:0] mul_din0_A;
output      [31:0] mul_din0_B;
input       [79:0] mul_dout0;

output      [31:0] mul_din1_A;
output      [31:0] mul_din1_B;
input       [79:0] mul_dout1;


output             div_din_valid;
input              div_dout_valid;
output      [31:0] div_din0_dividend;
output      [31:0] div_din0_divisor;
input       [63:0] div_dout0;  

output      [31:0] div_din1_dividend;
output      [31:0] div_din1_divisor;
input       [63:0] div_dout1;    
   
output reg         dout_valid;   
output reg [15:0]  dout_I;
output reg [15:0]  dout_Q;    
output reg [5:0]   dout_cnt;    

assign  mul_din_valid = din_valid;
assign  mul_din0_A  ={din_Q,din_I};
assign  mul_din0_B  ={-din_Q_ch,din_I_ch};
wire [32:0] mul_dout0_I = mul_dout0[32:0];
wire [32:0] mul_dout0_Q = mul_dout0[72:40];


assign  mul_din1_A  ={din_Q_ch,din_I_ch};
assign  mul_din1_B  ={-din_Q_ch,din_I_ch};
wire [32:0] mul_dout1_I = mul_dout1[32:0];
wire [32:0] mul_dout1_Q = mul_dout1[72:40];


assign div_din_valid = mul_dout_valid;
assign div_din0_dividend    = mul_dout0_I[31:0];
assign div_din0_divisor     = mul_dout1_I[31:0];

assign div_din1_dividend    = mul_dout0_Q[31:0];
assign div_din1_divisor     = mul_dout1_I[31:0];

wire        [31:0] div_dout0_I          = div_dout0[63:32];
wire        [31:0] div_dout0_F          = div_dout0[31:0]; 

wire        [31:0] div_dout0_I_unsign = (~div_dout0_I)+1'd1;
wire        [31:0] div_dout0_F_unsign = (~div_dout0_F)+1'd1; 

wire        [62:0] div_dout0_I_F    = ((div_dout0_I[31]==1'd0 & div_dout0_F[31]==1'd0)?{div_dout0_I         ,div_dout0_F[30:0]}:63'd0) | // case 0+ or ++
                                      ((div_dout0_I=='d0      & div_dout0_F[31]==1'd1)?(~{32'd0             ,div_dout0_F_unsign[30:0]}+1'd1):63'd0) | // case 0-
                                      ((div_dout0_I[31]==1'd1 & div_dout0_F[31]==1'd1)?(~{div_dout0_I_unsign,div_dout0_F_unsign[30:0]}+1'd1):63'd0) |// case -- 
                                      ((div_dout0_I[31]==1'd1 & div_dout0_F=='d0     )?(~{div_dout0_I_unsign,div_dout0[30:0]}+1'd1):63'd0) ;// case -0
                                       
wire        [15:0] div_dout0_slice = div_dout0_I_F[33-:16];


wire        [31:0] div_dout1_I = div_dout1[63:32];
wire        [31:0] div_dout1_F = div_dout1[31:0]; 

wire        [31:0] div_dout1_I_unsign = (~div_dout1_I)+1'd1;
wire        [31:0] div_dout1_F_unsign = (~div_dout1_F)+1'd1; 

wire        [62:0] div_dout1_I_F    = ((div_dout1_I[31]==1'd0 & div_dout1_F[31]==1'd0)?{div_dout1_I         ,div_dout1_F[30:0]}:63'd0) | // case 0+ or ++
                                      ((div_dout1_I=='d0      & div_dout1_F[31]==1'd1)?(~{32'd0             ,div_dout1_F_unsign[30:0]}+1'd1):63'd0) | // case 0-
                                      ((div_dout1_I[31]==1'd1 & div_dout1_F[31]==1'd1)?(~{div_dout1_I_unsign,div_dout1_F_unsign[30:0]}+1'd1):63'd0) |// case -- 
                                      ((div_dout1_I[31]==1'd1 & div_dout1_F=='d0     )?(~{div_dout1_I_unsign,div_dout1[30:0]}+1'd1):63'd0) ;
                                      
wire        [15:0] div_dout1_slice = div_dout1_I_F[33-:16];



always @(posedge sys_clk or negedge sys_rst_n) begin
    if(!sys_rst_n) begin
        dout_I      <='d0;
        dout_Q      <='d0;
        dout_valid   <='d0;
        dout_cnt     <=6'hFF;
           
    end
    else if (div_dout_valid) begin
        dout_I      <= div_dout0_slice;
        dout_Q      <= div_dout1_slice;
        dout_valid  <= div_dout_valid;     
        if (dout_cnt==6'd32)
            dout_cnt    <= 'd0;
        else 
            dout_cnt    <= dout_cnt + 1'd1;
    end
    else begin
        dout_valid <= div_dout_valid;    
    end
end    
    


endmodule
