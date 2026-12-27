#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "driver/usb_serial_jtag.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/*
 * One-shot, radio-off USB Serial/JTAG TX benchmark.
 * The host must send one exact START line before the benchmark runs. This
 * program does not initialize Wi-Fi/PHY, receive RF, or accept bulk host data.
 */
#define USB_TX_RING_BYTES       (32u * 1024u)
#define USB_RX_RING_BYTES       256u /* bounded one-shot START command only */
#define USB_WRITE_TIMEOUT_MS    500u
#define USB_DRAIN_TIMEOUT_MS    12000u
#define USB_CONNECT_SETTLE_MS   500u
#define USB_START_TIMEOUT_MS    15000u
#define USB_READY_INTERVAL_MS   200u
#define FRAME_COUNT             250u
#define FRAME_PAYLOAD_BYTES     4096u
#define HEADER_BYTES            32u
#define FRAME_HEADER_BYTES      16u
#define RECEIPT_BYTES           56u
#define RUN_ID                  0x20261205u

#define PAYLOAD_TOTAL_BYTES (FRAME_COUNT * FRAME_PAYLOAD_BYTES)
#define FRAME_WIRE_BYTES    (FRAME_HEADER_BYTES + FRAME_PAYLOAD_BYTES)
#define BULK_WIRE_BYTES     (HEADER_BYTES + FRAME_COUNT * FRAME_WIRE_BYTES)

static uint8_t payload[FRAME_PAYLOAD_BYTES];
static uint8_t frame[FRAME_WIRE_BYTES];

static void put_u32le(uint8_t *dst, uint32_t value)
{
    dst[0] = (uint8_t)value;
    dst[1] = (uint8_t)(value >> 8);
    dst[2] = (uint8_t)(value >> 16);
    dst[3] = (uint8_t)(value >> 24);
}

static void put_u64le(uint8_t *dst, uint64_t value)
{
    put_u32le(dst, (uint32_t)value);
    put_u32le(dst + 4, (uint32_t)(value >> 32));
}

static uint32_t crc32_ieee(const uint8_t *data, size_t size)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < size; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit) {
            const uint32_t mask = 0u - (crc & 1u);
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~crc;
}

static bool wait_for_explicit_start(void)
{
    static const uint8_t expected[] = {'S', 'T', 'A', 'R', 'T', '\n'};
    static const char ready[] = "S3TXREADY1 run=0x20261205 frames=250 payload=4096\n";
    static const char begin[] = "S3TXBEGIN1 run=0x20261205\n";
    uint8_t command[sizeof(expected)];
    size_t received = 0;
    const int64_t deadline = esp_timer_get_time() + (int64_t)USB_START_TIMEOUT_MS * 1000;
    int64_t next_ready_us = 0;

    while (received < sizeof(command) && esp_timer_get_time() < deadline) {
        if (!usb_serial_jtag_is_connected()) {
            return false;
        }
        const int64_t now = esp_timer_get_time();
        if (now >= next_ready_us) {
            if (usb_serial_jtag_write_bytes(ready, sizeof(ready) - 1,
                                            pdMS_TO_TICKS(USB_WRITE_TIMEOUT_MS)) !=
                (int)(sizeof(ready) - 1)) {
                return false;
            }
            next_ready_us = esp_timer_get_time() + (int64_t)USB_READY_INTERVAL_MS * 1000;
        }
        const int count = usb_serial_jtag_read_bytes(
            command + received, sizeof(command) - received, pdMS_TO_TICKS(100));
        if (count < 0) {
            return false;
        }
        received += (size_t)count;
    }
    if (received != sizeof(expected) || memcmp(command, expected, sizeof(expected)) != 0
            || !usb_serial_jtag_is_connected()) {
        return false;
    }

    /* Drain repeated READY records before the host switches to binary mode. */
    if (usb_serial_jtag_wait_tx_done(pdMS_TO_TICKS(1000)) != ESP_OK) {
        return false;
    }
    if (usb_serial_jtag_write_bytes(begin, sizeof(begin) - 1,
                                    pdMS_TO_TICKS(USB_WRITE_TIMEOUT_MS)) !=
        (int)(sizeof(begin) - 1)) {
        return false;
    }
    return usb_serial_jtag_wait_tx_done(pdMS_TO_TICKS(1000)) == ESP_OK
        && usb_serial_jtag_is_connected();
}

static void make_header(uint8_t out[HEADER_BYTES])
{
    memset(out, 0, HEADER_BYTES);
    memcpy(out, "S3USBTX1", 8);
    put_u32le(out + 8, 1u);
    put_u32le(out + 12, RUN_ID);
    put_u32le(out + 16, FRAME_COUNT);
    put_u32le(out + 20, FRAME_PAYLOAD_BYTES);
    put_u32le(out + 24, PAYLOAD_TOTAL_BYTES);
    put_u32le(out + 28, BULK_WIRE_BYTES);
}

