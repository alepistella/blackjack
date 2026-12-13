// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Composition root of the Blackjack additions to the base firmware.
/**
 * Included by the sketch after the headers of Waveshare: it is the only
 * file of ours that names their variables and functions. It builds the eight
 * machines, gives them what they need of the reference by pointer, and
 * defines the functions declared in bj_hooks.hpp.
 */

#ifndef BLACKJACK_BASE_FW__BJ_BLACKJACK_HPP_
#define BLACKJACK_BASE_FW__BJ_BLACKJACK_HPP_

#include <Arduino.h>
#include <esp_random.h>
#include <inttypes.h>

#include "bj_battery.hpp"
#include "bj_calibrator.hpp"
#include "bj_diagnostics.hpp"
#include "bj_display_turn.hpp"
#include "bj_edge_capture.hpp"
#include "bj_heading.hpp"
#include "bj_hooks.hpp"
#include "bj_logic.hpp"
#include "bj_motion_sampler.hpp"
#include "bj_power_monitor.hpp"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#if __has_include("bj_build_info.hpp")
#include "bj_build_info.hpp"
#endif
#ifndef BJ_GIT_COMMIT
/// Commit the firmware was built from; written by the build tool (DIA-001).
#define BJ_GIT_COMMIT "unknown"
#endif

