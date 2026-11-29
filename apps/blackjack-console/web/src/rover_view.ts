// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/**
 * @fileoverview 3D view of the rover pose for the Blackjack Console.
 *
 * The view draws the real rover: the triangles of the CAD model are filled
 * with the background colour and the sharp edges are drawn on top of them
 * with a depth test. Edges behind a surface are hidden, so only the outer,
 * visible lines remain. Plain WebGL, no library, no network.
 *
 * Frames: world and robot frames follow ROS REP 103, x forward, y left,
 * z up, metres and radians.
 */

/** Position and heading of the rover in the world frame. */
export interface Pose {
  x: number;
  y: number;
  /** Rotation about z, in radians, counter-clockwise from x. */
  heading: number;
}

/** Roll and pitch of the rover, in radians. */
export interface Attitude {
  roll: number;
  pitch: number;
}

/** An RGBA colour with components from 0 to 1. */
type Colour = readonly [number, number, number, number];

/** Buffers of one group of the model on the graphics card. */
interface ModelGroup {
  colour: Colour;
  points: WebGLBuffer;
  triangleIndex: WebGLBuffer;
  edgeIndex: WebGLBuffer;
  triangleIndexCount: number;
  edgeIndexCount: number;
}

/** Height above the ground that the camera looks at, in metres. */
const LOOK_AT_HEIGHT_M = 0.09;
/** Spacing of the ground grid, in metres. */
const GRID_STEP_M = 0.2;
/** Number of grid cells on each side of the rover. */
const GRID_CELLS = 12;
/** Minimum distance between two stored trail points, in metres. */
const TRAIL_STEP_M = 0.01;
/** Maximum number of trail points kept. */
const TRAIL_MAX_POINTS = 4000;
/** Vertical field of view of the camera, in radians. */
const FIELD_OF_VIEW_RAD = (32 * Math.PI) / 180;
/** Groups of the model, in drawing order. */
const GROUP_NAMES = ['rover', 'cover', 'top'] as const;

const FILL_COLOUR: Colour = [0.082, 0.11, 0.096, 1];
const GROUP_COLOUR: Record<(typeof GROUP_NAMES)[number], Colour> = {
  rover: [0.88, 0.91, 0.87, 1],
  cover: [0.49, 0.75, 0.52, 1],
  top: [0.91, 0.48, 0.17, 1],
};
const GRID_MINOR_COLOUR: Colour = [0.88, 0.91, 0.87, 0.1];
const GRID_MAJOR_COLOUR: Colour = [0.88, 0.91, 0.87, 0.26];
const TRAIL_COLOUR: Colour = [0.91, 0.48, 0.17, 0.85];
const AXIS_X_COLOUR: Colour = [0.87, 0.33, 0.27, 1];
const AXIS_Y_COLOUR: Colour = [0.49, 0.75, 0.52, 1];

const VERTEX_SHADER = `
  attribute vec3 position;
  uniform mat4 transform;
  void main() {
    gl_Position = transform * vec4(position, 1.0);
  }`;

const FRAGMENT_SHADER = `
  precision mediump float;
  uniform vec4 colour;
  void main() {
    gl_FragColor = colour;
  }`;

/**
 * Decodes base64 text into bytes.
 * @param text Base64 text.
 * @return The decoded bytes, in a buffer of their own.
 */
function decodeBytes(text: string): ArrayBuffer {
  const binary = atob(text);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes.buffer;
}

/**
 * Multiplies two 4x4 matrices stored by columns.
 * @return The product a * b.
 */
function multiply(a: Float32Array, b: Float32Array): Float32Array {
  const out = new Float32Array(16);
  for (let row = 0; row < 4; row++) {
    for (let column = 0; column < 4; column++) {
      let sum = 0;
      for (let k = 0; k < 4; k++) {
        sum += a[k * 4 + row] * b[column * 4 + k];
      }
      out[column * 4 + row] = sum;
    }
  }
  return out;
}

/**
 * Builds the matrix that places the robot frame in the world frame.
 * @return Translation * yaw * pitch * roll, by columns.
 */