static bool send_record(const uint8_t *record, size_t size, uint64_t *write_call_us)
{
    if (!usb_serial_jtag_is_connected()) {
        return false;
    }
    const int64_t before = esp_timer_get_time();
    const int accepted = usb_serial_jtag_write_bytes(
        record, size, pdMS_TO_TICKS(USB_WRITE_TIMEOUT_MS));
    *write_call_us += (uint64_t)(esp_timer_get_time() - before);
    return accepted == (int)size && usb_serial_jtag_is_connected();
}

static void wait_forever(void)
{
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

static void send_completion_receipt(uint32_t status, uint32_t frames_sent,
                                    uint64_t producer_us, uint64_t write_call_us,
                                    uint64_t drain_us)
{
    uint8_t receipt[RECEIPT_BYTES] = {0};
    memcpy(receipt, "S3TXEND1", 8);
    put_u32le(receipt + 8, 1u);
    put_u32le(receipt + 12, status);
    put_u32le(receipt + 16, frames_sent);
    put_u32le(receipt + 20, PAYLOAD_TOTAL_BYTES);
    put_u32le(receipt + 24, BULK_WIRE_BYTES);
    put_u64le(receipt + 28, producer_us);
    put_u64le(receipt + 36, write_call_us);
    put_u64le(receipt + 44, drain_us);
    put_u32le(receipt + 52, crc32_ieee(receipt, 52));

    /* This small out-of-band control record reports the one final drain wait.
     * It is excluded from bulk goodput and from the single wait_tx_done call.
     * The host validates receipt and CRC; no second flush/wait is performed. */
    if (usb_serial_jtag_is_connected()) {
        (void)usb_serial_jtag_write_bytes(receipt, sizeof(receipt),
                                          pdMS_TO_TICKS(USB_WRITE_TIMEOUT_MS));
    }
}

void app_main(void)
{
    usb_serial_jtag_driver_config_t config = {
        .tx_buffer_size = USB_TX_RING_BYTES,
        .rx_buffer_size = USB_RX_RING_BYTES,
    };
    if (usb_serial_jtag_driver_install(&config) != ESP_OK) {
        wait_forever();
    }

    for (size_t i = 0; i < FRAME_PAYLOAD_BYTES; ++i) {
        const uint32_t x = (uint32_t)i;
        payload[i] = (uint8_t)(((x * 73u + (x >> 3) * 19u + 0x5Au) ^ (x >> 7)) & 0xFFu);
    }
    const uint32_t payload_crc = crc32_ieee(payload, sizeof(payload));
    memcpy(frame, "FRM1", 4);
    put_u32le(frame + 8, FRAME_PAYLOAD_BYTES);
    put_u32le(frame + 12, payload_crc);
    memcpy(frame + FRAME_HEADER_BYTES, payload, sizeof(payload));
    uint8_t header[HEADER_BYTES];
    make_header(header);

    /* USB enumeration alone never starts the bulk stream. A bounded exact
     * START line is required after the host deliberately opens this port. */
    while (!usb_serial_jtag_is_connected()) {
        vTaskDelay(pdMS_TO_TICKS(50));
    }
    vTaskDelay(pdMS_TO_TICKS(USB_CONNECT_SETTLE_MS));
    if (!usb_serial_jtag_is_connected() || !wait_for_explicit_start()) {
        wait_forever();
    }

    uint64_t write_call_us = 0;
    uint32_t frames_sent = 0;
    const int64_t producer_start = esp_timer_get_time();

    bool ok = send_record(header, sizeof(header), &write_call_us);
    for (uint32_t seq = 0; ok && seq < FRAME_COUNT; ++seq) {
        put_u32le(frame + 4, seq);
        ok = send_record(frame, sizeof(frame), &write_call_us);
        if (ok) {
            ++frames_sent;
        }
    }
    const uint64_t producer_us = (uint64_t)(esp_timer_get_time() - producer_start);

    uint64_t drain_us = 0;
    uint32_t status = ok ? 0u : 1u;
    if (ok) {
        const int64_t drain_start = esp_timer_get_time();
        const esp_err_t drain_result = usb_serial_jtag_wait_tx_done(
            pdMS_TO_TICKS(USB_DRAIN_TIMEOUT_MS));
        drain_us = (uint64_t)(esp_timer_get_time() - drain_start);
        if (drain_result != ESP_OK || !usb_serial_jtag_is_connected()) {
            status = 2u;
        }
    }

    send_completion_receipt(status, frames_sent, producer_us, write_call_us, drain_us);
    /* One run per boot: a disconnect cannot silently restart or resume output.
     * A fresh controlled test requires an operator reset and a new host session. */
    wait_forever();
}
