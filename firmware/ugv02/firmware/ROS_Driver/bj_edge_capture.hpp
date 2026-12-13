// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Machine of the capture unit of the processor: the time of the encoder edges.

#ifndef BLACKJACK_BASE_FW__BJ_EDGE_CAPTURE_HPP_
#define BLACKJACK_BASE_FW__BJ_EDGE_CAPTURE_HPP_

#include <Arduino.h>

#include "bj_logic.hpp"
#include "bj_sketch_log.hpp"
#include "bj_state_machine.hpp"
#include "driver/gpio.h"
#include "driver/mcpwm_cap.h"
#include "esp_timer.h"

namespace bj
{

/// What the capture holds for one side. Written by the interrupt, read by the loop.
struct CaptureSide
{
  EdgeDecoder decoder;
  gpio_num_t edge_pin;
  gpio_num_t direction_pin;
  uint8_t index;
};

/// The two sides: 0 left (encoder A of the board), 1 right (encoder B).
static CaptureSide capture_sides[2] = {};
static portMUX_TYPE capture_lock = portMUX_INITIALIZER_UNLOCKED;
/// Store of the diagnostics and its switch. The interrupt stores only while it is on (DIA-009).
static EdgeTrace capture_trace;
static bool capture_recording = false;

/// Interrupt of a captured edge: decode it from the levels of the two phases.
/**
 * Both edges of the captured phase come here. The levels of the two phases
 * are read here and given to the decoder, which follows the rule of the
 * pulse counter of the encoder library (BJ-FAD-001, 3.2). The kind of edge
 * reported by the hardware is not used to count: it is only recorded.
 */
static bool IRAM_ATTR
onCapturedEdge(mcpwm_cap_channel_handle_t, const mcpwm_capture_event_data_t * event, void * user)
{
  CaptureSide * side = static_cast<CaptureSide *>(user);
  const bool level_a = gpio_get_level(side->edge_pin) != 0;
  const bool level_b = gpio_get_level(side->direction_pin) != 0;
  const int64_t now_us = esp_timer_get_time();
  portENTER_CRITICAL_ISR(&capture_lock);
  const int step = side->decoder.onEvent(level_a, level_b, event->cap_value, now_us);
  if (capture_recording) {
    const TraceEvent recorded = {
      event->cap_value, static_cast<uint16_t>(side->decoder.count),
      traceFlags(side->index, event->cap_edge == MCPWM_CAP_EDGE_POS, level_a, level_b, step), 0};
    capture_trace.push(recorded);
  }
  portEXIT_CRITICAL_ISR(&capture_lock);
  return false;
}

/// Machine that owns the capture unit (BJ-FRS-001, CAP-001 to CAP-003).
/**
 * Both edges of the first phase of each encoder are captured. The pins are
 * the ones the pulse counter of the encoder library already reads: a pin of
 * the processor can feed several of its units.
 */
class EdgeCapture : public StateMachine
{
public:
  /// One reading of a side, taken with the interrupt held off for the copy.
  struct Reading
  {
    int64_t count;
    int64_t mark_count;
    int64_t mark_us;
    uint32_t mark_ticks;
    uint32_t events;
    uint32_t rejected;
  };

  /// \param[in] left_edge_pin first phase of the left encoder.
  /// \param[in] left_direction_pin second phase of the left encoder.
  /// \param[in] right_edge_pin first phase of the right encoder.
  /// \param[in] right_direction_pin second phase of the right encoder.
  EdgeCapture(
    int left_edge_pin, int left_direction_pin, int right_edge_pin, int right_direction_pin)
  : StateMachine("CAPTURE", 100, EDGE_CAPTURE_TRANSITIONS, EDGE_CAPTURE_TRANSITION_COUNT)
  {
    capture_sides[0].edge_pin = static_cast<gpio_num_t>(left_edge_pin);
    capture_sides[0].direction_pin = static_cast<gpio_num_t>(left_direction_pin);
    capture_sides[0].index = 0;
    capture_sides[1].edge_pin = static_cast<gpio_num_t>(right_edge_pin);
    capture_sides[1].direction_pin = static_cast<gpio_num_t>(right_direction_pin);
    capture_sides[1].index = 1;
  }

  /// \return true when the capture runs.
  bool ready() const
  {
    return running_ && state() == ST_IDLE;
  }

  /// \return rate of the capture clock in hertz; zero before the capture runs.
  uint32_t tickHz() const
  {
    return tick_hz_;
  }

  /// \param[in] side 0 left, 1 right.
  /// \return captured count, mark and counters of that side.
  Reading read(uint8_t side) const
  {
    Reading reading;
    portENTER_CRITICAL(&capture_lock);
    const EdgeDecoder & decoder = capture_sides[side].decoder;
    reading.count = decoder.count;
    reading.mark_count = decoder.mark_count;
    reading.mark_us = decoder.mark_us;
    reading.mark_ticks = decoder.mark_ticks;
    reading.events = decoder.events;
    reading.rejected = decoder.rejected;
    portEXIT_CRITICAL(&capture_lock);
    return reading;
  }

  /// Give the store of the diagnostics its memory. Nothing is recorded yet.
  /// \param[in] memory room for the events.
  /// \param[in] capacity events that fit in it.
  void traceAttach(TraceEvent * memory, uint16_t capacity)
  {
    portENTER_CRITICAL(&capture_lock);
    capture_recording = false;
    capture_trace.attach(memory, capacity);
    portEXIT_CRITICAL(&capture_lock);
  }

