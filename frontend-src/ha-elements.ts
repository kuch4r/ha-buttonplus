/**
 * HA's own pickers are lazy-loaded by the HA frontend, so a custom panel cannot assume they exist.
 * Opening the entities card editor loads `ha-entity-picker`; until then, and outside HA (tests),
 * fields fall back to a plain input with suggestions.
 */

interface CardHelpers {
  createCardElement(config: Record<string, unknown>): HTMLElement;
}

type CardClass = { getConfigElement?: () => Promise<HTMLElement> };

export const hasEntityPicker = (): boolean => customElements.get("ha-entity-picker") !== undefined;

export async function loadEntityPicker(timeoutMs = 5000): Promise<boolean> {
  if (hasEntityPicker()) return true;
  const load = (window as unknown as { loadCardHelpers?: () => Promise<CardHelpers> }).loadCardHelpers;
  if (!load) return false;
  try {
    const card = (await load()).createCardElement({ type: "entities", entities: [] });
    await (card.constructor as CardClass).getConfigElement?.();
    await Promise.race([
      customElements.whenDefined("ha-entity-picker"),
      new Promise((resolve) => setTimeout(resolve, timeoutMs)),
    ]);
  } catch {
    // The fallback input still works.
  }
  return hasEntityPicker();
}
