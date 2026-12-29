import { readFile } from 'node:fs/promises';
import { setTimeout as delay } from 'node:timers/promises';
import { join } from 'node:path';

const DEFAULT_GAME_ORIGIN = 'https://endfield.hypergryph.com';
const WIDTH = 1280;
const HEIGHT = 720;
// Keep the captured viewport close to the aspect ratio used by MaaEnd templates.
const minimumFrameHeight = 684;
const maximumFrameHeight = 780;
const maxReply = 8 * 1024 * 1024;
const fixedKeys = new Map([
  [8, ['Backspace', 'Backspace']], [9, ['Tab', 'Tab']], [13, ['Enter', 'Enter']],
  [16, ['Shift', 'ShiftLeft', 8]], [17, ['Control', 'ControlLeft', 2]],
  [18, ['Alt', 'AltLeft', 1]], [19, ['Pause', 'Pause']], [20, ['CapsLock', 'CapsLock']],
  [27, ['Escape', 'Escape']], [32, [' ', 'Space']], [33, ['PageUp', 'PageUp']],
  [34, ['PageDown', 'PageDown']], [35, ['End', 'End']], [36, ['Home', 'Home']],
  [37, ['ArrowLeft', 'ArrowLeft']], [38, ['ArrowUp', 'ArrowUp']],
  [39, ['ArrowRight', 'ArrowRight']], [40, ['ArrowDown', 'ArrowDown']],
  [45, ['Insert', 'Insert']], [46, ['Delete', 'Delete']],
  [160, ['Shift', 'ShiftLeft', 8]], [161, ['Shift', 'ShiftRight', 8]],
  [162, ['Control', 'ControlLeft', 2]], [163, ['Control', 'ControlRight', 2]],
  [164, ['Alt', 'AltLeft', 1]], [165, ['Alt', 'AltRight', 1]],
  [186, [';', 'Semicolon']], [187, ['=', 'Equal']], [188, [',', 'Comma']],
  [189, ['-', 'Minus']], [190, ['.', 'Period']], [191, ['/', 'Slash']],
  [192, ['`', 'Backquote']], [219, ['[', 'BracketLeft']], [220, ['\\', 'Backslash']],
  [221, [']', 'BracketRight']], [222, ["'", 'Quote']],
]);
const buttons = [ ['left', 1], ['right', 2], ['middle', 4] ];

function keyFor(vk) {
  if (fixedKeys.has(vk)) return fixedKeys.get(vk);
  const char = String.fromCharCode(vk);
  if (vk >= 48 && vk <= 57) return [char, `Digit${char}`];
  if (vk >= 65 && vk <= 90) return [char.toLowerCase(), `Key${char}`];
  if (vk >= 112 && vk <= 123) return [`F${vk - 111}`, `F${vk - 111}`];
  throw new Error(`未映射的键码 ${vk}`);
}

class CDP {
  constructor(url) {
    this.socket = new WebSocket(url);
    this.nextId = 0;
    this.pending = new Map();
    this.socket.addEventListener('message', event => {
      const msg = JSON.parse(event.data);
      if (msg.id) this.pending.get(msg.id)?.(msg);
      else this.onEvent?.(msg);
    });
    this.socket.addEventListener('close', () => {
      for (const complete of this.pending.values()) complete({error: {message: 'Chrome 页面已断开'}});
    });
  }

  async ready() {
    await new Promise((resolve, reject) => {
      this.socket.addEventListener('open', resolve, {once: true});
      this.socket.addEventListener('error', () => reject(new Error('无法连接专用 Chrome')), {once: true});
      setTimeout(() => reject(new Error('连接 Chrome 超时')), 3000).unref();
    });
  }

  call(method, params = {}) {
    if (this.socket.readyState !== WebSocket.OPEN) throw new Error('Chrome 页面已断开');
    return new Promise((resolve, reject) => {
      const id = ++this.nextId;
      const complete = ({result, error}) => {
        this.pending.delete(id);
        clearTimeout(timer);
        if (error) reject(new Error(`${method} 失败：${error.message}`));
        else resolve(result);
      };
      const timer = setTimeout(() => complete({error: {message: '调用超时'}}), 3000);
      this.pending.set(id, complete);
      try {
        this.socket.send(JSON.stringify({id, method, params}));
      } catch (error) {
        complete({error});
      }
    });
  }

