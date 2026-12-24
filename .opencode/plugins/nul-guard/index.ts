import { Plugin } from "@opencode/plugin"

// TokenRouter (and likely other strict providers) reject any prompt/request
// containing a NUL byte (U+0000) with HTTP 400:
//   "Prompt text cannot contain a NUL (U+0000) character."
//
// A single shell/read/grep tool result with binary output is enough to poison
// a session forever: the NUL is stored in the session history and re-sent on
// every resume. This plugin prevents that at the source (tool output) and
// scrubs every outgoing model request as a safety net for already-poisoned
// sessions.
const NUL = "\u0000"
const REPLACEMENT = "\\x00"

const SKIP = new WeakSet<Function>([
  Date,
  RegExp,
  Map,
  Set,
  WeakMap,
  WeakSet,
  Promise,
  ArrayBuffer,
  DataView,
  Error,
])

function shouldSkip(value: object): boolean {
  if (ArrayBuffer.isView(value)) return true
  const proto = Object.getPrototypeOf(value)
  if (proto === null || proto === Object.prototype) return false
  // Skip built-ins; only walk JSON-like objects and OpenCode-owned instances.
  const ctor = proto.constructor
  return typeof ctor === "function" && SKIP.has(ctor)
}

function scrubValue(value: unknown, seen: WeakSet<object>): unknown {
  if (typeof value === "string") return value.includes(NUL) ? value.replaceAll(NUL, REPLACEMENT) : value
  if (value === null || typeof value !== "object") return value
  if (seen.has(value)) return value
  seen.add(value)

  if (Array.isArray(value)) {
    for (let i = 0; i < value.length; i += 1) {
      const next = scrubValue(value[i], seen)
      if (next !== value[i]) {
        try {
          value[i] = next as never
        } catch {}
      }
    }
    return value
  }

  if (shouldSkip(value)) return value

  for (const key of Object.keys(value)) {
    try {
      const current = (value as Record<string, unknown>)[key]
      const next = scrubValue(current, seen)
      if (next !== current) (value as Record<string, unknown>)[key] = next
    } catch {}
  }
  return value
}

function scrub(value: unknown): void {
  scrubValue(value, new WeakSet())
}

// Error#message is non-enumerable, so the generic walker above would miss it.
function scrubError(error: unknown): void {
  if (error === null || typeof error !== "object") return
  try {
    const record = error as { message?: unknown }
    if (typeof record.message === "string" && record.message.includes(NUL)) {
      record.message = record.message.replaceAll(NUL, REPLACEMENT)
    }
  } catch {}
  try {
    const response = (error as { response?: unknown }).response
    scrub(response)
  } catch {}
  scrub(error)
}

export default Plugin.define({
  id: "nul-guard",
  async setup(ctx) {
    // Primary fix: never persist NUL bytes from tool output into the session.
    await ctx.tool.hook("execute.after", (event) => {
      scrub(event.input)
      if (event.status === "completed") {
        scrub(event.result)
      } else {
        scrubError(event.error)
      }
    })

    // User prompts can carry NULs too (e.g. pasted binary); clean at admission.
    await ctx.session.hook("prompt", (event) => {
      scrub(event.prompt)
    })

    // Safety net for sessions that were already poisoned before this plugin
    // existed: sanitize every outgoing model request without mutating history.
    for (const name of ["context", "compaction", "generate", "title"] as const) {
      await ctx.session.hook(name, (event) => {
        scrub(event)
      })
    }
  },
})