namespace bj
{

static RadioWheelOrder radio_wheel_order;
static uint32_t calibration_wheel_stamp = 0;

/// The regulators of the reference start again, with zero output, from their set-points.
/**
 * Called when the input goes back to the reference, which happens only at
 * rest (SAF-004). The mode is set to manual first: the library clears its
 * sums only on the change from manual to automatic.
 */
static void reinitRegulators()
{
  pidA.SetMode(PID::Manual);
  pidB.SetMode(PID::Manual);
  pidA.Start(speedGetA, 0, pidA.GetSetpoint());
  pidB.Start(speedGetB, 0, pidB.GetSetpoint());
}

static EdgeCapture edge_capture(AENCA, AENCB, BENCA, BENCB);

/// \return supply voltage of the last reading, mV: what the map of the output follows (SPD-015).
static int32_t supplyMv();
/// \return steering correction of the machine of the heading (SPD-018).
static double headingSteer();

/// \return true while a calibration cycle runs: what the machines of the motion and of the
/// heading ask.
static bool calibrationRunning();

// Loop-owned. A radio bridge cut inhibits automatic output until a new motion command.
static bool wheel_drive_enabled = false;
static MotionEmergency motion_emergency;
static bool beginWheelOutput();
static void finishWheelWrite();

static const MotionBindings motion_bindings = {
  {&encoderA, &encoderB}, {&pidA, &pidB},     {&setpointA, &setpointB}, &plusesRate,
  &SET_MOTOR_DIR,         &usePIDCompute,     {&__kp, &__ki, &__kd},    THRESHOLD_PWM,
  {leftCtrl, rightCtrl},  reinitRegulators,   {&outputA, &outputB},     supplyMv,
  headingSteer,           calibrationRunning, beginWheelOutput,         finishWheelWrite,
  &wheel_drive_enabled,
};

/// Calibration of the base: five terrains, one in use; read and changed by the machines
/// MOTION, HEADING and CALIB and shown by the display (SPD-020, SPD-023).
static Calibration calibration;

static MotionSampler motion(motion_bindings, &edge_capture, &calibration);
/// \return true while the battery is being charged: what the supply monitor asks at a reading.
static bool batteryCharging();

static PowerMonitor power(&loadVoltage_V, batteryCharging);

static int32_t supplyMv()
{
  return power.meter().mv();
}

/// \return true while the rover is at rest: what the machine of the battery asks.
static bool roverResting()
{
  return motion.resting();
}

static Battery battery(&power, roverResting);

/// \return wanted speed of a side as commanded: what the machine of the heading asks.
static double motionSetpoint(uint8_t side)
{
  return motion.setpoint(side);
}

/// \return windowed speed of a side.
static double motionSpeed(uint8_t side)
{
  return motion.windowed(side);
}

/// \return true with the inputs 1, 2 and 3 of the regulator.
static bool motionOwnInput()
{
  return !motion.referenceInput();
}

/// File of the calibration, in the file system of the base (SPD-020). The name is the one of
/// WV 0.96 BJ 0.9.3, whose record is read as the forward table of terrain 0.
static const char TRIM_FILE[] = "/bj_trim.bin";
/// File in which a new record is written before it takes the place of the old one.
static const char TRIM_NEW_FILE[] = "/bj_trim.new";

/// Read the record of the calibration from the flash. The machine calls it once, in its
/// first SETUP. With no first file, the second one is read: it is there, whole, only when
/// the power was lost between the two steps with which trimSave() puts it in place.
static size_t trimLoad(uint8_t * record, size_t size)
{
  const char * name = nullptr;
  if (LittleFS.exists(TRIM_FILE)) {
    name = TRIM_FILE;
  } else if (LittleFS.exists(TRIM_NEW_FILE)) {
    name = TRIM_NEW_FILE;
  }
  if (name == nullptr) {
    return 0;
  }
  File file = LittleFS.open(name, "r");
  if (!file) {
    return 0;
  }
  const size_t count = file.read(record, size);
  file.close();
  return count;
}

/// Write the record of the calibration to the flash. Called at rest only (state SAVE).
/**
 * The record is written whole to a second file, which then takes the name
 * of the first: a loss of power during the write leaves the old record, not
 * a record cut in two (SPD-020). Where the file system does not let a file
 * take the name of one that exists, the first file is removed and the name
 * is given again: a loss of power between those two steps leaves the second
 * file, whole, which trimLoad() reads. The write blocks the loop for its
 * time: it is made at rest, never during a calibration cycle (BJ-FHA-001,
 * FH-03). Before the change of name the second file is read back and
 * compared with the record. Whether the first step is enough on this board
 * is checked in FT-B22.
 */
static bool trimSave(const uint8_t * record, size_t size)
{
  File file = LittleFS.open(TRIM_NEW_FILE, "w");
  if (!file) {
    return false;
  }
  const size_t count = file.write(record, size);
  file.close();
  // What was taken is not yet what is on the flash (the file system writes at the close, and
  // may have no room): the second file is read back and compared before it takes the place
  // of the good record.
  static uint8_t written[CALIBRATION_RECORD_BYTES];
  bool good = count == size && size <= sizeof(written);
  if (good) {
    File check = LittleFS.open(TRIM_NEW_FILE, "r");
    good = static_cast<bool>(check) && check.read(written, size) == size &&
           memcmp(written, record, size) == 0;
    if (check) {
      check.close();
    }
  }
  if (!good) {
    LittleFS.remove(TRIM_NEW_FILE);
    return false;
  }
  if (LittleFS.rename(TRIM_NEW_FILE, TRIM_FILE)) {
    return true;
  }
  LittleFS.remove(TRIM_FILE);
  if (LittleFS.rename(TRIM_NEW_FILE, TRIM_FILE)) {
    return true;
  }
  return false;  // the second file stays: trimLoad() reads it when the first is missing
}

/// \return travel summed of a side, m.
static double motionTravel(uint8_t side)
{
  return motion.travelNow(side);
}

static const HeadingBindings heading_bindings = {
  &gz,      roverResting, motionSetpoint,     motionSpeed,  motionOwnInput,
  trimLoad, trimSave,     calibrationRunning, motionTravel,
};

static Heading heading(heading_bindings, &calibration);

/// \return input of the regulator in use: what the machine of the calibration asks.
static uint8_t motionInput()
{
  return motion.input();
}

/// \return count of a side, positive as the travel grows.
static int64_t motionCount(uint8_t side)
{
  return motion.count(side);
}

/// \return output applied to a side.
static int32_t motionApplied(uint8_t side)
{
  return motion.applied(side);
}

/// Give the two set-points, as command 1 of the reference does. The one function through
/// which an addition of Blackjack writes a set-point; only the machine CALIB calls it
/// (CMP-004, SPD-024, SPD-025).
static void bjCalibrationDrive(double left, double right)
{
  if (left == 0.0 && right == 0.0) {
    setGoalSpeed(0, 0);
  } else if (
    motion_emergency.canDrive() && wheel_drive_enabled &&
    radio_wheel_order.tryCommand(calibration_wheel_stamp)) {
    setGoalSpeed(static_cast<float>(left), static_cast<float>(right));
    finishWheelWrite();
  } else {
    bjMotionCommand();
  }
}

/// Renew the motion time-out of the base, as a motion command does (SAF-002). Called by the
/// machine CALIB only while its own keepalive of 500 ms is met (SPD-025).
static void calibrationRenew()
{
  heartbeatStopFlag = false;
  bjHeartBeat.renew(millis());
}

static bool headingHoldOn()
{
  return heading.holdOn();
}

static bool headingZeroValid()
{
  return heading.zeroValid();
}

/// \return latest accepted mean and its completion time.
static GyroZeroBlock headingZeroBlock()
{
  return heading.zeroBlock();
}

/// Begin a new block of the zero of the gyro.
static void headingZeroRestart()
{
  heading.restartBlock();
}

/// \return true while the heading hold is in force.
static bool headingHolding()
{
  return heading.state() == HeadingStates::HOLD;
}

static HoldResult headingLastHold()
{
  return heading.lastHold();
}

static void headingSetCycle(bool on, double zero, double speed)
{
  heading.setCycle(on, zero, speed);
}

/// \return true while the speed regulator drives the wheels: false after command 11 of the
/// reference, which gives the output directly.
static bool motionRegulating()
{
  return wheel_drive_enabled && usePIDCompute;
}

/// \return heading of the hold in progress or of the last one, degrees.
static double headingDegrees()
{
  return heading.headingDeg();
}

/// \return true while the machine of the heading is in IDLE: not writing the flash, not in
/// an error.
static bool headingIdle()
{
  return heading.state() == ST_IDLE;
}

static const CalibratorBindings calibrator_bindings = {
  roverResting,       motionInput,      motionSetpoint, motionSpeed,        motionTravel,
  motionCount,        motionApplied,    supplyMv,       bjCalibrationDrive, calibrationRenew,
  headingHoldOn,      headingZeroValid, headingHolding, headingLastHold,    headingSetCycle,
  motionRegulating,   headingIdle,      headingDegrees, headingSteer,       headingZeroBlock,
  headingZeroRestart,
};

static Calibrator calibrator(calibrator_bindings, &calibration);

static bool calibrationRunning()
{
  return calibrator.running();
}

/// \return phase of the calibration cycle now: what screen 4 of the display asks (DSP-021).
static RunPhase calibrationRunPhase()
{
  return calibrator.runPhase();
}

/// \return speed of the calibration cycle, m/s.
static double calibrationRunSpeed()
{
  return calibrator.runSpeed();
}

static double headingSteer()
{
  return heading.steer();
}

static bool batteryCharging()
{
  return battery.charging();
}

/// \return charge left of the battery, 0 to 100; negative while it is not known.
static int32_t batteryPercent()
{
  return battery.percent();
}
static String * custom_lines[4] = {&customLine_0, &customLine_1, &customLine_2, &customLine_3};
/// Clients connected to the access point of the base now (DSP-019).
static uint8_t accessPointClients()
{
  return static_cast<uint8_t>(WiFi.softAPgetStationNum());
}
/// \return input of the regulator in use, for screen 4 (DSP-021).
static uint8_t displayInput()
{
  return motion.input();
}
/// \return commands 151 taken, for screen 4 (DSP-021).
static uint32_t displayInputChoices()
{
  return motion.inputChoices();
}
/// \param[in] index 0 P, 1 I, 2 D.
/// \return gain of the regulator in use, as command 2 left it (DSP-021).
static float displayGain(uint8_t index)
{
  return index == 0 ? __kp : (index == 1 ? __ki : __kd);
}
static DisplayTurn screens(
  &display, &power, &ap_ssid, &ap_password, custom_lines, accessPointClients, batteryCharging,
  batteryPercent, &calibration, calibrationRunPhase, calibrationRunSpeed, displayInput,
  displayInputChoices, displayGain);
static PassTimer pass_timer;
/// Free bytes of the transmit buffer of the serial port (DIA-007).
static int transmitRoom()
{
  return Serial.availableForWrite();
}
static Diagnostics diagnostics(&edge_capture, transmitRoom, malloc, free);
/// Extended feedback on (EXT-001). Off at power-on.
static bool extended_on = false;
/// Counter of the lines 1010 (EXT-006).
static uint32_t line_number = 0;

}  // namespace bj

