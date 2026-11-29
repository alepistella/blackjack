// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/**
 * @fileoverview From ROS messages to what the panels of the page show.
 *
 * Pure functions and one small store, with no access to the page and none to
 * the network: they are tested with Node. The interfaces are those of
 * BJ-ICD-001 chapter 3; the gateway speaks the rosbridge protocol, version 2.
 */

/** A ROS time. */
export interface Stamp {
  sec: number;
  nanosec: number;
}

/** Seconds of a ROS time. */
export function seconds(stamp: Stamp): number {
  return stamp.sec + stamp.nanosec * 1e-9;
}

/** A ROS time from seconds. */
export function stampOf(time: number): Stamp {
  const sec = Math.floor(time);
  return {sec, nanosec: Math.round((time - sec) * 1e9)};
}

/**
 * Clock of the board, as the page knows it from the stamps it receives.
 *
 * A velocity command carries the time of the board, so that the driver can
 * refuse a command that travelled for too long (BJ-SRS-DRV-005). The offset
 * is taken from the freshest message: the delay of the network makes a
 * command look older, never younger.
 */
export class BoardClock {
  private offset: number | null = null;

  /** Takes the stamp of a message received now. */
  note(stamp: Stamp, localSeconds: number): void {
    const offset = seconds(stamp) - localSeconds;
    // The largest offset seen belongs to the message that travelled least.
    if (this.offset === null || offset > this.offset) {
      this.offset = offset;
    }
  }

  /** Time of the board now, or null before the first message. */
  now(localSeconds: number): Stamp | null {
    return this.offset === null ? null : stampOf(localSeconds + this.offset);
  }
}

/** Frame of the rosbridge protocol that publishes a velocity command. */
export function velocityFrame(
  topic: string,
  stamp: Stamp,
  linear: number,
  angular: number,
): object {
  return {
    op: 'publish',
    topic,
    msg: {
      header: {stamp, frame_id: 'base_footprint'},
      twist: {
        linear: {x: linear, y: 0, z: 0},
        angular: {x: 0, y: 0, z: angular},
      },
    },
  };
}

/** Service and request for each message kind of the page (BJ-SRS-CON-003). */
export function serviceFor(
  kind: string,
  data: Record<string, unknown>,
): {service: string; type: string; args: object} | null {
  const trigger = 'std_srvs/srv/Trigger';
  switch (kind) {
    case 'estop':
      return {service: 'emergency/request', type: trigger, args: {}};
    case 'reset':
      return {service: 'emergency/release', type: trigger, args: {}};
    case 'pose_reset':
      return {service: 'base_driver/reset_odometry', type: trigger, args: {}};
    case 'restart':
      return {service: 'supervisor/restart_failed', type: trigger, args: {}};
    case 'anim':
      return {
        service: 'mcu/set_animation',
        type: 'blackjack_interfaces/srv/SetMatrixAnimation',
        args: {name: String(data['name'] ?? '')},
      };
    case 'bright':
      return {
        service: 'mcu/set_brightness',
        type: 'blackjack_interfaces/srv/SetMatrixBrightness',
        args: {level: Number(data['level'] ?? 0)},
      };
    default:
      return null;
  }
}

/** One log line of the topic `log` as the four fields the panel shows. */
export function logLine(message: {
  stamp: Stamp;
  module: string;
  state: number;
  state_name: string;
  message: string;
}): string {
  const time = new Date(seconds(message.stamp) * 1000).toISOString();
  const state = `${message.state} ${message.state_name}`.trim();
  return [time, message.module, state, message.message].join('\t');
}

/** Heading in radians of a planar orientation quaternion. */
export function headingOf(orientation: {z: number; w: number}): number {
  return 2 * Math.atan2(orientation.z, orientation.w);
}

/** Roll and pitch in degrees of an orientation quaternion. */
export function rollPitchDegrees(q: {
  x: number;
  y: number;
  z: number;
  w: number;
}): {r: number; p: number} {
  const roll = Math.atan2(
    2 * (q.w * q.x + q.y * q.z),
    1 - 2 * (q.x * q.x + q.y * q.y),
  );
  const sine = Math.max(-1, Math.min(1, 2 * (q.w * q.y - q.z * q.x)));
  const degrees = 180 / Math.PI;
  return {r: roll * degrees, p: Math.asin(sine) * degrees};
}

/** Share of the difference taken at every message when an angle is smoothed for the display. */
export const DISPLAY_SHARE = 1 / 7;

/** Move a displayed angle towards a new reading by a share of the difference (BJ-SRS-CON-012). */
export function smoothedForDisplay(shown: number | undefined, reading: number): number {
  if (shown === undefined || !Number.isFinite(shown)) {
    return reading;
  }
  return shown + DISPLAY_SHARE * (reading - shown);
}

/** Topics the page subscribes to in mode ROS, with their types. */
export const SUBSCRIPTIONS: readonly (readonly [string, string])[] = [
  ['wheel_odometry', 'blackjack_interfaces/msg/WheelOdometry'],
  ['odometry/wheel', 'nav_msgs/msg/Odometry'],
  ['odometry/filtered', 'nav_msgs/msg/Odometry'],
  ['imu/data_raw', 'sensor_msgs/msg/Imu'],
  ['imu/base_orientation', 'sensor_msgs/msg/Imu'],
  ['imu/mag', 'sensor_msgs/msg/MagneticField'],
  ['battery_state', 'sensor_msgs/msg/BatteryState'],
  ['link/raw', 'blackjack_interfaces/msg/LinkLine'],
  ['link/status', 'blackjack_interfaces/msg/LinkStatus'],
  ['mcu/status', 'blackjack_interfaces/msg/McuStatus'],
  ['emergency', 'std_msgs/msg/Bool'],
  ['machine_states', 'blackjack_interfaces/msg/MachineStates'],
  ['log', 'blackjack_interfaces/msg/LogLine'],
  ['supervisor/state', 'std_msgs/msg/String'],
];
