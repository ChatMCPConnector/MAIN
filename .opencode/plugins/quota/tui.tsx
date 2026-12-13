import { Plugin } from "@opencode/plugin/tui"
import { Show } from "solid-js"

// Antigravity ist als opencode-Provider entfernt (nur noch glm2api). Damit ist
// auch die Google-Quota-Anzeige in der rechten Sidebar obsolet; der Ordner
// llm-proxies/antigravity-proxy bleibt bestehen. Hier nur noch Context.
export default Plugin.define({
  id: "context.sidebar",
  setup(context) {
    const formatTokenCount = (n: number) => {
      if (n >= 1_000_000) return (n / 1_000_000).toFixed(2).replace(/\.00$/, "") + "M"
      if (n >= 10_000) return (n / 1000).toFixed(2).replace(/\.00$/, "") + "K"
      return n.toLocaleString("en-US")
    }

    const makeBar = (pct: number, totalLen = 30) => {
      let filled = Math.round((pct / 100) * totalLen)
      if (pct > 0 && filled === 0) filled = 1
      if (pct < 100 && filled === totalLen) filled = totalLen - 1
      filled = Math.min(totalLen, Math.max(0, filled))
      return {
        filled: "█".repeat(filled),
        empty: "░".repeat(totalLen - filled),
      }
    }

    const currencyFormatter = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" })

    // Context-Bereich (mit Fortschrittsbalken)
    const ContextSection = (props: { sessionID?: string }) => {
      const session = () => (props.sessionID ? context.data.session.get(props.sessionID) : undefined)
      const messages = () => (props.sessionID ? context.data.session.message.list(props.sessionID) : [])
      const cost = () => (props.sessionID ? context.data.session.cost(props.sessionID) : 0)

      const models = () => {
        const s = session()
        return context.data.location.model.list(s?.location ?? context.location)
      }

      const contextInfo = () => {
        const msgs = messages()
        if (!msgs || msgs.length === 0) return null
        const s = session()
        const revertID = s?.revert?.messageID

        const limitIdx = revertID ? msgs.findIndex((m) => m.id === revertID) : -1
        const endIdx = limitIdx === -1 ? msgs.length : limitIdx

        const compactionIdx = msgs.findLastIndex(
          (m, i) => m.type === "compaction" && m.status === "completed" && i < endIdx
        )

        const lastAssistant = msgs.findLast(
          (m, i) => m.type === "assistant" && m.tokens && i > compactionIdx && i < endIdx
        )
        if (!lastAssistant || !lastAssistant.tokens) return null

        const t = lastAssistant.tokens
        const total = (t.input || 0) + (t.output || 0) + (t.reasoning || 0) + (t.cache?.read || 0) + (t.cache?.write || 0)
        if (total <= 0) return null

        const modList = models()
        const modelInfo = modList?.find(
          (m) => m.providerID === lastAssistant.model?.providerID && m.id === lastAssistant.model?.id
        )
        const contextLimit = modelInfo?.limit?.context

        let percent: number | undefined
        if (contextLimit && contextLimit > 0) {
          percent = Math.round((total / contextLimit) * 100)
        }

        return {
          tokens: total,
          limit: contextLimit,
          percent,
        }
      }

      return (
        <Show when={contextInfo() || cost() > 0}>
          <box flexDirection="column" gap={0} paddingBottom={1}>
            <text fg={context.theme.text.base}>
              <b>Context</b>
            </text>

            {/* keyed ist Pflicht: ohne keyed übergibt Show nur einen Accessor,
                `info()` wurde einmal gezogen und der Block fror auf dem Wert
                beim Session-Öffnen ein (live reproduziert: 11.311 statt 21.1K). */}
            <Show when={contextInfo()} keyed>
              {(inf) => {
                const pct = () => inf.percent ?? 0
                const bar = () => makeBar(pct(), 30)
                const tokenStr = () => {
                  if (inf.limit) {
                    return `${inf.tokens.toLocaleString("en-US")} / ${formatTokenCount(inf.limit)} tokens`
                  }
                  return `${inf.tokens.toLocaleString("en-US")} tokens`
                }

                return (
                  <box flexDirection="column" gap={0}>
                    <text fg={context.theme.text.muted}>{tokenStr()}</text>
                    <Show when={inf.percent !== undefined}>
                      <box flexDirection="row">
                        <Show when={bar().filled.length > 0}>
                          <text fg={context.theme.text.muted}>{bar().filled}</text>
                        </Show>
                        <Show when={bar().empty.length > 0}>
                          <text fg={context.theme.border.base ?? context.theme.text.muted}>{bar().empty}</text>
                        </Show>
                      </box>
                      <text fg={context.theme.text.muted}>{pct()}% used</text>
                    </Show>
                  </box>
                )
              }}
            </Show>

            <Show when={cost() > 0}>
              <text fg={context.theme.text.muted}>
                {currencyFormatter.format(cost())} spent
              </text>
            </Show>
          </box>
        </Show>
      )
    }

    // In der rechten Sidebar: nur noch Context
    context.ui.slot({
      prepend: "sidebar.content",
      render: (input) => (
        <box flexDirection="column" gap={0}>
          <ContextSection sessionID={input?.sessionID} />
        </box>
      ),
    })
  },
})
