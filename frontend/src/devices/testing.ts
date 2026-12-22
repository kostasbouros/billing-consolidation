// Fixtures for the device screen tests.

/** A device row as the API sends it, with the fields a test cares about. */
export const device = (key: string, more: object = {}) => ({
  device_key: key, outcome: "unexplained", on_invoice: true, on_ax: false, customer_key: "C1", customer_from_ax: false,
  td_services: [], ax_entities: [], ax_products: [], probable_swap: false, ...more,
});
