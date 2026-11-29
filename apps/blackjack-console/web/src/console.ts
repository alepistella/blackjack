// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/**
 * @fileoverview Page logic of the Blackjack Console.
 *
 * The page holds no robot logic. It shows what the application sends and
 * sends what the operator asks. The message names are those of the class
 * WebConsole (blackjack_base/machines/web_console.py). Timers in a browser
 * are events: nothing in this file waits.
 *
 * Two modes (BJ-SRS-CON-001). DIRECT: the application owns the link and the
 * page speaks to it alone. ROS: the application has left the link; the page
 * commands and observes the robot through the gateway of the ROS system
 * (ros_gateway.ts), and asks the application only to change mode.
 */

import {headingOf, logLine, rollPitchDegrees, smoothedForDisplay} from './ros_adapter.js';
import {RosGateway} from './ros_gateway.js';
import {Attitude, Pose, RoverView} from './rover_view.js';

/** Values of one telemetry domain, by key. */
type DomainValues = Record<string, number | string>;

/** Message "telemetry": values by domain and the pose from the odometers. */
interface TelemetryMessage {
  domains?: Record<string, DomainValues>;
  /** Seconds since the last feedback frame, or null before the first one. */
  age: number | null;
  frames?: number;
  pose?: Pose & {distance: number};
}

/** State of one machine of the application. */
interface MachineState {
  name: string;
  /** State as "number NAME". */
  state: string;
  /** ROS 2 lifecycle state that the state corresponds to. */
  lifecycle?: string;
  errors: number;
  last_error: string;
}

/** Status line of the sketch, as relayed by the application. */
interface McuStatus {
  fw?: string;
  anim?: string;
  bright?: number;
  rx?: number;
  rxb?: number;
  tx?: number;
  rxdrop?: number;
  txdrop?: number;
}

/** Message "state": machines, link counters and microcontroller status. */
interface StateMessage {
  namespace: string;
  mode: string;
  /** Why the last change of mode was refused, or empty. */
  mode_message?: string;
  machines?: MachineState[];
  link: {rx: number; tx: number};
  emergency: boolean;
  mcu?: McuStatus;
  mcu_age: number | null;
}

/** Message "log": lines of the application log. */
interface LogMessage {
  lines?: string[];
  /** True when the lines replace what the panel shows. */
  replay?: boolean;
}

/** One frame of the link to the rover. */
interface RawFrame {
  dir: 'RX' | 'TX';
  t: string;
  text: string;
}

/** Message "reply": a command sent to the rover, or its reply. */
interface ReplyMessage {
  t: string;
  command?: object;
  reply?: object;
}

/** Signs of a drive direction: linear (forward +) and angular (left +). */
type Direction = readonly [number, number];

/** Maximum number of lines kept in each log panel. */
const MAX_LOG_LINES = 600;
/** Period at which a held motion command is renewed, in milliseconds. */
const DRIVE_RENEW_MS = 100;
/** Period at which the age of the rover feedback is checked, in ms. */
const FEEDBACK_CHECK_MS = 250;
/** Order of the telemetry domains in the panel. */
const DOMAIN_ORDER = ['motion', 'odometry', 'attitude', 'imu', 'power'];
/** Animations of the LED matrix, as known by the sketch. */
const ANIMATIONS = ['off', 'scan', 'pulse', 'rain', 'radar', 'link', 'solid'];
/**
 * Direction of each drive key. The four diagonal keys combine a linear and
 * an angular speed, so the rover follows an arc.
 */
const DRIVE_KEYS: Record<string, Direction> = {
  w: [1, 0],
  s: [-1, 0],
  a: [0, 1],
  d: [0, -1],
  q: [1, 1],
  e: [1, -1],
  z: [-1, 1],
  c: [-1, -1],
};
/** Raw commands offered as presets: label and JSON text. */
const RAW_PRESETS: readonly (readonly [string, string])[] = [
  ['IMU data', '{"T":126}'],
  ['Base feedback', '{"T":130}'],
  ['Feedback on', '{"T":131,"cmd":1}'],
  ['Feedback off', '{"T":131,"cmd":0}'],
  ['Feedback 50 ms', '{"T":142,"cmd":50}'],
  ['Echo off', '{"T":143,"cmd":0}'],
  ['Heartbeat 3 s', '{"T":136,"cmd":3000}'],
  ['Lights off', '{"T":132,"IO4":0,"IO5":0}'],
  ['OLED default', '{"T":-3}'],
];

