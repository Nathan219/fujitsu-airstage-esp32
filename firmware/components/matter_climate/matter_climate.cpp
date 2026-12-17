#include "matter_climate.h"

#include <cmath>
#include <cstring>

#include "esphome/components/network/util.h"
#include "esphome/core/application.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include <esp_netif.h>

#include <esp_matter.h>
#include <esp_matter_core.h>
#include <esp_matter_providers.h>

#include <app/clusters/fan-control-server/CodegenIntegration.h>
#include <app/server/Server.h>
#include <crypto/CHIPCryptoPAL.h>
#include <lib/support/Span.h>
#include <platform/CHIPDeviceLayer.h>
#include <platform/CommissionableDataProvider.h>
#include <setup_payload/OnboardingCodesUtil.h>
#include <setup_payload/SetupPayload.h>

namespace esphome::matter_climate {

static const char *const TAG = "matter_climate";

using namespace esp_matter;
using namespace chip::app::Clusters;
using chip::Protocols::InteractionModel::Status;
using SystemModeEnum = Thermostat::SystemModeEnum;
using FanModeEnum = FanControl::FanModeEnum;

static constexpr uint32_t IDENTITY_MAGIC = 0x4D545231;  // "MTR1"
static constexpr uint32_t PBKDF2_ITERATIONS = 1000;
static constexpr uint32_t PUSH_HOLD_MS = 6000;
static constexpr uint32_t RESYNC_INTERVAL_MS = 30000;
static constexpr uint32_t IPV6_WAIT_MS = 20000;

static MatterClimate *g_instance = nullptr;

// ---------------------------------------------------------------------------
// Commissioning data: per-device passcode, discriminator and SPAKE2+ salt from NVS.

class IdentityCommissionableDataProvider : public chip::DeviceLayer::CommissionableDataProvider {
 public:
  CHIP_ERROR init(const SetupIdentity &id) {
    this->passcode_ = id.passcode;
    this->discriminator_ = id.discriminator;
    memcpy(this->salt_, id.salt, sizeof(this->salt_));
    chip::Crypto::Spake2pVerifier verifier;
    ReturnErrorOnFailure(verifier.Generate(PBKDF2_ITERATIONS, chip::ByteSpan(this->salt_), this->passcode_));
    chip::MutableByteSpan out(this->verifier_);
    ReturnErrorOnFailure(verifier.Serialize(out));
    this->verifier_len_ = out.size();
    return CHIP_NO_ERROR;
  }

  CHIP_ERROR GetSetupDiscriminator(uint16_t &value) override {
    value = this->discriminator_;
    return CHIP_NO_ERROR;
  }
  CHIP_ERROR SetSetupDiscriminator(uint16_t) override { return CHIP_ERROR_NOT_IMPLEMENTED; }
  CHIP_ERROR GetSpake2pIterationCount(uint32_t &value) override {
    value = PBKDF2_ITERATIONS;
    return CHIP_NO_ERROR;
  }
  CHIP_ERROR GetSpake2pSalt(chip::MutableByteSpan &buf) override {
    return chip::CopySpanToMutableSpan(chip::ByteSpan(this->salt_), buf);
  }
  CHIP_ERROR GetSpake2pVerifier(chip::MutableByteSpan &buf, size_t &out_len) override {
    out_len = this->verifier_len_;
    return chip::CopySpanToMutableSpan(chip::ByteSpan(this->verifier_, this->verifier_len_), buf);
  }
  CHIP_ERROR GetSetupPasscode(uint32_t &value) override {
    value = this->passcode_;
    return CHIP_NO_ERROR;
  }
  CHIP_ERROR SetSetupPasscode(uint32_t) override { return CHIP_ERROR_NOT_IMPLEMENTED; }

 protected:
  uint32_t passcode_{0};
  uint16_t discriminator_{0};
  uint8_t salt_[32]{};
  uint8_t verifier_[chip::Crypto::kSpake2p_VerifierSerialized_Length]{};
  size_t verifier_len_{0};
};

static IdentityCommissionableDataProvider g_commissionable_data;

// ---------------------------------------------------------------------------
// Matter -> ESPHome. These run on the Matter task and only queue work for loop().

class FanDelegate : public FanControl::Delegate {
 public:
  Status HandleStep(FanControl::StepDirectionEnum, bool, bool) override { return Status::UnsupportedCommand; }

