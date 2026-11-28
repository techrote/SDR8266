#ifndef BYTEBANG_S3_PROTOCOL_LIMITS_H
#define BYTEBANG_S3_PROTOCOL_LIMITS_H
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace bytebang_s3 {
// Decimal uint32 only. scanf/strtoul sign/overflow ambiguity is not admitted.
inline bool parse_u32(const char *text, uint32_t &result) {
    if (!text || !*text) return false;
    uint32_t value = 0;
    for (const char *p = text; *p; ++p) {
        if (*p < '0' || *p > '9') return false;
        const uint32_t digit = static_cast<uint32_t>(*p - '0');
        if (value > (UINT32_MAX - digit) / 10U) return false;
        value = value * 10U + digit;
    }
    result = value;
    return true;
}
inline size_t tokens(const char *line, char *buffer, size_t capacity,
                     char **output, size_t maximum_tokens) {
    if (!line || std::strlen(line) >= capacity) return 0;
    std::strcpy(buffer, line);
    size_t count = 0;
    char *cursor = buffer;
    while (*cursor) {
        while (*cursor == ' ') ++cursor;
        if (!*cursor) break;
        if (count == maximum_tokens) return 0;
        output[count++] = cursor;
        while (*cursor && *cursor != ' ') ++cursor;
        if (*cursor) *cursor++ = '\0';
    }
    return count;
}
// Exact framing used by the USB command loop. CR is accepted only immediately
// before LF, never removed from the middle of a command.
class LineReceiver {
public:
    enum class Event { MORE, READY, INVALID };
    char text[160];
    size_t length;
    bool invalid, saw_cr;
    LineReceiver() { reset(); }
    void reset() { length = 0; invalid = false; saw_cr = false; text[0] = '\0'; }
    Event push(char value) {
        if (value == '\n') {
            text[length] = '\0';
            return invalid ? Event::INVALID : Event::READY;
        }
        if (value == '\r') {
            if (saw_cr) invalid = true;
            saw_cr = true;
        } else if (saw_cr || static_cast<unsigned char>(value) < 32
                   || static_cast<unsigned char>(value) > 126 || length >= sizeof(text) - 1) {
            invalid = true;
        } else if (!invalid) {
            text[length++] = value;
        }
        return Event::MORE;
    }
};
} // namespace bytebang_s3
#endif
