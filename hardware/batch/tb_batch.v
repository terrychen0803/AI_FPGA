`timescale 1ns/1ps
module tb_batch;
 reg clk=0, resetn=0;
 always #5 clk=~clk;
 wire [10:0] addr;
 wire [31:0] dout, cfg;
 wire [3:0] we;
 wire [127:0] payload;
 wire token;
 reg ack=0;
 reg [31:0] mem[0:2047];
 reg [31:0] din=0;
 lab7_batch_control #(.DWELL_CYCLES(12)) queue (
    .clk(clk),.rst_n(resetn),.din(din),.addr(addr),.dout(dout),.we(we),
    .app_payload(payload),.app_toggle(token),.app_ack(ack),.batch_rx_config(cfg));
 always @(posedge clk) begin
    din <= mem[addr];
    if(we==15) mem[addr] <= dout;
    ack <= token;
 end
 reg [15:0] sample=0;
 reg valid=0, ready=0;
 wire [31:0] rx_word;
 wire rx_valid, rx_last;
 ofdm_rx_axis ingress(.clk(clk),.resetn(resetn),.i_data(sample),.q_data(~sample),
     .eq_valid(valid),.config_word(cfg),.m_axis_tdata(rx_word),.m_axis_tvalid(rx_valid),
     .m_axis_tready(ready),.m_axis_tlast(rx_last));
 integer j, received=0, sent=0;
 reg old_token=0;
 always @(posedge clk) begin
    if (resetn && token!=old_token) begin
       if(sent==0 && payload!==128'h1_00000002_00000003_00000004) $fatal(1,"FIFO record 0");
       if(sent==1 && payload!==128'h5_00000006_00000007_00000008) $fatal(1,"FIFO record 1");
       sent=sent+1;old_token=token;
    end
    if (rx_valid && ready) begin
       received=received+1;
       if(rx_word!=={~16'(received),16'(received)}) $fatal(1,"I/Q word");
       if(rx_last!==(received==4)) $fatal(1,"TLAST position");
    end
 end
 initial begin
    for(j=0;j<2048;j=j+1) mem[j]=0;
    mem[0]=32'h9000;mem[7]=2;mem[9]=32'h80000004;
    for(j=0;j<4;j=j+1) begin mem[256+j]=j+1;mem[264+j]=j+5;end
    #30;resetn=1;
    repeat(40) @(negedge clk);
    ready=1;
    for(j=1;j<=4;j=j+1) begin
      sample=j;valid=1;@(negedge clk);valid=0;@(negedge clk);
    end
    repeat(120) @(negedge clk);
    if (received!=4 || sent!=2 || mem[8]!=2) $fatal(1,"batch counts");
    $display("BATCH_SIM_PASS");
    $finish;
 end
endmodule
