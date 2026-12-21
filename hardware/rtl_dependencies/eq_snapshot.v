`timescale 1ns/1ps
module eq_snapshot(input clk, input rstn, input capture_trigger,
 input din_valid, input [15:0] din_I0, input [15:0] din_Q0,
 output reg [10:0] addr, output reg [31:0] dout,
 output reg en, output [3:0] we);
 reg trig1,trig2,trig_last;
 reg busy,mark_done;
 reg [10:0] count;
 assign we=4'b1111;
 always @(posedge clk or negedge rstn) begin
  if(!rstn) begin
   trig1<=0;trig2<=0;trig_last<=0;busy<=0;mark_done<=0;count<=0;
   en<=0;addr<=0;dout<=0;
  end else begin
   trig1<=capture_trigger;trig2<=trig1;trig_last<=trig2;
   en<=0;
   if(trig2 && !trig_last && !busy && !mark_done) begin
    count<=0;busy<=1;
   end else if(busy && din_valid) begin
    en<=1;addr<=count;dout<={din_Q0,din_I0};
    if(count==1023) begin busy<=0;mark_done<=1;end
    else count<=count+1;
   end else if(mark_done) begin
    en<=1;addr<=2047;dout<=32'h4c374f4b;mark_done<=0;
   end
  end
 end
endmodule