namespace bj
{
/// \param[in] name name of a field of the command being read.
/// \param[in] missing value to give when the field is not there.
/// \return the field when it is a whole number of zero or more; -2 when it is there and is
/// anything else; `missing` when it is not there.
static int32_t wholeField(const char * name, int32_t missing)
{
  if (!jsonCmdReceive.containsKey(name)) {
    return missing;
  }
  if (!jsonCmdReceive[name].is<int32_t>()) {
    return -2;
  }
  const int32_t value = jsonCmdReceive[name].as<int32_t>();
  return value < 0 ? -2 : value;
}
}  // namespace bj

bool bjReferenceInput()
{
  return bj::motion.referenceInput();
}

double bjOdometryStep(uint8_t side, int32_t counts)
{
  return bj::motion.odometryStep(side, counts);
}

void bjMotionCommand()
{
  bj::calibrator.foreign();
}

/// Keep the direct command and its nested mission steps off the loop JSON store.
static std::atomic<TaskHandle_t> bj_loop_task{nullptr};
static StaticJsonDocument<256> bj_radio_json;
static bj::RadioMailbox bj_radio_mail;
static std::atomic<bool> bj_radio_servo_stop{false};
static bool bj_from_radio = false;
static std::atomic<uint32_t> bj_radio_cut_stamp{0};
static bool bj_mission_active = false;
static uint32_t bj_mission_cut_stamp = 0;
static uint32_t bj_loop_policy_stamp = 0;
static bool bj_imu_ready = true;
static bool bj_emergency_bridge_off = false;
static uint32_t bj_uart_arm_key = 0;
static bool bj_emergency_answered = false;
// Raised by every stop that lowers the direction inputs, under the wheel ownership.
static std::atomic<bool> bj_bridge_pwm_stale{false};
static uint32_t bj_loop_wheel_stamp = 0;
// Only accessed by direct dispatch in the ESP-NOW receive task.
static uint32_t bj_direct_wheel_stamp = 0;
static uint32_t bj_direct_phase_stamp = 0;
static uint32_t bj_direct_policy_stamp = 0;

static bool bjInLoopTask()
{
  return xTaskGetCurrentTaskHandle() == bj_loop_task.load();
}

StaticJsonDocument<256> & bjCommandDocument()
{
  return bjInLoopTask() ? jsonCmdReceive : bj_radio_json;
}

bool bjCycleTakes(int command_type)
{
  return bjInLoopTask() && ((bj_from_radio && !bj_radio_policy.current(bj_loop_policy_stamp)) ||
                            bj::calibrator.takes(command_type));
}

static bool bjCutMotionBridge()
{
  // Both direction inputs low, PWM high commands the TB6612FNG high-impedance stop.
  switchEmergencyStop();
  const bool left = ledcWrite(PWMA, MAX_PWM);
  const bool right = ledcWrite(PWMB, MAX_PWM);
  bj_bridge_pwm_stale = true;
  return left && right;
}

