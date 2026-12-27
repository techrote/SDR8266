cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# Build only this app and its declared dependencies. It has no Wi-Fi or PHY use.
idf_build_set_property(MINIMAL_BUILD ON)
project(s3_usb_driver_txbench)
