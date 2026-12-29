import { apiGet, apiPost } from './client'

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
  booked_peak?: number
  upper_bound?: number
  available: number
  status: string
  fare?: number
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
  occupants?: Record<string, Occupant[]>
  composition?: { coach: string; class: string }[]
  stops?: string[]
}

export interface Occupant {
  pnr: string
  name: string
  age: number
  from: string
  to: string
  i: number
  j: number
}

export interface GroupPlan {
  found: boolean
  coach: string | null
  placement: number[]
  types: string[]
  scope: string | null
  bays: number[]
  calls: number
  tried: { coach: string; placement: number[] | null; span: number | null; calls: number }[]
  seniors: number[]
}

export type RouteMode = 'fewest_changes'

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
  groupPlan: (train: string, date: string, cls: string, from: string, to: string, ages: number[]) =>
    apiGet<GroupPlan>(`/trains/${train}/group-plan?${qs({ date, class: cls, from, to, ages: ages.join(',') })}`),
}

export const COACH_PREFIX: Record<string, string> = { SL: 'S', '3A': 'B', '2A': 'A', '1A': 'H', CC: 'C' }

export function duration(min: number) {
  return `${Math.floor(min / 60)}h ${String(min % 60).padStart(2, '0')}m`
}

// ---------------------------------------------------------------- booking, PNR
export interface PassengerIn {
  name: string
  age: number
  gender: 'M' | 'F' | 'O'
  pref: string | null
}

export interface Berth {
  coach: string
  coach_index: number
  berth: number
  type: string
}

export interface PassengerOut extends PassengerIn {
  id: string
  status: 'CNF' | 'RAC' | 'WL' | 'CAN'
  berth: Berth | null
  booked_as: string
  current: string
}

export interface FareLine {
  name: string
  formula: string
  amount: number
}

export interface Fare {
  class: string
  km: number
  tatkal: boolean
  per_passenger: number
  lines: FareLine[]
  passengers?: number
  total?: number
}

export interface Booking {
  pnr: string
  train: string
  train_name: string
  date: string
  start_date: string
  from: string
  to: string
  class: string
  quota: string
  tatkal: boolean
  dep: string
  arr: string
  fare: Fare
  total_fare: number
  refunded: number
  status: 'CONFIRMED' | 'PARTIAL' | 'WAITING' | 'CANCELLED'
  passengers: PassengerOut[]
}

export interface TrainChoice {
  train: string
  from: string
  to: string
  date: string
  class: string
}

export interface SeatView { held: string[]; waiting: number; together?: { bays: number; same_bay: boolean }; error?: string }

export interface PassengersChoice {
  seat_preview?: SeatView
  passengers: PassengerIn[]
  quota: 'GN' | 'SS' | 'LD'
  tatkal: boolean
  together: boolean
}

export interface SessionState {
  id: string
  step: 'train' | 'passengers' | 'review' | 'confirm'
  history: string[]
  train?: TrainChoice
  passengers?: PassengersChoice
  review?: { fare: Fare; hold?: { held: string[]; waiting: number; seconds_left: number; together?: { bays: number; same_bay: boolean } } | null }
  hold_expired?: boolean
}

export interface CancelResult {
  pnr: string
  cancelled: number[]
  refund: number
  skipped?: { pnr: string; passenger: number; name: string; from: string; to: string; quota: string; list: string; reason: string }[]
  promoted: { pnr: string; passenger: number; from: string; to: string; berth: Berth | null }[]
  booking: Booking
}

export interface WaitEntry {
  id: string
  pnr: string
  name: string
  quota: string
  from: string
  to: string
}

export interface Message { id: number; to: string; kind: string; text: string; at: string | null; read: boolean }
export interface Inbox { pnr: string; messages: Message[]; unread: number }