/**
 * Returns the element with the given id.
 * @throws {Error} When the page has no such element.
 */
function byId<T extends HTMLElement = HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (element === null) {
    throw new Error(`the page has no element with id ${id}`);
  }
  return element as T;
}

const socket = io(`http://${window.location.host}`);
const view = new RoverView(
  byId<HTMLCanvasElement>('view'),
  globalThis.BJ_ROVER_MODEL,
);
const paused: Record<string, boolean> = {raw: false, applog: false};
let lastFeedbackMs = 0;
let shownNamespace: string | null = null;
let heldDirections = new Map<string, Direction>();
let wasMoving = false;

/** Port of the gateway of the ROS system on the board (BJ-ICD-001 chapter 6). */
const GATEWAY_PORT = 9090;
/** Least time between two redraws of the telemetry in mode ROS, in ms. */
const ROS_TELEMETRY_MS = 100;
/** Message kinds that always go to the application, whatever the mode. */
const APPLICATION_KINDS = ['hello', 'namespace', 'mode'];

let mode = 'DIRECT';
let gateway: RosGateway | null = null;
/** What the ROS topics last said, kept to build the panels. */
const ros = {
  domains: {} as Record<string, DomainValues>,
  pose: {x: 0, y: 0, heading: 0, distance: 0},
  frames: 0,
  drawn: 0,
  machines: [] as MachineState[],
  link: {rx: 0, tx: 0},
  emergency: true,
  mcu: {} as McuStatus,
  supervisor: '',
};

/** Shows a note beside the mode buttons. */
function modeNote(text: string): void {
  byId('modeNote').textContent = text;
}

/**
 * Sends one message: to the application in mode DIRECT, to the robot through
 * the gateway in mode ROS. While the gateway is not reachable no command is
 * sent (BJ-SRS-CON-006).
 */
function send(kind: string, data: object = {}): void {
  if (mode !== 'ROS' || APPLICATION_KINDS.includes(kind)) {
    socket.emit(kind, data);
    return;
  }
  if (gateway === null || !gateway.connected) {
    modeNote('gateway not reachable: nothing sent');
    return;
  }
  const values = data as Record<string, unknown>;
  if (kind === 'velocity') {
    gateway.velocity(Number(values['x'] ?? 0), Number(values['z'] ?? 0));
  } else if (kind === 'stop') {
    gateway.velocity(0, 0);
  } else if (
    !gateway.request(kind, values, (answer) => {
      modeNote(`${kind}: ${answer.success ? 'done' : 'refused'} ${answer.message}`);
    })
  ) {
    modeNote(`${kind} is not available in mode ROS`);
  }
}

/**
 * Sets the text and the colour class of a status pill.
 * @param level One of ok, warn, bad, or empty.
 */
function setPill(element: HTMLElement, text: string, level = ''): void {
  element.textContent = text;
  element.className = level ? `pill ${level}` : 'pill';
}

/**
 * Formats a telemetry value for display.
 * @return Text with a fixed number of decimals for fractions.
 */
function formatValue(value: number | string): string {
  if (typeof value !== 'number' || Number.isInteger(value)) {
    return String(value);
  }
  return value.toFixed(Math.abs(value) < 10 ? 3 : 2);
}

/** Creates a span with a class and a text. */
function span(className: string, text: string): HTMLSpanElement {
  const element = document.createElement('span');
  element.className = className;
  element.textContent = text;
  return element;
}

/**
 * Appends a row to a log panel, keeps the panel bounded and follows the end
 * when the operator has not scrolled back.
 * @param pauseKey Key in the paused map, when the panel can pause.
 */
function appendRow(
  panel: HTMLElement,
  row: HTMLElement,
  pauseKey?: string,
): void {
  if (pauseKey !== undefined && paused[pauseKey]) {
    return;
  }
  const follows =
    panel.scrollTop + panel.clientHeight >= panel.scrollHeight - 30;
  panel.appendChild(row);
  while (panel.childNodes.length > MAX_LOG_LINES && panel.firstChild) {
    panel.removeChild(panel.firstChild);
  }
  if (follows) {
    panel.scrollTop = panel.scrollHeight;
  }
}

