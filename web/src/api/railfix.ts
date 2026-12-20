import { apiGet } from './client'

export interface Station {
  code: string
  name: string
  zone: string
  division?: string
  lat: number
  lon: number
  platforms?: number
}

export interface Track {
  a: string
  b: string
  km: number
  minutes: number
}

export interface Suggestion {
  code: string
  name: string
  zone: string
  matched: string
}

export interface Availability {
  class: string
  capacity: number
  available: number
  status: string
}

export interface TrainSummary {
  number: string
  name: string
  type: string
  from: string
  to: string
  classes: string[]
  runs_on: string[]
}

export interface TrainRow {
  train: TrainSummary
  from: string
  to: string
  start_date: string
  dep: string
  arr: string
  arr_day_offset: number
  duration_min: number
  km: number
  stops: string[]
  availability: Availability[]
}

export interface Leg {
  train: string
  name: string
  from: string
  to: string
  dep: string
  arr: string
  minutes: number
  km: number
  stops: string[]
}

export interface Route {
  mode: string
  legs: Leg[]
  changes: number
  ride_time: string
  km: number
  est_fare_sl: number
  path: string[]
}

export interface BerthRow {
  berth: number
  type: string
  bay: number
  bits: string
  free: boolean
}

export interface CoachView {
  train: string
  class: string
  coach: string
  coaches: string[]
  segments: string[]
  berths: BerthRow[]
  start_date: string
  i: number
  j: number
  free: number
}

export type RouteMode = 'fastest' | 'cheapest' | 'fewest_changes'

const qs = (params: Record<string, string>) => new URLSearchParams(params).toString()

export const api = {
  network: () => apiGet<{ stations: Station[]; tracks: Track[]; zones: Record<string, string> }>('/stations'),
  suggest: (q: string) => apiGet<{ mode: string; stations: Suggestion[] }>(`/stations/suggest?${qs({ q })}`),
  searchTrains: (from: string, to: string, date: string, sort: string) =>
    apiGet<{ trains: TrainRow[]; first_after: number | null }>(
      `/trains/search?${qs({ from, to, date, sort })}`,
    ),
  routes: (from: string, to: string, mode: RouteMode) =>
    apiGet<Route | null>(`/routes?${qs({ from, to, mode })}`),
  coach: (train: string, coach: string, date: string, from: string, to: string) =>
    apiGet<CoachView>(`/trains/${train}/coach/${coach}?${qs({ date, from, to })}`),
}

export const COACH_PREFIX: Record<string, string> = { SL: 'S', '3A': 'B', '2A': 'A', '1A': 'H', CC: 'C' }

export function duration(min: number) {
  return `${Math.floor(min / 60)}h ${String(min % 60).padStart(2, '0')}m`
}