/// A stop that is not the cut: the direction inputs low, the PWM inputs as they were.
static void bjStopBridge()
{
  switchEmergencyStop();
  bj_bridge_pwm_stale = true;
}

static void bjAnswerEmergency(int command, bool ok, uint32_t key = 0)
{
  const int state = bj::motion_emergency.latched() ? 1 : (bj::motion_emergency.canDrive() ? 0 : 2);
  char text[96];
  snprintf(
    text, sizeof(text), "{\"T\":1023,\"cmd\":%d,\"ok\":%d,\"st\":%d,\"key\":%" PRIu32 "}", command,
    ok ? 1 : 0, state, key);
  Serial.println(text);
  bj_emergency_answered = true;
}

/// Before the first wheel write after a stop. A stop leaves the PWM inputs as they were,
/// the cut leaves them high, and the wheel writers raise a direction input before they
/// write a new PWM value: the PWM inputs go to zero first and the bridge is given the time
/// to take them (SAF-007). The direction inputs are low all that time.
/// \return false when the PWM driver refused a write.
static bool bjSettleBridgePwm()
{
  if (!bj_bridge_pwm_stale.exchange(false)) {
    return true;
  }
  const bool left = ledcWrite(PWMA, 0);
  const bool right = ledcWrite(PWMB, 0);
  delayMicroseconds(bj::restartSettleUs(static_cast<uint32_t>(freq)));  // settle only
  return left && right;
}

/// The PWM driver refused a write: nothing is driven and the emergency is latched (SAF-007).
static void bjLatchOnBridgeFault()
{
  bj::motion_emergency.stop();
  bj::setEmergency(true);
  bj::wheel_drive_enabled = false;
  setGoalSpeed(0, 0);
  bj_emergency_bridge_off = bjCutMotionBridge();
}

static void bjApplyWheelStops()
{
  const uint8_t stops = bj::radio_wheel_order.takeStops();
  if (
    (stops & (bj::RADIO_WHEEL_ZERO | bj::RADIO_CUT_OUTPUT)) != 0u ||
    (stops != 0u && (bj::calibrator.radioStamp() & 1u) != 0u)) {
    // A cut calibration also clears the set-points for a bridge-only stop.
    setGoalSpeed(0, 0);
  }
  if ((stops & bj::RADIO_CUT_OUTPUT) != 0u) {
    bj::wheel_drive_enabled = false;
    bj::reinitRegulators();
    bj::motion.cutDrive();
    outputA = 0;
    outputB = 0;
  }
  if ((stops & (bj::RADIO_WHEEL_SWITCH | bj::RADIO_CUT_OUTPUT)) != 0u) {
    if (bj::motion_emergency.canDrive()) {
      bjStopBridge();
    } else {
      bj_emergency_bridge_off = bjCutMotionBridge();
    }
  }
  if ((stops & bj::RADIO_DEFER_SERVO) != 0u) {
    bj_radio_servo_stop = true;
  }
  bj::radio_wheel_order.release();
}

void bjRadioWheelStops()
{
  if (bj::radio_wheel_order.tryStop()) {
    bjApplyWheelStops();
  }
}

namespace bj
{
static bool beginWheelOutput()
{
  if (
    !motion_emergency.canDrive() || !wheel_drive_enabled ||
    !radio_wheel_order.tryCommand(radio_wheel_order.stamp())) {
    return false;
  }
  if (!bjSettleBridgePwm()) {
    bjLatchOnBridgeFault();
    finishWheelWrite();
    return false;
  }
  if (radio_wheel_order.stopPending()) {
    finishWheelWrite();
    return false;
  }
  return true;
}

static void finishWheelWrite()
{
  radio_wheel_order.release();
  bjRadioWheelStops();
}
}  // namespace bj

void bjReferenceDrivePass()
{
  getLeftSpeed();
  if (bj::beginWheelOutput()) {
    LeftPidControllerCompute();
    getRightSpeed();
    RightPidControllerCompute();
    bj::finishWheelWrite();
  } else {
    getRightSpeed();
  }
}

void bjRadioServoStop()
{
  if (bj_radio_servo_stop.exchange(false)) {
    emergencyStopProcessing();
  }
}

