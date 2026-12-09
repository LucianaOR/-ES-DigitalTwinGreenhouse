let csrf: string | null = null
let starting: Promise<boolean> | null = null
const origin = () => ({ 'X-GreenTwin-Origin': window.location.origin })

export function controlHeaders(): Record<string, string> {
  return { ...origin(), 'X-GreenTwin-CSRF': csrf ?? '', 'Content-Type': 'application/json' }
}

export function startControlSession(): Promise<boolean> {
  if (starting) return starting
  const params = new URLSearchParams(window.location.hash.slice(1))
  const bootstrap = params.get('greentwin_start')
  if (bootstrap) window.history.replaceState(null, '', window.location.pathname + window.location.search)
  starting = (async () => {
    try {
      const response = await fetch('/api/v1/control/session', bootstrap ? {
        method: 'POST', headers: { ...origin(), 'Content-Type': 'application/json' }, body: JSON.stringify({ bootstrap }),
      } : { headers: origin() })
      if (!response.ok) return false
      csrf = (await response.json()).csrf
      return typeof csrf === 'string'
    } catch { return false }
  })().finally(() => { starting = null })
  return starting
}
