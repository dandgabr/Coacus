"""Exercise the OpenCode gate against an isolated governor ledger."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST_CHECK = "process.platform === 'linux' && VERIFIED_BACKGROUND_HOSTS.has(stdout.trim())"


@unittest.skipUnless(shutil.which('node'), 'Node is required')
class OpenCodeGovernorGateTests(unittest.TestCase):
    def test_closed_event_stream_rejects_background_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate().replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            (Path(tmp) / 'gate.mjs').write_text(source)
            script = '''
import assert from 'node:assert/strict';
import { CoacusGovernor } from './gate.mjs';
const hooks = await CoacusGovernor({event:{subscribe: async function* () {}}});
await new Promise(resolve => setImmediate(resolve));
await assert.rejects(hooks['tool.execute.before'](
  {tool:'subagent', sessionID:'parent', callID:'call', args:{background:true}},
  {args:{background:true}}
), /event subscription/);
'''
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', script],
                cwd=tmp, env=dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1'),
                text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_failed_event_stream_rejects_background_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate().replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            (Path(tmp) / 'gate.mjs').write_text(source)
            script = '''
import assert from 'node:assert/strict';
import { CoacusGovernor } from './gate.mjs';
const hooks = await CoacusGovernor({event:{subscribe: async function* () { throw new Error('stream failed'); }}});
await new Promise(resolve => setImmediate(resolve));
await assert.rejects(hooks['tool.execute.before'](
  {tool:'subagent', sessionID:'parent', callID:'call', args:{background:true}},
  {args:{background:true}}
), /event subscription/);
'''
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', script],
                cwd=tmp, env=dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1'),
                text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_v2_hook_correlates_call_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate().replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            (Path(tmp) / 'gate.mjs').write_text(source)
            script = '''
import assert from 'node:assert/strict';
import plugin from './gate.mjs';
const hooks = {};
await plugin.setup({tool:{hook: async (name, fn) => {hooks[name] = fn;}}});
const call = {tool:'task', sessionID:'session', id:'call-1', input:{}};
await hooks['execute.before'](call);
await assert.rejects(hooks['execute.before'](call), /duplicate/);
await hooks['execute.after']({...call, status:'completed', result:''});
await hooks['execute.before'](call);
await hooks['execute.after']({...call, status:'completed', result:''});
'''
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', script],
                cwd=tmp, env=dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1'),
                text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_separate_processes_do_not_share_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate().replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            (Path(tmp) / 'gate.mjs').write_text(source)
            (Path(tmp) / 'child.mjs').write_text('''
import { CoacusGovernor } from './gate.mjs';
const hooks = await CoacusGovernor();
const call = {tool:'task', sessionID:'same', callID:'same'};
await hooks['tool.execute.before'](call, {args:{}});
process.send('acquired');
process.on('message', async () => {
  await hooks['tool.execute.after'](call, {output:''});
  process.exit(0);
});
''')
            driver = '''
import assert from 'node:assert/strict';
import { fork } from 'node:child_process';
const first = fork('./child.mjs', [], {stdio:['ignore','ignore','inherit','ipc'], execArgv:[]});
await new Promise(r => first.once('message', r));
const second = fork('./child.mjs', [], {stdio:['ignore','ignore','inherit','ipc'], execArgv:[]});
let acquired = false;
second.on('message', () => { acquired = true; });
await new Promise(r => setTimeout(r, 500));
assert.equal(acquired, false);
first.send('release');
await new Promise(r => second.once('message', r));
second.send('release');
await Promise.all([first, second].map(p => new Promise(r => p.exitCode !== null ? r() : p.once('exit', r))));
'''
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', driver],
                cwd=tmp, env=dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1'),
                text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_stale_completion_and_failed_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate().replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            wrapper = Path(tmp) / 'wrapper.py'
            wrapper.write_text('''import os, runpy, sys
if sys.argv[1] == "release" and os.path.exists(os.environ["FAIL_MARKER"]):
    sys.exit(1)
if sys.argv[1] == "acquire":
    sys.argv[4] = "0"
sys.argv[0] = os.environ["REAL_GOVERNOR"]
runpy.run_path(sys.argv[0], run_name="__main__")
''')
            source = source.replace("COACUS_ROOT + '/scripts/coacus_governor.py'", json.dumps(str(wrapper)))
            (Path(tmp) / 'gate.mjs').write_text(source)
            marker = Path(tmp) / 'fail'
            script = r'''
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { writeFileSync, unlinkSync } from 'node:fs';
import { CoacusGovernor } from './gate.mjs';
const hooks = await CoacusGovernor();
const before = hooks['tool.execute.before'], after = hooks['tool.execute.after'];
const call = {tool:'task', sessionID:'session', callID:'stale'};
const ledger = (code) => execFileSync(process.env.PYTHON_TEST, ['-c', code], {encoding:'utf8'}).trim();
const prefix = "from engine.governor.ledger import Ledger; l=Ledger(scope='opencode', max_total=1); ";
await before(call, {args:{}});
const replacement = ledger(prefix + "_, rows=l._read(); p=rows[0].split(); l.release(p[1], token=p[3]); print(l.acquire(p[1], timeout=0))");
await after(call, {output:''});
assert.equal(ledger(prefix + "_, rows=l._read(); print(rows[0].split()[3])"), replacement);
ledger(prefix + "_, rows=l._read(); p=rows[0].split(); l.release(p[1], token=p[3])");
const fail = {...call, callID:'failure'};
await before(fail, {args:{}});
writeFileSync(process.env.FAIL_MARKER, '');
await assert.rejects(after(fail, {output:''}), /reclaimed when its lease ends/);
await assert.rejects(before(fail, {args:{}}), /duplicate/);
assert.equal(ledger(prefix + "print(l.status()['running'])"), '1');
unlinkSync(process.env.FAIL_MARKER);
await after(fail, {output:''});
assert.equal(ledger(prefix + "print(l.status()['running'])"), '0');
const waiting = {...call, callID:'waiting'};
await before(call, {args:{}});
await assert.rejects(before(waiting, {args:{}}), /concurrency cap reached/);
await after(call, {output:''});
await before(waiting, {args:{}});
await after(waiting, {output:''});
assert.equal(ledger(prefix + "print(l.status()['running'])"), '0');
'''
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1',
                       FAIL_MARKER=str(marker), PYTHON_TEST=sys.executable,
                       REAL_GOVERNOR=str(ROOT / 'scripts/coacus_governor.py'), PYTHONPATH=str(ROOT))
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', script],
                                    cwd=tmp, env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_call_lifetime_and_denials(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate()
            source = source.replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            plugin = Path(tmp) / 'gate.mjs'
            plugin.write_text(source)
            script = r'''
import assert from 'node:assert/strict';
import { CoacusGovernor } from './gate.mjs';
const hooks = await CoacusGovernor();
const before = hooks['tool.execute.before'];
const after = hooks['tool.execute.after'];
const call = {tool:'task', sessionID:'session', callID:'first'};
await assert.rejects(before({tool:'task',sessionID:'session'}, {args:{}}), /missing stable/);
await assert.rejects(before({...call, callID:'background'}, {args:{background:true}}), /background/);
await before(call, {args:{}});
await assert.rejects(before(call, {args:{}}), /duplicate/);
const other = {...call, callID:'other'};
const waiting = before(other, {args:{}});
await new Promise(resolve => setTimeout(resolve, 300));
await after(call, {output:''});
await waiting;
await after(other, {output:''});
await before(call, {args:{}});
assert.equal(hooks['chat.message'], undefined);
await after({...call, callID:'unknown'}, {output:''});
await after(call, {output:''});
await before(call, {args:{}});
await after(call, {output:{error:{message:'HTTP 429'}}});
'''
            result = subprocess.run(
                [shutil.which('node'), '--input-type=module', '-e', script],
                cwd=tmp, env=dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1'),
                text=True, capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            from engine.governor.ledger import Ledger
            status = Ledger(Path(tmp), scope='opencode').status()
            self.assertEqual(status['running'], 0)
            self.assertEqual(status['paused'], 1)

    def test_background_subagent_lifecycle_tracking(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate()
            source = source.replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            source = source.replace(HOST_CHECK, 'stdout.trim() === process.version')
            plugin_path = Path(tmp) / 'gate.mjs'
            plugin_path.write_text(source)
            script = r'''
import assert from 'node:assert/strict';
import plugin from './gate.mjs';

const hooks = {};
let pushEvent;
const eventStream = {
  [Symbol.asyncIterator]() {
    const queue = [];
    const resolvers = [];
    pushEvent = (item) => {
      if (resolvers.length > 0) {
        resolvers.shift()({ value: item, done: false });
      } else {
        queue.push(item);
      }
    };
    return {
      next: () => {
        if (queue.length > 0) {
          return Promise.resolve({ value: queue.shift(), done: false });
        }
        return new Promise(resolve => resolvers.push(resolve));
      }
    };
  }
};

await plugin.setup({
  tool: {
    hook: async (name, fn) => { hooks[name] = fn; }
  },
  event: {
    subscribe: () => eventStream
  }
});

const before = hooks['execute.before'];
const after = hooks['execute.after'];

// 1. Successful background subagent dispatch
const bgCall1 = { tool: 'subagent', sessionID: 'parent-1', id: 'call-bg-1', input: { background: true } };
await before(bgCall1);

// Tool executes and returns immediately with child session ID
await after({
  ...bgCall1,
  status: 'completed',
  result: { output: { sessionID: 'child-ses-1', status: 'running' } }
});

// Since concurrency cap is 1, a second spawn must be blocked / timeout
const otherCall = { tool: 'task', sessionID: 'parent-1', id: 'call-other', input: {} };
const blockedWait = before(otherCall);
let otherAcquired = false;
blockedWait.then(() => { otherAcquired = true; }).catch(() => {});
await new Promise(r => setTimeout(r, 300));
assert.equal(otherAcquired, false, 'Second subagent must not acquire slot while background subagent runs');

// Terminal event: child session succeeds!
pushEvent({ type: 'session.execution.succeeded', data: { sessionID: 'child-ses-1' } });

// Now blockedWait should resolve and acquire slot!
await blockedWait;
assert.equal(otherAcquired, true, 'Second subagent must acquire slot after background subagent completes');
await after({ ...otherCall, status: 'completed', result: '' });

// 2. Background subagent that fails with rate limit during execution
const bgCall2 = { tool: 'subagent', sessionID: 'parent-1', id: 'call-bg-2', input: { background: true } };
await before(bgCall2);
await after({
  ...bgCall2,
  status: 'completed',
  result: { output: { sessionID: 'child-ses-2', status: 'running' } }
});

pushEvent({
  type: 'session.execution.failed',
  data: { sessionID: 'child-ses-2', error: 'HTTP 429 Too Many Requests: quota exceeded' }
});
await new Promise(r => setTimeout(r, 300));

// 3. Background subagent spawn failure (error status on tool return)
const bgCall3 = { tool: 'subagent', sessionID: 'parent-1', id: 'call-bg-3', input: { background: true } };
await before(bgCall3);
// No child session was created since acquisition, so no worker exists.
await after({
  ...bgCall3,
  status: 'error',
  error: 'Model not available'
});
'''
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1')
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', script],
                cwd=tmp, env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('before child confirmation', result.stderr)
            from engine.governor.ledger import Ledger
            status = Ledger(Path(tmp), scope='opencode').status()
            self.assertEqual(status['running'], 0)
            self.assertEqual(status['paused'], 1)


    def test_heartbeat_renews_a_running_call_and_records_the_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate
            source = _opencode_governor_gate().replace('"__COACUS_ROOT__"', json.dumps(str(ROOT)))
            source = source.replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
            (Path(tmp) / 'gate.mjs').write_text(source)
            script = r'''
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CoacusGovernor } from './gate.mjs';
const hooks = await CoacusGovernor();
const call = {tool:'task', sessionID:'session', callID:'long'};
await hooks['tool.execute.before'](call, {args:{}});
const row = () => readFileSync('ledger-opencode', 'utf8').split('\n')[1].split(' ');
assert.equal(row()[7].split(':')[0], String(process.pid));
const first = Number(row()[6]);
await new Promise(r => setTimeout(r, 2500));
assert.ok(Number(row()[6]) > first, 'lease was not renewed');
await hooks['tool.execute.after'](call, {output:''});
process.exit(0);
'''
            env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1',
                       GOVERNOR_LEASE_SECONDS='3')
            result = subprocess.run([shutil.which('node'), '--input-type=module', '-e', script],
                cwd=tmp, env=env, text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            from engine.governor.ledger import Ledger
            self.assertEqual(Ledger(Path(tmp), scope='opencode').status()['running'], 0)

    def test_background_requires_an_exact_verified_linux_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            from engine.generators.plugins import _opencode_governor_gate

            source = _opencode_governor_gate().replace(
                'const exec = promisify(execFile);',
                "const exec = async (_file, args) => ({stdout: args[0] === '--version'"
                " ? process.argv[1] : 'fixture-token'});",
            )
            (Path(tmp) / 'gate.mjs').write_text(source, encoding='utf-8')
            script = '''
import assert from 'node:assert/strict';
import plugin from './gate.mjs';
const [, , platform, expected] = process.argv;
Object.defineProperty(process, 'platform', {value: platform});
let before;
const dispose = await plugin.setup({
  event: {subscribe: async function* () { await new Promise(() => {}); }},
  tool: {hook: async (name, fn) => { if (name === 'execute.before') before = fn; }}
});
const dispatch = before({
  tool: 'subagent', sessionID: 'parent', id: 'call', input: {prompt: 'fixture'}
});
try {
  if (expected === 'allow') await dispatch;
  else await assert.rejects(dispatch, /unverified OpenCode version/);
} finally {
  dispose();
}
'''
            cases = [
                ('opencode v2.5.1\n', 'linux', 'allow'),
                ('opencode v2.6.4\n', 'linux', 'allow'),
                ('opencode v2.6.4-dev', 'linux', 'deny'),
                ('opencode v2.6.5', 'linux', 'deny'),
                ('opencode v2.6.4', 'darwin', 'deny'),
            ]
            for version, platform, expected in cases:
                with self.subTest(version=version, platform=platform):
                    result = subprocess.run(
                        [shutil.which('node'), '--input-type=module', '-e', script,
                         version, platform, expected],
                        cwd=tmp, text=True, capture_output=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_background_event_order_and_uncertain_completion(self):
        script = r'''
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { unlinkSync, writeFileSync } from 'node:fs';
import plugin from './gate.mjs';

const [scenario] = process.argv.slice(1);
const hooks = {};
let subscriptions = 0;
let signal;
let resolveEvent;
let acknowledge;
const dispose = await plugin.setup({
  tool: {hook: async (name, fn) => { hooks[name] = fn; }},
  event: {subscribe: (options) => {
    subscriptions++;
    signal = options.signal;
    return { [Symbol.asyncIterator]: () => ({
      next() {
        acknowledge?.();
        return new Promise(resolve => { resolveEvent = resolve; });
      }
    }) };
  }}
});
const send = (event) => new Promise(resolve => {
  acknowledge = resolve;
  resolveEvent({value: event, done: false});
});
const terminal = (sessionID) => ({type: 'session.execution.succeeded', data: {sessionID}});
const before = hooks['execute.before'], after = hooks['execute.after'];
const call = {tool: 'subagent', sessionID: 'parent', id: 'call', input: {prompt: 'fixture'}};
const completed = {...call, status: 'completed', result: {metadata: {sessionID: 'child'}}};
const status = () => JSON.parse(execFileSync(process.env.PYTHON_TEST, [
  '-c', "import json; from engine.governor.ledger import Ledger; print(json.dumps(Ledger(scope='opencode', max_total=1).status()))"
], {encoding: 'utf8'}));

await assert.rejects(before({...call, input: {sessionID: 'previous'}}), /follow-up/);
await before(call);
assert.equal(status().running, 1);
if (scenario === 'early' || scenario === 'early rate limit') {
  await send({type: 'session.created', data: {sessionID: 'child', parentID: 'parent'}});
  const limited = scenario === 'early rate limit';
  await send(limited ? {
    type: 'session.execution.failed',
    data: {sessionID: 'child', error: {status: 429, message: 'Provider rejected the request'}}
  } : terminal('child'));
  await after(completed);
  assert.equal(status().running, 0);
  assert.equal(status().paused, limited ? 1 : 0);
} else if (scenario === 'missing') {
  await assert.rejects(after({...completed, result: {output: 'sessionID: unrelated'}}), /reclaimed when its lease ends/);
  assert.equal(status().running, 1);
} else if (scenario === 'closed') {
  resolveEvent({done: true});
  await new Promise(setImmediate);
  await assert.rejects(after(completed), /reclaimed when its lease ends/);
  assert.equal(status().running, 1);
  await assert.rejects(before({...call, id: 'other'}), /event subscription/);
} else if (scenario === 'ambiguous') {
  await assert.rejects(after({...completed, result: {
    sessionID: 'other', metadata: {sessionID: 'child'}
  }}), /reclaimed when its lease ends/);
  assert.equal(status().running, 1);
} else {
  await after(completed);
  await send(terminal('unrelated'));
  await send({type: 'session.execution.interrupted', data: {sessionID: 'child', reason: 'shutdown'}});
  assert.equal(status().running, 1);
  if (scenario === 'release failure') writeFileSync(process.env.FAIL_MARKER, '');
  await send(terminal('child'));
  if (scenario === 'release failure') {
    assert.equal(status().running, 1);
    await assert.rejects(before(call), /duplicate/);
    unlinkSync(process.env.FAIL_MARKER);
    await send(terminal('child'));
  }
  assert.equal(status().running, 0);
  await send(terminal('child'));
  assert.equal(status().running, 0);
}
assert.equal(subscriptions, 1);
dispose();
assert.equal(signal.aborted, true);
'''
        for scenario in ('early', 'early rate limit', 'missing', 'closed', 'ambiguous', 'late', 'release failure'):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as tmp:
                from engine.generators.plugins import _opencode_governor_gate

                folder = Path(tmp)
                wrapper = folder / 'wrapper.py'
                wrapper.write_text(
                    'import os, runpy, sys\n'
                    'if sys.argv[1] == "release" and os.path.exists(os.environ["FAIL_MARKER"]):\n'
                    '    sys.exit(1)\n'
                    'sys.argv[0] = os.environ["REAL_GOVERNOR"]\n'
                    'runpy.run_path(sys.argv[0], run_name="__main__")\n',
                    encoding='utf-8',
                )
                source = _opencode_governor_gate().replace('"__COACUS_PYTHON__"', json.dumps(sys.executable))
                source = source.replace(HOST_CHECK, 'stdout.trim() === process.version')
                source = source.replace("COACUS_ROOT + '/scripts/coacus_governor.py'", json.dumps(str(wrapper)))
                (folder / 'gate.mjs').write_text(source, encoding='utf-8')
                env = dict(os.environ, GOVERNOR_STATE_DIR=tmp, ORCH_MAX_CONCURRENT='1',
                           FAIL_MARKER=str(folder / 'fail'), PYTHON_TEST=sys.executable,
                           REAL_GOVERNOR=str(ROOT / 'scripts/coacus_governor.py'), PYTHONPATH=str(ROOT))
                result = subprocess.run(
                    [shutil.which('node'), '--input-type=module', '-e', script, scenario],
                    cwd=tmp, env=env, text=True, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
