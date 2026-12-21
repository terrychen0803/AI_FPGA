`timescale 1ns/1ps
// PS word0: prior controls + bit12 application enable.
// Words1..4: payload big-endian words; word5: monotonically changing generation.
// Word6: last generation acknowledged by TX at an OFDM symbol boundary.
module lab7_batch_control #(parameter [31:0] DWELL_CYCLES = 32'd1000000)(input clk,input rst_n,input [31:0] din,
 output reg [10:0] addr,output reg [31:0] dout,output en,output reg [3:0] we,
 output reg [7:0] advance,output reg known_payload,output reg [1:0] tx_gain_shift,
 output reg raw_fullrate, output reg app_enable,output reg [127:0] app_payload,
 output reg app_toggle,input app_ack,output reg [1:0] app_shift,
 output reg [31:0] batch_rx_config);
 assign en=1'b1;
 (* ASYNC_REG="TRUE" *) reg ack_meta,ack_sync;
 reg [4:0] phase;reg [2:0] wait_count;reg [1:0] index;
 reg [127:0] shadow;
 reg [31:0] candidate,sent_generation,applied_generation;
 reg pending;
 // Bit 15 selects the BRAM-backed TX FIFO. Word 7 commits the producer
 // index, word 8 is the consumed index, word 9 arms the RX DMA stream.
 // Slots start at word 256, eight words per slot, modulo 128.
 reg batch_mode;
 reg [6:0] consumer;
 reg [31:0] dwell;

 always @(posedge clk or negedge rst_n)
 if(!rst_n) begin ack_meta<=0;ack_sync<=0;end
 else begin ack_meta<=app_ack;ack_sync<=ack_meta;end
 always @(posedge clk or negedge rst_n)
 if(!rst_n) begin
  addr<=0;dout<=0;we<=0;advance<=0;known_payload<=0;tx_gain_shift<=0;
  raw_fullrate<=0;app_shift<=0;app_enable<=0;app_payload<=0;app_toggle<=0;
  phase<=0;wait_count<=0;index<=0;shadow<=0;candidate<=0;
  sent_generation<=0;applied_generation<=0;pending<=0;
  batch_mode<=0;consumer<=0;dwell<=0;batch_rx_config<=0;
 end else begin
  we<=0;
  if(pending && ack_sync==app_toggle) begin
   pending<=0;applied_generation<=sent_generation;
  end
  if(dwell!=0)dwell<=dwell-1'b1;
  case(phase)
   0:begin addr<=0;wait_count<=3;phase<=1;end
   1:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else begin
      advance<=din[7:0];known_payload<=din[8];tx_gain_shift<=din[10:9];
      raw_fullrate<=din[11];app_enable<=din[12];batch_mode<=din[15];
      if (!din[15]) app_shift<=din[14:13];
      addr<=9;wait_count<=3;phase<=7;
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
   7:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else begin
      batch_rx_config<=din;
      addr<=batch_mode ? 7 : 5;wait_count<=3;phase<=batch_mode ? 8 : 2;
     end
   8:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else if(din[6:0]!=consumer && !pending && dwell==0)begin
      addr<=11'd256+{consumer,3'b000};index<=0;wait_count<=3;phase<=9;
     end else phase<=0;
   9:if(wait_count!=0)wait_count<=wait_count-1'b1;
     else begin
      case(index)
       0:shadow[127:96]<=din;1:shadow[95:64]<=din;
       2:shadow[63:32]<=din;3:shadow[31:0]<=din;
      endcase
      addr<=addr+1'b1;wait_count<=3;
      if(index==3)phase<=10;
      else index<=index+1'b1;
     end
   10:if(wait_count!=0)wait_count<=wait_count-1'b1;
      else begin
       app_shift<=din[1:0];app_payload<=shadow;
       // Let the bundled payload and separately synchronized shift settle.
       wait_count<=7;phase<=11;
      end
   11:if(wait_count!=0)wait_count<=wait_count-1'b1;
      else begin app_toggle<=~app_toggle;phase<=12;end
   12:if(ack_sync==app_toggle)begin dwell<=DWELL_CYCLES;phase<=13;end
   13:if(dwell==0)begin
       consumer<=consumer+1'b1;addr<=8;dout<={25'b0,consumer+7'd1};we<=4'b1111;phase<=6;
      end
   default:phase<=0;
  endcase
 end
endmodule
