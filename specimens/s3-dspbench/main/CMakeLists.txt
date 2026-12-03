set(_sdk_sha "")
execute_process(
    COMMAND git -C "$ENV{IDF_PATH}" rev-parse HEAD
    OUTPUT_VARIABLE _sdk_sha
    OUTPUT_STRIP_TRAILING_WHITESPACE
    COMMAND_ERROR_IS_FATAL ANY
)
if(NOT _sdk_sha STREQUAL "b774170ff46c393eeb5e495ea37936038d3f4f4f")
    message(FATAL_ERROR "s3-dspbench is pinned to ESP-IDF 5.5.5 commit b774170")
endif()

set(_source_manifest "")
foreach(_path IN ITEMS
        "CMakeLists.txt"
        "main/CMakeLists.txt"
        "main/main.c"
        "sdkconfig.defaults"
        "partitions.csv"
        "build.ps1")
    set(_source_path "${CMAKE_CURRENT_LIST_DIR}/../${_path}")
    file(SHA256 "${_source_path}" _hash)
    string(APPEND _source_manifest "${_path}:${_hash}\n")
endforeach()
string(SHA256 _source_digest "${_source_manifest}")

idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES esp_driver_usb_serial_jtag esp_hw_support esp_rom esp_system spi_flash heap
)

target_compile_options(${COMPONENT_LIB} PRIVATE -O2 -fno-fast-math -ffp-contract=off)
target_compile_definitions(${COMPONENT_LIB} PRIVATE
    "S3DSPBENCH_SOURCE_DIGEST=\"${_source_digest}\"")