void bjReferenceWheelCommand(int command_type, float left, float right)
{
  if (bj_mission_active && bj_mission_cut_stamp != bj_radio_cut_stamp.load()) {
    return;
  }
  const double yaw = command_type == CMD_ROS_CTRL ? right * TRACK_WIDTH / 2.0 : 0.0;
  const double lhs = command_type == CMD_ROS_CTRL ? left - yaw : left;
  const double rhs = command_type == CMD_ROS_CTRL ? left + yaw : right;
  if (!bj::validWheelDemand(lhs, rhs, command_type == CMD_PWM_INPUT ? 255.0 : 2.0)) {
    return;
  }
  if (bj::motion_emergency.canDrive() && bj_uart_arm_key != 0) {
    return;  // A repeated keyed start cannot become a normal wheel command.
  }
  const uint32_t ticket = bj_from_radio ? bj_loop_wheel_stamp : bj::radio_wheel_order.stamp();
  if (!bj::radio_wheel_order.tryCommand(ticket)) {
    return;
  }
  const bool starts = !bj::motion_emergency.canDrive();
  if (starts && !bj::motion_emergency.restartReady(bj_uart_arm_key)) {
    bj::finishWheelWrite();
    return;
  }
  if (!bjSettleBridgePwm()) {
    bjLatchOnBridgeFault();
    bj::finishWheelWrite();
    return;
  }
  if (bj::radio_wheel_order.stopPending()) {
    bj::finishWheelWrite();
    return;
  }
  if (starts) {
    bj::motion_emergency.restart(bj_uart_arm_key);
    bj::radio_wheel_order.invalidate();
  }
  bjMotionCommand();
  bj::wheel_drive_enabled = true;
  heartbeatStopFlag = false;
  bjHeartBeat.renew(millis());
  if (command_type == CMD_PWM_INPUT) {
    usePIDCompute = false;
    leftCtrl(left);
    rightCtrl(right);
  } else if (command_type == CMD_ROS_CTRL) {
    rosCtrl(left, right);
  } else {
    setGoalSpeed(left, right);
  }
  bj::finishWheelWrite();
  if (starts) {
    // The latch is released, also when a stop of the radio took the wheels in this step.
    bjAnswerEmergency(command_type, true);
  }
}

BjMissionScope::BjMissionScope() : cut_stamp_(bj_radio_cut_stamp.load())
{
  if (bjInLoopTask()) {
    owns_ = !bj_mission_active;
    if (owns_) {
      bj_mission_cut_stamp = cut_stamp_;
      bj_mission_active = true;
    } else {
      cut_stamp_ = bj_mission_cut_stamp;
    }
  }
}

BjMissionScope::~BjMissionScope()
{
  if (owns_) {
    bj_mission_active = false;
  }
}

bool BjMissionScope::current() const
{
  return cut_stamp_ == bj_radio_cut_stamp.load() &&
         (!bjInLoopTask() || !bj_from_radio || bj_radio_policy.current(bj_loop_policy_stamp));
}

static void bjPostRadioWheelStop(bool zero, bool defer_servo)
{
  bjMotionCommand();
  bj_radio_cut_stamp++;
  const uint8_t stop = zero ? bj::RADIO_WHEEL_ZERO : bj::RADIO_WHEEL_SWITCH;
  bj::radio_wheel_order.postStop(
    stop | bj::RADIO_CUT_OUTPUT | (zero && defer_servo ? bj::RADIO_DEFER_SERVO : 0));
  if (bj::radio_wheel_order.tryStop()) {
    // The receive task touches only the bridge. The loop retires demand before driving again.
    bjStopBridge();
    bj::radio_wheel_order.release();
  }
}

void bjReferenceStop(int command_type)
{
  const bool zero = command_type == CMD_EMERGENCY_STOP;
  if (bjInLoopTask()) {
    if (bj_from_radio) {
      bjPostRadioWheelStop(zero, false);
    } else {
      bjMotionCommand();
      bj::radio_wheel_order.postStop(zero ? bj::RADIO_WHEEL_ZERO : bj::RADIO_WHEEL_SWITCH);
    }
    bjRadioWheelStops();
  } else {
    bjPostRadioWheelStop(zero, false);
  }
  if (zero) {
    emergencyStopProcessing();
  }
}

void bjMotionEmergencyBoot()
{
  bj::setEmergency(true);
  bj_emergency_bridge_off = bjCutMotionBridge();
}

static void bjLatchUartStop()
{
  bj::motion_emergency.stop();
  bj::setEmergency(true);
  bj_emergency_bridge_off = false;
  bjMotionCommand();
  bj_radio_cut_stamp++;
  bj::radio_wheel_order.postStop(bj::RADIO_WHEEL_ZERO | bj::RADIO_CUT_OUTPUT);
  bjRadioWheelStops();
  bjAnswerEmergency(167, true);
}

void bjDispatchUartCommand()
{
  const int command = jsonCmdReceive["T"].as<int>();
  if (command == 168) {
    const uint32_t now = millis();
    bj::motion_emergency.observe(now, bj::motion.count(0), bj::motion.count(1));
    const uint32_t random = esp_random();
    const uint32_t key = random == 0 ? 1 : random;
    const bool ok = bj::motion_emergency.rearm(now, bj_emergency_bridge_off, key);
    if (ok) {
      bj::setEmergency(false);
    }
    bjAnswerEmergency(command, ok, ok ? key : 0);
    return;
  }
  const bool wheel =
    command == CMD_SPEED_CTRL || command == CMD_PWM_INPUT || command == CMD_ROS_CTRL;
  if (wheel) {
    bj_uart_arm_key =
      jsonCmdReceive["arm"].is<uint32_t>() ? jsonCmdReceive["arm"].as<uint32_t>() : 0;
  }
  const bool keyed = bj_uart_arm_key != 0;
  bj_emergency_answered = false;
  jsonCmdReceiveHandler();
  bj_uart_arm_key = 0;
  // A wheel command that did not start says so: always when it carried a key, at most once
  // per second when the latch refused it with no key (SAF-007).
  if (
    wheel && !bj_emergency_answered &&
    (keyed || (!bj::motion_emergency.canDrive() && bj::motion_emergency.reportRefusal(millis())))) {
    bjAnswerEmergency(command, false);
  }
}

