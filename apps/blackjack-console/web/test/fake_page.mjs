// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

// A page with no browser, for the tests of console.js: the few objects of a
// browser that the page logic touches, each one recording what is done to it.

/** One element of the fake page. */
export class FakeElement {
  constructor(id = '') {
    this.id = id;
    this.handlers = {};
    this.dataset = {};
    this.style = {};
    this.childNodes = [];
    this.textContent = '';
    this.className = '';
    this.value = '';
    this.checked = false;
    this.type = '';
    this.scrollTop = 0;
    this.clientHeight = 0;
    this.scrollHeight = 0;
    const classes = new Set();
    this.classList = {
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
      toggle: (name, on) => (on ?? !classes.has(name) ? classes.add(name) : classes.delete(name)),
      contains: (name) => classes.has(name),
    };
  }
  get firstChild() {
    return this.childNodes[0] ?? null;
  }
  addEventListener(name, handler) {
    (this.handlers[name] ??= []).push(handler);
  }
  fire(name, event = {}) {
    for (const handler of this.handlers[name] ?? []) {
      handler({preventDefault() {}, ...event});
    }
  }
  appendChild(child) {
    this.childNodes.push(child);
    return child;
  }
  removeChild(child) {
    this.childNodes = this.childNodes.filter((one) => one !== child);
  }
  replaceChildren(...children) {
    this.childNodes = children;
  }
  querySelectorAll() {
    return [];
  }
  setPointerCapture() {}
  blur() {}
  focus() {}
  getContext() {
    return null; // no WebGL: the 3D view declares itself not ready
  }
}

/** The socket.io socket of the application, recording what the page emits. */
export class FakeSocket {
  constructor() {
    this.connected = true;
    this.sent = [];
    this.handlers = {};
  }
  emit(kind, data) {
    this.sent.push([kind, data]);
  }
  on(kind, handler) {
    this.handlers[kind] = handler;
  }
  kinds() {
    return this.sent.map(([kind]) => kind);
  }
}

/**
 * Puts a fake page in the globals and returns its parts.
 * @param {object} padButton dataset of the one pad button of the page.
 */
export function installPage(padButton = {x: '1', z: '0'}) {
  const elements = new Map();
  const windowObject = new FakeElement('window');
  windowObject.location = {host: 'board.test:7000', hostname: 'board.test'};
  windowObject.setTimeout = (...values) => setTimeout(...values);
  const pad = new FakeElement('pad');
  pad.dataset = padButton;
  const socket = new FakeSocket();
  const documentObject = {
    activeElement: null,
    getElementById(id) {
      if (!elements.has(id)) {
        elements.set(id, new FakeElement(id));
      }
      return elements.get(id);
    },
    createElement: (tag) => new FakeElement(tag),
    createTextNode: (text) => ({textContent: text}),
    querySelectorAll: (selector) => (selector === '.key[data-x]' ? [pad] : []),
    addEventListener() {},
  };
  globalThis.window = windowObject;
  globalThis.document = documentObject;
  globalThis.HTMLInputElement = FakeElement;
  globalThis.io = () => socket;
  globalThis.requestAnimationFrame = () => 0;
  return {window: windowObject, document: documentObject, socket, pad, byId: documentObject.getElementById};
}
