import type { PageModel, PreviewButton, PreviewItem } from "./types";

export type Module = "none" | "bar" | "display" | "unknown";

const MODULES: Record<number, Module> = { 0: "none", 1: "bar", 3: "display" };

export interface Row {
  connector: number;
  module: Module;
  left?: PreviewButton;
  right?: PreviewButton;
}

/** Page 0 is shown on every page. */
const shownOn = (itemPage: number, page: number): boolean => itemPage === 0 || itemPage === page;

/** One row per connector, top to bottom; connector n holds button positions 2n-1 and 2n. */
export function rows(model: PageModel, page: number): Row[] {
  const button = (position: number): PreviewButton | undefined => {
    const candidates = model.buttons.filter((b) => b.position === position && shownOn(b.page, page));
    return candidates.find((b) => b.page === page) ?? candidates[0];
  };
  return model.connectors.map((type, index) => {
    const connector = index + 1;
    const module = MODULES[type] ?? "unknown";
    return module === "none"
      ? { connector, module }
      : { connector, module, left: button(2 * connector - 1), right: button(2 * connector) };
  });
}

export const itemsOn = (model: PageModel, page: number): PreviewItem[] =>
  model.items.filter((item) => shownOn(item.page, page));

/** Position in % of the screen; the font scales with the screen width. */
/** The em of each device font size in % of the screen width, as in core/textfit.py. */
export const FONT_EM: Record<number, number> = { 1: 4.4, 2: 6.3, 3: 9.75, 4: 14.5, 5: 21.25 };

export function itemStyle(item: PreviewItem): Record<string, string> {
  return {
    left: `${item.x}%`,
    top: `${item.y}%`,
    width: `${item.width}%`,
    "font-size": `${FONT_EM[item.fontsize] ?? (FONT_EM[5] * item.fontsize) / 5}cqw`,
  };
}

export const itemText = (item: PreviewItem): string =>
  [item.label, item.value + (item.unit ? ` ${item.unit}` : "")].filter(Boolean).join(" ");

const SVG_NS = 'xmlns="http://www.w3.org/2000/svg"';

/**
 * Rendered as an image so markup in a button icon can never run as script. The device
 * draws icons without a namespace; an image needs one.
 */
export const svgSrc = (svg: string): string =>
  `data:image/svg+xml,${encodeURIComponent(svg.includes("xmlns=") ? svg : svg.replace(/^\s*<svg\b/, `<svg ${SVG_NS}`))}`;