/**
 * Returns the colour class of a machine state text.
 * @param text State as "number NAME".
 */
function stateClass(text: string): string {
  if (/ERROR|FAILURE|EMERGENCY/.test(text)) {
    return 'st-bad';
  }
  return /WAIT|INIT|SETUP|CONFIGURE/.test(text) ? 'st-wait' : 'st-ok';
}

/** Releases every held drive key and pad button. */
function releaseAll(): void {
  heldDirections = new Map();
  for (const key of document.querySelectorAll('.key.held')) {
    key.classList.remove('held');
  }
}

/** Tells whether the operator is typing in a text field. */
function isTyping(): boolean {
  const active = document.activeElement;
  return active instanceof HTMLInputElement && active.type === 'text';
}

// ---- Messages from the application ----------------------------------------

/** Shows the telemetry by domain and moves the rover in the 3D view. */
function onTelemetry(message: TelemetryMessage): void {
  const domains = message.domains ?? {};
  if (message.age !== null && message.age !== undefined) {
    lastFeedbackMs = Date.now() - message.age * 1000;
  }
  const names = Object.keys(domains);
  if (names.length > 0) {
    const rank = (name: string) =>
      DOMAIN_ORDER.includes(name)
        ? DOMAIN_ORDER.indexOf(name)
        : DOMAIN_ORDER.length;
    names.sort((a, b) => rank(a) - rank(b));
    const panel = byId('domains');
    panel.textContent = '';
    for (const name of names) {
      const block = document.createElement('div');
      block.className = 'domain';
      block.appendChild(span('eyebrow', name));
      const grid = document.createElement('div');
      grid.className = 'kv';
      for (const [key, value] of Object.entries(domains[name])) {
        grid.appendChild(span('k', key));
        grid.appendChild(span('v', formatValue(value)));
      }
      block.appendChild(grid);
      panel.appendChild(block);
    }
  }
  if (message.pose) {
    const degrees = domains['attitude'] ?? {};
    const attitude: Attitude = {
      roll: (Number(degrees['r'] ?? 0) * Math.PI) / 180,
      pitch: (Number(degrees['p'] ?? 0) * Math.PI) / 180,
    };
    view.setPose(message.pose, attitude);
    const {x, y, heading, distance} = message.pose;
    const headingDeg = ((heading * 180) / Math.PI).toFixed(1);
    byId('poseText').textContent =
      `x ${x.toFixed(3)} m   y ${y.toFixed(3)} m   heading ${headingDeg} deg` +
      `   travelled ${distance.toFixed(3)} m   frames ${message.frames ?? 0}`;
  }
}

/** Shows the state of the machines, the link and the microcontroller. */
function onState(message: StateMessage): void {
  const namespaceField = byId<HTMLInputElement>('ns');
  if (
    document.activeElement !== namespaceField &&
    shownNamespace !== message.namespace
  ) {
    namespaceField.value = message.namespace;
    shownNamespace = message.namespace;
  }
  byId('modeDirect').classList.toggle('on', message.mode === 'DIRECT');
  byId('modeRos').classList.toggle('on', message.mode === 'ROS');
  byId('linkCount').textContent =
    `rx ${message.link.rx} / tx ${message.link.tx}`;
  byId('estop').classList.toggle('latched', message.emergency);
  byId('estop').textContent = message.emergency
    ? 'Emergency in force'
    : 'Emergency stop';

  const body = document.createElement('tbody');
  for (const machine of message.machines ?? []) {
    const row = document.createElement('tr');
    const nameCell = document.createElement('td');
    const stateCell = document.createElement('td');
    nameCell.textContent = machine.name;
    stateCell.className = `s ${stateClass(machine.state)}`;
    stateCell.textContent = machine.state;
    if (machine.lifecycle) {
      const lifecycle = document.createElement('div');
      lifecycle.className = 'lifecycle';
      lifecycle.textContent = machine.lifecycle;
      stateCell.appendChild(lifecycle);
    }
    if (machine.errors) {
      const error = document.createElement('div');
      const detail = machine.last_error ? `: ${machine.last_error}` : '';
      error.className = 'err';
      error.textContent = `errors ${machine.errors}${detail}`;
      nameCell.appendChild(error);
    }
    row.append(nameCell, stateCell);
    body.appendChild(row);
  }
  const table = byId<HTMLTableElement>('machines');
  table.replaceChild(body, table.tBodies[0]);

  const mcu = message.mcu ?? {};
  if (mcu.fw) {
    const age = message.mcu_age === null ? '-' : `${message.mcu_age} s`;
    byId('mcuText').textContent =
      `firmware ${mcu.fw}   status age ${age}\n` +
      `uart rx ${mcu.rx} lines (${mcu.rxb ?? '-'} bytes) tx ${mcu.tx}   ` +
      `dropped rx ${mcu.rxdrop} tx ${mcu.txdrop}`;
    byId('brightV').textContent = String(mcu.bright);
    const slider = byId<HTMLInputElement>('bright');
    if (document.activeElement !== slider) {
      slider.value = String(mcu.bright);
    }
  } else {
    byId('mcuText').textContent = 'microcontroller: no status';
  }
  for (const button of byId('anims').children) {
    const name = (button as HTMLElement).dataset['name'];
    button.classList.toggle('on', name === mcu.anim);
  }
}

