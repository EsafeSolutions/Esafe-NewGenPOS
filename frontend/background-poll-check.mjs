import assert from 'node:assert/strict'
import { backgroundPoll } from './src/backgroundPoll.js'

let clock = 0, visible = true, user = 'cashier', calls = 0, release, fail = false
const poll = backgroundPoll({ intervalMs: 30000, now: () => clock, scope: () => user,
  canRun: () => visible, run: async () => {
    calls++
    if (fail) throw new Error('Server unavailable')
    if (release === undefined) await new Promise(resolve => { release = resolve })
  },
})
const first = poll()
await Promise.all([poll(), poll(true), poll(new Event('focus'))])
assert.equal(calls, 1, 'An in-flight badge read is shared even for forced checks')
release(); await first
for (let i = 0; i < 20; i++) await poll(new Event('focus'))
assert.equal(calls, 1, 'Focus events cannot bypass the request interval')
clock = 30000; visible = false
await poll(); await poll(true)
assert.equal(calls, 1, 'Hidden/locked/offline guard applies to every trigger')
visible = true; await poll()
assert.equal(calls, 2, 'Foreground polling resumes after its deadline')
user = 'manager'; await poll()
assert.equal(calls, 3, 'A new user gets a fresh access hint')
await poll(true)
assert.equal(calls, 4, 'An explicit completed action can refresh the badge immediately')
clock = 60000; fail = true; await poll(); await poll()
assert.equal(calls, 5, 'Failures back off instead of creating an event-driven retry loop')
console.log('PASS background request budget, overlap, lifecycle guards, user changes, explicit refresh and failure cooldown')
