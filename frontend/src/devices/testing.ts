// Fixtures for the device screen tests.
import type { Device } from "./pages";

/** A device row as the API sends it: every field, empty unless the test sets it. */
export const device = (key: string, more: Partial<Device> = {}): Device => ({
  device_key: key, outcome: "unexplained", on_invoice: true, on_ax: false, customer_key: "C1", customer_from_ax: false, customer_name: "C1",
  td_services: [], ax_entities: [], ax_products: [], probable_swap: false,
  td_region: null, td_company: null, td_unit_name: null, td_invoice_no: null,
  ax_billing_customer_code: null, ax_billing_customer_name: null, ax_vehicle: null,
  review_reason: null, unexplained_group: null, unit_status: null, last_data_days: null,
  product_info: null, unit_model: null, sim: null, created_date: null, category: null, distributor_id: null, mark: null,
  ...more,
});