/**
 * Appends lines of the application log. A line has four tab-separated
 * fields: timestamp, module, module state, message.
 */
function onLog(message: LogMessage): void {
  const filter = byId<HTMLInputElement>('logFilter').value.trim().toLowerCase();
  const panel = byId('applog');
  if (message.replay) {
    panel.textContent = '';
  }
  for (const line of message.lines ?? []) {
    if (filter && !line.toLowerCase().includes(filter)) {
      continue;
    }
    const fields = line.split('\t');
    const row = document.createElement('div');
    if (fields.length >= 4) {
      const stateStyle = /ERROR|FAILURE/.test(fields[2]) ? 'lbad' : 'ls';
      row.appendChild(span('lt', `${fields[0]}\t`));
      row.appendChild(span('lm', `${fields[1]}\t`));
      row.appendChild(span(stateStyle, `${fields[2]}\t`));
      row.appendChild(document.createTextNode(fields.slice(3).join('\t')));
    } else {
      row.textContent = line;
    }
    appendRow(panel, row, 'applog');
  }
}

/** Appends frames of the link to the rover, as sent and received. */
function onRaw(message: {frames?: RawFrame[]}): void {
  const hideFeedback = byId<HTMLInputElement>('rawHideFb').checked;
  for (const frame of message.frames ?? []) {
    const isFeedback = frame.dir === 'RX' && /"T":\s*1001/.test(frame.text);
    if (hideFeedback && isFeedback) {
      continue;
    }
    const row = document.createElement('div');
    const style = frame.dir === 'TX' ? 'tx' : 'rx';
    row.appendChild(span('t', `${frame.t}  `));
    row.appendChild(span(style, `${frame.dir}  ${frame.text.trim()}`));
    appendRow(byId('raw'), row, 'raw');
  }
}

/** Appends a command or its reply to the replies panel. */
function onReply(message: ReplyMessage): void {
  const row = document.createElement('div');
  const label = message.command ? 'CMD  ' : 'RPL  ';
  const content = JSON.stringify(message.command ?? message.reply);
  row.appendChild(span('t', `${message.t}  `));
  row.appendChild(span(message.command ? 'tx' : 'rx', label + content));
  appendRow(byId('replies'), row);
}

socket.on('connect', () => {
  setPill(byId('pillSocket'), 'online', 'ok');
  send('hello');
});
socket.on('disconnect', () => {
  setPill(byId('pillSocket'), 'offline', 'bad');
  releaseAll();
});
socket.on('telemetry', (message: TelemetryMessage) => {
  if (mode === 'DIRECT') {
    onTelemetry(message);
  }
});
socket.on('state', onApplicationState);
socket.on('log', (message: LogMessage) => {
  if (mode === 'DIRECT') {
    onLog(message);
  }
});
socket.on('raw', (message: {frames?: RawFrame[]}) => {
  if (mode === 'DIRECT') {
    onRaw(message);
  }
});
socket.on('reply', onReply);