function robotToWorld(pose: Pose, attitude: Attitude): Float32Array {
  const ch = Math.cos(pose.heading);
  const sh = Math.sin(pose.heading);
  const cp = Math.cos(attitude.pitch);
  const sp = Math.sin(attitude.pitch);
  const cr = Math.cos(attitude.roll);
  const sr = Math.sin(attitude.roll);
  // prettier-ignore
  return new Float32Array([
    ch * cp, sh * cp, -sp, 0,
    ch * sp * sr - sh * cr, sh * sp * sr + ch * cr, cp * sr, 0,
    ch * sp * cr + sh * sr, sh * sp * cr - ch * sr, cp * cr, 0,
    pose.x, pose.y, 0, 1,
  ]);
}

/** Draws the rover, its trail and the ground in one WebGL canvas. */
export class RoverView {
  /** True when WebGL and the rover model are both available. */
  readonly ready: boolean;

  private readonly gl: WebGLRenderingContext | null;
  private readonly groups: ModelGroup[] = [];
  private readonly camera = {azimuth: -2.2, elevation: 0.45, distance: 0.95};
  private pose: Pose = {x: 0, y: 0, heading: 0};
  private attitude: Attitude = {roll: 0, pitch: 0};
  private trail: number[] = [];
  private trailChanged = true;
  private gridOrigin: [number, number] | null = null;
  private gridCounts = {minor: 0, major: 0};
  private positionAttribute = 0;
  private transformUniform: WebGLUniformLocation | null = null;
  private colourUniform: WebGLUniformLocation | null = null;
  private sceneBuffer: WebGLBuffer | null = null;
  private trailBuffer: WebGLBuffer | null = null;