  async evaluate(expression) {
    const response = await this.call('Runtime.evaluate', {expression, returnByValue: true});
    if (response.exceptionDetails || !response.result.value) throw new Error('无法确定页面画面或窗口尺寸');
    return response.result.value;
  }
}

class ChromeController {
  constructor(config) {
    this.config = config;
    this.keys = new Map();
    this.mouse = [WIDTH / 2, HEIGHT / 2];
    this.virtual = {x: WIDTH / 2, y: HEIGHT / 2};
    this.pressed = new Set();
  }

  async connect() {
    const {profile, testUrl} = this.config;
    this.targetUrl = testUrl ? new URL(testUrl) : null;
    if (this.targetUrl && (this.targetUrl.protocol !== 'http:' || this.targetUrl.hostname !== '127.0.0.1')) {
      throw new Error('离线测试页面必须位于本机环回地址');
    }
    const portPath = join(profile, 'DevToolsActivePort');
    const port = Number((await readFile(portPath, 'utf8')).split('\n')[0]);
    if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('专用 Chrome 端口无效');
    const endpoint = `127.0.0.1:${port}`;
    const answer = await fetch(`http://${endpoint}/json/list`, {
      signal: AbortSignal.timeout(3000), redirect: 'error',
    }).catch(() => {
      throw new Error('专用 Chrome 未连接，请用「打开云终末地.command」打开游戏');
    });
    if (!answer.ok) throw new Error('无法读取专用 Chrome 页面');
    const targets = await answer.json();
    const pages = targets.filter(target => target.type === 'page' && this.matches(target.url));
    if (pages.length !== 1) throw new Error('专用 Chrome 中应有且只有一个对应的云游戏页面');
    const socket = new URL(pages[0].webSocketDebuggerUrl);
    if (socket.protocol !== 'ws:' || socket.host !== endpoint || socket.pathname !== `/devtools/page/${pages[0].id}`) {
      throw new Error('专用 Chrome 页面地址无效');
    }
    this.cdp = new CDP(socket);
    await this.cdp.ready();
    await this.cdp.call('Page.enable');
    const {frameTree: {frame}} = await this.cdp.call('Page.getFrameTree');
    this.frameId = frame.id;
    this.cdp.onEvent = ({method, params}) => {
      if (method === 'Page.frameNavigated' && !params.frame.parentId) this.navigated = true;
      if (method === 'Inspector.detached' || method === 'Inspector.targetCrashed') this.navigated = true;
    };
    this.geometry = await this.inspect(true);
    this.virtual = {x: WIDTH / 2, y: HEIGHT / 2};
    await this.cdp.call('Emulation.setFocusEmulationEnabled', {enabled: true});
    return Buffer.alloc(0);
  }

  matches(value) {
    try {
      const url = new URL(value);
      if (this.targetUrl) return url.href === this.targetUrl.href;
      return url.origin === DEFAULT_GAME_ORIGIN && ['/cloud', '/cloud/'].includes(url.pathname);
    } catch {
      return false;
    }
  }

  async inspect(repair = false) {
    if (this.navigated) throw new Error('Chrome 页面已重新加载，请重新连接控制器');
    const {url, width, height, scale, visualScale, onLandingPage} = await this.cdp.evaluate(`(() => ({
      url: location.href, width: innerWidth, height: innerHeight, scale: devicePixelRatio,
      visualScale: visualViewport?.scale,
      onLandingPage: Array.from(document.querySelectorAll('button, a, [role="button"]')).some(element => {
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        return element.textContent.trim() === '开始游戏' && rect.width > 0 && rect.height > 0 &&
          style.display !== 'none' && style.visibility === 'visible';
      })
    }))()`);
    if (this.navigated || !this.matches(url)) throw new Error('Chrome 页面已离开云游戏，请重新连接控制器');
    const frameHeight = Math.round(height * WIDTH / width);
    if (visualScale !== 1 || scale <= 0 || scale > 4 ||
        (this.geometry && scale !== this.geometry.scale)) {
      throw new Error('屏幕缩放已改变，请恢复缩放后重新连接控制器');
    }
    const changed = this.geometry && (width !== this.geometry.width || height !== this.geometry.height);
    const invalid = changed || width < WIDTH || frameHeight < minimumFrameHeight || frameHeight > maximumFrameHeight;
    // The launcher's 1280x800 window has a 32px title bar. A 720px
    // viewport shifts the PC trade slider and both rows of shop captions.
    const preferLauncher = !this.geometry && repair && frameHeight < 750;
    if (invalid || preferLauncher) {
      // Only restore on connection or before a fresh frame. Never resize to
      // accommodate a click computed from an earlier screenshot.
      const now = Date.now();
      if (repair && !this.pressed.size && !this.keys.size && now >= (this.retryAfter ?? 0)) {
        this.retryAfter = now + 5000;
        const {windowId, bounds} = await this.cdp.call('Browser.getWindowForTarget');
        if (bounds.windowState === 'normal' && !this.navigated) {
          const target = this.geometry ?? {width: WIDTH, height: 768};
          await this.cdp.call('Browser.setWindowBounds', {windowId, bounds: {
            width: bounds.width + target.width - width,
            height: bounds.height + target.height - height,
          }});
          await delay(600);
          const actual = await this.inspect();
          this.retryAfter = 0;
          return actual;
        }
      }
      if (invalid) throw new Error(`浏览器视口为 ${width}×${height}，请恢复专用窗口后重新连接`);
    }
    return {width, height, scale, onLandingPage};
  }

