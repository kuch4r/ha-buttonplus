export interface HomeAssistant {
  callWS<T>(msg: Record<string, unknown>): Promise<T>;
}

export interface Device {
  entry_id: string;
  title: string;
  macid: string;
  host: string;
  firmware: string | null;
  online: boolean;
  connectors: unknown[];
}