/**
 * Takes the state sent by the application. In mode DIRECT it is shown as it
 * is; in mode ROS only the mode and the namespace come from the application,
 * the rest from the robot.
 */
function onApplicationState(message: StateMessage): void {
  if (message.mode_message) {
    modeNote(message.mode_message);
  }
  if (message.mode !== mode) {
    mode = message.mode;
    if (mode === 'ROS') {
      openGateway(message.namespace);
    } else {
      gateway?.close();
      gateway = null;
      modeNote('');
    }
  }
  if (mode === 'DIRECT') {
    onState(message);
  }
}

/** Opens the gateway of the ROS system and asks it to take the link. */
function openGateway(namespace: string): void {
  modeNote('connecting to the gateway');
  const one = new RosGateway(
    `ws://${window.location.hostname}:${GATEWAY_PORT}`,
    namespace,
    onRosTopic,
    (connected) => {
      modeNote(connected ? 'gateway connected' : 'gateway not reachable');
      if (connected) {
        one.call('supervisor/take_link', 'std_srvs/srv/Trigger', {}, (answer) =>
          modeNote(`ROS system: ${answer.message || 'link taken'}`),
        );
      }
    },
  );
  gateway = one;
  one.open();
}

/** Shows the state of the robot as the ROS topics tell it. */
function showRosState(): void {
  onState({
    namespace: shownNamespace ?? '',
    mode: 'ROS',
    machines: ros.machines,
    link: ros.link,
    emergency: ros.emergency,
    mcu: ros.mcu,
    mcu_age: 0,
  });
}

/** Takes one message of a topic of the robot (BJ-SRS-CON-004). */
function onRosTopic(topic: string, message: Record<string, unknown>): void {
  const m = message as Record<string, never>;
  switch (topic) {
    case 'wheel_odometry':
      ros.frames += 1;
      lastFeedbackMs = Date.now();
      ros.domains['motion'] = {L: m['left_speed_mps'], R: m['right_speed_mps']};
      ros.domains['odometry'] = {
        ...ros.domains['odometry'],
        odl: m['left_counts'],
        odr: m['right_counts'],
      };
      if (Date.now() - ros.drawn >= ROS_TELEMETRY_MS) {
        ros.drawn = Date.now();
        onTelemetry({
          domains: ros.domains,
          age: null,
          frames: ros.frames,
          pose: ros.pose,
        });
      }
      break;
    case 'odometry/wheel':
    case 'odometry/filtered': {
      const pose = (m['pose'] as Record<string, never>)['pose'] as {
        position: {x: number; y: number};
        orientation: {z: number; w: number};
      };
      const prefix = topic === 'odometry/wheel' ? 'wheel' : 'fused';
      ros.domains['odometry'] = {
        ...ros.domains['odometry'],
        [`${prefix} x`]: pose.position.x,
        [`${prefix} y`]: pose.position.y,
        [`${prefix} yaw`]: headingOf(pose.orientation),
      };
      if (topic === 'odometry/filtered') {
        const moved = Math.hypot(
          pose.position.x - ros.pose.x,
          pose.position.y - ros.pose.y,
        );
        ros.pose = {
          x: pose.position.x,
          y: pose.position.y,
          heading: headingOf(pose.orientation),
          distance: ros.pose.distance + moved,
        };
      }
      break;
    }
    case 'imu/data_raw': {
      const a = m['linear_acceleration'] as {x: number; y: number; z: number};
      const g = m['angular_velocity'] as {x: number; y: number; z: number};
      ros.domains['imu'] = {ax: a.x, ay: a.y, az: a.z, gx: g.x, gy: g.y, gz: g.z};
      break;
    }
    case 'imu/base_orientation': {
      // Roll and pitch as the base computes them, smoothed for the display (BJ-SRS-CON-012).
      const read = rollPitchDegrees(
        m['orientation'] as {x: number; y: number; z: number; w: number},
      );
      const shown = (ros.domains['attitude'] ?? {}) as {r?: number; p?: number};
      ros.domains['attitude'] = {
        r: smoothedForDisplay(shown.r, read.r),
        p: smoothedForDisplay(shown.p, read.p),
      };
      break;
    }
    case 'battery_state':
      ros.domains['power'] = {v: m['voltage']};
      break;
    case 'link/raw':
      onRaw({
        frames: [
          {
            dir: m['direction'] === 0 ? 'RX' : 'TX',
            t: new Date().toISOString(),
            text: String(m['text']),
          },
        ],
      });
      break;
    case 'link/status':
      ros.link = {rx: Number(m['rx_lines']), tx: Number(m['tx_lines'])};
      showRosState();
      break;
    case 'mcu/status':
      ros.mcu = {
        fw: m['firmware_version'],
        anim: m['animation'],
        bright: m['brightness'],
        rx: m['uart_rx_lines'],
        rxb: m['uart_rx_bytes'],
        tx: m['uart_tx_lines'],
        rxdrop: m['uart_rx_dropped'],
        txdrop: m['uart_tx_dropped'],
      };
      break;
    case 'emergency':
      ros.emergency = Boolean(m['data']);
      showRosState();
      break;
    case 'machine_states':
      ros.machines = (m['machines'] as Record<string, never>[]).map((one) => ({
        name: String(one['name']),
        state: `${one['state']} ${one['state_name']}`,
        lifecycle: String(one['lifecycle']),
        errors: Number(one['error_count']),
        last_error: String(one['last_error']),
      }));
      showRosState();
      break;
    case 'log':
      onLog({lines: [logLine(m as never)]});
      break;
    case 'supervisor/state':
      ros.supervisor = String(m['data']);
      modeNote(`supervisor: ${ros.supervisor}`);
      break;
    default:
      break;
  }
}

