import { vi } from 'vitest'
import type { MapData, RobotState, Room } from '@/api/types'

export interface Sent {
  url: string
  method: string
  body: unknown
}

/** Server-Ersatz: beantwortet jede Anfrage mit `answer` und merkt sie sich. */
export function serve(answer: (request: Sent) => unknown, status = 200) {
  const sent: Sent[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const request = { url, method: init.method ?? 'GET', body: init.body ? JSON.parse(String(init.body)) : undefined }
      sent.push(request)
      return new Response(JSON.stringify(await answer(request)), { status })
    }),
  )
  return sent
}

export const room = (id: number, attrs: Room['attrs'] = {}, extra: Partial<Room> = {}): Room => ({
  id, name: `Raum ${id}`, named: true, color: '#000', hidden: false, attrs, nei: null, bbox: [0, 0, 1, 1], ...extra,
})

export const mapData = (extra: Partial<MapData> = {}): MapData => ({
  ok: true, map_id: 24, map_name: 'EG', map_angle: 0, view: 'saved', active: true, mtime: 1, live: { available: false },
  width: 100, height: 100, origin: [0, 0], grid: 50, rooms: [room(1), room(2)], room_types: {},
  maps: { ids: [24], current: 24, items: [] }, zones: {}, robot: null, markers: null, path: [], ...extra,
})

export const robotState = (extra: Partial<RobotState> = {}) =>
  ({ did: 'A', state: 'IDLE', online: true, ...extra }) as RobotState