void bjUartOverflow()
{
  char line[80];
  snprintf(
    line, sizeof(line), "{\"T\":1024,\"err\":\"uart_line_too_long\",\"max\":%zu}",
    bj::UART_LINE_MAX);
  Serial.println(line);
}

void bjDispatchUartLine(const char * bytes, size_t length)
{
  const bool parsed = deserializeJson(jsonCmdReceive, bytes, length) == DeserializationError::Ok;
  if (parsed && jsonCmdReceive["T"].as<int>() == 167) {
    bjLatchUartStop();
    return;
  }
  if (!parsed || !bj::uartLineIsOneValue(bytes, length)) {
    // A damaged line can supply a complete stop, but never an ordinary command.
    const bool stop = bj::visitUartOpenings(bytes, length, [](const char * object, size_t size) {
      StaticJsonDocument<256> candidate;
      return deserializeJson(candidate, object, size) == DeserializationError::Ok &&
             candidate["T"].as<int>() == 167;
    });
    if (stop) {
      bjLatchUartStop();
    }
    return;
  }
  if (InfoPrint == 1 && uartCmdEcho) {
    Serial.print(bytes);
  }
  bjDispatchUartCommand();
}

bool bjRadioMaintenanceBlocked(int command_type)
{
  return bjInLoopTask() && bj_from_radio && bj::radioMaintenance(command_type) &&
         ((!usePIDCompute && bj::wheel_drive_enabled) || !bj::motion.resting() ||
          bj::motion.applied(0) != 0 || bj::motion.applied(1) != 0);
}

bool bjDeferRadioLoopCommand(int command_type)
{
  if (bjInLoopTask() || !bj::radioUsesLoop(command_type)) {
    return false;
  }
  char text[sizeof(bj::RadioCommand::text)] = {};
  if (measureJson(bj_radio_json) < sizeof(text)) {
    serializeJson(bj_radio_json, text, sizeof(text));
    bj_radio_mail.offer(
      text, bj_direct_phase_stamp, millis(), bj_direct_wheel_stamp, bj_direct_policy_stamp);
  }
  return true;
}

void bjRadioReceive(const char * text, bool direct, uint32_t policy_stamp)
{
  if (!bj_radio_policy.current(policy_stamp)) {
    return;
  }
  const uint32_t now = millis();
  const uint32_t stamp = bj::calibrator.radioStamp();
  const uint32_t wheel_stamp = bj::radio_wheel_order.stamp();
  char parsed[sizeof(bj::RadioCommand::text)] = {};
  strncpy(parsed, text, sizeof(parsed) - 1);
  if (deserializeJson(bj_radio_json, parsed) != DeserializationError::Ok) {
    bj_radio_json.clear();
    return;
  }
  const int type = bj_radio_json["T"].as<int>();
  if (type == 167 || type == 168) {
    bj_radio_json.clear();
    return;
  }
  if (type == CMD_EMERGENCY_STOP || type == CMD_SWITCH_OFF) {
    if (direct) {
      bjReferenceStop(type);
    } else {
      bjPostRadioWheelStop(type == CMD_EMERGENCY_STOP, true);
    }
  } else if (bj::radioUsesLoop(type) || !direct) {
    if (!bj::cycleLets(type) && (stamp & 1u) != 0u) {
      bj::calibrator.foreign();
    } else {
      bj_radio_mail.offer(text, stamp, now, wheel_stamp, policy_stamp);
    }
  } else if ((type >= 150 && type <= 166) || !bj::calibrator.tryRadioCommand(stamp)) {
    bj::calibrator.foreign();
  } else {
    bj_direct_wheel_stamp = wheel_stamp;
    bj_direct_phase_stamp = stamp;
    bj_direct_policy_stamp = policy_stamp;
    jsonCmdReceiveHandler();
    bj::calibrator.finishRadioCommand();
  }
  bj_radio_json.clear();
}

void bjRadioDispatch()
{
  bjRadioWheelStops();
  bj::RadioCommand command;
  if (!bj_radio_mail.take(command) || !bj_radio_policy.current(command.policy_stamp)) {
    return;
  }
  if (deserializeJson(jsonCmdReceive, command.text) != DeserializationError::Ok) {
    jsonCmdReceive.clear();
    return;
  }
  const int type = jsonCmdReceive["T"].as<int>();
  const uint32_t stamp = bj::calibrator.radioStamp();
  const bool fresh = !bj::radioCommandExpired(command, stamp, millis());
  if (bj::cycleLets(type) || (fresh && command.wheel_stamp == bj::radio_wheel_order.stamp())) {
    bj_loop_wheel_stamp = command.wheel_stamp;
    bj_loop_policy_stamp = command.policy_stamp;
    bj_from_radio = true;
    jsonCmdReceiveHandler();
    bj_from_radio = false;
  } else if ((stamp & 1u) != 0u && (command.stamp == stamp || command.stamp + 1u == stamp)) {
    bj::calibrator.foreign();
  }
  jsonCmdReceive.clear();
}

void bjImuBiasChanged(bool ready)
{
  bj_imu_ready = ready;
  bj::heading.invalidateGyro(millis());
}