  /**
   * @param canvas Canvas to draw on.
   * @param model Content of rover_model.js, or undefined when it is missing.
   */
  constructor(
    private readonly canvas: HTMLCanvasElement,
    model: RoverModel | undefined,
  ) {
    this.gl = canvas.getContext('webgl', {antialias: true, alpha: true});
    this.ready = this.gl !== null && model !== undefined;
    if (this.gl === null) {
      return;
    }
    this.createProgram(this.gl);
    if (model !== undefined) {
      this.loadModel(this.gl, model);
    }
    this.sceneBuffer = this.gl.createBuffer();
    this.trailBuffer = this.gl.createBuffer();
    this.attachPointer();
    const frame = () => {
      this.draw();
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  /** Sets the pose to draw and extends the trail. */
  setPose(pose: Pose, attitude: Attitude): void {
    this.pose = pose;
    this.attitude = attitude;
    const n = this.trail.length;
    const moved =
      n === 0 ||
      Math.hypot(this.trail[n - 3] - pose.x, this.trail[n - 2] - pose.y) >
        TRAIL_STEP_M;
    if (moved) {
      this.trail.push(pose.x, pose.y, 0.002);
      if (this.trail.length > TRAIL_MAX_POINTS * 3) {
        this.trail.splice(0, 3);
      }
      this.trailChanged = true;
    }
  }

  /** Forgets the trail. */
  clearTrail(): void {
    this.trail = [];
    this.trailChanged = true;
  }

  /** Compiles the one shader program of the view. */
  private createProgram(gl: WebGLRenderingContext): void {
    const program = gl.createProgram();
    const sources: [number, string][] = [
      [gl.VERTEX_SHADER, VERTEX_SHADER],
      [gl.FRAGMENT_SHADER, FRAGMENT_SHADER],
    ];
    for (const [type, source] of sources) {
      const shader = gl.createShader(type);
      if (shader === null) {
        continue;
      }
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    gl.useProgram(program);
    this.positionAttribute = gl.getAttribLocation(program, 'position');
    this.transformUniform = gl.getUniformLocation(program, 'transform');
    this.colourUniform = gl.getUniformLocation(program, 'colour');
    gl.enableVertexAttribArray(this.positionAttribute);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.clearColor(0, 0, 0, 0);
  }

  /** Uploads the triangles and the edges of every group of the model. */
  private loadModel(gl: WebGLRenderingContext, model: RoverModel): void {
    for (const name of GROUP_NAMES) {
      const source = model.groups[name];
      if (source === undefined) {
        continue;
      }
      const quantised = new Int16Array(decodeBytes(source.p));
      const points = new Float32Array(quantised.length);
      for (let i = 0; i < quantised.length; i++) {
        points[i] = quantised[i] * model.unitMetres;
      }
      const group: ModelGroup = {
        colour: GROUP_COLOUR[name],
        points: gl.createBuffer(),
        triangleIndex: gl.createBuffer(),
        edgeIndex: gl.createBuffer(),
        triangleIndexCount: source.triangles * 3,
        edgeIndexCount: source.edges * 2,
      };
      gl.bindBuffer(gl.ARRAY_BUFFER, group.points);
      gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, group.triangleIndex);
      gl.bufferData(
        gl.ELEMENT_ARRAY_BUFFER,
        new Uint16Array(decodeBytes(source.t)),
        gl.STATIC_DRAW,
      );
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, group.edgeIndex);
      gl.bufferData(
        gl.ELEMENT_ARRAY_BUFFER,
        new Uint16Array(decodeBytes(source.e)),
        gl.STATIC_DRAW,
      );
      this.groups.push(group);
    }
  }

  /** Orbit with a drag, zoom with the wheel. */
  private attachPointer(): void {
    let last: [number, number] | null = null;
    const canvas = this.canvas;
    canvas.addEventListener('pointerdown', event => {
      last = [event.clientX, event.clientY];
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener('pointermove', event => {
      if (last === null) {
        return;
      }
      this.camera.azimuth -= (event.clientX - last[0]) * 0.008;
      const elevation =
        this.camera.elevation + (event.clientY - last[1]) * 0.006;
      this.camera.elevation = Math.min(1.5, Math.max(0.05, elevation));
      last = [event.clientX, event.clientY];
    });
    canvas.addEventListener('pointerup', () => {
      last = null;
    });
    canvas.addEventListener(
      'wheel',
      event => {
        event.preventDefault();
        const distance = this.camera.distance * (event.deltaY > 0 ? 1.1 : 0.9);
        this.camera.distance = Math.min(8, Math.max(0.35, distance));
      },
      {passive: false},
    );
  }

  /**
   * Builds projection * view for the orbit camera around the rover.
   * @return The matrix, by columns.
   */
  private cameraMatrix(): Float32Array {
    const {azimuth, elevation, distance} = this.camera;
    const target = [this.pose.x, this.pose.y, LOOK_AT_HEIGHT_M];
    const eye = [
      target[0] + distance * Math.cos(elevation) * Math.cos(azimuth),
      target[1] + distance * Math.cos(elevation) * Math.sin(azimuth),
      target[2] + distance * Math.sin(elevation),
    ];
    const forward = [
      (target[0] - eye[0]) / distance,
      (target[1] - eye[1]) / distance,
      (target[2] - eye[2]) / distance,
    ];
    // side = forward x up, with up = z.
    const sideLength = Math.hypot(forward[0], forward[1]);
    const side = [forward[1] / sideLength, -forward[0] / sideLength, 0];
    const up = [
      side[1] * forward[2] - side[2] * forward[1],
      side[2] * forward[0] - side[0] * forward[2],
      side[0] * forward[1] - side[1] * forward[0],
    ];
    const dot = (a: number[], b: number[]) =>
      a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    // prettier-ignore
    const view = new Float32Array([
      side[0], up[0], -forward[0], 0,
      side[1], up[1], -forward[1], 0,
      side[2], up[2], -forward[2], 0,
      -dot(side, eye), -dot(up, eye), dot(forward, eye), 1,
    ]);
    const scale = 1 / Math.tan(FIELD_OF_VIEW_RAD / 2);
    const aspect = this.canvas.width / this.canvas.height;
    const near = 0.02;
    const far = 40;
    // prettier-ignore
    const projection = new Float32Array([
      scale / aspect, 0, 0, 0,
      0, scale, 0, 0,
      0, 0, (far + near) / (near - far), -1,
      0, 0, (2 * far * near) / (near - far), 0,
    ]);
    return multiply(projection, view);
  }

  /**
   * Rebuilds the ground grid and the world axes when the rover has moved to
   * another grid cell.
   */
  private updateScene(gl: WebGLRenderingContext): void {
    const originX = Math.round(this.pose.x / GRID_STEP_M) * GRID_STEP_M;
    const originY = Math.round(this.pose.y / GRID_STEP_M) * GRID_STEP_M;
    if (
      this.gridOrigin !== null &&
      this.gridOrigin[0] === originX &&
      this.gridOrigin[1] === originY
    ) {
      return;
    }
    this.gridOrigin = [originX, originY];
    const minor: number[] = [];
    const major: number[] = [];
    const reach = GRID_CELLS * GRID_STEP_M;
    for (let i = -GRID_CELLS; i <= GRID_CELLS; i++) {
      const x = originX + i * GRID_STEP_M;
      const y = originY + i * GRID_STEP_M;
      const isMajorX = Math.abs(Math.round(x / GRID_STEP_M)) % 5 === 0;
      const isMajorY = Math.abs(Math.round(y / GRID_STEP_M)) % 5 === 0;
      (isMajorX ? major : minor).push(
        ...[x, originY - reach, 0, x, originY + reach, 0],
      );
      (isMajorY ? major : minor).push(
        ...[originX - reach, y, 0, originX + reach, y, 0],
      );
    }
    const axes = [0, 0, 0.001, 0.3, 0, 0.001, 0, 0, 0.001, 0, 0.3, 0.001];
    this.gridCounts = {minor: minor.length / 3, major: major.length / 3};
    gl.bindBuffer(gl.ARRAY_BUFFER, this.sceneBuffer);
    gl.bufferData(
      gl.ARRAY_BUFFER,
      new Float32Array([...minor, ...major, ...axes]),
      gl.DYNAMIC_DRAW,
    );
  }

  /** Draws one frame. */
  private draw(): void {
    const gl = this.gl;
    if (gl === null) {
      return;
    }
    const canvas = this.canvas;
    const ratio = Math.min(2, window.devicePixelRatio || 1);
    // Size as drawn on the screen: the page is scaled by --ui-scale.
    const box = canvas.getBoundingClientRect();
    const width = Math.max(1, Math.round(box.width * ratio));
    const height = Math.max(1, Math.round(box.height * ratio));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    gl.viewport(0, 0, width, height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const camera = this.cameraMatrix();
    const position = this.positionAttribute;

    // Rover: filled faces first, pushed back a little, then the edges.
    const robot = multiply(camera, robotToWorld(this.pose, this.attitude));
    gl.uniformMatrix4fv(this.transformUniform, false, robot);
    for (const group of this.groups) {
      gl.bindBuffer(gl.ARRAY_BUFFER, group.points);
      gl.vertexAttribPointer(position, 3, gl.FLOAT, false, 0, 0);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1, 2);
      gl.uniform4fv(this.colourUniform, FILL_COLOUR);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, group.triangleIndex);
      gl.drawElements(
        gl.TRIANGLES,
        group.triangleIndexCount,
        gl.UNSIGNED_SHORT,
        0,
      );
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.uniform4fv(this.colourUniform, group.colour);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, group.edgeIndex);
      gl.drawElements(gl.LINES, group.edgeIndexCount, gl.UNSIGNED_SHORT, 0);
    }

    // Ground, world axes and trail, in the world frame. The rover hides them.
    this.updateScene(gl);
    gl.uniformMatrix4fv(this.transformUniform, false, camera);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.sceneBuffer);
    gl.vertexAttribPointer(position, 3, gl.FLOAT, false, 0, 0);
    const {minor, major} = this.gridCounts;
    gl.uniform4fv(this.colourUniform, GRID_MINOR_COLOUR);
    gl.drawArrays(gl.LINES, 0, minor);
    gl.uniform4fv(this.colourUniform, GRID_MAJOR_COLOUR);
    gl.drawArrays(gl.LINES, minor, major);
    gl.uniform4fv(this.colourUniform, AXIS_X_COLOUR);
    gl.drawArrays(gl.LINES, minor + major, 2);
    gl.uniform4fv(this.colourUniform, AXIS_Y_COLOUR);
    gl.drawArrays(gl.LINES, minor + major + 2, 2);

    gl.bindBuffer(gl.ARRAY_BUFFER, this.trailBuffer);
    if (this.trailChanged) {
      gl.bufferData(
        gl.ARRAY_BUFFER,
        new Float32Array(this.trail),
        gl.DYNAMIC_DRAW,
      );
      this.trailChanged = false;
    }
    gl.vertexAttribPointer(position, 3, gl.FLOAT, false, 0, 0);
    gl.uniform4fv(this.colourUniform, TRAIL_COLOUR);
    gl.drawArrays(gl.LINE_STRIP, 0, this.trail.length / 3);
  }
}
