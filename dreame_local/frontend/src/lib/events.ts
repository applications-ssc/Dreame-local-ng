import type { RobotEvent } from '@/api/types'
import { expandJson } from './json'

export interface EventGroup {
  event: RobotEvent
  results: RobotEvent[]
}

export function eventBody({ ts: _ts, kind: _kind, ...body }: RobotEvent) {
  return body
}

/** `command_result` unter das zugehörige `command` (gleicher Roboter, gleiche ID) stellen. */
export function groupEvents(events: RobotEvent[]): EventGroup[] {
  const key = (event: RobotEvent) => `${event.did ?? ''}/${event.id}`
  const commands = new Map<string, EventGroup>()
  for (const event of events) {
    if (event.kind === 'command' && event.id != null && !commands.has(key(event))) {
      commands.set(key(event), { event, results: [] })
    }
  }
  const groups: EventGroup[] = []
  for (const event of events) {
    const command = commands.get(key(event))
    // Die Liste beginnt mit dem neuesten Ereignis, Ergebnisse stehen zeitlich geordnet unter dem Befehl.
    if (event.kind === 'command_result' && command) command.results.unshift(event)
    else groups.push(command?.event === event ? command : { event, results: [] })
  }
  return groups
}

const eventLine = (event: RobotEvent) =>
  `${event.ts} ${event.kind} ${JSON.stringify(expandJson(eventBody(event)))}`

export const groupText = ({ event, results }: EventGroup) =>
  [eventLine(event), ...results.map((result) => `  └> ${eventLine(result)}`)].join('\n')
