// Every API response that reads or changes a structure carries an `inspector` field.
export interface InspectorStep {
  op: string
  [field: string]: unknown
}

export interface InspectorPayload {
  structure: string
  operation?: string
  complexity?: string
  snapshot: Record<string, unknown>
  steps: InspectorStep[]
  counters?: Record<string, number>
}

export interface ApiResult<T> {
  result: T
  inspector?: InspectorPayload | InspectorPayload[]
}
