// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief What the code of Waveshare calls of the Blackjack additions.
/**
 * Included before the headers of Waveshare, which are compiled as one unit
 * with the sketch. The functions are defined in bj_blackjack.hpp, included
 * after them. Every call from the code of Waveshare is marked there with a
 * comment that starts with "BJ:".
 */

#ifndef BLACKJACK_BASE_FW__BJ_HOOKS_HPP_
#define BLACKJACK_BASE_FW__BJ_HOOKS_HPP_

#include <Arduino.h>

#include "bj_logic.hpp"

/// Motion time-out of the base (SAF-001, SAF-002). It replaces the two variables of Waveshare.
bj::HeartBeat bjHeartBeat;

/// \return true while the regulator of Waveshare drives the wheels (reference input).
bool bjReferenceInput();

/// \param[in] side 0 left, 1 right.
/// \param[in] counts step of the count of the side, positive as the travel grows.
/// \return travel of that step for the travel and the speeds of the reference, m (SPD-016).
double bjOdometryStep(uint8_t side, int32_t counts);

/// A command of the reference that moves or stops the wheels, changes how they are driven
/// or holds the loop was read. It leaves a mark: a start of a calibration cycle read in the
/// same step is refused, and a cycle that runs ends (SPD-024, SPD-025). Called before the
/// command is carried out.
void bjMotionCommand();

/// Called by the command handler before any command of the reference is carried out.
/// \param[in] command_type field T of the command.
/// \return true while a calibration cycle runs, and after one that was cut until its end is
/// settled (the rover at rest with no output applied for 150 ms, or 10 s), when the command
/// is not one that a cycle lets through (bj::cycleLets): the command is then NOT carried
/// out, and a cycle that runs ends (SPD-025). A command that holds the loop is so kept from
/// the time in which a cycle drives the wheels and in which they roll after it was cut.
bool bjCycleTakes(int command_type);

/// JSON storage for the task that called the reference handler or mission.
StaticJsonDocument<256> & bjCommandDocument();

/// Receive a bounded JSON command from the radio task (SPD-025).
void bjRadioReceive(const char * text, bool direct, uint32_t policy_stamp);

/// Inhibit the motor bridge at startup and handle UART-only emergency commands.
void bjMotionEmergencyBoot();
void bjDispatchUartCommand();
/// Dispatch a physical UART line, giving a standalone stop priority (SAF-006).
void bjDispatchUartLine(const char * bytes, size_t length);
void bjUartOverflow();

/// Take radio work and dispatch it from the main loop.
void bjRadioDispatch();

/// Service a pending wheel stop before writing periodic drive output.
void bjRadioWheelStops();

/// Run the reference wheel regulators as one bounded wheel transaction.
void bjReferenceDrivePass();

/// Perform deferred servo stop work after the wheel/control pass.
void bjRadioServoStop();

/// Apply a bounded reference wheel command under radio stop ordering.
void bjReferenceWheelCommand(int command_type, float left, float right);

/// Perform the reference command 0 or 115 and mark a foreign command.
void bjReferenceStop(int command_type);
bool bjDeferRadioLoopCommand(int command_type);
bool bjRadioMaintenanceBlocked(int command_type);
void bjImuBiasChanged(bool ready);

class BjMissionScope
{
public:
  BjMissionScope();
  ~BjMissionScope();
  bool current() const;

private:
  bool owns_ = false;
  uint32_t cut_stamp_ = 0;
};

/// Record one successfully decoded gyro FIFO field (SPD-017).
void bjGyroFrame();

/// Called after each feedback line 1001 has been sent (EXT-002).
void bjAfterFeedbackLine();

/// Run a command added by Blackjack.
/// \param[in] command_type field T of the command.
/// \return true when the command was one of ours.
bool bjHandleCommand(int command_type);

/// Called once at every pass of the main loop, in place of the display update of Waveshare.
void bjLoop();

/// Draw the wordmark in the picture of the display, without sending it.
void bjDrawWordmark();

/// Orientation from the 9 axis quaternion of the motion processor (CMP-007).
/** It writes the quaternion and the angles of the reference, which upstream leaves at zero. */
/// \param[in] raw_q1 x part, scaled by 2^30.
/// \param[in] raw_q2 y part, scaled by 2^30.
/// \param[in] raw_q3 z part, scaled by 2^30.
void bjOrientation(int32_t raw_q1, int32_t raw_q2, int32_t raw_q3);

/// Wait for the display before it is started, and print how it answered (DSP-016). Only in
/// setup(), before the display library is started.
void bjDisplayReady();

/// A phase of the initialisation starts: start screen sent whole (DSP-008). Only in setup().
/**
 * The first call also creates the task that redraws the start screen every
 * 200 ms until bjStartDone() (DSP-015; BJ-FAD-001, 4.5).
 */
/// \param[in] phase number of the phase, 1 to 13.
void bjStartPhase(uint8_t phase);

/// The phase in progress ends, or cannot end: its outcome is shown (DSP-011, DSP-014).
/**
 * With OK, DONE, OFF or FAIL the call returns after 1 s, so that the outcome
 * can be read (DSP-012). With ERR it returns at once: the caller tries again.
 */
/// \param[in] outcome outcome of the phase.
void bjStartOutcome(bj::StartOutcome outcome);

/// Outcome of the check of the arm servos: OK, OFF or FAIL from the module type (DSP-011).
/// \param[in] succeeded true when every servo answered.
void bjStartArmResult(bool succeeded);

/// The initialisation is complete: the task of the start screen ends, then the wordmark is
/// sent whole (DSP-001, DSP-015). Only in setup().
void bjStartDone();

/// The custom text command of the reference (3): its lines are stored, show them (DSP-007).
void bjCustomScreen();

/// The reset of the custom text (-3): the turn of the screens starts again (DSP-007).
void bjDefaultScreens();

#endif  // BLACKJACK_BASE_FW__BJ_HOOKS_HPP_
