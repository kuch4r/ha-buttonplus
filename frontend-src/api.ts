import type { Device, DeviceStatus, HomeAssistant, PageModel, Problem, Settings } from "./types";

export const listDevices = (hass: HomeAssistant): Promise<Device[]> =>
  hass.callWS<Device[]>({ type: "buttonplus/devices" });

/** Websocket errors arrive as `{code, message}`, not as `Error`. */
export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  if (typeof err === "object" && err !== null && "message" in err) return String(err.message);
  return String(err);
}

export const subscribePreview = (
  hass: HomeAssistant,
  entryId: string,
  callback: (model: PageModel) => void,
): Promise<() => void> =>
  hass.connection.subscribeMessage<PageModel>(callback, { type: "buttonplus/preview/subscribe", entry_id: entryId });

export const getSettings = (hass: HomeAssistant, entryId: string) =>
  hass.callWS<{ settings: Settings; revision: number }>({ type: "buttonplus/settings/get", entry_id: entryId });

export const getStatus = (hass: HomeAssistant, entryId: string) =>
  hass.callWS<DeviceStatus>({ type: "buttonplus/device/status", entry_id: entryId });

export const validateSettings = (hass: HomeAssistant, entryId: string, settings: Settings) =>
  hass.callWS<{ problems: Problem[] }>({ type: "buttonplus/settings/validate", entry_id: entryId, settings });

/** `revision` is the draft the settings were edited from; a newer draft makes this fail with `stale_revision`. */
export const applySettings = (hass: HomeAssistant, entryId: string, settings: Settings, revision: number) =>
  hass.callWS<{ revision: number }>({ type: "buttonplus/settings/apply", entry_id: entryId, settings, revision });

export function errorCode(err: unknown): string | undefined {
  return typeof err === "object" && err !== null && "code" in err ? String(err.code) : undefined;
}

/** An `apply_failed` error still saved the draft; this is its revision. */
export function savedRevision(err: unknown): number | undefined {
  if (errorCode(err) !== "apply_failed" || typeof err !== "object" || err === null) return undefined;
  const placeholders = (err as { translation_placeholders?: { revision?: unknown } }).translation_placeholders;
  return typeof placeholders?.revision === "number" ? placeholders.revision : undefined;
}
