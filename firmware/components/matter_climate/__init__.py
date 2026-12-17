"""Expose an ESPHome climate entity as a Matter device, alongside the native API.

ESPHome keeps owning Wi-Fi; Matter runs on the same connection and is
commissioned on-network (no Bluetooth), using Espressif's esp_matter SDK.
"""

import esphome.codegen as cg
from esphome.components import button, climate, network, sensor, text_sensor
from esphome.components.esp32 import (
    add_idf_component,
    add_idf_sdkconfig_option,
    include_builtin_idf_component,
    require_mbedtls_ecp,
    require_mbedtls_tls_extras,
    require_vfs_select,
)
import esphome.config_validation as cv
from esphome.const import (
    CONF_ID,
    ENTITY_CATEGORY_CONFIG,
    ENTITY_CATEGORY_DIAGNOSTIC,
    ICON_RESTART_ALERT,
)
from esphome.core import CORE

CODEOWNERS = []
DEPENDENCIES = ["esp32", "wifi"]
AUTO_LOAD = ["button", "network", "sensor", "text_sensor"]

ESP_MATTER_VERSION = "1.6.1"

CONF_CLIMATE_ID = "climate_id"
CONF_DEVICE_TYPE = "device_type"
CONF_PASSCODE = "passcode"
CONF_DISCRIMINATOR = "discriminator"
CONF_OUTDOOR_TEMPERATURE_SENSOR = "outdoor_temperature_sensor"
CONF_PAIRING_CODE = "pairing_code"
CONF_QR_CODE = "qr_code"
CONF_OPEN_COMMISSIONING_WINDOW = "open_commissioning_window"
CONF_FACTORY_RESET = "factory_reset"

matter_climate_ns = cg.esphome_ns.namespace("matter_climate")
MatterClimate = matter_climate_ns.class_("MatterClimate", cg.Component)
DeviceType = matter_climate_ns.enum("DeviceType", is_class=True)
OpenCommissioningWindowButton = matter_climate_ns.class_(
    "OpenCommissioningWindowButton", button.Button
)
FactoryResetButton = matter_climate_ns.class_("FactoryResetButton", button.Button)

DEVICE_TYPES = {
    "thermostat": DeviceType.THERMOSTAT,
    "room_air_conditioner": DeviceType.ROOM_AIR_CONDITIONER,
}

# Matter core spec 5.1.7.1: these setup passcodes are not allowed.
INVALID_PASSCODES = {
    0,
    11111111,
    22222222,
    33333333,
    44444444,
    55555555,
    66666666,
    77777777,
    88888888,
    99999999,
    12345678,
    87654321,
}


def validate_passcode(value):
    value = cv.int_range(min=1, max=99999998)(value)
    if value in INVALID_PASSCODES:
        raise cv.Invalid(f"{value} is not an allowed Matter setup passcode")
    return value


CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(MatterClimate),
            cv.Required(CONF_CLIMATE_ID): cv.use_id(climate.Climate),
            cv.Optional(CONF_DEVICE_TYPE, default="thermostat"): cv.enum(
                DEVICE_TYPES, lower=True
            ),
            cv.Optional(CONF_PASSCODE): validate_passcode,
            cv.Optional(CONF_DISCRIMINATOR): cv.int_range(min=0, max=0xFFF),
            cv.Optional(CONF_OUTDOOR_TEMPERATURE_SENSOR): cv.use_id(sensor.Sensor),
            cv.Optional(CONF_PAIRING_CODE): text_sensor.text_sensor_schema(
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                icon="mdi:numeric",
            ),
            cv.Optional(CONF_QR_CODE): text_sensor.text_sensor_schema(
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                icon="mdi:qrcode",
            ),
            cv.Optional(CONF_OPEN_COMMISSIONING_WINDOW): button.button_schema(
                OpenCommissioningWindowButton,
                entity_category=ENTITY_CATEGORY_CONFIG,
                icon="mdi:link-variant",
            ),
            cv.Optional(CONF_FACTORY_RESET): button.button_schema(
                FactoryResetButton,
                entity_category=ENTITY_CATEGORY_CONFIG,
                icon=ICON_RESTART_ALERT,
            ),
        }
    ).extend(cv.COMPONENT_SCHEMA),
    cv.only_on_esp32,
    cv.only_with_framework("esp-idf"),
    network.require_ipv6("matter_climate"),
)


