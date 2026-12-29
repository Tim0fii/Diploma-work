import { useSearchParams } from 'react-router'

/** Filters live in the URL, so a view can be bookmarked, shared and linked to from other pages. */
export function useFilters(): [URLSearchParams, (changes: Record<string, string>) => void] {
  const [params, setParams] = useSearchParams()
  // One call per user action: React Router does not queue several updates like useState does.
  const setFilters = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace: true })
  }
  return [params, setFilters]
}
