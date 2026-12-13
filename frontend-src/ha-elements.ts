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
  const importPicker = async () => {
    const card = (await load()).createCardElement({ type: "entities", entities: [] });
    await (card.constructor as CardClass).getConfigElement?.();
    await customElements.whenDefined("ha-entity-picker");
  };
  try {
    await Promise.race([importPicker(), new Promise((resolve) => setTimeout(resolve, timeoutMs))]);
  } catch {
    // The fallback input still works.
  }
  return hasEntityPicker();
}
