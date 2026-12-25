import { act, renderHook } from "@testing-library/react";
import { expect, test } from "vitest";
import { buildRoute, parseRoute, useRoute } from "./route";

test("a full address survives a round trip", () => {
  const hash = "/devices?period=2026-11&run=12&customer=542655552&outcome=unexplained";
  expect(buildRoute(parseRoute(hash))).toBe(hash);
});

test("the parts of an address are read", () => {
  expect(parseRoute("/devices?period=2026-11&run=12&customer=542655552&outcome=unexplained")).toEqual({
    screen: "devices", rest: "", period: "2026-11", run: 12,
    filters: { customer: "542655552", outcome: "unexplained" },
  });
});

test("an empty address is the dashboards", () => {
  expect(parseRoute("")).toEqual({ screen: "dashboards", rest: "", filters: {} });
  expect(parseRoute("/")).toEqual({ screen: "dashboards", rest: "", filters: {} });
});

test("an unknown screen is reported as unknown", () => {
  expect(parseRoute("/nowhere").screen).toBe("unknown");
  expect(buildRoute({ screen: "unknown", period: "2026-11" })).toBe("/dashboards?period=2026-11");
});

test("the administration keeps the rest of its path", () => {
  expect(parseRoute("/admin/users")).toEqual({ screen: "admin", rest: "/users", filters: {} });
});

test("a month that does not exist is dropped", () => {
  expect(parseRoute("/devices?period=2026-13").period).toBeUndefined();
  expect(parseRoute("/devices?period=2026-1").period).toBeUndefined();
  expect(parseRoute("/devices?period=2026-00").period).toBeUndefined();
});

test("a run that is not a positive whole number is dropped", () => {
  for (const run of ["-1", "abc", "0", "1.5", ""]) {
    expect(parseRoute(`/devices?run=${run}`).run, run).toBeUndefined();
  }
});

test("a filter that is not a catalogue dimension is dropped", () => {
  expect(parseRoute("/devices?plate=X&region=Greece").filters).toEqual({ region: "Greece" });
});

test("built addresses use a fixed order and leave out empty values", () => {
  expect(buildRoute({ screen: "customers", filters: { outcome: "matched_id", customer: "", region: "Greece" } }))
    .toBe("/customers?region=Greece&outcome=matched_id");
  expect(buildRoute({ screen: "trends" })).toBe("/trends");
  expect(buildRoute({ screen: "admin", rest: "/audit" })).toBe("/admin/audit");
});

test("values with spaces or ampersands are encoded and read back", () => {
  const hash = buildRoute({ screen: "devices", filters: { company: "A & B Ltd" } });
  expect(parseRoute(hash).filters).toEqual({ company: "A & B Ltd" });
});

test("moving to another screen keeps the period and filters but not the sub-page", () => {
  window.location.hash = "/admin/users?period=2026-11&region=Greece";
  const { result } = renderHook(() => useRoute());
  act(() => result.current[1]({ screen: "devices" }));
  expect(window.location.hash).toBe("#/devices?period=2026-11&region=Greece");
  act(() => result.current[1]({ filters: { outcome: "unexplained" } }));
  expect(window.location.hash).toBe("#/devices?period=2026-11&outcome=unexplained");
  window.location.hash = "";
});

test("a KPI card's list is kept in the address until another screen opens; an unknown one is dropped", () => {
  const hash = "/devices?period=2026-11&run=12&list=new_unexplained&region=greece";
  expect(buildRoute(parseRoute(hash))).toBe(hash);
  expect(parseRoute("/devices?list=everything").list).toBeUndefined();
  window.history.replaceState(null, "", `/#${hash}`);
  const { result } = renderHook(() => useRoute());
  act(() => result.current[1]({ period: "2026-10" }));
  expect(parseRoute(window.location.hash).list).toBe("new_unexplained");
  act(() => result.current[1]({ screen: "customers" }));
  expect(parseRoute(window.location.hash).list).toBeUndefined();
});

test("blank filters repeat in the address; one with a value, or of no such dimension, is dropped", () => {
  const hash = "/devices?list=invoiced&region=greece&unexplained_group=company_in_ax&blank=product&blank=service";
  const route = parseRoute(hash);
  expect(route.list).toBe("invoiced");
  expect(route.filters).toEqual({ region: "greece", unexplained_group: "company_in_ax", blank: "product,service" });
  expect(buildRoute(route)).toBe(hash);
  expect(parseRoute("/devices?product=SAM&blank=product&blank=outcome&blank=region").filters)
    .toEqual({ product: "SAM", blank: "region" });
});

test("columns of the files are filters too, with a value or blank; any other key is dropped", () => {
  const hash = "/devices?period=2026-11&run=12&region=greece&ax.service_start.year=2024&unit.make=B%26W&blank=product&blank=ax.network_provider";
  const route = parseRoute(hash);
  expect(route.filters).toEqual({ region: "greece", "ax.service_start.year": "2024", "unit.make": "B&W", blank: "product,ax.network_provider" });
  expect(buildRoute(route)).toBe(hash);
  expect(parseRoute("/devices?ax.service_start.day=1&sim.x=2&ax.=3&unit.make=A&blank=unit.make&blank=nothing.here").filters).toEqual({ "unit.make": "A" });
});

test("a typed device is kept in the address", () => {
  const hash = "/devices?period=2026-11&run=12&device=%7E0017";
  expect(parseRoute(hash).filters).toEqual({ device: "~0017" });
  expect(buildRoute(parseRoute(hash))).toBe(hash);
});