export const bookingApi = {
  start: () => apiPost<SessionState>('/booking/start'),
  step: (sid: string, kind: string, data: unknown) => apiPost<SessionState>(`/booking/${sid}/step`, { kind, data }),
  back: (sid: string) => apiPost<SessionState>(`/booking/${sid}/back`),
  fare: (sid: string) => apiGet<Fare>(`/booking/${sid}/fare`),
  confirm: (sid: string) => apiPost<Booking>(`/booking/${sid}/confirm`),
  pnr: (pnr: string) => apiGet<Booking>(`/pnr/${pnr}`),
  messages: (pnr: string) => apiGet<Inbox>(`/pnr/${pnr}/messages`),
  cancel: (pnr: string, passengers?: number[]) =>
    apiPost<CancelResult>(`/pnr/${pnr}/cancel`, passengers ? { passengers } : {}),
  waitlist: (train: string, startDate: string, cls: string) =>
    apiGet<{ rac_limit: number; rac: WaitEntry[]; waitlist: WaitEntry[] }>(`/waitlist/${train}/${startDate}/${cls}`),
}

// ---------------------------------------------------------------- Tatkal
export interface TatkalResult {
  run_id: string
  mode: 'fair' | 'race'
  users: number
  bots: number
  seats: number
  sold: number
  sold_out_at_ms: number | null
  booked_users: number
  booked_bots: number
  bot_share: number
  smart_bots: number
  requests: number
  rejected: number
  flagged: number
  users_gave_up: number
  wait_ms: { median: number | null; p90: number | null; max: number | null; mean?: number | null }
  order_fairness?: number | null
  out_of_order_pairs?: number
  wait_histogram: { bin: string; users: number }[]
  sample_user: { id: number; arrived_ms: number; booked_ms: number | null; tries: number }
  frames: number
}

export interface TatkalFrame {
  t: number
  seats_left: number
  booked_users: number
  booked_bots: number
  queue: number
  requests: number
  rejected: number
  flagged: number
  events_pending: number
  sample_position: number | null
  sample_booked: boolean
  sample_tries: number
  heap_top?: string[]
  ring?: { capacity: number; head: number; tail: number; size: number; front: { client: number; bot: boolean; slot: number }[] } | null
  last_flag?: { client: number; t: number; times: number[]; limit: number; window_ms: number; smart: boolean } | null
  req_users?: number
  req_bots?: number
}

export interface TatkalParams {
  users: number
  bots: number
  seats: number
  seed: number
  server_rps: number
}

export const tatkalApi = {
  simulate: (p: TatkalParams, mode: 'fair' | 'race') => apiPost<TatkalResult>('/tatkal/simulate', { ...p, mode }),
  frames: (run: string) => apiGet<{ run_id: string; total: number; frames: TatkalFrame[] }>(`/tatkal/${run}/frames`),
}

// ---------------------------------------------------------------- admin
export interface Slot {
  from: number
  to: number
  from_hhmm: string
  to_hhmm: string
  train: string
  name: string
}

export interface ZoneNode {
  id: string
  label: string
  count: number
  children: ZoneNode[]
}

export const adminApi = {
  revenue: (from: string, to: string) =>
    apiGet<{ days: { date: string; bookings: number; revenue: number }[]; total_revenue: number; total_bookings: number }>(
      `/admin/revenue?${qs({ from, to })}`,
    ),
  bookings: (from: string, to: string) =>
    apiGet<{ count: number; bookings: { pnr: string; date: string; train: string; from: string; to: string; class: string; passengers: number; status: string; fare: number }[] }>(
      `/admin/bookings?${qs({ from, to })}`,
    ),
  platforms: (station: string) =>
    apiGet<{ station: string; name: string; platforms: { platform: number; slots: Slot[] }[] }>(`/admin/platforms/${station}`),
  assign: (station: string, body: { platform: number; train: string; start: string; end: string }) =>
    apiPost<{ ok: boolean; message?: string }>(`/admin/platforms/${station}/assign`, body),
  zones: (focus?: string) =>
    apiGet<{ tree: ZoneNode; zones: { zone: string; name: string; stations: number }[]; path: string[] | null; traversals: Record<'preorder' | 'inorder' | 'postorder' | 'levelorder', string[]>; binary_height: number; leaves: number; nodes: number }>(
      `/admin/zones${focus ? `?${qs({ focus })}` : ''}`,
    ),
  network: () => apiGet<{ blocked: string[][]; cut_off: string[]; affected_trains: string[]; components: number }>('/admin/network'),
  block: (a: string, b: string) =>
    apiPost<{ blocked: string[][]; cut_off: string[]; affected_trains: string[]; components: number }>('/admin/block-track', { a, b }),
  addTrain: (body: { number: string; name: string; type: string; route: string[]; departs: string }) =>
    apiPost<{ train: TrainSummary; balanced: { height: number; comparisons: number }; bst: { height: number; comparisons: number } }>(
      '/admin/trains',
      body,
    ),
  compare: (n: number) =>
    apiGet<{ n: number; balanced: { height: number; comparisons: number }; bst: { height: number; comparisons: number } }>(
      `/admin/trees/compare?n=${n}`,
    ),
  undo: () => apiPost<{ undone: string; remaining: string[] }>('/admin/undo'),
  history: () => apiGet<string[]>('/admin/history'),
}

