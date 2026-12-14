import type { Engine, Register } from 'claude-code'

// Read by .claude/bin/devkit-statusline-pet.sh (PET_TYPING_SECONDS); only the time is written, never the draft.
const WRITE_EVERY_MS = 500

async function resolveStateDir($: Engine): Promise<string | undefined> {
  const override = await $.env.get('DEVKIT_PET_STATE_DIR')
  if (override) return override
  const configDir = await $.env.get('CLAUDE_CONFIG_DIR')
  if (configDir) return `${configDir}/devkit-pet`
  const home = await $.env.get('HOME')
  return home ? `${home}/.claude/devkit-pet` : undefined
}

export const register: Register = on => {
  let lastWriteMs = 0

  on('prompt.edit', async ($, e, next) => {
    const box = await next(e)
    const nowMs = Date.now()
    if (nowMs - lastWriteMs < WRITE_EVERY_MS) return box
    lastWriteMs = nowMs
    try {
      const stateDir = await resolveStateDir($)
      if (!stateDir) return box
      const sessionId = (await $.session.id()).replace(/[^a-zA-Z0-9_-]/g, '')
      await $.fs.write(`${stateDir}/devkit-pet-typing-${sessionId}.txt`, String(Math.floor(nowMs / 1000)))
    } catch {
      // Also lands here while the state dir does not exist yet: the pet just misses a beat; typing must never fail because of it.
    }
    return box
  })
}
