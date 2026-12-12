export interface HomeAssistant {
  callWS<T>(msg: Record<string, unknown>): Promise<T>;
  connection: {
    subscribeMessage<T>(callback: (event: T) => void, msg: Record<string, unknown>): Promise<() => void>;
  };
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

export interface PreviewItem {
  displayitemid: string;
  page: number;
  x: number;
  y: number;
  width: number;
  fontsize: number;
  align: "left" | "center" | "right";
  label: string;
  unit: string;
  value: string;
}

export interface PreviewButton {
  buttonid: string;
  position: number;
  page: number;
  label: string;
  toplabel: string;
  svg: string;
}

export interface PageModel {
  connectors: number[];
  items: PreviewItem[];
  buttons: PreviewButton[];
}