export interface ComplexityRow {
  structure: string
  lab: string
  file: string
  used_for: string
  operations: string
  space: string
}

export interface BenchRow {
  n: number
  build_ms: number | null
  op_us: number
  naive_us: number | null
}

export interface BenchResult {
  generated: string
  machine: string
  sizes: number[]
  queries: number
  benchmarks: {
    id: string
    name: string
    op: string
    complexity: string
    naive: string
    note: string | null
    rows: BenchRow[]
    growth: { from: number; to: number; measured: number | null; expected: number; naive_to: number | null; naive_measured: number | null; naive_expected: number }
  }[]
  sorted_inserts: { n: number; balanced_ms: number; bst_ms: number; balanced_height: number; bst_height: number }[]
}

export const benchApi = {
  get: () => apiGet<{ complexity: ComplexityRow[]; bench: BenchResult | null }>('/bench'),
}

export interface EdgeSide {
  outcome: string
  metrics: [string, string | number][]
  timeline?: string[]
  legs?: { pnr: string; from: string; to: string; berth: string; status: string }[]
}

export interface EdgeCase {
  id: string
  title: string
  problem: string
  fix: string
  structures: string[]
  screen: string
  date: string | null
  setup?: string[]
  simple?: EdgeSide
  railfix?: EdgeSide
  links?: { label: string; to: string }[]
}

export const edgeApi = {
  list: () => apiGet<EdgeCase[]>('/edge-cases'),
  run: (id: string) => apiPost<EdgeCase>(`/edge-cases/${id}/run`, {}),
}

// ---------------------------------------------------------------- story mode
export interface StoryChapter {
  n: number
  id: string
  title: string
  edge: string
}

export interface StoryScreen {
  lede: string
  facts?: [string, string | number][]
  table?: { title: string; columns: string[]; rows: (string | number)[][] }
  timeline?: string[]
  compare?: { simple: string; railfix: string }
  fare_lines?: FareLine[]
  ticket?: Booking
  tickets?: Booking[]
  summary?: [string, string][]
}

export interface StoryVisual {
  kind: 'classes' | 'typo' | 'segments' | 'stack' | 'coaches' | 'clicks' | 'berthline'
  rows?: { cls: string; capacity: number; free: number; status: string }[]
  typed?: string
  matched?: string
  result?: string
  title?: string
  stops?: string[]
  berths?: { label: string; type: string; bits: string }[]
  frames?: { label: string; items: string[]; popped?: string }[]
  coaches?: { coach: string; bays: { berth: number; type: string; state: 'sold' | 'held' | 'family' | 'free' }[][] }[]
  expired?: string[]
  clicks?: { label: string; result: string; note: string }[]
  berth?: string
  pieces?: { name: string; a: number; b: number; state: 'cancelled' | 'sold' | 'promoted' }[]
  queue?: { name: string; journey: string; was: string; now: string; ok: boolean }[]
}

export interface StoryStep extends StoryChapter {
  headline: string
  big?: { simple: [string, string]; railfix: [string, string] }
  visual?: StoryVisual
  total: number
  date: string
  train: string
  screen: StoryScreen
  explain: { short: string; problem: string; fix: string; structures: { name: string; why: string; complexity: string }[] }
}

export const storyApi = {
  chapters: () => apiGet<StoryChapter[]>('/story'),
  run: (n: number) => apiPost<StoryStep>(`/story/${n}`),
}
