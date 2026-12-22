import type { WidgetType } from "./api";

type Json = Record<string, unknown>;

/** What a widget's settings form offers, read from the catalogue's JSON schema: the KPIs, a count
 * with its limits, and each allowed filter with its fixed values (null: free text). */
export type SettingsShape = {
  kpis?: string[];
  count?: { key: string; min: number; max: number };
  filters: { dimension: string; values: string[] | null }[];
};

function enumOf(property: Json | undefined): string[] | null {
  if (!property) return null;
  if (Array.isArray(property.enum)) return property.enum as string[];
  const options = (property.anyOf ?? []) as Json[];
  const listed = options.find((o) => Array.isArray(o.enum));
  return listed ? (listed.enum as string[]) : null;
}

export function settingsShape(type: WidgetType): SettingsShape {
  const schema = type.config_schema as Json;
  const properties = (schema.properties ?? {}) as Record<string, Json>;
  const filterProps = ((((schema.$defs ?? {}) as Json).Filters as Json | undefined)?.properties ?? {}) as Record<string, Json>;
  const shape: SettingsShape = { filters: [] };
  const kpis = enumOf(properties.kpi);
  if (kpis) shape.kpis = kpis;
  for (const key of ["n", "limit"]) {
    const p = properties[key];
    if (p && p.type === "integer") shape.count = { key, min: Number(p.minimum ?? 1), max: Number(p.maximum ?? 200) };
  }
  if (properties.filters) {
    shape.filters = type.dimensions.map((dimension) => ({ dimension, values: enumOf(filterProps[dimension]) }));
  }
  return shape;
}
