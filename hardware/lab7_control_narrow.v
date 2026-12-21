`timescale 1ns/1ps
// PS word0: prior controls + bit12 application enable.
// Words1..4: payload big-endian words; word5: monotonically changing generation.
// Word6: last generation acknowledged by TX at an OFDM symbol boundary.
module lab7_control_narrow(input clk,input rst_n,input [31:0] din,
 output reg [10:0] addr,output reg [31:0] dout,output en,output reg [3:0] we,
 output reg [7:0] advance,output reg known_payload,output reg [1:0] tx_gain_shift,
 output reg raw_fullrate, output reg app_enable,output reg [127:0] app_payload,
 output reg app_toggle,input app_ack,output reg [1:0] app_shift);
 assign en=1'b1;
 (* ASYNC_REG="TRUE" *) reg ack_meta,ack_sync;
 reg [3:0] phase;reg [2:0] wait_count;reg [1:0] index;
 reg [127:0] shadow;
 reg [31:0] candidate,sent_generation,applied_generation;
 reg pending;
 always @(posedge clk or negedge rst_n)
 if(!rst_n) begin ack_meta<=0;ack_sync<=0;end
 else begin ack_meta<=app_ack;ack_sync<=ack_meta;end
 always @(posedge clk or negedge rst_n)
 if(!rst_n) begin
  addr<=0;dout<=0;we<=0;advance<=0;known_payload<=0;tx_gain_shift<=0;
  raw_fullrate<=0;app_shift<=0;app_enable<=0;app_payload<=0;app_toggle<=0;
  phase<=0;wait_count<=0;index<=0;shadow<=0;candidate<=0;
  sent_generation<=0;applied_generation<=0;pending<=0;
 end else begin
  we<=0;
  if(pending && ack_sync==app_toggle) begin
   pending<=0;applied_generation<=sent_generation;
  end
  case(phase)
   0:begin addr<=0;wait_count<=3;phase<=1;end
   1:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else begin
      advance<=din[7:0];known_payload<=din[8];tx_gain_shift<=din[10:9];
      raw_fullrate<=din[11];app_enable<=din[12];app_shift<=din[14:13];
      addr<=5;wait_count<=3;phase<=2;
     end
   2:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else if(din!=sent_generation && !pending) begin
      candidate<=din;index<=0;addr<=1;wait_count<=3;phase<=3;
     end else phase<=5;
   3:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else begin
      case(index)
       0:shadow[127:96]<=din;
       1:shadow[95:64]<=din;
       2:shadow[63:32]<=din;
       3:shadow[31:0]<=din;
      endcase
      wait_count<=3;
      if(index==3)begin addr<=5;phase<=4;end
      else begin index<=index+1'b1;addr<=addr+1'b1;end
     end
   4:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else begin
      if(din==candidate && !pending)begin
       app_payload<=shadow;app_toggle<=~app_toggle;
       sent_generation<=candidate;pending<=1;
      end
      phase<=5;
     end
   5:begin addr<=6;dout<=applied_generation;we<=4'b1111;phase<=6;end
   6:phase<=0;
   default:phase<=0;
  endcase
 end
endmodule
