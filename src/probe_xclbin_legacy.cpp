// Parse metadata using isolated XRT2.13. Never opens a device or loads hardware.
#include <experimental/xrt_xclbin.h>
#include <iostream>
#include <stdexcept>
int main(int argc,char**argv) {
  if(argc!=2)return 2;
  try {
    xrt::xclbin image(argv[1]);
    auto kernels=image.get_kernels();
    std::cout<<"scope=file_parse_only; devices_opened=0; kernels="<<kernels.size()<<"\n";
    for(const auto& kernel:kernels)std::cout<<kernel.get_name()<<"\n";
    if(kernels.size()!=1 || kernels[0].get_name()!="DPUCZDX8G")return 1;
    auto cus=kernels[0].get_cus();
    if(cus.size()!=1 || cus[0].get_base_address()!=0x80010000)throw std::runtime_error("CU count/base mismatch");
    auto args=kernels[0].get_args();
    if(args.size()!=13)throw std::runtime_error("Argument count mismatch");
    for(int i=3;i<13;++i) {
      auto memories=args[i].get_mems();
      if(memories.size()!=1 || memories[0].get_tag()!="HP0" || memories[0].get_base_address()!=0 || memories[0].get_size_kb()!=0x200000)
        throw std::runtime_error("Memory connectivity mismatch");
    }
    std::cout<<"cu_count=1; base=0x80010000; args=13; pointer_args3..12=HP0_2GiB; PASS\n";
    return 0;
  } catch(const std::exception& ex) {std::cerr<<ex.what()<<"\n";return 1;}
}
