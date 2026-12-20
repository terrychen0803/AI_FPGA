#include "cmodel/xfft_v9_1_bitacc_cmodel.h"
#include <iostream>
#include <cmath>
int main(){
 auto g=xilinx_ip_xfft_v9_1_get_default_generics();
 g.C_NFFT_MAX=6;g.C_ARCH=3;g.C_HAS_NFFT=0;g.C_USE_FLT_PT=0;g.C_INPUT_WIDTH=16;g.C_TWIDDLE_WIDTH=16;g.C_HAS_SCALING=1;g.C_HAS_BFP=0;g.C_HAS_ROUNDING=0;g.C_NSSR=1;
 auto *state=xilinx_ip_xfft_v9_1_create_state(g);if(!state)return 2;
 for(int block=0;block<2;block++){
  double re[64],im[64],ore[64],oim[64];int scale[3]={1,1,0};
  for(int k=0;k<64;k++){double i,q;if(!(std::cin>>i>>q))return 3;re[k]=i/32768.;im[k]=q/32768.;}
  xilinx_ip_xfft_v9_1_inputs in={6,re,64,im,64,scale,3,0};
  xilinx_ip_xfft_v9_1_outputs out={ore,64,oim,64,0,0};
  if(xilinx_ip_xfft_v9_1_bitacc_simulate(state,in,&out))return 4;
  std::cerr<<"block "<<block<<" overflow "<<out.overflow<<"\n";
  for(int k=0;k<64;k++)std::cout<<block<<","<<k<<","<<std::lround(ore[k]*32768)<<","<<std::lround(oim[k]*32768)<<"\n";
 }
 xilinx_ip_xfft_v9_1_destroy_state(state);
}
