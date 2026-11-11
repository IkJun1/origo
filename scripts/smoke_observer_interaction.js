#!/usr/bin/env node
"use strict";
/** Offline observer event-loop smoke using only Node built-ins.
 *
 * This validates keyboard/pointer interaction wiring, time continuity, and
 * first-person movement without a browser, GPU, CDN or external JS packages.
 * It is NOT a real WebGL visual regression; run a browser E2E separately.
 */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const py = fs.readFileSync("src/systema/i_integration/observer_page.py", "utf8");
const html = py.split("PAGE = r'''")[1]?.split("'''")[0];
assert.ok(html && html.includes("<script>"), "observer HTML not found");
const source = html.split("<script>")[1].split("</script>")[0];
new vm.Script(source, { filename: "observer-inline.js" });

const registry = new Map();
const create = (id) => ({
  id, value: id === "speed" ? "1" : "",
  style: {}, textContent: "", className: "", children: [],
  classList: {
    add() {}, remove() {}, toggle() {}
  },
  listeners: {},
  addEventListener(name, fn) { this.listeners[name] = fn; },
  appendChild(child) { this.children.push(child); },
  setPointerCapture() {},
  getContext() { return null; },
  getBoundingClientRect() { return {left:0,top:0,width:114,height:114}; },
  requestPointerLock() {}
});
const get = (id) => {
  if (!registry.has(id)) registry.set(id, create(id));
  return registry.get(id);
};
const listeners = {};
let scheduled;
let wall = 0;
let time_s = 0;
const requests = [];
let activeMode = null;
const worldBody = (id, position, static_ = false) => ({
  id,
  position,
  quaternion_wxyz: [1, 0, 0, 0],
  radius_m: id === "explorer_avatar" ? .34 : .2,
  color: [130, 156, 125],
  kind: "body",
  material: "granite",
  static: static_
});
function scene(dynamic=false) {
  return {
    seed: 41, time_s,
    terrain: dynamic ? null : {
      origin: [63, 63], pitch_m: 2, physical: true,
      heights_m: [[0, 0], [0, 0]]
    },
    landscape: null, water: null, explorer_id: "explorer_avatar",
    bodies: [
      worldBody("explorer_avatar", [64, 64, .5]),
      worldBody("stone", [63.25, 64.98, .2])
    ],
    plants: [], animals: [], grasps: []
  };
}
const context = {
  document: {
    getElementById: get,
    createElement: () => create("new"),
    querySelector: () => get("stage"),
    addEventListener(name, fn) { listeners["document:" + name] = fn; },
    hidden: false,
    pointerLockElement: null
  },
  window: {
    devicePixelRatio: 1,
    addEventListener(name, fn) { listeners[name] = fn; }
  },
  performance: { now: () => wall },
  requestAnimationFrame(fn) { scheduled = fn; },
  console, Math, Date, Float32Array, Promise,
  setTimeout, clearTimeout,
  fetch: async (url, options={}) => {
    const p = options.method==="POST" ? JSON.parse(options.body) : null;
    requests.push({url, method:options.method||"GET",payload:p});
    if (options.method === "POST") {
      if (url === "/api/tick" || url === "/api/drive")
        time_s += p.seconds;
      return {ok:true, json:async()=>({time_s}),text:async()=>""};
    }
    return {
      ok:true,
      json:async()=>url.startsWith("/api/scene3d")
        ? scene(url.includes("dynamic=1"))
        : {time_s,weather:{ambient_k:293.15},scene:"nature"},
      text:async()=>"",
    };
  }
};
vm.createContext(context);
vm.runInContext(source, context, {timeout:1500});

const flush = async () => {
  for (let i=0; i<12; i++) await Promise.resolve();
  await new Promise(resolve => setImmediate(resolve));
};
const tick = async (ms) => {
  wall=ms;
  assert.equal(typeof scheduled, "function");
  scheduled(wall);
  await flush();
};

