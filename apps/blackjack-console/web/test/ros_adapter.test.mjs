// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

// Tests of the adapter between ROS messages and the page. Run after the build:
//   node --test web/test
// REQ: BJ-SRS-CON-003 BJ-SRS-CON-004 BJ-SRS-CON-012 BJ-SRS-DRV-005

import assert from 'node:assert/strict';
import {test} from 'node:test';

import {
  BoardClock,
  headingOf,
  logLine,
  rollPitchDegrees,
  seconds,
  serviceFor,
  smoothedForDisplay,
  stampOf,
  SUBSCRIPTIONS,
  velocityFrame,
} from '../../assets/ros_adapter.js';

test('a ROS time goes to seconds and back', () => {
  const stamp = stampOf(1795854527.25);
  assert.deepEqual(stamp, {sec: 1795854527, nanosec: 250000000});
  assert.equal(seconds(stamp), 1795854527.25);
});

test('the clock of the board is unknown before the first message', () => {
  assert.equal(new BoardClock().now(100), null);
});

test('the clock of the board follows the message that travelled least', () => {
  const clock = new BoardClock();
  clock.note(stampOf(5000.0), 100.3); // 0.3 s on the way
  clock.note(stampOf(5001.0), 101.05); // 0.05 s on the way: the better one
  clock.note(stampOf(5002.0), 102.4);
  assert.ok(Math.abs(seconds(clock.now(110.0)) - 5009.95) < 1e-6);
});

test('a velocity command is stamped and lies in the plane', () => {
  const frame = velocityFrame('/blackjack/cmd_vel', stampOf(12.5), 0.2, -0.5);
  assert.equal(frame.op, 'publish');
  assert.equal(frame.topic, '/blackjack/cmd_vel');
  assert.deepEqual(frame.msg.header.stamp, {sec: 12, nanosec: 500000000});
  assert.deepEqual(frame.msg.twist.linear, {x: 0.2, y: 0, z: 0});
  assert.deepEqual(frame.msg.twist.angular, {x: 0, y: 0, z: -0.5});
});

test('every command of the page has its service, and no other kind has one', () => {
  assert.equal(serviceFor('estop', {}).service, 'emergency/request');
  assert.equal(serviceFor('reset', {}).service, 'emergency/release');
  assert.equal(serviceFor('pose_reset', {}).service, 'base_driver/reset_odometry');
  assert.equal(serviceFor('restart', {}).service, 'supervisor/restart_failed');
  assert.deepEqual(serviceFor('anim', {name: 'rain'}).args, {name: 'rain'});
  assert.deepEqual(serviceFor('bright', {level: '6'}).args, {level: 6});
  assert.equal(serviceFor('raw', {json: '{"T":0}'}), null);
  assert.equal(serviceFor('velocity', {}), null);
});

test('a log line keeps its four fields', () => {
  const line = logLine({
    stamp: {sec: 0, nanosec: 0},
    module: 'blackjack/UGV02',
    state: 20,
    state_name: 'IDLE',
    message: 'first feedback received',
  });
  assert.equal(
    line,
    '1970-01-01T00:00:00.000Z\tblackjack/UGV02\t20 IDLE\tfirst feedback received',
  );
  const sketch = logLine({
    stamp: {sec: 0, nanosec: 0},
    module: 'blackjack/SKETCH-BRIDGE',
    state: 20,
    state_name: '',
    message: 'watchdog tripped',
  });
  assert.equal(sketch.split('\t')[2], '20');
});

test('heading, roll and pitch come from the quaternion', () => {
  const half = Math.PI / 4;
  assert.ok(Math.abs(headingOf({z: Math.sin(half), w: Math.cos(half)}) - Math.PI / 2) < 1e-9);
  const level = rollPitchDegrees({x: 0, y: 0, z: 0.3, w: 0.95});
  assert.ok(Math.abs(level.r) < 1e-9 && Math.abs(level.p) < 1e-9);
  const tilted = rollPitchDegrees({x: Math.sin(0.1), y: 0, z: 0, w: Math.cos(0.1)});
  assert.ok(Math.abs(tilted.r - (0.2 * 180) / Math.PI) < 1e-6);
});

test('the page subscribes only to topics of the interface document', () => {
  const names = SUBSCRIPTIONS.map(([name]) => name);
  assert.equal(new Set(names).size, names.length);
  for (const needed of ['odometry/filtered', 'log', 'machine_states', 'emergency', 'link/raw']) {
    assert.ok(names.includes(needed), needed);
  }
  assert.ok(!names.includes('cmd_vel'));
});

test('an angle shown by the page moves towards a reading by one seventh, and starts at it', () => {
  assert.equal(smoothedForDisplay(undefined, 2.5), 2.5);
  assert.equal(smoothedForDisplay(Number.NaN, 2.5), 2.5);
  assert.ok(Math.abs(smoothedForDisplay(1.0, 2.4) - 1.2) < 1e-12);
  let shown = 0;
  for (let step = 0; step < 60; step += 1) {
    shown = smoothedForDisplay(shown, step % 2 ? 1.5 : 0.5); // a reading that shakes by 1 degree
  }
  assert.ok(Math.abs(shown - 1.0) < 0.1); // the view shakes by less than a tenth of it
});

test('the attitude of the page comes from the orientation computed by the base', () => {
  const names = SUBSCRIPTIONS.map(([name]) => name);
  assert.ok(names.includes('imu/base_orientation'));
  assert.ok(!names.includes('imu/data'));
});
