/** Alle Endpunkte der Oberfläche; nur dieses Verzeichnis spricht mit dem Server. */
import { ApiError, get, post, urlFor } from './client'
import type {
  Backup,
  Command,
  Diagnostics,
  MapCheck,
  MapData,
  MapView,
  MissingMap,
  RobotPosition,
  RobotState,
  RoomAction,
  ShortcutAction,
  ShortcutOverview,
} from './types'

export { ApiError, useRobotIdFrom } from './client'

export async function getState(withProps: boolean) {
  const state = await get<RobotState>('api/state', withProps ? {} : { props: 0 })
  if (state.state === undefined) throw new ApiError('invalid_response')
  return state
}
export const sendCommand = (command: Command) => post('api/command', command)

/** `mapId` wählt eine gespeicherte Karte, null die des Roboters. */
const viewParams = (view: MapView | 'auto', mapId: number | null) => ({ view, ...(mapId !== null && { map: mapId }) })
export const getMap = (view: MapView | 'auto', mapId: number | null = null) =>
  get<MapData | MissingMap>('api/rooms', viewParams(view, mapId))
export const getRobotPosition = (view: MapView, mapId: number | null = null) =>
  get<RobotPosition>('api/robot', viewParams(view, mapId))
export const sendRoomAction = (action: RoomAction) => post('api/rooms/action', action)
export const mapImageUrl = (version: string, view: MapView, showHidden: boolean, mapId: number | null = null) =>
  urlFor('api/map.png', { v: version, ...viewParams(view, mapId), ...(showHidden && { hidden: 1 }) })

export const getShortcuts = () => get<ShortcutOverview>('api/shortcuts')
export const sendShortcutAction = (action: ShortcutAction) => post('api/shortcuts/action', action)

export const getBackups = () => get<Backup[]>('api/backups')
export const backupImageUrl = (slot: string, file: string, member: string) =>
  urlFor('api/backup_image', { slot, file, member })

export const getDiagnostics = () => get<Diagnostics>('api/diagnostics')
export const checkMap = () => get<MapCheck>('api/mapcheck')
