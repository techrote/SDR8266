idf_component_register(
    SRCS "app.c" "../../../common/sri_pipeline.c" "../../../common/sri_wire.c" "../../../idf/sri_tasks.c"
    INCLUDE_DIRS "../../../common" "../../../idf"
    PRIV_REQUIRES esp_timer heap freertos esp_psram)
