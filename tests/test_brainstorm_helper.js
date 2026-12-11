const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const filename = path.join(__dirname, '../methodology/workflows/brainstorming/scripts/helper.js');
const source = fs.readFileSync(filename, 'utf8');
const {
  nextReconnectDelay, MIN_RECONNECT_MS, MAX_RECONNECT_MS, TOMBSTONE_AFTER_MS,
} = require(filename);

function element() {
  return {
    style: { setProperty(name, value) { this[name] = value; } },
    setAttribute(name, value) { this[name] = value; },
  };
}

function browser({ key = null, framed = true, hasBody = true, blockedStorage = false } = {}) {
  let now = 0;
  const elements = [];
  const sockets = [];
  const timers = new Map();
  const navigations = [];
  const listeners = {};
  const status = framed ? element() : null;
  const document = {
    body: hasBody ? { appendChild: el => elements.push(el) } : null,
    createElement: element,
    querySelector: selector => selector === '.status' ? status : null,
    getElementById: id => elements.find(el => el.id === id),
    addEventListener: (type, handler) => { listeners[type] = handler; },
  };
  class WebSocket {
    static OPEN = 1;

    constructor(url) {
      this.url = url;
      this.sent = [];
      this.readyState = 0;
      sockets.push(this);
    }

    open() {
      this.readyState = WebSocket.OPEN;
      this.onopen();
    }

    message(data) {
      this.onmessage({ data });
    }

    send(data) {
      this.sent.push(JSON.parse(data));
    }

    close() {
      this.readyState = 3;
      this.onclose();
    }
  }
  const window = {
    location: {
      host: 'localhost',
      reload() { navigations.push('reload'); },
      replace(url) { navigations.push(url); },
    },
    sessionStorage: {
      getItem(name) {
        assert.equal(name, 'brainstorm-session-key');
        if (blockedStorage) throw new Error('Storage is blocked');
        return key;
      },
    },
  };
  vm.runInNewContext(source, {
    window, document, WebSocket,
    Date: { now: () => now },
    setTimeout(callback, delay) {
      const timer = { callback, delay };
      timers.set(timer, now + delay);
      return timer;
    },
    clearTimeout(timer) { timers.delete(timer); },
  }, { filename });

  function advance(delay) {
    const end = now + delay;
    while (timers.size) {
      const [timer, deadline] = [...timers].sort((a, b) => a[1] - b[1])[0];
      if (deadline > end) break;
      assert.ok(deadline >= now);
      now = deadline;
      timer.callback();
      assert.ok(!timers.has(timer), 'a reconnect consumes its timer');
    }
    now = end;
  }

  return { window, elements, sockets, status, timers, navigations, listeners, advance };
}

test('the reconnect delay doubles and stops at the documented limit', () => {
  assert.equal(nextReconnectDelay(MIN_RECONNECT_MS, MAX_RECONNECT_MS), 1000);
  assert.equal(nextReconnectDelay(20000, MAX_RECONNECT_MS), 30000);
});

test('server errors reuse a text alert and reload commands navigate', () => {
  const app = browser();
  const [socket] = app.sockets;
  socket.message('unexpected data');
  assert.deepEqual(app.elements, []);
  assert.deepEqual(app.navigations, []);
  socket.message(JSON.stringify({ type: 'error', message: 'Failed to save choice' }));
  assert.equal(app.elements.length, 1);
  assert.equal(app.elements[0].role, 'alert');
  assert.match(app.elements[0].textContent, /failed to save choice/i);
  const alert = app.elements[0];
  socket.message(JSON.stringify({ type: 'error', message: '<strong>Raw markup</strong>' }));
  assert.deepEqual(app.elements, [alert]);
  assert.equal(alert.innerHTML, undefined);
  assert.doesNotMatch(alert.textContent, /Raw markup/);
  socket.message(JSON.stringify({ type: 'reload' }));
  assert.deepEqual(app.navigations, ['reload']);
});

test('sessions encode their key and flush queued choices once the socket opens', () => {
  const app = browser({ key: 'sample key&more' });
  const [socket] = app.sockets;
  assert.equal(socket.url, 'ws://localhost/?key=sample%20key%26more');
  assert.equal(app.status.textContent, 'Connecting…');
  assert.equal(app.status.style['--status-color'], 'var(--text-tertiary)');
  app.window.brainstorm.choice('first');
  app.listeners.click({ target: { closest: () => null } });
  const choice = { textContent: '  Second  ', dataset: { choice: 'second' }, id: '' };
  app.listeners.click({ target: { closest: () => choice } });
  assert.deepEqual(socket.sent, []);
  socket.open();
  assert.equal(app.status.textContent, 'Connected');
  assert.equal(app.status.style['--status-color'], 'var(--success)');
  assert.deepEqual(socket.sent, [
    { timestamp: 0, type: 'choice', value: 'first' },
    { timestamp: 0, type: 'click', text: 'Second', choice: 'second', id: null },
  ]);
  app.advance(5);
  choice.id = 'second';
  app.listeners.click({ target: { closest: () => choice } });
  app.window.brainstorm.choice('third', { label: 'Third' });
  assert.deepEqual(socket.sent.slice(2), [
    { timestamp: 5, type: 'click', text: 'Second', choice: 'second', id: 'second' },
    { timestamp: 5, type: 'choice', value: 'third', label: 'Third' },
  ]);
  socket.close();
  app.advance(500);
  app.sockets[1].open();
  assert.deepEqual(app.sockets[1].sent, []);
  assert.deepEqual(app.navigations, []);
});