void bjGyroFrame()
{
  if (bj_imu_ready) {
    bj::heading.gyroFrame(millis());
  }
}

void bjAfterFeedbackLine()
{
  if (!bj::extended_on) {
    return;
  }
  bj::ExtendedLine line = {};
  // The two counts and the time are read one after the other (EXT-005).
  line.count_left = bj::motion.count(0);
  line.count_right = bj::motion.count(1);
  line.t_us = esp_timer_get_time();
  line.n = bj::line_number++;
  line.windowed_left = bj::motion.windowed(0);
  line.windowed_right = bj::motion.windowed(1);
  line.period_left = bj::motion.period(0);
  line.period_right = bj::motion.period(1);
  if (bj::edge_capture.ready()) {
    const bj::EdgeCapture::Reading left = bj::edge_capture.read(0);
    const bj::EdgeCapture::Reading right = bj::edge_capture.read(1);
    line.edge_ticks_left = left.mark_ticks;
    line.edge_ticks_right = right.mark_ticks;
    line.edges_left = SET_MOTOR_DIR ? -left.count : left.count;
    line.edges_right = SET_MOTOR_DIR ? -right.count : right.count;
  }
  line.mv = bj::power.meter().mv();
  line.ma = bj::power.meter().ma();
  line.mah = bj::power.meter().mah();
  line.mwh = bj::power.meter().mwh();
  line.at_limit = bj::power.meter().atLimitCount();
  line.input = bj::motion.input();
  line.output_left = bj::motion.applied(0);
  line.output_right = bj::motion.applied(1);
  char text[288];
  if (bj::formatExtendedLine(text, sizeof(text), line) > 0) {
    Serial.println(text);
  }
}

bool bjHandleCommand(int command_type)
{
  char text[160];
  if (command_type < 150 || command_type > 166) {
    return false;
  }
  if (!bjInLoopTask() || bj_from_radio) {
    // A command left by the radio for the loop: nothing of
    // Blackjack is carried out and nothing is answered; a cycle that runs is ended.
    bj::calibrator.foreign();
    return true;
  }
  switch (command_type) {
    case 150: {
      const int wanted = jsonCmdReceive["cmd"] | -1;
      if (wanted == 0 || wanted == 1) {
        bj::extended_on = (wanted == 1);
      }
      return true;
    }
    case 151:
      bj::motion.requestInput(jsonCmdReceive["cmd"] | -1);
      return true;
    case 152:
      if (bj::formatVersionLine(text, sizeof(text), BJ_GIT_COMMIT, bj::edge_capture.tickHz()) > 0) {
        Serial.println(text);
      }
      return true;
    case 153:
      if (
        bj::formatDiagnosisLine(
          text, sizeof(text), bj::pass_timer.longestUs(), bj::motion.differences(0),
          bj::motion.differences(1), bj::power.meter().atLimitCount(), bj::battery.charging(),
          bj::battery.state(), bj::battery.restMv(), bj::battery.percent()) > 0) {
        Serial.println(text);
      }
      return true;
    case 154:
      bj::diagnostics.request(154, jsonCmdReceive["cmd"] | -1, jsonCmdReceive["ms"] | -1);
      return true;
    case 155:
      bj::diagnostics.request(155, 0);
      return true;
    case 156:
      bj::motion.requestMap(
        true, jsonCmdReceive["d"] | 0, jsonCmdReceive["al"] | -1.0, jsonCmdReceive["bl"] | -1.0,
        jsonCmdReceive["ar"] | -1.0, jsonCmdReceive["br"] | -1.0);
      return true;
    case 157:
      bj::motion.requestMap(false, jsonCmdReceive["d"] | 0, 0.0, 0.0, 0.0, 0.0);
      return true;
    case 158:
      bj::motion.requestAdaptation(true, jsonCmdReceive["c"] | -1.0);
      return true;
    case 159:
      bj::motion.requestAdaptation(false, 0.0);
      return true;
    case 160:
      bj::heading.request(
        160, jsonCmdReceive["cmd"] | -1, jsonCmdReceive["bf"] | bj::BALANCE_FIELD_NONE,
        jsonCmdReceive["bb"] | bj::BALANCE_FIELD_NONE);
      return true;
    case 161:
      bj::heading.request(161, 0);
      return true;
    case 162:
      bj::motion.requestTravel(
        jsonCmdReceive["d"] | -1, jsonCmdReceive["i"] | -1, jsonCmdReceive["k"] | -1);
      return true;
    case 163:
      // The one new command that can move the wheels: only through the machine CALIB (CMP-004).
      // A field that is there and is not a whole number, or is below zero, is a field outside
      // its limits (-2), told apart from a field that is missing.
      bj::calibrator.request(
        163, bj::wholeField("cmd", -1), bj::wholeField("i", -1), bj::wholeField("mm", -1),
        bj::wholeField("dry", 0));
      return true;
    case 164:
      bj::calibrator.request(164, 0, 0, 0);
      return true;
    case 165:
      bj::heading.request(165, jsonCmdReceive["ter"] | -1);
      return true;
    case 166:
      bj::heading.request(166, 0);
      return true;
    default:
      return false;
  }
}

