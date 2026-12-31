import type { Room } from '@/api/types'
import { adjacent, parseFloor, UNVERIFIED_FLOORS } from '@/lib/rooms'
import { dynamicKey, msg, type Text } from '@/lib/text'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useRobotStore } from '@/stores/robot'
import { useUiStore } from '@/stores/ui'

/** Aktionen an Räumen und Zonen samt Rückfrage */
export function useRoomActions() {
  const ui = useUiStore()
  const map = useMapStore()
  const robot = useRobotStore()
  const editor = useEditorStore()

  function globalValues(): Text {
    const { suction, water } = robot.state ?? {}
    const nameOf = (group: string, value?: string | null) => (value ? msg(dynamicKey(group, value)) : '–')
    return msg('dialog.cleanGlobalValues', {
      suction: nameOf('enum.suction', suction),
      water: nameOf('enum.water', water),
    })
  }

  async function clean(roomNames: string) {
    const ids = [...editor.selected]
    const usesRoomValues = robot.customizedOn
    const confirmed = await ui.confirm({
      title: msg('dialog.cleanTitle', {}, ids.length),
      body: [roomNames, usesRoomValues ? msg('dialog.cleanRoomValues') : globalValues()],
      confirm: msg('dialog.startCleaning'),
    })
    if (!confirmed) return
    const chosen = usesRoomValues ? map.rooms.filter((room) => ids.includes(room.id)) : []
    const times = chosen.flatMap((room) => {
      const value = map.valueOf(room, 'times')
      return value ? [[room.id, value] as const] : []
    })
    const params = chosen.map(
      (room) => [room.id, { suction: map.valueOf(room, 'suction'), wetness: map.valueOf(room, 'wetness') }] as const,
    )
    await map.run(
      { action: 'clean', ids, times: Object.fromEntries(times), params: Object.fromEntries(params) },
      msg('job.clean'),
    )
  }

  async function merge() {
    const [a, b] = editor.selected
    if (a === undefined || b === undefined) return
    const body = [
      msg('dialog.mergeBody', { a: map.nameOf(a), idA: a, b: map.nameOf(b), idB: b }),
      msg('dialog.irreversible'),
    ]
    if (adjacent(map.rooms, a, b) === false) body.unshift(msg('dialog.mergeWarning'))
    const confirmed = await ui.confirm({
      title: msg('dialog.mergeTitle'),
      body,
      confirm: msg('dialog.mergeConfirm'),
      danger: true,
    })
    if (confirmed && (await map.run({ action: 'merge', ids: [a, b] }, msg('job.merge')))) editor.select([])
  }

  async function rename(id: number, current: string) {
    const name = await ui.prompt({
      title: msg('dialog.renameTitle'),
      input: { label: msg('dialog.renameLabel'), value: current },
      confirm: msg('common.rename'),
    })
    if (name) await map.run({ action: 'rename', id, name }, msg('job.rename'))
  }

  async function setHidden({ id }: Room, hidden: boolean) {
    const kind = hidden ? 'hide' : 'show'
    const confirmed = await ui.confirm({
      title: msg(`dialog.${kind}Title`, { name: map.nameOf(id) }),
      body: [msg(`dialog.${kind}Body`)],
      confirm: msg(`dialog.${kind}Confirm`),
    })
    if (confirmed) await map.run({ action: 'hide_room', id, hidden }, msg(`job.${kind}`))
  }

  async function setFloor({ id }: Room, value: string) {
    const { material, direction } = parseFloor(value)
    const body = [msg('dialog.floorBody', { floor: msg(dynamicKey('enum.floor', value)) })]
    if (UNVERIFIED_FLOORS.has(material)) body.push(msg('dialog.floorUnverified'))
    const confirmed = await ui.confirm({
      title: msg('dialog.floorTitle', { name: map.nameOf(id) }),
      body,
      confirm: msg('common.set'),
    })
    if (confirmed) await map.run({ action: 'set_floor', id, material, direction }, msg('job.floor'))
  }

  async function setType({ id }: Room, type: number, typeName: string) {
    const confirmed = await ui.confirm({
      title: msg('dialog.typeTitle', { name: map.nameOf(id), type: typeName }),
      body: [msg('dialog.typeBody')],
      confirm: msg('common.set'),
    })
    if (confirmed) await map.run({ action: 'set_room_type', id, type }, msg('job.roomType'))
  }

  // ---- Zonen
  async function cleanZones() {
    const areas = editor.zones.clean
    const confirmed = await ui.confirm({
      title: msg('dialog.zoneCleanTitle', {}, areas.length),
      body: [globalValues()],
      confirm: msg('dialog.startCleaning'),
    })
    if (confirmed) await map.run({ action: 'zone_clean', areas }, msg('job.zoneClean'))
  }
  async function saveZones() {
    editor.finishEditing()
    const { nogo, nomop, wall } = editor.zones
    const counts = {
      nogo: msg('zones.countNogo', {}, nogo.length),
      nomop: msg('zones.countNomop', {}, nomop.length),
      wall: msg('zones.countWall', {}, wall.length),
    }
    const confirmed = await ui.confirm({
      title: msg('dialog.zonesTitle'),
      body: [msg('dialog.zonesBody', counts), msg('dialog.zonesReplace')],
      confirm: msg('dialog.zonesConfirm'),
    })
    if (confirmed) await editor.saveZones()
  }
  async function clearZones() {
    editor.finishEditing()
    const confirmed = await ui.confirm({
      title: msg('dialog.clearTitle'),
      body: [msg('dialog.clearBody')],
      confirm: msg('dialog.clearConfirm'),
      danger: true,
    })
    if (confirmed) await editor.clearZones()
  }

  return { clean, merge, rename, setHidden, setFloor, setType, cleanZones, saveZones, clearZones }
}