  async screenshot() {
    this.captureFailed = true;
    const {width, height, scale} = await this.inspect(true);
    const {data} = await this.cdp.call('Page.captureScreenshot', {
      format: 'jpeg', quality: 90, fromSurface: true, captureBeyondViewport: false,
      clip: {x: 0, y: 0, width, height, scale: WIDTH / (width * scale)},
    });
    await this.inspect();
    const frame = Buffer.from(data, 'base64');
    if (!frame.length || frame.length >= maxReply) throw new Error('截图数据异常');
    this.captureFailed = false;
    return frame;
  }

  viewPoint(x, y) {
    if (!(x >= 0 && x < WIDTH && y >= 0 && y < HEIGHT)) throw new Error('输入坐标越界');
    return {x: x * this.geometry.width / WIDTH, y: y * this.geometry.height / HEIGHT};
  }

  get modifiers() {
    return Array.from(this.keys.values()).reduce((mask, key) => mask | (key[2] ?? 0), 0);
  }

  async mouseEvent(type, contact = 0, clicks = 1, extra = {}) {
    const [button] = buttons[contact] ?? [];
    if (!button) throw new Error(`未映射的鼠标按键 ${contact}`);
    let mask = 0;
    for (const id of this.pressed) mask |= buttons[id][1];
    const ignoreButton = type === 'mouseMoved' || type === 'mouseWheel';
    await this.cdp.call('Input.dispatchMouseEvent', {
      type, ...this.viewPoint(...this.mouse), button: ignoreButton ? 'none' : button,
      buttons: mask, clickCount: ignoreButton ? 0 : clicks, modifiers: this.modifiers, ...extra,
    });
  }

  async touchDown(contact, x, y) {
    if (!buttons[contact] || this.pressed.has(contact)) throw new Error('鼠标按键状态无效');
    this.viewPoint(x, y);
    this.mouse = [x, y];
    await this.mouseEvent('mouseMoved');
    this.pressed.add(contact);
    await this.mouseEvent('mousePressed', contact);
  }

  async touchMove(contact, x, y) {
    this.viewPoint(x, y);
    this.mouse = [x, y];
    await this.mouseEvent('mouseMoved', contact);
  }

  async touchUp(contact) {
    if (!this.pressed.delete(contact)) return;
    try {
      await this.mouseEvent('mouseReleased', contact);
    } catch (error) {
      this.pressed.add(contact);
      throw error;
    }
  }

  async relativeMove(dx, dy) {
    if (!dx && !dy) return;
    // Pointer lock turns the camera from per-event deltas, but CDP can only express
    // absolute positions. Keep a virtual cursor so successive deltas accumulate
    // instead of snapping back to the same point every time.
    const margin = 40;
    const next = {x: this.virtual.x + dx, y: this.virtual.y + dy};
    if (next.x < margin || next.x > WIDTH - margin || next.y < margin || next.y > HEIGHT - margin) {
      throw new Error('视角移动累计超出虚拟光标范围，请重新连接控制器');
    }
    this.virtual = next;
    await this.cdp.call('Input.dispatchMouseEvent', {
      type: 'mouseMoved', ...this.viewPoint(next.x, next.y),
      button: 'none', buttons: 0, clickCount: 0, modifiers: this.modifiers,
    });
  }

