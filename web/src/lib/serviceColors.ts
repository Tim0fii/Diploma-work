import { useServices } from '../api/queries'

/** Categorical palette in its fixed, colour-blind-checked order (dark surface). */
export const SERIES_COLORS = [
  '#338ced',
  '#e76624',
  '#00a888',
  '#d28e05',
  '#e24d8b',
  '#0aac23',
  '#9887ef',
  '#eb6263',
] as const

const OTHER = '#9c9c9c'

/** A service keeps its colour in every trace: the colour depends on the registry, not on the trace. */
export function useServiceColor(): (service: string) => string {
  const { data } = useServices()
  const names = (data ?? []).map((service) => service.name)
  return (service) => SERIES_COLORS[names.indexOf(service)] ?? OTHER
}
