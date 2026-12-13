// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the capture driver: it keeps the callbacks so that the test raises edges.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__DRIVER__MCPWM_CAP_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__DRIVER__MCPWM_CAP_H_

#include <cstdint>

typedef int esp_err_t;
#define ESP_OK 0
#define ESP_FAIL -1
#define MCPWM_CAPTURE_CLK_SRC_DEFAULT 0

enum mcpwm_capture_edge_t
{
  MCPWM_CAP_EDGE_POS,
  MCPWM_CAP_EDGE_NEG,
};
struct mcpwm_capture_event_data_t
{
  uint32_t cap_value;
  mcpwm_capture_edge_t cap_edge;
};
struct StubCaptureChannel;
typedef int * mcpwm_cap_timer_handle_t;
typedef StubCaptureChannel * mcpwm_cap_channel_handle_t;
typedef bool (*mcpwm_capture_event_cb_t)(
  mcpwm_cap_channel_handle_t, const mcpwm_capture_event_data_t *, void *);

struct mcpwm_capture_timer_config_t
{
  int group_id;
  int clk_src;
};
struct mcpwm_capture_channel_config_t
{
  int gpio_num;
  uint32_t prescale;
  struct
  {
    bool pos_edge;
    bool neg_edge;
    bool pull_down;
  } flags;
};
struct mcpwm_capture_event_callbacks_t
{
  mcpwm_capture_event_cb_t on_cap;
};
struct StubCaptureChannel
{
  int gpio_num;
  bool pull_down;
  bool pos_edge;
  bool neg_edge;
  mcpwm_capture_event_cb_t on_cap;
  void * user;
  bool enabled;
};

/// What the test sets and reads of the stand-in capture unit.
struct StubCapture
{
  bool fail_timer = false;
  int timers_created = 0;
  int channels_created = 0;
  StubCaptureChannel channels[2] = {};
};

inline StubCapture & stubCapture()
{
  static StubCapture capture;
  return capture;
}

inline esp_err_t mcpwm_new_capture_timer(
  const mcpwm_capture_timer_config_t *, mcpwm_cap_timer_handle_t * timer)
{
  static int handle = 0;
  if (stubCapture().fail_timer) {
    return ESP_FAIL;
  }
  stubCapture().timers_created++;
  *timer = &handle;
  return ESP_OK;
}
inline esp_err_t mcpwm_new_capture_channel(
  mcpwm_cap_timer_handle_t, const mcpwm_capture_channel_config_t * config,
  mcpwm_cap_channel_handle_t * channel)
{
  StubCaptureChannel * slot = &stubCapture().channels[stubCapture().channels_created % 2];
  stubCapture().channels_created++;
  slot->gpio_num = config->gpio_num;
  slot->pull_down = config->flags.pull_down;
  slot->pos_edge = config->flags.pos_edge;
  slot->neg_edge = config->flags.neg_edge;
  *channel = slot;
  return ESP_OK;
}
inline esp_err_t mcpwm_capture_channel_register_event_callbacks(
  mcpwm_cap_channel_handle_t channel, const mcpwm_capture_event_callbacks_t * callbacks,
  void * user)
{
  channel->on_cap = callbacks->on_cap;
  channel->user = user;
  return ESP_OK;
}
inline esp_err_t mcpwm_capture_channel_enable(mcpwm_cap_channel_handle_t channel)
{
  channel->enabled = true;
  return ESP_OK;
}
inline esp_err_t mcpwm_capture_timer_enable(mcpwm_cap_timer_handle_t)
{
  return ESP_OK;
}
inline esp_err_t mcpwm_capture_timer_start(mcpwm_cap_timer_handle_t)
{
  return ESP_OK;
}
inline esp_err_t mcpwm_capture_timer_get_resolution(mcpwm_cap_timer_handle_t, uint32_t * hertz)
{
  *hertz = 80000000;
  return ESP_OK;
}

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__DRIVER__MCPWM_CAP_H_