  async keyEvent(vk, down) {
    const entry = keyFor(vk);
    const [key, code] = entry;
    const repeated = down && this.keys.has(vk);
    if (down) this.keys.set(vk, entry);
    else this.keys.delete(vk);
    try {
      await this.cdp.call('Input.dispatchKeyEvent', {
        type: down ? 'keyDown' : 'keyUp', key, code, modifiers: this.modifiers,
        windowsVirtualKeyCode: vk, autoRepeat: repeated,
      });
    } catch (error) {
      if (!down) this.keys.set(vk, entry);
      throw error;
    }
  }

  async release() {
    // Releasing on a replacement document would send events to the wrong page.
    if (!this.cdp || !this.geometry || this.navigated || this.cdp.socket.readyState !== WebSocket.OPEN) return;
    const releases = [...this.pressed].map(contact => this.touchUp(contact));
    for (const key of this.keys.keys()) releases.push(this.keyEvent(key, false));
    await Promise.allSettled(releases);
  }

  async execute({op, args = []}) {
    if (op === 'connect') return this.connect();
    if (op === 'capture') return this.screenshot();
    if (op === 'inactive') {
      await this.release();
      return Buffer.alloc(0);
    }
    if (this.captureFailed) throw new Error('截图失败，等待重新获取画面');
    const {onLandingPage} = await this.inspect();
    if (!this.targetUrl && onLandingPage) throw new Error('请先在 Chrome 手动进入云游戏');
    switch (op) {
      case 'click':
        await this.touchDown(0, ...args);
        await delay(80);
        await this.touchUp(0);
        break;
      case 'swipe': {
        const [x1, y1, x2, y2, duration] = args;
        this.viewPoint(x2, y2);
        const steps = Math.max(1, Math.min(120, Math.ceil(duration / 16)));
        try {
          await this.touchDown(0, x1, y1);
          for (let step = 1; step <= steps; ++step) {
            await delay(Math.min(2000, duration) / steps);
            if (this.navigated) throw new Error('拖动期间页面已重新加载');
            await this.touchMove(0, x1 + (x2 - x1) * step / steps, y1 + (y2 - y1) * step / steps);
          }
        } finally {
          if (!this.navigated) await this.touchUp(0);
        }
        break;
      }
      case 'touchDown': await this.touchDown(...args); break;
      case 'touchMove': await this.touchMove(...args); break;
      case 'touchUp': await this.touchUp(...args); break;
      case 'clickKey':
        await this.keyEvent(args[0], true);
        await delay(100);
        if (this.navigated) throw new Error('按键期间页面已重新加载');
        await this.keyEvent(args[0], false);
        break;
      case 'keyDown': await this.keyEvent(args[0], true); break;
      case 'keyUp': await this.keyEvent(args[0], false); break;
      case 'scroll': await this.mouseEvent('mouseWheel', 0, 0, {deltaX: args[0], deltaY: -args[1]}); break;
      case 'relativeMove': await this.relativeMove(...args); break;
      default: throw new Error('控制器动作无效');
    }
    return Buffer.alloc(0);
  }
}

async function writeReply(ok, data) {
  if (data.length >= maxReply) throw new Error('截图超过传输大小');
  const header = Buffer.alloc(5);
  header.writeUInt32BE(data.length + 1);
  header[4] = Number(ok);
  await new Promise((resolve, reject) => process.stdout.write(Buffer.concat([header, data]), err => err ? reject(err) : resolve()));
}

const config = JSON.parse(process.argv[2]);
const controller = new ChromeController(config);
let pending = '';
try {
  process.stdin.setEncoding('utf8');
  for await (const chunk of process.stdin) {
    pending += chunk;
    if (pending.length > 8192) throw new Error('控制器请求过长');
    let index;
    while ((index = pending.indexOf('\n')) >= 0) {
      const line = pending.slice(0, index);
      pending = pending.slice(index + 1);
      try {
        await writeReply(true, await controller.execute(JSON.parse(line)));
      } catch (error) {
        await controller.release();
        await writeReply(false, Buffer.from(error.message));
      }
    }
  }
} finally {
  await controller.release();
  controller.cdp?.socket.close();
}
