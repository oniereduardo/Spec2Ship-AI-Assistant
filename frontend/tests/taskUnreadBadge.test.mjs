import { after, before, describe, it } from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { createServer } from 'vite'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const frontendRoot = path.resolve(__dirname, '..')

let vite
let TaskTabBadge

before(async () => {
  vite = await createServer({
    root: frontendRoot,
    server: { middlewareMode: true },
    appType: 'custom',
    logLevel: 'silent',
    optimizeDeps: { noDiscovery: true },
  })
  const mod = await vite.ssrLoadModule('/src/pages/TasksPage.jsx')
  TaskTabBadge = mod.TaskTabBadge
})

after(async () => {
  await vite?.close()
})

describe('TaskTabBadge unread indicator', () => {
  it('renders a red circular badge with only the unread count for the chat tab', () => {
    const html = renderToStaticMarkup(React.createElement(TaskTabBadge, { tabKey: 'chat', value: 3 }))
    assert.match(html, /background:#F05252/)
    assert.match(html, /border-radius:999px/)
    assert.match(html, />3<\/span>$/)
    assert.doesNotMatch(html, /nuevo|nuevos|\bnew\b/i)
  })

  it('renders nothing for the chat tab when there are no unread messages', () => {
    const html = renderToStaticMarkup(React.createElement(TaskTabBadge, { tabKey: 'chat', value: '' }))
    assert.equal(html, '')
  })

  it('renders the standard muted counter for non-chat tabs', () => {
    const html = renderToStaticMarkup(React.createElement(TaskTabBadge, { tabKey: 'files', value: 5 }))
    assert.match(html, /color:var\(--muted\)/)
    assert.match(html, />5<\/span>$/)
    assert.doesNotMatch(html, /#F05252/)
  })
})
