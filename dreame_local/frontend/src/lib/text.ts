import type { MessageKey } from '@/i18n'

/** Übersetzbarer Text; erst die Anzeige löst ihn auf, daher folgt er einem Sprachwechsel. */
export interface Message {
  key: MessageKey
  params?: Record<string, Text | number>
  /** Anzahl für die Mehrzahlform, in der Übersetzung `{n}` */
  count?: number
}
/** Zeichenketten sind Daten (Raumname, Text des Servers) und bleiben unverändert. */
export type Text = string | Message

export const msg = (key: MessageKey, params?: Message['params'], count?: number): Message => ({ key, params, count })

/** Schlüssel aus einem Wert des Roboters; ob es ihn gibt, prüft die Anzeige. */
export const dynamicKey = (group: string, value: string | number) => `${group}.${value}` as MessageKey
