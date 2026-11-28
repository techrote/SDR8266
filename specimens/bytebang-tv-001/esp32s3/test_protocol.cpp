// Native regression for the exact numeric parser used by target firmware.
#include "src/protocol_limits.h"
#include <cassert>
#include <cstdio>
#include <string>
int main() {
    uint32_t value = 17;
    assert(bytebang_s3::parse_u32("0", value) && value == 0);
    assert(bytebang_s3::parse_u32("4294967295", value) && value == UINT32_MAX);
    for (const char *bad : {"4294967296", "4294967297", "18446744073709551616", "-1", "+1", "1.0", "1ms", "", " 1", "1 ", "1\t2"}) {
        value = 17;
        assert(!bytebang_s3::parse_u32(bad, value));
        assert(value == 17); // rejection cannot mutate the destination
    }
    char buffer[160]; char *parts[8];
    assert(bytebang_s3::tokens("CONFIG TAL PLASMA PDM 160 120 16000000", buffer, sizeof(buffer), parts, 8) == 7);
    assert(std::string(parts[4]) == "160");
    assert(bytebang_s3::tokens("A B C D E F G H I", buffer, sizeof(buffer), parts, 8) == 0);
    const std::string too_long(160, 'x');
    assert(bytebang_s3::tokens(too_long.c_str(), buffer, sizeof(buffer), parts, 8) == 0);
    assert(bytebang_s3::tokens("ARM 4294967297", buffer, sizeof(buffer), parts, 8) == 2);
    assert(!bytebang_s3::parse_u32(parts[1], value));
    bytebang_s3::LineReceiver receiver;
    for (const char *valid : {"START\n", "START\r\n"}) {
        receiver.reset();
        bytebang_s3::LineReceiver::Event event = bytebang_s3::LineReceiver::Event::MORE;
        for (const char *p = valid; *p; ++p) event = receiver.push(*p);
        assert(event == bytebang_s3::LineReceiver::Event::READY);
        assert(std::string(receiver.text) == "START");
    }
    for (const auto &invalid : {std::string("ST\rART\n"), std::string("START\0junk\n", 11),
                                std::string("START\r\r\n"), std::string(160, 'A') + "\n"}) {
        receiver.reset();
        bytebang_s3::LineReceiver::Event event = bytebang_s3::LineReceiver::Event::MORE;
        for (const char ch : invalid) event = receiver.push(ch);
        assert(event == bytebang_s3::LineReceiver::Event::INVALID);
    }
    receiver.reset();
    receiver.push(static_cast<char>(0xff));
    assert(receiver.push('\n') == bytebang_s3::LineReceiver::Event::INVALID);
    std::puts("BYTEBANG S3 command bounds and framing: PASS");
}
