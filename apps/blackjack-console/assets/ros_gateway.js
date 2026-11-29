// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0
/**
 * @fileoverview Client of the WebSocket gateway of the ROS system.
 *
 * The rosbridge protocol, version 2, with the three operations the console
 * uses: publish, subscribe, call_service (BJ-ICD-001 chapter 6). No library:
 * the page works with no access to the Internet (BJ-SRS-CON-007). Nothing
 * here waits: the socket calls back.
 */
import { BoardClock, SUBSCRIPTIONS, serviceFor, velocityFrame, } from './ros_adapter.js';
/** Connection to the gateway for one namespace. */
export class RosGateway {
    url;
    namespace;
    onTopic;
    onLink;
    socket = null;
    clock = new BoardClock();
    pending = new Map();
    calls = 0;
    /** Velocity commands not sent because the gateway or its clock was missing. */
    notSent = 0;
    constructor(url, namespace, onTopic, onLink) {
        this.url = url;
        this.namespace = namespace;
        this.onTopic = onTopic;
        this.onLink = onLink;
    }
    /** True while commands can be sent (BJ-SRS-CON-006). */
    get connected() {
        return this.socket !== null && this.socket.readyState === WebSocket.OPEN;
    }
    /** Opens the connection and subscribes to the topics of the robot. */
    open() {
        this.close();
        const socket = new WebSocket(this.url);
        this.socket = socket;
        socket.addEventListener('open', () => {
            for (const [topic, type] of SUBSCRIPTIONS) {
                this.sendFrame({ op: 'subscribe', topic: this.name(topic), type });
            }
            this.onLink(true);
        });
        socket.addEventListener('close', () => {
            if (this.socket === socket) {
                this.onLink(false);
            }
        });
        socket.addEventListener('message', (event) => {
            this.take(JSON.parse(String(event.data)));
        });
    }
    /** Closes the connection. */
    close() {
        const socket = this.socket;
        this.socket = null;
        socket?.close();
    }
    /** Publishes one velocity command with the time of the board. */
    velocity(linear, angular) {
        const stamp = this.clock.now(Date.now() / 1000);
        if (!this.connected || stamp === null) {
            this.notSent += 1;
            return;
        }
        this.sendFrame(velocityFrame(this.name('cmd_vel'), stamp, linear, angular));
    }
    /**
     * Calls the service that a message kind of the page stands for.
     * @return False when the kind has no service in mode ROS.
     */
    request(kind, data, done) {
        const call = serviceFor(kind, data);
        if (call === null) {
            return false;
        }
        this.call(call.service, call.type, call.args, done);
        return true;
    }
    /** Calls one service of the robot; the answer comes through `done`. */
    call(service, type, args, done) {
        if (!this.connected) {
            done({ success: false, message: 'gateway not reachable' });
            return;
        }
        this.calls += 1;
        const id = `call-${this.calls}`;
        this.pending.set(id, done);
        this.sendFrame({
            op: 'call_service',
            id,
            service: this.name(service),
            type,
            args,
        });
    }
    name(relative) {
        return `/${this.namespace}/${relative}`;
    }
    sendFrame(frame) {
        this.socket?.send(JSON.stringify(frame));
    }
    take(frame) {
        if (frame['op'] === 'service_response') {
            const done = this.pending.get(String(frame['id']));
            this.pending.delete(String(frame['id']));
            const values = (frame['values'] ?? {});
            done?.({
                success: frame['result'] !== false && values['success'] !== false,
                message: String(values['message'] ?? ''),
            });
            return;
        }
        if (frame['op'] !== 'publish') {
            return;
        }
        const prefix = `/${this.namespace}/`;
        const topic = String(frame['topic']);
        const message = frame['msg'];
        const header = message['header'];
        const stamp = header?.stamp ?? message['stamp'];
        if (stamp !== undefined) {
            this.clock.note(stamp, Date.now() / 1000);
        }
        this.onTopic(topic.startsWith(prefix) ? topic.slice(prefix.length) : topic, message);
    }
}