def _configure_idf():
    add_idf_component(name="espressif/esp_matter", ref=ESP_MATTER_VERSION)
    # esp_matter links against the app component, which it assumes is called "main".
    cg.add_cmake_arg("EXECUTABLE_COMPONENT_NAME", "src")

    # esp_matter's CMakeLists REQUIRES these unconditionally; ESPHome excludes them by default.
    for name in (
        "bt",
        "console",
        "esp_eth",
        "esp_http_client",
        "esp-tls",
        "tcp_transport",
        "fatfs",
        "wear_levelling",
        "sdmmc",
        "openthread",
        "ieee802154",
        "esp_hal_ieee802154",
        "spiffs",
        "json",
        "protocomm",
        "protobuf-c",
        "esp_coex",
    ):
        include_builtin_idf_component(name)

    # Matter over Wi-Fi, commissioned over the network ESPHome already joined.
    add_idf_sdkconfig_option("CONFIG_ENABLE_CHIPOBLE", False)
    add_idf_sdkconfig_option("CONFIG_BT_ENABLED", False)
    add_idf_sdkconfig_option("CONFIG_ENABLE_WIFI_STATION", True)
    add_idf_sdkconfig_option("CONFIG_ENABLE_WIFI_AP", False)
    add_idf_sdkconfig_option("CONFIG_OPENTHREAD_ENABLED", False)
    add_idf_sdkconfig_option("CONFIG_ENABLE_MATTER_OVER_THREAD", False)
    add_idf_sdkconfig_option("CONFIG_ENABLE_OTA_REQUESTOR", False)
    add_idf_sdkconfig_option("CONFIG_ENABLE_CHIP_SHELL", False)
    add_idf_sdkconfig_option("CONFIG_CUSTOM_COMMISSIONABLE_DATA_PROVIDER", True)
    add_idf_sdkconfig_option("CONFIG_EXAMPLE_COMMISSIONABLE_DATA_PROVIDER", False)
    add_idf_sdkconfig_option("CONFIG_CHIP_DISCOVERY_TIMEOUT_SECS", 900)
    add_idf_sdkconfig_option("CONFIG_ESP_MATTER_MAX_DYNAMIC_ENDPOINT_COUNT", 2)

    # Matter's own minimal mDNS shares UDP 5353 with ESPHome's mdns component;
    # that only works when both sockets set SO_REUSEADDR, which the mdns
    # component does in its BSD-socket mode.
    add_idf_sdkconfig_option("CONFIG_USE_MINIMAL_MDNS", True)
    add_idf_sdkconfig_option("CONFIG_MDNS_NETWORKING_SOCKET", True)
    add_idf_sdkconfig_option("CONFIG_LWIP_SO_REUSE", True)
    add_idf_sdkconfig_option("CONFIG_LWIP_SO_REUSE_RXTOALL", True)
    require_vfs_select()

    add_idf_sdkconfig_option("CONFIG_LWIP_IPV6", True)
    add_idf_sdkconfig_option("CONFIG_LWIP_IPV6_AUTOCONFIG", True)
    add_idf_sdkconfig_option("CONFIG_LWIP_TCPIP_CORE_LOCKING", True)
    add_idf_sdkconfig_option("CONFIG_USE_TCPIP_CORE_LOCK_FOR_THREAD_SAFETY", True)

    require_mbedtls_ecp()
    require_mbedtls_tls_extras(["CONFIG_MBEDTLS_CCM_C"])
    add_idf_sdkconfig_option("CONFIG_MBEDTLS_HKDF_C", True)
    add_idf_sdkconfig_option("CONFIG_MBEDTLS_X509_CSR_WRITE_C", True)
    add_idf_sdkconfig_option("CONFIG_MBEDTLS_PK_WRITE_C", True)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)

    clim = await cg.get_variable(config[CONF_CLIMATE_ID])
    cg.add(var.set_climate(clim))
    cg.add(var.set_device_type(config[CONF_DEVICE_TYPE]))
    if CONF_PASSCODE in config:
        cg.add(var.set_passcode(config[CONF_PASSCODE]))
    if CONF_DISCRIMINATOR in config:
        cg.add(var.set_discriminator(config[CONF_DISCRIMINATOR]))
    if CONF_OUTDOOR_TEMPERATURE_SENSOR in config:
        sens = await cg.get_variable(config[CONF_OUTDOOR_TEMPERATURE_SENSOR])
        cg.add(var.set_outdoor_temperature_sensor(sens))
    if conf := config.get(CONF_PAIRING_CODE):
        sens = await text_sensor.new_text_sensor(conf)
        cg.add(var.set_pairing_code_text_sensor(sens))
    if conf := config.get(CONF_QR_CODE):
        sens = await text_sensor.new_text_sensor(conf)
        cg.add(var.set_qr_code_text_sensor(sens))
    if conf := config.get(CONF_OPEN_COMMISSIONING_WINDOW):
        btn = await button.new_button(conf)
        await cg.register_parented(btn, var)
    if conf := config.get(CONF_FACTORY_RESET):
        btn = await button.new_button(conf)
        await cg.register_parented(btn, var)

    if CORE.is_esp32:
        _configure_idf()
