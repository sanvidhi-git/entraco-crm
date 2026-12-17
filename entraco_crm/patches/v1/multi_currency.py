"""Multi-currency enquiries: order value in the quoted currency and the rate at order on enquiries already
ordered, then the exchange gain / loss of every foreign-currency enquiry."""

import frappe


def execute():
	from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import refresh_exchange_rates

	for e in frappe.get_all("Busduct Enquiry", filters={"sales_order": ("is", "set")}, fields=["name", "sales_order"]):
		so = frappe.db.get_value("Sales Order", e.sales_order, ["net_total", "conversion_rate", "docstatus"], as_dict=True)
		if so and so.docstatus == 1:
			frappe.db.set_value("Busduct Enquiry", e.name, {"order_value_fc": so.net_total,
				"order_exchange_rate": so.conversion_rate or 1}, update_modified=False)
	refresh_exchange_rates()