(async () => {
  await flush();
  assert.equal(get("error").textContent, "", "UI failed during first scene load");
  assert.equal(get("viewModeName").textContent, "", "observer label should be initial markup");
  get("playButton").listeners.click();
  assert.equal(get("runStatus").textContent, "재생 중");
  get("pushStone").onclick();
  await flush();
  assert.equal(get("runStatus").textContent, "재생 중",
    "applying force must NOT pause playback");
  assert.ok(requests.some(r=>r.url==="/api/force"));

  await tick(300);
  assert.ok(requests.some(r=>r.url==="/api/tick"),
    "observer physics should continue after action");

  get("viewSwitch").listeners.click();
  assert.equal(get("viewModeName").textContent, "CHARACTER");
  assert.equal(get("runStatus").textContent, "재생 중");
  listeners.keydown({
    code:"KeyW",repeat:false,preventDefault(){},
  });
  await tick(650);
  assert.ok(requests.some(r=>r.url==="/api/drive"),
    "W key in character view must issue physical drive request");
  listeners.keyup({code:"KeyW"});
  listeners.keydown({code:"KeyE",repeat:false,preventDefault(){}});
  await flush();
  assert.ok(requests.some(r=>r.url==="/api/interact"),
    "E should request proximity-limited physical interaction");

  get("touchStick").listeners.pointerdown({
    pointerId:1,clientX:95,clientY:57,preventDefault(){}});
  await tick(900);
  assert.ok(requests.some(r=>r.url==="/api/drive" &&
    r.payload.move[0]!==0 || r.url==="/api/drive" && r.payload.move[1]!==0),
    "virtual joystick must issue a nonzero physical movement vector");
  get("touchStick").listeners.pointerup({pointerId:1});
  // Window blur must release a still-held touch pointer as well as keys.
  get("touchStick").listeners.pointerdown({
    pointerId:2,clientX:95,clientY:57,preventDefault(){}});
  await tick(1040);
  listeners.blur();
  await tick(1180);
  let drive = requests.filter(r=>r.url==="/api/drive").at(-1);
  assert.ok(drive.payload.move.every(v=>v===0),
    "window blur must release the virtual joystick");

  // A backgrounded tab must discard the queued jump and keyboard motion.
  listeners.keydown({code:"KeyW",repeat:false,preventDefault(){}});
  get("touchJump").listeners.click();
  context.document.hidden=true;
  listeners["document:visibilitychange"]();
  await tick(1320);
  drive = requests.filter(r=>r.url==="/api/drive").at(-1);
  assert.ok(drive.payload.move.every(v=>v===0) && !drive.payload.jump,
    "hidden tab must release keys and cancel a pending jump");
  context.document.hidden=false;
  get("touchJump").listeners.click();
  await tick(1460);
  assert.ok(requests.some(r=>r.url==="/api/drive" && r.payload.jump),
    "touch jump must reach the physical character command");
  get("touchInteract").listeners.click();
  await flush();

  get("touchStick").listeners.pointerdown({
    pointerId:3,clientX:95,clientY:57,preventDefault(){}});
  get("viewSwitch").listeners.click();
  assert.equal(get("viewModeName").textContent, "OBSERVER");
  get("viewSwitch").listeners.click();
  await tick(1600);
  drive = requests.filter(r=>r.url==="/api/drive").at(-1);
  assert.ok(drive.payload.move.every(v=>v===0),
    "re-entering character mode must not retain observer-era touch input");
  get("viewSwitch").listeners.click();
  assert.equal(get("viewModeName").textContent, "OBSERVER");
  assert.equal(get("runStatus").textContent, "재생 중");
  console.log(JSON.stringify({
    passed:true,simulated_time_s:time_s,
    actions:requests.filter(r=>r.method==="POST").map(r=>r.url),
    renderer:"mocked/no WebGL context",
    caveat:"browser GPU and visual appearance require real-browser E2E"
  },null,2));
})().catch(e => {console.error(e); process.exitCode=1;});
