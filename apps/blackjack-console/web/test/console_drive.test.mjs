// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

// Tests of the drive controls of the page, with the real console.js on a fake
// page and a clock moved by the test. Run after the build:
//   node --test web/test
// REQ: BJ-SRS-CON-009 BJ-SRS-SAF-012

import assert from 'node:assert/strict';
import {mock, test} from 'node:test';

import {installPage} from './fake_page.mjs';

mock.timers.enable({apis: ['setInterval', 'setTimeout', 'Date']});
const page = installPage();
await import('../../assets/console.js');
const armed = page.byId('armed');
page.byId('lin').value = '0.2';
page.byId('ang').value = '0.5';

/** Arms the pad, forgets what was sent and leaves no control held. */
function fresh() {
  page.window.fire('blur');
  mock.timers.tick(200);
  armed.checked = true;
  page.socket.sent.length = 0;
}

/** Moves the clock and returns the kinds of the messages sent meanwhile. */
function during(milliseconds) {
  const before = page.socket.sent.length;
  mock.timers.tick(milliseconds);
  return page.socket.sent.slice(before).map(([kind]) => kind);
}

test('a held drive key sends the velocity command at 10 Hz', () => {
  fresh();
  page.window.fire('keydown', {key: 'w'});
  const sent = during(1000);
  assert.ok(sent.every((kind) => kind === 'velocity'));
  assert.ok(sent.length >= 8 && sent.length <= 12, `${sent.length} commands in one second`);
  assert.deepEqual(page.socket.sent.at(-1), ['velocity', {x: 0.2, z: 0}]);
  page.window.fire('keyup', {key: 'w'});
});

test('a held pad button sends the velocity command at 10 Hz', () => {
  fresh();
  page.pad.fire('pointerdown', {pointerId: 1});
  const sent = during(2000);
  assert.ok(sent.length >= 16 && sent.length <= 24, `${sent.length} commands in two seconds`);
  page.pad.fire('pointerup');
  assert.deepEqual(during(300), ['stop']);
});

test('releasing the key sends one stop and no further command', () => {
  fresh();
  page.window.fire('keydown', {key: 'a'});
  during(500);
  page.window.fire('keyup', {key: 'A'});
  assert.deepEqual(during(150), ['stop']);
  assert.deepEqual(during(1000), []);
});

test('a page that loses the focus stops the rover', () => {
  fresh();
  page.window.fire('keydown', {key: 'q'});
  during(500);
  page.window.fire('blur');
  assert.deepEqual(during(150), ['stop']);
  assert.deepEqual(during(1000), []);
});

test('a page that is closed while it drives attempts a stop at once', () => {
  fresh();
  page.window.fire('keydown', {key: 's'});
  during(500);
  page.socket.sent.length = 0;
  page.window.fire('pagehide');
  assert.deepEqual(page.socket.kinds(), ['stop']);
  assert.deepEqual(during(1000), []);
});

test('a page that is closed at rest sends nothing', () => {
  fresh();
  page.window.fire('pagehide');
  assert.deepEqual(page.socket.kinds(), []);
});

test('the space bar stops at once and releases every control', () => {
  fresh();
  page.window.fire('keydown', {key: 'w'});
  during(300);
  page.socket.sent.length = 0;
  page.window.fire('keydown', {key: ' '});
  assert.equal(page.socket.kinds()[0], 'stop');
  assert.ok(!during(1000).includes('velocity'));
});

test('no command leaves a pad that is not armed', () => {
  fresh();
  armed.checked = false;
  page.window.fire('keydown', {key: 'w'});
  page.pad.fire('pointerdown', {pointerId: 1});
  assert.deepEqual(during(1000), []);
});

test('disarming while a key is held stops the rover', () => {
  fresh();
  page.window.fire('keydown', {key: 'w'});
  during(300);
  armed.checked = false;
  armed.fire('change');
  assert.deepEqual(during(150), ['stop']);
});
