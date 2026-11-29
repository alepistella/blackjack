// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

// Tests of the client of the gateway, with a WebSocket that the test owns.
// Run after the build:
//   node --test web/test
// REQ: BJ-SRS-CON-006 BJ-SRS-CON-008

import assert from 'node:assert/strict';
import {test} from 'node:test';

import {RosGateway} from '../../assets/ros_gateway.js';

/** A WebSocket that opens, closes and receives only when the test says so. */
class FakeWebSocket {
  static OPEN = 1;
  static last = null;
  constructor(url) {
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    this.handlers = {};
    FakeWebSocket.last = this;
  }
  addEventListener(name, handler) {
    this.handlers[name] = handler;
  }
  send(text) {
    this.sent.push(JSON.parse(text));
  }
  close() {
    this.readyState = 3;
  }
  becomeOpen() {
    this.readyState = FakeWebSocket.OPEN;
    this.handlers.open();
  }
  drop() {
    this.readyState = 3;
    this.handlers.close();
  }
  receive(frame) {
    this.handlers.message({data: JSON.stringify(frame)});
  }
  operations() {
    return this.sent.map((frame) => frame.op);
  }
}
globalThis.WebSocket = FakeWebSocket;

/** Returns a gateway for the namespace bj01 with what it told the page. */
function gatewayUnderTest() {
  const told = {link: [], topics: []};
  const gateway = new RosGateway(
    'ws://board.test:9090',
    'bj01',
    (topic, message) => told.topics.push([topic, message]),
    (connected) => told.link.push(connected),
  );
  gateway.open();
  return {gateway, told, socket: FakeWebSocket.last};
}

/** A message of the robot stamped with the present time, to teach the clock. */
function stampedNow() {
  const now = Date.now() / 1000;
  const stamp = {sec: Math.floor(now), nanosec: 0};
  return {op: 'publish', topic: '/bj01/link/status', msg: {header: {stamp}}};
}

test('opening returns at once and nothing is sent before the gateway answers', () => {
  const {gateway, told, socket} = gatewayUnderTest();
  assert.equal(gateway.connected, false);
  assert.deepEqual(socket.sent, []);
  assert.deepEqual(told.link, []);
  socket.becomeOpen();
  assert.deepEqual(told.link, [true]);
  assert.ok(socket.operations().every((operation) => operation === 'subscribe'));
  assert.ok(socket.sent.length > 0);
});

test('no velocity command leaves while the gateway is not reachable', () => {
  const {gateway, socket} = gatewayUnderTest();
  gateway.velocity(0.2, 0);
  assert.deepEqual(socket.sent, []);
  assert.equal(gateway.notSent, 1);
});

test('no velocity command leaves before the time of the board is known', () => {
  const {gateway, socket} = gatewayUnderTest();
  socket.becomeOpen();
  gateway.velocity(0.2, 0);
  assert.ok(!socket.operations().includes('publish'));
  assert.equal(gateway.notSent, 1);
  socket.receive(stampedNow());
  gateway.velocity(0.2, 0);
  const command = socket.sent.at(-1);
  assert.equal(command.op, 'publish');
  assert.equal(command.topic, '/bj01/cmd_vel');
});

test('a lost gateway is told to the page and stops the commands', () => {
  const {gateway, told, socket} = gatewayUnderTest();
  socket.becomeOpen();
  socket.receive(stampedNow());
  socket.drop();
  assert.deepEqual(told.link, [true, false]);
  assert.equal(gateway.connected, false);
  const before = socket.sent.length;
  gateway.velocity(0.2, 0);
  assert.equal(socket.sent.length, before);
  assert.equal(gateway.notSent, 1);
});

test('a service asked with no gateway is refused at once, with the reason', () => {
  const {gateway, socket} = gatewayUnderTest();
  const answers = [];
  gateway.call('emergency/request', 'std_srvs/srv/Trigger', {}, (answer) => answers.push(answer));
  assert.deepEqual(answers, [{success: false, message: 'gateway not reachable'}]);
  assert.deepEqual(socket.sent, []);
});

test('a service call returns at once and its answer comes back later', () => {
  const {gateway, socket} = gatewayUnderTest();
  socket.becomeOpen();
  const answers = [];
  gateway.call('emergency/request', 'std_srvs/srv/Trigger', {}, (answer) => answers.push(answer));
  const call = socket.sent.at(-1);
  assert.equal(call.op, 'call_service');
  assert.equal(call.service, '/bj01/emergency/request');
  assert.deepEqual(answers, []);
  socket.receive({op: 'service_response', id: call.id, result: true, values: {success: true, message: 'latch set'}});
  assert.deepEqual(answers, [{success: true, message: 'latch set'}]);
});

test('a refusal of the robot reaches the page as a refusal', () => {
  const {gateway, socket} = gatewayUnderTest();
  socket.becomeOpen();
  const answers = [];
  gateway.call('emergency/release', 'std_srvs/srv/Trigger', {}, (answer) => answers.push(answer));
  const call = socket.sent.at(-1);
  socket.receive({op: 'service_response', id: call.id, result: true, values: {success: false, message: 'cause present'}});
  assert.deepEqual(answers, [{success: false, message: 'cause present'}]);
});

test('a topic of the rover reaches the page with its name in the namespace', () => {
  const {told, socket} = gatewayUnderTest();
  socket.becomeOpen();
  socket.receive({op: 'publish', topic: '/bj01/emergency', msg: {data: true}});
  assert.deepEqual(told.topics, [['emergency', {data: true}]]);
});
