#include <mednafen/ngp/neopop.h>
#include <mednafen/ngp/TLCS-900h/TLCS900h_disassemble.h>
#include <mednafen/ngp/TLCS-900h/TLCS900h_interpret.h>

#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>

namespace TLCS900H
{
uint32 pc = 0;
uint8 first = 0;
uint8 second = 0;
uint8 R = 0;
uint8 rCode = 0;
int size = 0;
bool brCode = false;
}

namespace MDFN_IEN_NGP
{
std::vector<uint8> image;

uint8 loadB(uint32 address)
{
    if (address < 0x200000 || address - 0x200000 >= image.size())
        throw std::out_of_range("Instruction reads outside the ROM window");
    return image[address - 0x200000];
}

uint16 loadW(uint32 address)
{
    return loadB(address) | (static_cast<uint16>(loadB(address + 1)) << 8);
}

uint32 loadL(uint32 address)
{
    return loadW(address) | (static_cast<uint32>(loadW(address + 2)) << 16);
}
}

int main(int argc, char** argv)
{
    if (argc != 4)
    {
        std::cerr << "Usage: disassemble ROM CPU_ADDRESS INSTRUCTION_COUNT\n";
        return 1;
    }
    try
    {
        std::ifstream input(argv[1], std::ios::binary);
        if (!input)
            throw std::runtime_error("Cannot open ROM");
        MDFN_IEN_NGP::image.assign(
            std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>());
        if (MDFN_IEN_NGP::image.size() != 2097152)
            throw std::runtime_error("Expected a 2 MiB ROM");
        TLCS900H::pc = std::stoul(argv[2], nullptr, 0);
        const unsigned long count = std::stoul(argv[3], nullptr, 0);
        if (count == 0 || count > 100000)
            throw std::runtime_error("Instruction count must be between 1 and 100000");
        for (unsigned long index = 0; index < count; ++index)
            std::cout << TLCS900H::TLCS900h_disassemble() << '\n';
    }
    catch (const std::exception& error)
    {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}