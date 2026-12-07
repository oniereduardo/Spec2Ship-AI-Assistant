import { createContext, useContext, useEffect, useState } from 'react'
import { api } from '@/core/api'

const DEFAULT_CAPABILITIES = Object.freeze({
  enterprise: false,
  multi_workspace: false,
  remote_mcp: false,
  sso: false,
  webhooks: false,
})

const DEFAULT_VALUE = Object.freeze({
  edition: 'community',
  isEnterprise: false,
  capabilities: DEFAULT_CAPABILITIES,
  loaded: false,
})

const EditionContext = createContext(DEFAULT_VALUE)

export function EditionProvider({ children, initialEdition }) {
  const [state, setState] = useState(() => {
    if (initialEdition) {
      const isEnt = initialEdition === 'enterprise'
      return {
        edition: isEnt ? 'enterprise' : 'community',
        isEnterprise: isEnt,
        capabilities: {
          enterprise: isEnt,
          multi_workspace: isEnt,
          remote_mcp: isEnt,
          sso: isEnt,
          webhooks: isEnt,
        },
        loaded: true,
      }
    }
    return DEFAULT_VALUE
  })

  useEffect(() => {
    if (initialEdition) return
    let alive = true
    api.get('/api/system/info')
      .then((info) => {
        if (!alive) return
        const ed = info?.edition === 'enterprise' ? 'enterprise' : 'community'
        setState({
          edition: ed,
          isEnterprise: ed === 'enterprise',
          capabilities: { ...DEFAULT_CAPABILITIES, ...(info?.capabilities || {}) },
          loaded: true,
        })
      })
      .catch(() => {
        if (alive) setState((s) => ({ ...s, loaded: true }))
      })
    return () => { alive = false }
  }, [initialEdition])

  return <EditionContext.Provider value={state}>{children}</EditionContext.Provider>
}

export function useEdition() {
  return useContext(EditionContext)
}

export function EnterpriseOnly({ children, fallback = null }) {
  const { isEnterprise } = useEdition()
  return isEnterprise ? children : fallback
}