for (const [label, options, recovery] of [
  ['with a session key', { key: 'sample key' }, '/?key=sample%20key'],
  ['when storage is blocked', { blockedStorage: true, framed: false }, 'reload'],
]) {
  test('reconnects with backoff and recovers from a pause ' + label, () => {
    const app = browser(options);
    app.sockets[0].open();
    if (options.blockedStorage) assert.equal(app.sockets[0].url, 'ws://localhost');
    const delays = [500, 1000, 2000, 4000, 8000, 16000, 30000, 30000];
    for (const [index, delay] of delays.entries()) {
      app.sockets.at(-1).close();
      assert.equal(app.timers.size, 1);
      assert.equal(app.elements.length, index < 5 ? 0 : 1);
      if (app.status) {
        assert.equal(app.status.textContent, index < 5 ? 'Reconnecting…' : 'Disconnected');
        assert.equal(app.status.style['--status-color'], index < 5 ? 'var(--warning)' : 'var(--error)');
      }
      app.advance(delay - 1);
      assert.equal(app.sockets.length, index + 1);
      app.advance(1);
      assert.equal(app.sockets.length, index + 2);
    }
    assert.equal(TOMBSTONE_AFTER_MS, 15000);
    assert.match(app.elements[0].innerHTML, /Companion paused/);
    app.sockets.at(-1).open();
    assert.deepEqual(app.navigations, [recovery]);
    app.sockets.at(-1).close();
    app.advance(499);
    assert.equal(app.sockets.length, 9);
    app.advance(1);
    assert.equal(app.sockets.length, 10);
  });
}

test('socket errors schedule one reconnect even when close notifications overlap', () => {
  const app = browser();
  const [socket] = app.sockets;
  socket.onerror();
  assert.equal(app.timers.size, 1);
  socket.onerror();
  assert.equal(app.timers.size, 1);
  app.advance(500);
  assert.equal(app.sockets.length, 2);
  assert.equal(app.status.textContent, 'Connecting…');
});

test('the helper can receive errors and reconnect before the document body is available', () => {
  const app = browser({ hasBody: false });
  app.sockets[0].message(JSON.stringify({ type: 'error' }));
  for (const delay of [500, 1000, 2000, 4000, 8000]) {
    app.sockets.at(-1).close();
    app.advance(delay);
  }
  app.sockets.at(-1).close();
  assert.deepEqual(app.elements, []);
  assert.equal(app.status.textContent, 'Disconnected');
});

test('selection supports single choice, multiple choices and ungrouped choices', () => {
  const app = browser();
  function option(name, parents) {
    const classes = new Set();
    return {
      dataset: { choice: name }, classes,
      closest: selector => parents[selector] || null,
      classList: {
        add: key => classes.add(key),
        remove: key => classes.delete(key),
        toggle(key) { if (!classes.delete(key)) classes.add(key); },
      },
    };
  }
  const options = { dataset: {}, querySelectorAll: () => [first, second] };
  const first = option('first', { '.options': options });
  const second = option('second', { '.options': options });
  const cards = { dataset: { multiselect: '' } };
  const third = option('third', { '.cards': cards });
  const fourth = option('fourth', { '.cards': cards });
  const loose = option('loose', {});
  assert.equal(app.window.selectedChoice, null);
  app.window.toggleSelect(first);
  app.window.toggleSelect(second);
  assert.deepEqual([first.classes.has('selected'), second.classes.has('selected')], [false, true]);
  assert.equal(app.window.selectedChoice, 'second');
  app.window.toggleSelect(third);
  app.window.toggleSelect(fourth);
  assert.ok(third.classes.has('selected') && fourth.classes.has('selected'));
  app.window.toggleSelect(third);
  assert.ok(!third.classes.has('selected') && fourth.classes.has('selected'));
  app.window.toggleSelect(loose);
  assert.ok(loose.classes.has('selected'));
  assert.equal(app.window.selectedChoice, 'loose');
});
