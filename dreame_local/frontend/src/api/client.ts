import type { ServerProblem } from './types'

/** Fehler mit übersetzbarem Code; `message` ist der Text des Servers als Ersatz. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly params: Record<string, string | number> = {},
    message: string = code,
  ) {
    super(message)
    this.name = 'ApiError'
  }

  static from(problem: ServerProblem, fallback = 'rejected') {
    // Ohne Code ist der Text des Servers die beste Auskunft, sonst wäre der Grund verloren.
    return new ApiError(problem.code ?? (problem.error ? '' : fallback), problem.params, problem.error)
  }
}

const READ_TIMEOUT = 15_000
// Der Server wartet bis zu 30 s auf den Roboter.
const COMMAND_TIMEOUT = 60_000

let robotId = () => ''
/** Quelle der Roboter-ID; der Zustand selbst liegt im Pinia-Store. */
export function useRobotIdFrom(source: () => string) {
  robotId = source
}

/** Relative Adresse (HA-Ingress, Reverse-Proxy) mit dem gewählten Roboter. */
export function urlFor(path: string, params: Record<string, string | number> = {}) {
  const query = new URLSearchParams(Object.entries(params).map(([key, value]) => [key, String(value)]))
  const did = robotId()
  if (did) query.set('did', did)
  const search = query.toString()
  return search ? `${path}?${search}` : path
}

async function request<T>(url: string, init: RequestInit, timeout: number): Promise<T> {
  const signal = AbortSignal.timeout(timeout)
  let response: Response
  let text: string
  try {
    response = await fetch(url, { ...init, signal })
    text = await response.text()
  } catch {
    throw new ApiError(signal.aborted ? 'timeout' : 'network')
  }
  let body: T & ServerProblem
  try {
    body = JSON.parse(text)
  } catch {
    throw response.ok ? new ApiError('invalid_response') : new ApiError('http', { status: response.status })
  }
  if (body?.code === 'unknown_robot') throw ApiError.from(body)
  return body
}

export function get<T>(path: string, params: Record<string, string | number> = {}) {
  return request<T>(urlFor(path, params), { cache: 'no-store' }, READ_TIMEOUT)
}

/** Der Server meldet eine Ablehnung als `{ok: false}`; hier wird daraus ein Fehler. */
export async function post(path: string, body: unknown): Promise<void> {
  const answer = await request<ServerProblem & { ok: boolean }>(
    urlFor(path),
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    COMMAND_TIMEOUT,
  )
  if (!answer.ok) throw ApiError.from(answer)
}
