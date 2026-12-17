"""Busduct type moves from fixed checkboxes on the enquiry to a Busduct Type link on each line.

Seeds Busduct Type from the values already used, fills the enquiry's Busduct Types summary, and copies the
type onto existing quotation, order acknowledgement and sales order lines."""

import frappe


def execute():
	from entraco_crm.setup.install import create_custom_fields, CUSTOM_FIELDS, seed_busduct_types

	seed_busduct_types()
	create_custom_fields({k: CUSTOM_FIELDS[k] for k in ("Quotation Item", "Sales Order Item")}, ignore_validate=True, update=True)

	for name in frappe.get_all("Busduct Enquiry", pluck="name"):
		types = []
		for t in frappe.get_all("Busduct Enquiry Item", filters={"parent": name, "parenttype": "Busduct Enquiry"},
				order_by="idx", pluck="product_type"):
			if t and t not in types:
				types.append(t)
		frappe.db.set_value("Busduct Enquiry", name, "busduct_types", ", ".join(types), update_modified=False)

	# quotation lines were made one per enquiry line, in order
	for q in frappe.get_all("Quotation", filters={"busduct_enquiry": ("is", "set")}, fields=["name", "busduct_enquiry"]):
		enquiry_types = frappe.get_all("Busduct Enquiry Item", filters={"parent": q.busduct_enquiry, "parenttype": "Busduct Enquiry"},
			order_by="idx", pluck="product_type")
		lines = frappe.get_all("Quotation Item", filters={"parent": q.name, "parenttype": "Quotation"},
			fields=["name", "busduct_type"], order_by="idx")
		if len(lines) != len(enquiry_types):
			continue
		for line, t in zip(lines, enquiry_types):
			if not line.busduct_type and t:
				frappe.db.set_value("Quotation Item", line.name, "busduct_type", t, update_modified=False)

	frappe.db.sql("""update `tabSales Order Item` soi join `tabQuotation Item` qi on qi.name = soi.quotation_item
		set soi.busduct_type = qi.busduct_type where ifnull(soi.busduct_type, '') = '' and ifnull(qi.busduct_type, '') != ''""")

	for oa in frappe.get_all("Order Acknowledgement", fields=["name", "quotation"]):
		q_types = frappe.get_all("Quotation Item", filters={"parent": oa.quotation, "parenttype": "Quotation"}, order_by="idx",
			pluck="busduct_type")
		lines = frappe.get_all("Order Acknowledgement Item", filters={"parent": oa.name}, fields=["name", "busduct_type"], order_by="idx")
		if len(lines) == len(q_types):
			for line, t in zip(lines, q_types):
				if not line.busduct_type and t:
					frappe.db.set_value("Order Acknowledgement Item", line.name, "busduct_type", t, update_modified=False)
