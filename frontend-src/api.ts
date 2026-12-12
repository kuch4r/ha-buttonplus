import type { Device, HomeAssistant, PageModel } from "./types";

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