  /// Stop recording and forget the memory of the store: the caller may free it after this.
  void traceDetach()
  {
    portENTER_CRITICAL(&capture_lock);
    capture_recording = false;
    capture_trace.detach();
    portEXIT_CRITICAL(&capture_lock);
  }

  /// Empty the store and record every event from now on.
  void traceBegin()
  {
    portENTER_CRITICAL(&capture_lock);
    capture_trace.clear();
    capture_recording = true;
    portEXIT_CRITICAL(&capture_lock);
  }

  /// Stop recording; the events stay in the store.
  void traceEnd()
  {
    portENTER_CRITICAL(&capture_lock);
    capture_recording = false;
    portEXIT_CRITICAL(&capture_lock);
  }

  /// \return events stored.
  uint16_t traceSize() const
  {
    portENTER_CRITICAL(&capture_lock);
    const uint16_t size = capture_trace.size();
    portEXIT_CRITICAL(&capture_lock);
    return size;
  }

  /// \return events that came with the store full.
  uint32_t traceLost() const
  {
    portENTER_CRITICAL(&capture_lock);
    const uint32_t lost = capture_trace.lost();
    portEXIT_CRITICAL(&capture_lock);
    return lost;
  }

  /// \return true when the store is full.
  bool traceFull() const
  {
    portENTER_CRITICAL(&capture_lock);
    const bool full = capture_trace.full();
    portEXIT_CRITICAL(&capture_lock);
    return full;
  }

  /// \return the store, to be read only while nothing is recorded.
  const EdgeTrace & trace() const
  {
    return capture_trace;
  }

protected:
  void step(uint32_t) override
  {
    switch (state()) {
      case ST_INIT:
        changeMachineState(ST_SETUP, true);
        break;
      case ST_SETUP:
        if (!running_) {
          logNote(name(), state(), "creating the capture timer and channels, library calls");
          if (!start()) {
            fail("capture unit not created", REASON_IO_ERROR);
            break;
          }
          running_ = true;
        }
        operational();
        changeMachineState(ST_IDLE, true);
        break;
      case ST_IDLE:
        break;
      default:
        fail("state with no handler", REASON_NO_HANDLER);
        break;
    }
  }

  /// The capture is of use to the others also during an emergency.
  bool stopsOnEmergency() const override
  {
    return false;
  }

private:
  /// Create timer and channels once. What was created stays: a retry does not create it twice.
  bool start()
  {
    if (timer_ == nullptr) {
      mcpwm_capture_timer_config_t timer_config = {};
      timer_config.group_id = 0;
      timer_config.clk_src = MCPWM_CAPTURE_CLK_SRC_DEFAULT;
      if (mcpwm_new_capture_timer(&timer_config, &timer_) != ESP_OK) {
        timer_ = nullptr;
        return false;
      }
    }
    for (uint8_t side = 0; side < 2; side++) {
      if (channels_[side] != nullptr) {
        continue;
      }
      // The decoder starts from zero with the level the pin has now.
      portENTER_CRITICAL(&capture_lock);
      capture_sides[side].decoder = EdgeDecoder();
      capture_sides[side].decoder.start(gpio_get_level(capture_sides[side].edge_pin) != 0);
      portEXIT_CRITICAL(&capture_lock);
      mcpwm_capture_channel_config_t channel_config = {};
      channel_config.gpio_num = capture_sides[side].edge_pin;
      channel_config.prescale = 1;
      // Both edges: the decoder needs the falling edge to take a spike back (CAP-001).
      channel_config.flags.pos_edge = true;
      channel_config.flags.neg_edge = true;
      // Same weak pull as the encoder library asks for, where the pin has one (CAP-010).
      channel_config.flags.pull_down =
        pinHasInternalPull(static_cast<uint8_t>(capture_sides[side].edge_pin));
      if (mcpwm_new_capture_channel(timer_, &channel_config, &channels_[side]) != ESP_OK) {
        channels_[side] = nullptr;
        return false;
      }
      mcpwm_capture_event_callbacks_t callbacks = {};
      callbacks.on_cap = onCapturedEdge;
      if (
        mcpwm_capture_channel_register_event_callbacks(
          channels_[side], &callbacks, &capture_sides[side]) != ESP_OK ||
        mcpwm_capture_channel_enable(channels_[side]) != ESP_OK) {
        return false;
      }
    }
    if (!timer_started_) {
      if (
        mcpwm_capture_timer_enable(timer_) != ESP_OK ||
        mcpwm_capture_timer_start(timer_) != ESP_OK) {
        return false;
      }
      timer_started_ = true;
    }
    return mcpwm_capture_timer_get_resolution(timer_, &tick_hz_) == ESP_OK && tick_hz_ > 0;
  }

  mcpwm_cap_timer_handle_t timer_ = nullptr;
  mcpwm_cap_channel_handle_t channels_[2] = {nullptr, nullptr};
  uint32_t tick_hz_ = 0;
  bool timer_started_ = false;
  bool running_ = false;
};

}  // namespace bj

#endif  // BLACKJACK_BASE_FW__BJ_EDGE_CAPTURE_HPP_
