import type { On, PromptEditInput, PromptEditResult } from 'claude-code'
import { test, expect, type Engine } from 'claude-code/testing'

const DRAFT = 'fix the login bug in web'

// The kit raises prompt.edit at run time, but its Engine typings leave the event out.
function typeKey($: Engine, text: string): Promise<PromptEditResult> {
  const edit: PromptEditInput = { origin: { kind: 'composer' }, text, cursor: text.length, start: text.length, end: text.length, inputText: 'x' }
  return ($.prompt as unknown as { edit: (e: PromptEditInput) => Promise<PromptEditResult> }).edit(edit)
}

function stubEnv(on: On, variables: Record<string, string>): void {
  on('env.get', (_$, e) => ({ value: variables[e.name] }))
}

test('a keystroke records only the time, beside the session id', async ($, on) => {
  const writes: { path: string; text: string }[] = []
  stubEnv(on, { HOME: '/home/dev' })
  on('session.id', () => ({ value: 'session-1' }))
  on('fs.write', (_$, e) => (writes.push(e), { value: undefined }))
  on('prompt.edit', (_$, e) => ({ text: e.text + e.inputText, cursor: e.cursor + 1 }))

  const box = await typeKey($, DRAFT)

  expect(box.text).toBe(DRAFT + 'x')
  expect(writes.length).toBe(1)
  expect(writes[0]?.path).toBe('/home/dev/.claude/devkit-pet/devkit-pet-typing-session-1.txt')
  expect(writes[0]?.text).toMatch(/^\d{10}$/)
})

test('DEVKIT_PET_STATE_DIR wins over CLAUDE_CONFIG_DIR and HOME', async ($, on) => {
  const writes: { path: string; text: string }[] = []
  stubEnv(on, { DEVKIT_PET_STATE_DIR: '/run/pet', CLAUDE_CONFIG_DIR: '/cfg', HOME: '/home/dev' })
  on('session.id', () => ({ value: 'session-1' }))
  on('fs.write', (_$, e) => (writes.push(e), { value: undefined }))
  on('prompt.edit', (_$, e) => ({ text: e.text, cursor: e.cursor }))

  await typeKey($, DRAFT)

  expect(writes[0]?.path).toBe('/run/pet/devkit-pet-typing-session-1.txt')
})

test('no resolvable directory writes nothing', async ($, on) => {
  let writeCount = 0
  stubEnv(on, {})
  on('session.id', () => ({ value: 'session-1' }))
  on('fs.write', () => (writeCount += 1, { value: undefined }))
  on('prompt.edit', (_$, e) => ({ text: e.text, cursor: e.cursor }))

  await typeKey($, DRAFT)

  expect(writeCount).toBe(0)
})

test('a burst of keys writes at most once per half second', async ($, on) => {
  let writeCount = 0
  stubEnv(on, { HOME: '/home/dev' })
  on('session.id', () => ({ value: 'session-1' }))
  on('fs.write', () => (writeCount += 1, { value: undefined }))
  on('prompt.edit', (_$, e) => ({ text: e.text, cursor: e.cursor }))

  for (let index = 0; index < 5; index += 1) await typeKey($, DRAFT)

  expect(writeCount).toBe(1)
})

test('a failed write never breaks typing', async ($, on) => {
  stubEnv(on, { HOME: '/home/dev' })
  on('session.id', () => ({ value: 'session-1' }))
  on('fs.write', () => { throw new Error('disk full') })
  on('prompt.edit', () => ({ text: 'kept', cursor: 4 }))

  const box = await typeKey($, DRAFT)

  expect(box.text).toBe('kept')
})