/** Asks for a mode. Leaving mode ROS, the ROS system frees the link first. */
function askMode(target: string): void {
  if (target === mode) {
    return;
  }
  if (target === 'ROS') {
    socket.emit('mode', {mode: 'ROS'});
    return;
  }
  send('stop'); // zero speed before the link changes hands (BJ-SRS-CON-010)
  const leave = () => socket.emit('mode', {mode: 'DIRECT'});
  if (gateway === null || !gateway.connected) {
    leave();
    return;
  }
  modeNote('asking the ROS system to free the link');
  gateway.call('supervisor/release_link', 'std_srvs/srv/Trigger', {}, () => {
    // The nodes deactivate one after the other: give them their time.
    window.setTimeout(leave, 1500);
  });
}

byId('modeDirect').addEventListener('click', () => askMode('DIRECT'));
byId('modeRos').addEventListener('click', () => askMode('ROS'));

// ---- Rover feedback indicator ----------------------------------------------

setInterval(() => {
  const pill = byId('pillRover');
  if (!lastFeedbackMs) {
    setPill(pill, 'no data');
    return;
  }
  const age = (Date.now() - lastFeedbackMs) / 1000;
  if (age < 0.5) {
    setPill(pill, 'live', 'ok');
  } else {
    setPill(pill, `silent ${age.toFixed(1)} s`, age < 2 ? 'warn' : 'bad');
  }
}, FEEDBACK_CHECK_MS);

// ---- Commands from the operator --------------------------------------------

byId('estop').addEventListener('click', () => {
  releaseAll();
  send('estop');
});
byId('reset').addEventListener('click', () => send('reset'));
byId('stopBtn').addEventListener('click', () => {
  releaseAll();
  send('stop');
});
byId('poseReset').addEventListener('click', () => {
  send('pose_reset');
  view.clearTrail();
});
byId('trailClear').addEventListener('click', () => view.clearTrail());
byId('restartFailed').addEventListener('click', () => send('restart'));

/** Sends the namespace typed by the operator. */
function applyNamespace(): void {
  send('namespace', {name: byId<HTMLInputElement>('ns').value.trim()});
  shownNamespace = null;
}
byId('nsSet').addEventListener('click', applyNamespace);
byId('ns').addEventListener('keydown', event => {
  if (event.key === 'Enter') {
    applyNamespace();
    byId('ns').blur();
  }
});

/** Sends the raw command typed by the operator. */
function sendRaw(): void {
  send('raw', {json: byId<HTMLInputElement>('rawIn').value});
}
byId('rawSend').addEventListener('click', sendRaw);
byId('rawIn').addEventListener('keydown', event => {
  if (event.key === 'Enter') {
    sendRaw();
  }
});