  void OnFanDriveStateChanged(const FanControl::FanDriveState &state) override {
    if (g_instance == nullptr || g_instance->is_pushing())
      return;
    int16_t percent = state.percentSetting.IsNull() ? -1 : state.percentSetting.Value();
    g_instance->queue_fan(chip::to_underlying(state.mode), percent);
  }
};

static FanDelegate g_fan_delegate;

static esp_err_t on_attribute_update(attribute::callback_type_t type, uint16_t endpoint_id, uint32_t cluster_id,
                                     uint32_t attribute_id, esp_matter_attr_val_t *val, void *priv_data) {
  if (type != attribute::POST_UPDATE || g_instance == nullptr || g_instance->is_pushing() || endpoint_id == 0)
    return ESP_OK;

  if (cluster_id == Thermostat::Id) {
    switch (attribute_id) {
      case Thermostat::Attributes::SystemMode::Id:
        g_instance->queue_system_mode(val->val.u8);
        break;
      case Thermostat::Attributes::OccupiedHeatingSetpoint::Id:
      case Thermostat::Attributes::OccupiedCoolingSetpoint::Id:
        g_instance->queue_setpoint(val->val.i16);
        break;
      default:
        break;
    }
  } else if (cluster_id == OnOff::Id && attribute_id == OnOff::Attributes::OnOff::Id) {
    g_instance->queue_on_off(val->val.b);
  }
  return ESP_OK;
}

static esp_err_t on_identify(identification::callback_type_t type, uint16_t endpoint_id, uint8_t effect_id,
                             uint8_t effect_variant, void *priv_data) {
  ESP_LOGI(TAG, "Identify request on endpoint %u", endpoint_id);
  return ESP_OK;
}

static void on_matter_event(const ChipDeviceEvent *event, intptr_t arg) {
  using namespace chip::DeviceLayer;
  switch (event->Type) {
    case DeviceEventType::kCommissioningComplete:
      ESP_LOGI(TAG, "Commissioning complete");
      break;
    case DeviceEventType::kFailSafeTimerExpired:
      ESP_LOGW(TAG, "Commissioning failed: fail-safe timer expired");
      break;
    case DeviceEventType::kCommissioningWindowOpened:
      ESP_LOGI(TAG, "Commissioning window opened");
      break;
    case DeviceEventType::kCommissioningWindowClosed:
      ESP_LOGI(TAG, "Commissioning window closed");
      break;
    case DeviceEventType::kFabricRemoved:
    case DeviceEventType::kFabricCommitted:
    case DeviceEventType::kFabricUpdated:
      if (g_instance != nullptr)
        g_instance->on_fabrics_changed();
      break;
    default:
      break;
  }
}

// ---------------------------------------------------------------------------
// Mapping helpers

static int16_t to_centi(float celsius) { return static_cast<int16_t>(lroundf(celsius * 100.0f)); }

static bool matter_auto_uses_heat_cool(const climate::ClimateTraits &traits) {
  return traits.supports_mode(climate::CLIMATE_MODE_HEAT_COOL);
}

static uint8_t system_mode_from_climate(climate::ClimateMode mode) {
  switch (mode) {
    case climate::CLIMATE_MODE_HEAT_COOL:
    case climate::CLIMATE_MODE_AUTO:
      return chip::to_underlying(SystemModeEnum::kAuto);
    case climate::CLIMATE_MODE_COOL:
      return chip::to_underlying(SystemModeEnum::kCool);
    case climate::CLIMATE_MODE_HEAT:
      return chip::to_underlying(SystemModeEnum::kHeat);
    case climate::CLIMATE_MODE_FAN_ONLY:
      return chip::to_underlying(SystemModeEnum::kFanOnly);
    case climate::CLIMATE_MODE_DRY:
      return chip::to_underlying(SystemModeEnum::kDry);
    case climate::CLIMATE_MODE_OFF:
    default:
      return chip::to_underlying(SystemModeEnum::kOff);
  }
}

static optional<climate::ClimateMode> climate_mode_from_system_mode(uint8_t mode, const climate::ClimateTraits &traits) {
  optional<climate::ClimateMode> result;
  switch (static_cast<SystemModeEnum>(mode)) {
    case SystemModeEnum::kOff:
      result = climate::CLIMATE_MODE_OFF;
      break;
    case SystemModeEnum::kAuto:
      result = matter_auto_uses_heat_cool(traits) ? climate::CLIMATE_MODE_HEAT_COOL : climate::CLIMATE_MODE_AUTO;
      break;
    case SystemModeEnum::kCool:
    case SystemModeEnum::kPrecooling:
      result = climate::CLIMATE_MODE_COOL;
      break;
    case SystemModeEnum::kHeat:
    case SystemModeEnum::kEmergencyHeat:
      result = climate::CLIMATE_MODE_HEAT;
      break;
    case SystemModeEnum::kFanOnly:
      result = climate::CLIMATE_MODE_FAN_ONLY;
      break;
    case SystemModeEnum::kDry:
      result = climate::CLIMATE_MODE_DRY;
      break;
    default:
      break;
  }
  if (result.has_value() && !traits.supports_mode(*result))
    return {};
  return result;
}

// Matter has Low/Medium/High; the bottom of the percent range maps to QUIET where supported.
static climate::ClimateFanMode fan_from_percent(uint8_t percent, const climate::ClimateTraits &traits) {
  if (percent < 25 && traits.supports_fan_mode(climate::CLIMATE_FAN_QUIET))
    return climate::CLIMATE_FAN_QUIET;
  if (percent < 50)
    return climate::CLIMATE_FAN_LOW;
  if (percent < 80)
    return climate::CLIMATE_FAN_MEDIUM;
  return climate::CLIMATE_FAN_HIGH;
}

static int16_t percent_from_fan(climate::ClimateFanMode fan) {
  switch (fan) {
    case climate::CLIMATE_FAN_QUIET:
      return 15;
    case climate::CLIMATE_FAN_LOW:
      return 33;
    case climate::CLIMATE_FAN_MEDIUM:
      return 66;
    case climate::CLIMATE_FAN_HIGH:
      return 100;
    default:
      return -1;
  }
}

static bool attr_report(uint16_t endpoint, uint32_t cluster, uint32_t attribute, esp_matter_attr_val_t val) {
  esp_err_t err = attribute::report(endpoint, cluster, attribute, &val);
  if (err != ESP_OK) {
    ESP_LOGW(TAG, "Report 0x%04" PRIX32 "/0x%04" PRIX32 " failed: %s", cluster, attribute, esp_err_to_name(err));
    return false;
  }
  return true;
}

// ---------------------------------------------------------------------------

void MatterClimate::setup() {
  g_instance = this;
  this->load_identity_();
  if (!this->create_data_model_()) {
    this->state_ = State::FAILED;
    this->mark_failed();
    return;
  }

  this->climate_->add_on_state_callback([this](climate::Climate &) { this->push_needed_ = true; });
  if (this->outdoor_sensor_ != nullptr)
    this->outdoor_sensor_->add_on_state_callback([this](float) { this->push_needed_ = true; });
}

void MatterClimate::load_identity_() {
  this->identity_pref_ = global_preferences->make_preference<SetupIdentity>(fnv1_hash("matter_climate_identity"), true);
  SetupIdentity stored{};
  bool valid = this->identity_pref_.load(&stored) && stored.magic == IDENTITY_MAGIC &&
               chip::SetupPayload::IsValidSetupPIN(stored.passcode) && stored.discriminator <= 0xFFF;

  if (!valid) {
    stored.magic = IDENTITY_MAGIC;
    do {
      stored.passcode = random_uint32() % 99999998u + 1u;
    } while (!chip::SetupPayload::IsValidSetupPIN(stored.passcode));
    stored.discriminator = random_uint32() & 0xFFF;
    random_bytes(stored.salt, sizeof(stored.salt));
  }

  bool changed = !valid;
  if (this->fixed_passcode_ != 0 && stored.passcode != this->fixed_passcode_) {
    stored.passcode = this->fixed_passcode_;
    changed = true;
  }
  if (this->fixed_discriminator_ <= 0xFFF && stored.discriminator != this->fixed_discriminator_) {
    stored.discriminator = this->fixed_discriminator_;
    changed = true;
  }
  if (changed) {
    this->identity_pref_.save(&stored);
    global_preferences->sync();
  }
  this->identity_ = stored;
}

bool MatterClimate::create_data_model_() {
  const climate::ClimateTraits traits = this->climate_->get_traits();
  const bool can_heat = traits.supports_mode(climate::CLIMATE_MODE_HEAT);
  const bool can_cool = traits.supports_mode(climate::CLIMATE_MODE_COOL);
  const bool can_auto =
      can_heat && can_cool &&
      (traits.supports_mode(climate::CLIMATE_MODE_HEAT_COOL) || traits.supports_mode(climate::CLIMATE_MODE_AUTO));
  if (!can_heat && !can_cool) {
    ESP_LOGE(TAG, "Climate entity supports neither heat nor cool; Matter thermostat needs one");
    return false;
  }

  const int16_t min_sp = to_centi(traits.get_visual_min_temperature());
  const int16_t max_sp = to_centi(traits.get_visual_max_temperature());
  const int16_t initial_sp = std::max(min_sp, std::min<int16_t>(max_sp, 2200));

  node::config_t node_config;
  strncpy(node_config.root_node.basic_information.node_label, App.get_friendly_name().c_str(),
          sizeof(node_config.root_node.basic_information.node_label) - 1);
  node_t *node = node::create(&node_config, on_attribute_update, on_identify);
  if (node == nullptr) {
    ESP_LOGE(TAG, "Failed to create Matter node");
    return false;
  }

  cluster::thermostat::config_t thermostat_config;
  thermostat_config.local_temperature = nullable<int16_t>();
  thermostat_config.system_mode = chip::to_underlying(SystemModeEnum::kOff);
  thermostat_config.features.heating.occupied_heating_setpoint = initial_sp;
  thermostat_config.features.cooling.occupied_cooling_setpoint = initial_sp;
  // The unit has a single target temperature, so both setpoints mirror it and may be equal.
  thermostat_config.features.auto_mode.min_setpoint_dead_band = 0;
  uint32_t features = 0;
  if (can_heat)
    features |= cluster::thermostat::feature::heating::get_id();
  if (can_cool)
    features |= cluster::thermostat::feature::cooling::get_id();
  if (can_auto)
    features |= cluster::thermostat::feature::auto_mode::get_id();
  thermostat_config.feature_flags = features;
  if (can_heat && can_cool) {
    thermostat_config.control_sequence_of_operation =
        chip::to_underlying(Thermostat::ControlSequenceOfOperationEnum::kCoolingAndHeating);
  } else if (can_cool) {
    thermostat_config.control_sequence_of_operation =
        chip::to_underlying(Thermostat::ControlSequenceOfOperationEnum::kCoolingOnly);
  } else {
    thermostat_config.control_sequence_of_operation =
        chip::to_underlying(Thermostat::ControlSequenceOfOperationEnum::kHeatingOnly);
  }

  endpoint_t *ep;
  if (this->device_type_ == DeviceType::ROOM_AIR_CONDITIONER) {
    endpoint::room_air_conditioner::config_t config;
    config.on_off.on_off = false;
    config.thermostat = thermostat_config;
    ep = endpoint::room_air_conditioner::create(node, &config, ENDPOINT_FLAG_NONE, nullptr);
  } else {
    endpoint::thermostat::config_t config;
    config.thermostat = thermostat_config;
    ep = endpoint::thermostat::create(node, &config, ENDPOINT_FLAG_NONE, nullptr);
  }
  if (ep == nullptr) {
    ESP_LOGE(TAG, "Failed to create Matter endpoint");
    return false;
  }
  this->endpoint_id_ = endpoint::get_id(ep);

  cluster_t *thermostat = cluster::get(ep, Thermostat::Id);
  namespace tattr = cluster::thermostat::attribute;
  if (can_heat) {
    tattr::create_abs_min_heat_setpoint_limit(thermostat, min_sp);
    tattr::create_abs_max_heat_setpoint_limit(thermostat, max_sp);
    tattr::create_min_heat_setpoint_limit(thermostat, min_sp);
    tattr::create_max_heat_setpoint_limit(thermostat, max_sp);
  }
  if (can_cool) {
    tattr::create_abs_min_cool_setpoint_limit(thermostat, min_sp);
    tattr::create_abs_max_cool_setpoint_limit(thermostat, max_sp);
    tattr::create_min_cool_setpoint_limit(thermostat, min_sp);
    tattr::create_max_cool_setpoint_limit(thermostat, max_sp);
  }
  tattr::create_thermostat_running_state(thermostat, 0);
  tattr::create_thermostat_running_mode(thermostat, chip::to_underlying(Thermostat::ThermostatRunningModeEnum::kOff));
  if (this->outdoor_sensor_ != nullptr)
    tattr::create_outdoor_temperature(thermostat, nullable<int16_t>());

  if (traits.get_supports_fan_modes()) {
    cluster::fan_control::config_t fan_config;
    const bool fan_auto = traits.supports_fan_mode(climate::CLIMATE_FAN_AUTO);
    fan_config.fan_mode_sequence = chip::to_underlying(fan_auto ? FanControl::FanModeSequenceEnum::kOffLowMedHighAuto
                                                                : FanControl::FanModeSequenceEnum::kOffLowMedHigh);
    fan_config.fan_mode = chip::to_underlying(FanModeEnum::kOff);
    fan_config.percent_setting = nullable<uint8_t>(0);
    cluster::fan_control::create(ep, &fan_config, CLUSTER_FLAG_SERVER);
  }
  return true;
}

bool MatterClimate::start_matter_() {
  CHIP_ERROR chip_err = g_commissionable_data.init(this->identity_);
  if (chip_err != CHIP_NO_ERROR) {
    ESP_LOGE(TAG, "SPAKE2+ verifier generation failed: %" CHIP_ERROR_FORMAT, chip_err.Format());
    return false;
  }
  set_custom_commissionable_data_provider(&g_commissionable_data);

  esp_err_t err = esp_matter::start(on_matter_event);
  if (err != ESP_OK) {
    if (!esp_matter::is_started()) {
      ESP_LOGE(TAG, "esp_matter::start failed: %s", esp_err_to_name(err));
      return false;
    }
    ESP_LOGW(TAG, "Matter started with a warning: %s", esp_err_to_name(err));
  }

  lock::ScopedChipStackLock lock(portMAX_DELAY);
  // ESPHome owns the Wi-Fi connection; Matter only observes it.
  chip_err = chip::DeviceLayer::ConnectivityMgr().SetWiFiStationMode(
      chip::DeviceLayer::ConnectivityManager::kWiFiStationMode_ApplicationControlled);
  if (chip_err != CHIP_NO_ERROR)
    ESP_LOGW(TAG, "Could not hand Wi-Fi control to ESPHome: %" CHIP_ERROR_FORMAT, chip_err.Format());
  FanControl::SetDefaultDelegate(this->endpoint_id_, &g_fan_delegate);
  return true;
}

static bool has_ipv6_link_local() {
  esp_netif_t *netif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
  if (netif == nullptr)
    return false;
  esp_ip6_addr_t ip6;
  return esp_netif_get_ip6_linklocal(netif, &ip6) == ESP_OK;
}

void MatterClimate::loop() {
  const uint32_t now = millis();

  if (this->state_ == State::WAIT_FOR_NETWORK) {
    if (!network::is_connected()) {
      this->network_up_since_ = 0;
      return;
    }
    if (this->network_up_since_ == 0)
      this->network_up_since_ = now;
    // Matter runs over IPv6; starting before the link-local address exists delays DNS-SD advertising.
    if (!has_ipv6_link_local() && now - this->network_up_since_ < IPV6_WAIT_MS)
      return;
    ESP_LOGI(TAG, "Network up, starting Matter");
    if (!this->start_matter_()) {
      this->state_ = State::FAILED;
      this->status_set_error(LOG_STR("Matter failed to start"));
      return;
    }
    this->state_ = State::RUNNING;
    this->push_needed_ = true;
  }
  if (this->state_ != State::RUNNING)
    return;

  this->apply_pending_();

  if (now - this->last_push_ > RESYNC_INTERVAL_MS)
    this->push_needed_ = true;
  if (this->push_needed_ && static_cast<int32_t>(now - this->hold_push_until_) >= 0)
    this->push_state_();

  if (this->codes_dirty_)
    this->publish_codes_();
}

void MatterClimate::queue_system_mode(uint8_t mode) {
  LockGuard guard(this->pending_lock_);
  this->pending_.has_system_mode = true;
  this->pending_.system_mode = mode;
  this->pending_dirty_ = true;
}

void MatterClimate::queue_on_off(bool on) {
  LockGuard guard(this->pending_lock_);
  this->pending_.has_on_off = true;
  this->pending_.on_off = on;
  this->pending_dirty_ = true;
}

void MatterClimate::queue_setpoint(int16_t centi_celsius) {
  LockGuard guard(this->pending_lock_);
  this->pending_.has_setpoint = true;
  this->pending_.setpoint = centi_celsius;
  this->pending_dirty_ = true;
}

void MatterClimate::queue_fan(uint8_t fan_mode, int16_t percent) {
  LockGuard guard(this->pending_lock_);
  this->pending_.has_fan = true;
  this->pending_.fan_mode = fan_mode;
  this->pending_.fan_percent = percent;
  this->pending_dirty_ = true;
}

void MatterClimate::apply_pending_() {
  PendingControl req;
  {
    LockGuard guard(this->pending_lock_);
    if (!this->pending_dirty_)
      return;
    req = this->pending_;
    this->pending_ = PendingControl{};
    this->pending_dirty_ = false;
  }

  const climate::ClimateTraits traits = this->climate_->get_traits();
  auto call = this->climate_->make_call();
  bool any = false;
  optional<climate::ClimateMode> new_mode;

  if (req.has_system_mode) {
    new_mode = climate_mode_from_system_mode(req.system_mode, traits);
    if (!new_mode.has_value()) {
      ESP_LOGW(TAG, "Matter requested unsupported system mode %u", req.system_mode);
    } else if (this->device_type_ == DeviceType::ROOM_AIR_CONDITIONER && *new_mode != climate::CLIMATE_MODE_OFF &&
               this->climate_->mode == climate::CLIMATE_MODE_OFF && !(req.has_on_off && req.on_off)) {
      // A Room Air Conditioner keeps its mode while switched off; only remember it.
      this->last_on_mode_ = *new_mode;
      new_mode.reset();
    }
  }
  if (req.has_on_off) {
    if (!req.on_off) {
      new_mode = climate::CLIMATE_MODE_OFF;
    } else if (!new_mode.has_value() && this->climate_->mode == climate::CLIMATE_MODE_OFF) {
      climate::ClimateMode resume = this->last_on_mode_;
      if (resume == climate::CLIMATE_MODE_OFF || !traits.supports_mode(resume))
        resume = matter_auto_uses_heat_cool(traits) ? climate::CLIMATE_MODE_HEAT_COOL : climate::CLIMATE_MODE_AUTO;
      if (traits.supports_mode(resume))
        new_mode = resume;
    }
  }

  if (req.has_fan) {
    auto fan_mode = static_cast<FanModeEnum>(req.fan_mode);
    if (fan_mode == FanModeEnum::kOff) {
      new_mode = climate::CLIMATE_MODE_OFF;
    } else {
      optional<climate::ClimateFanMode> fan;
      if (fan_mode == FanModeEnum::kAuto || fan_mode == FanModeEnum::kSmart) {
        if (traits.supports_fan_mode(climate::CLIMATE_FAN_AUTO))
          fan = climate::CLIMATE_FAN_AUTO;
      } else if (req.fan_percent > 0) {
        fan = fan_from_percent(req.fan_percent, traits);
      } else if (fan_mode == FanModeEnum::kLow) {
        fan = climate::CLIMATE_FAN_LOW;
      } else if (fan_mode == FanModeEnum::kMedium) {
        fan = climate::CLIMATE_FAN_MEDIUM;
      } else {
        fan = climate::CLIMATE_FAN_HIGH;
      }
      if (fan.has_value() && traits.supports_fan_mode(*fan)) {
        call.set_fan_mode(*fan);
        any = true;
      }
    }
  }

  if (new_mode.has_value() && *new_mode != this->climate_->mode) {
    call.set_mode(*new_mode);
    any = true;
  }

  if (req.has_setpoint) {
    float target = req.setpoint / 100.0f;
    target = std::max(traits.get_visual_min_temperature(), std::min(traits.get_visual_max_temperature(), target));
    call.set_target_temperature(target);
    any = true;
  }

  if (any) {
    ESP_LOGD(TAG, "Applying Matter request");
    call.perform();
  }
  this->hold_push_until_ = millis() + PUSH_HOLD_MS;
  this->push_needed_ = true;
}

void MatterClimate::push_state_() {
  this->push_needed_ = false;
  this->last_push_ = millis();

  const climate::Climate &c = *this->climate_;
  const climate::ClimateTraits traits = this->climate_->get_traits();
  const uint16_t ep = this->endpoint_id_;
  const bool is_on = c.mode != climate::CLIMATE_MODE_OFF;
  if (is_on)
    this->last_on_mode_ = c.mode;

  lock::ScopedChipStackLock lock(portMAX_DELAY);
  this->pushing_ = true;

  nullable<int16_t> local;
  if (!std::isnan(c.current_temperature))
    local = to_centi(c.current_temperature);
  attr_report(ep, Thermostat::Id, Thermostat::Attributes::LocalTemperature::Id, esp_matter_nullable_int16(local));

  if (this->outdoor_sensor_ != nullptr) {
    nullable<int16_t> outdoor;
    if (this->outdoor_sensor_->has_state() && !std::isnan(this->outdoor_sensor_->state))
      outdoor = to_centi(this->outdoor_sensor_->state);
    attr_report(ep, Thermostat::Id, Thermostat::Attributes::OutdoorTemperature::Id, esp_matter_nullable_int16(outdoor));
  }

  if (!std::isnan(c.target_temperature)) {
    const int16_t sp = to_centi(c.target_temperature);
    if (traits.supports_mode(climate::CLIMATE_MODE_HEAT))
      attr_report(ep, Thermostat::Id, Thermostat::Attributes::OccupiedHeatingSetpoint::Id, esp_matter_int16(sp));
    if (traits.supports_mode(climate::CLIMATE_MODE_COOL))
      attr_report(ep, Thermostat::Id, Thermostat::Attributes::OccupiedCoolingSetpoint::Id, esp_matter_int16(sp));
  }

  uint8_t system_mode = system_mode_from_climate(c.mode);
  if (this->device_type_ == DeviceType::ROOM_AIR_CONDITIONER) {
    attr_report(ep, OnOff::Id, OnOff::Attributes::OnOff::Id, esp_matter_bool(is_on));
    if (!is_on && this->last_on_mode_ != climate::CLIMATE_MODE_OFF)
      system_mode = system_mode_from_climate(this->last_on_mode_);
  }
  attr_report(ep, Thermostat::Id, Thermostat::Attributes::SystemMode::Id, esp_matter_enum8(system_mode));

  uint16_t running_state = 0;
  uint8_t running_mode = chip::to_underlying(Thermostat::ThermostatRunningModeEnum::kOff);
  switch (c.action) {
    case climate::CLIMATE_ACTION_HEATING:
      running_state = chip::to_underlying(Thermostat::RelayStateBitmap::kHeat);
      running_mode = chip::to_underlying(Thermostat::ThermostatRunningModeEnum::kHeat);
      break;
    case climate::CLIMATE_ACTION_COOLING:
    case climate::CLIMATE_ACTION_DRYING:
      running_state = chip::to_underlying(Thermostat::RelayStateBitmap::kCool);
      running_mode = chip::to_underlying(Thermostat::ThermostatRunningModeEnum::kCool);
      break;
    case climate::CLIMATE_ACTION_FAN:
      running_state = chip::to_underlying(Thermostat::RelayStateBitmap::kFan);
      break;
    default:
      break;
  }
  if (running_state != 0 && is_on)
    running_state |= chip::to_underlying(Thermostat::RelayStateBitmap::kFan);
  attr_report(ep, Thermostat::Id, Thermostat::Attributes::ThermostatRunningState::Id,
              esp_matter_bitmap16(running_state));
  attr_report(ep, Thermostat::Id, Thermostat::Attributes::ThermostatRunningMode::Id, esp_matter_enum8(running_mode));

  if (FanControlCluster *fan = FanControl::FindClusterOnEndpoint(ep)) {
    if (!is_on) {
      fan->SetFanMode(FanModeEnum::kOff);
    } else if (c.fan_mode.has_value()) {
      if (*c.fan_mode == climate::CLIMATE_FAN_AUTO) {
        fan->SetFanMode(FanModeEnum::kAuto);
      } else {
        int16_t percent = percent_from_fan(*c.fan_mode);
        if (percent > 0) {
          fan->SetPercentSetting(chip::app::DataModel::MakeNullable(static_cast<chip::Percent>(percent)));
          fan->SetPercentCurrent(static_cast<chip::Percent>(percent));
        }
      }
    }
  }

  this->pushing_ = false;
}

void MatterClimate::publish_codes_() {
  this->codes_dirty_ = false;
  char manual[32] = {};
  char qr[128] = {};
  uint8_t fabrics = 0;
  {
    lock::ScopedChipStackLock lock(portMAX_DELAY);
    chip::RendezvousInformationFlags flags(chip::RendezvousInformationFlag::kOnNetwork);
    chip::MutableCharSpan manual_span(manual, sizeof(manual) - 1);
    if (GetManualPairingCode(manual_span, flags) == CHIP_NO_ERROR)
      manual[manual_span.size()] = '\0';
    chip::MutableCharSpan qr_span(qr, sizeof(qr) - 1);
    if (GetQRCode(qr_span, flags) == CHIP_NO_ERROR)
      qr[qr_span.size()] = '\0';
    fabrics = chip::Server::GetInstance().GetFabricTable().FabricCount();
  }

  ESP_LOGI(TAG, "Matter fabrics: %u", fabrics);
  ESP_LOGI(TAG, "Manual pairing code: %s", manual);
  ESP_LOGI(TAG, "QR code: %s", qr);
  if (fabrics == 0)
    ESP_LOGI(TAG, "QR code image: https://project-chip.github.io/connectedhomeip/qrcode.html?data=%s", qr);

  if (this->pairing_code_sensor_ != nullptr)
    this->pairing_code_sensor_->publish_state(manual);
  if (this->qr_code_sensor_ != nullptr)
    this->qr_code_sensor_->publish_state(qr);
}

void MatterClimate::open_commissioning_window() {
  if (this->state_ != State::RUNNING) {
    ESP_LOGW(TAG, "Matter is not running yet");
    return;
  }
  lock::ScopedChipStackLock lock(portMAX_DELAY);
  auto &manager = chip::Server::GetInstance().GetCommissioningWindowManager();
  if (manager.IsCommissioningWindowOpen()) {
    ESP_LOGI(TAG, "Commissioning window is already open");
    return;
  }
  CHIP_ERROR err = manager.OpenBasicCommissioningWindow(chip::System::Clock::Seconds32(15 * 60));
  if (err != CHIP_NO_ERROR) {
    ESP_LOGW(TAG, "Opening commissioning window failed: %" CHIP_ERROR_FORMAT, err.Format());
  } else {
    this->codes_dirty_ = true;
  }
}

void MatterClimate::factory_reset() {
  if (this->state_ != State::RUNNING) {
    ESP_LOGW(TAG, "Matter is not running yet");
    return;
  }
  ESP_LOGW(TAG, "Removing all Matter fabrics and restarting");
  esp_matter::factory_reset();
}

void MatterClimate::dump_config() {
  ESP_LOGCONFIG(TAG,
                "Matter climate:\n"
                "  Device type: %s\n"
                "  Endpoint: %u\n"
                "  Discriminator: %u\n"
                "  Passcode: %08" PRIu32,
                this->device_type_ == DeviceType::ROOM_AIR_CONDITIONER ? "Room Air Conditioner" : "Thermostat",
                this->endpoint_id_, this->identity_.discriminator, this->identity_.passcode);
  LOG_TEXT_SENSOR("  ", "Pairing code", this->pairing_code_sensor_);
  LOG_TEXT_SENSOR("  ", "QR code", this->qr_code_sensor_);
}

}  // namespace esphome::matter_climate
