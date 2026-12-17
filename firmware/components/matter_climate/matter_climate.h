#pragma once

#include <cstdint>

#include "esphome/components/button/button.h"
#include "esphome/components/climate/climate.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/core/component.h"
#include "esphome/core/helpers.h"
#include "esphome/core/preferences.h"

namespace esphome::matter_climate {

enum class DeviceType : uint8_t { THERMOSTAT, ROOM_AIR_CONDITIONER };

// Requests coming from Matter controllers. Written on the Matter task, applied in loop().
struct PendingControl {
  bool has_system_mode{false};
  uint8_t system_mode{0};
  bool has_on_off{false};
  bool on_off{false};
  bool has_setpoint{false};
  int16_t setpoint{0};  // 0.01 °C
  bool has_fan{false};
  uint8_t fan_mode{0};          // Matter FanModeEnum
  int16_t fan_percent{-1};      // -1 = null
};

// Commissioning identity persisted in NVS so every device gets its own setup code.
struct SetupIdentity {
  uint32_t magic;
  uint32_t passcode;
  uint16_t discriminator;
  uint8_t salt[32];
} __attribute__((packed));

class MatterClimate : public Component {
 public:
  void set_climate(climate::Climate *climate) { this->climate_ = climate; }
  void set_device_type(DeviceType type) { this->device_type_ = type; }
  void set_passcode(uint32_t passcode) { this->fixed_passcode_ = passcode; }
  void set_discriminator(uint16_t discriminator) { this->fixed_discriminator_ = discriminator; }
  void set_outdoor_temperature_sensor(sensor::Sensor *sensor) { this->outdoor_sensor_ = sensor; }
  void set_pairing_code_text_sensor(text_sensor::TextSensor *s) { this->pairing_code_sensor_ = s; }
  void set_qr_code_text_sensor(text_sensor::TextSensor *s) { this->qr_code_sensor_ = s; }

  void setup() override;
  void loop() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::AFTER_WIFI; }

  void open_commissioning_window();
  void factory_reset();

  // Called on the Matter task.
  void queue_system_mode(uint8_t mode);
  void queue_on_off(bool on);
  void queue_setpoint(int16_t centi_celsius);
  void queue_fan(uint8_t fan_mode, int16_t percent);
  bool is_pushing() const { return this->pushing_; }
  void on_fabrics_changed() { this->codes_dirty_ = true; }

  const SetupIdentity &identity() const { return this->identity_; }

 protected:
  enum class State : uint8_t { WAIT_FOR_NETWORK, RUNNING, FAILED };

  void load_identity_();
  bool create_data_model_();
  bool start_matter_();
  void apply_pending_();
  void push_state_();
  void publish_codes_();

  climate::Climate *climate_{nullptr};
  sensor::Sensor *outdoor_sensor_{nullptr};
  text_sensor::TextSensor *pairing_code_sensor_{nullptr};
  text_sensor::TextSensor *qr_code_sensor_{nullptr};
  DeviceType device_type_{DeviceType::THERMOSTAT};
  uint32_t fixed_passcode_{0};
  uint16_t fixed_discriminator_{0xFFFF};

  SetupIdentity identity_{};
  ESPPreferenceObject identity_pref_;

  State state_{State::WAIT_FOR_NETWORK};
  uint32_t network_up_since_{0};
  uint16_t endpoint_id_{0};

  Mutex pending_lock_;
  PendingControl pending_{};
  bool pending_dirty_{false};

  // While a Matter write is in flight, the climate entity still reports the old state
  // until the unit acknowledges it; don't overwrite what the controller just set.
  uint32_t hold_push_until_{0};
  bool push_needed_{true};
  uint32_t last_push_{0};
  bool pushing_{false};
  bool codes_dirty_{true};

  climate::ClimateMode last_on_mode_{climate::CLIMATE_MODE_OFF};
};

class OpenCommissioningWindowButton : public button::Button, public Parented<MatterClimate> {
 protected:
  void press_action() override { this->parent_->open_commissioning_window(); }
};

class FactoryResetButton : public button::Button, public Parented<MatterClimate> {
 protected:
  void press_action() override { this->parent_->factory_reset(); }
};

}  // namespace esphome::matter_climate