for (const [label, json] of RAW_PRESETS) {
  const button = document.createElement('button');
  button.className = 'btn small';
  button.textContent = label;
  button.addEventListener('click', () => {
    byId<HTMLInputElement>('rawIn').value = json;
  });
  byId('presets').appendChild(button);
}

for (const name of ANIMATIONS) {
  const button = document.createElement('button');
  button.className = 'btn small';
  button.textContent = name;
  button.dataset['name'] = name;
  button.addEventListener('click', () => send('anim', {name}));
  byId('anims').appendChild(button);
}
byId('bright').addEventListener('change', () => {
  send('bright', {level: Number(byId<HTMLInputElement>('bright').value)});
});
byId('lin').addEventListener('input', () => {
  const speed = Number(byId<HTMLInputElement>('lin').value);
  byId('linV').textContent = `${speed.toFixed(2)} m/s`;
});
byId('ang').addEventListener('input', () => {
  const speed = Number(byId<HTMLInputElement>('ang').value);
  byId('angV').textContent = `${speed.toFixed(2)} rad/s`;
});

for (const button of document.querySelectorAll<HTMLElement>('[data-clear]')) {
  button.addEventListener('click', () => {
    byId(button.dataset['clear'] ?? '').textContent = '';
  });
}
for (const button of document.querySelectorAll<HTMLElement>('[data-pause]')) {
  button.addEventListener('click', () => {
    const key = button.dataset['pause'] ?? '';
    paused[key] = !paused[key];
    button.classList.toggle('on', paused[key]);
    button.textContent = paused[key] ? 'Resume' : 'Pause';
  });
}

// ---- Driving ----------------------------------------------------------------
// A motion command is sent only while a key or a pad button is held and the
// operator has armed the pad. It is renewed every DRIVE_RENEW_MS and a stop
// is sent on release. The driver board class adds its own timeout.

/** Tells whether the operator has armed the drive pad. */
function isArmed(): boolean {
  return byId<HTMLInputElement>('armed').checked;
}

window.addEventListener('keydown', event => {
  if (isTyping()) {
    return;
  }
  if (event.key === ' ') {
    event.preventDefault();
    releaseAll();
    send('stop');
    return;
  }
  const key = event.key.toLowerCase();
  const direction = DRIVE_KEYS[key];
  if (direction !== undefined && isArmed()) {
    heldDirections.set(key, direction);
  }
});
window.addEventListener('keyup', event => {
  heldDirections.delete(event.key.toLowerCase());
});
window.addEventListener('blur', releaseAll);
// The page is closing while it commands a motion: one last stop is attempted
// (BJ-SRS-SAF-012). If it does not leave, the timeout of the driver stops the
// rover.
window.addEventListener('pagehide', () => {
  if (wasMoving || heldDirections.size > 0) {
    releaseAll();
    wasMoving = false;
    send('stop');
  }
});

for (const button of document.querySelectorAll<HTMLElement>('.key[data-x]')) {
  const linear = Number(button.dataset['x']);
  const angular = Number(button.dataset['z']);
  const id = `pad${linear}${angular}`;
  button.addEventListener('pointerdown', event => {
    if (!isArmed()) {
      return;
    }
    button.setPointerCapture(event.pointerId);
    heldDirections.set(id, [linear, angular]);
    button.classList.add('held');
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    button.addEventListener(name, () => {
      heldDirections.delete(id);
      button.classList.remove('held');
    });
  }
}
byId('armed').addEventListener('change', () => {
  if (!isArmed()) {
    releaseAll();
  }
});

setInterval(() => {
  const held = [...heldDirections.values()];
  if (held.length > 0 && isArmed() && socket.connected) {
    const linear = Math.sign(held.reduce((sum, d) => sum + d[0], 0));
    const angular = Math.sign(held.reduce((sum, d) => sum + d[1], 0));
    send('velocity', {
      x: linear * Number(byId<HTMLInputElement>('lin').value),
      z: angular * Number(byId<HTMLInputElement>('ang').value),
    });
    wasMoving = true;
  } else if (wasMoving) {
    wasMoving = false;
    send('stop');
  }
}, DRIVE_RENEW_MS);

if (!view.ready) {
  byId('viewNote').textContent =
    'The 3D view needs WebGL and the file rover_model.js.';
}
