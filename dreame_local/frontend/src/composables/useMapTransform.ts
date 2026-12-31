import { inject, provide, type ComputedRef, type InjectionKey } from 'vue'

export interface MapTransform {
  /** Bildpixel der Karte je Bildschirmpixel */
  unit: number
  /** Wie `unit`, wächst beim Zoomen leicht: für Schrift und Symbole */
  labelUnit: number
  /** Drehung der Anzeige in Grad gegen den Uhrzeigersinn */
  rotation: number
}

const KEY: InjectionKey<ComputedRef<MapTransform>> = Symbol('map-transform')

/** Maßstab und Drehung der Karte für alle Ebenen darüber */
export const provideMapTransform = (transform: ComputedRef<MapTransform>) => provide(KEY, transform)
export function useMapTransform() {
  const transform = inject(KEY)
  if (!transform) throw new Error('useMapTransform needs a parent that provides the map transform')
  /** SVG-Drehung, die Schrift um ihren Ankerpunkt aufrecht stellt */
  const upright = (x: number, y: number) =>
    transform.value.rotation ? `rotate(${transform.value.rotation} ${x} ${y})` : undefined
  return { transform, upright }
}