void bjLoop()
{
  const uint32_t now = millis();
  // The code of Waveshare reads this variable; its display update, which set it, is not called.
  currentTimeMillis = now;
  bj::pass_timer.pass(esp_timer_get_time());
  bj::diagnostics.passTime(bj::pass_timer.lastUs());
  bj::BusTurn::newPass();
  bj::edge_capture.loopManager(now);
  bj::motion_emergency.observe(now, bj::motion.count(0), bj::motion.count(1));
  bjRadioWheelStops();
  bj::motion.loopManager(now);
  bj::heading.loopManager(now);
  bj::calibration_wheel_stamp = bj::radio_wheel_order.stamp();
  bj::calibrator.loopManager(now);
  bj::calibrator.settle(now);  // also while that machine does not work (SPD-025)
  bj::diagnostics.loopManager(now);
  bj::power.loopManager(now);
  bj::battery.loopManager(now);
  bj::screens.loopManager(now);
}

void bjDrawWordmark()
{
  bj::screens.drawWordmark();
}

void bjOrientation(int32_t raw_q1, int32_t raw_q2, int32_t raw_q3)
{
  const bj::Orientation orientation = bj::orientationFromDmp(raw_q1, raw_q2, raw_q3);
  q0 = orientation.q0;
  q1 = orientation.q1;
  q2 = orientation.q2;
  q3 = orientation.q3;
  icm_roll = orientation.roll;
  icm_pitch = orientation.pitch;
  icm_yaw = orientation.yaw;
}

// Start screen (BJ-FAD-001, chapter 4). setup() waits inside the functions of the reference, so
// the start screen is redrawn by a task of its own, which lives from the first phase to
// bjStartDone(). One lock is taken for every use of the state, of the picture and of the
// display. The whole picture is sent with the call of the display library: the loop has not
// started, so no pass is held (DSP-006 holds once the loop runs).
static bj::StartView start_view;
static SemaphoreHandle_t start_lock = nullptr;
static volatile bool start_task_wanted = false;
static volatile bool start_task_alive = false;

// Caller holds the lock.
static void startRedraw()
{
  bj::screens.drawStartScreen(start_view, millis());
  bj::screens.sendWhole();
}

static void startTask(void * unused)
{
  (void)unused;
  while (start_task_wanted) {  // start only
    if (xSemaphoreTake(start_lock, portMAX_DELAY) == pdTRUE) {
      if (start_task_wanted) {
        startRedraw();
      }
      xSemaphoreGive(start_lock);
    }
    vTaskDelay(pdMS_TO_TICKS(bj::START_REDRAW_MS));  // start only
  }
  start_task_alive = false;
  vTaskDelete(nullptr);
}

void bjDisplayReady()
{
  delay(bj::START_DISPLAY_WAIT_MS);  // start only; the first transfer failed at 13 ms
  bool answered = false;
  const uint8_t tries = bj::DisplayTurn::waitForDisplay(&answered);
  char text[64];
  if (bj::formatDisplayReady(text, sizeof(text), tries, millis(), answered) > 0) {
    Serial.println(text);
  }
}

void bjStartPhase(uint8_t phase)
{
  if (bj_loop_task.load() == nullptr) {
    // Setup and its boot mission both run in the loop task.
    bj_loop_task = xTaskGetCurrentTaskHandle();
  }
  if (start_lock == nullptr) {
    start_lock = xSemaphoreCreateMutex();
  }
  if (start_lock == nullptr) {
    return;
  }
  xSemaphoreTake(start_lock, portMAX_DELAY);
  start_view.phase = phase;
  start_view.outcome = bj::START_RUNNING;
  start_view.since_ms = millis();
  startRedraw();
  xSemaphoreGive(start_lock);
  if (!start_task_wanted) {
    start_task_wanted = true;
    start_task_alive = true;
    if (
      xTaskCreatePinnedToCore(
        startTask, "bj_start", 4096, nullptr, 1, nullptr, ARDUINO_RUNNING_CORE) != pdPASS) {
      start_task_alive = false;
    }
  }
}

void bjStartOutcome(bj::StartOutcome outcome)
{
  if (start_lock == nullptr) {
    return;
  }
  xSemaphoreTake(start_lock, portMAX_DELAY);
  start_view.outcome = outcome;
  start_view.outcome_ms = millis();
  startRedraw();
  xSemaphoreGive(start_lock);
  const uint32_t hold = bj::startOutcomeHold(outcome);
  if (hold > 0) {
    delay(hold);  // start only
  }
}

void bjStartArmResult(bool succeeded)
{
  bjStartOutcome(bj::startArmOutcome(succeeded, moduleType));
}

void bjStartDone()
{
  start_task_wanted = false;
  for (uint8_t waited = 0; start_task_alive && waited < 100; waited++) {
    delay(10);  // start only
  }
  if (start_lock != nullptr) {
    xSemaphoreTake(start_lock, portMAX_DELAY);
  }
  bj::screens.drawWordmark();
  bj::screens.sendWhole();
  if (start_lock != nullptr) {
    xSemaphoreGive(start_lock);
  }
}

void bjCustomScreen()
{
  bj::screens.requestCustom();
}

void bjDefaultScreens()
{
  bj::screens.requestDefault();
}

#endif  // BLACKJACK_BASE_FW__BJ_BLACKJACK_HPP_
