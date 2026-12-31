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

export const getMap = (view: MapView | 'auto') => get<MapData | MissingMap>('api/rooms', { view })
export const getRobotPosition = (view: MapView) => get<RobotPosition>('api/robot', { view })
export const sendRoomAction = (action: RoomAction) => post('api/rooms/action', action)
export const mapImageUrl = (version: string, view: MapView, showHidden: boolean) =>
  urlFor('api/map.png', { v: version, view, ...(showHidden && { hidden: 1 }) })

export const getShortcuts = () => get<ShortcutOverview>('api/shortcuts')
export const sendShortcutAction = (action: ShortcutAction) => post('api/shortcuts/action', action)

export const getBackups = () => get<Backup[]>('api/backups')
export const backupImageUrl = (slot: string, file: string, member: string) =>
  urlFor('api/backup_image', { slot, file, member })

export const getDiagnostics = () => get<Diagnostics>('api/diagnostics')
export const checkMap = () => get<MapCheck>('api/mapcheck')
