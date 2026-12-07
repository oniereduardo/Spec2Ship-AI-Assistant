import { useData } from '@/core/live'

/** Lista de analizadores del backend y un mapa id → nombre para mostrar. */
export function useAnalyzers() {
  const { data, reload } = useData('/api/analyzers', ['analyzer'])
  const list = data?.analyzers ?? []
  const labels = Object.fromEntries(list.map((a) => [a.id, a.name]))
  return { list, labels, template: data?.template, userDir: data?.user_dir, reload, loaded: !!data }
}
