"""F-SALES-04 PO Register: customer purchase orders booked as sales orders."""

import frappe
from frappe import _
from frappe.utils import flt

from entraco_crm.utils.currency import in_quoted, money_options, total_rows


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, values = ["so.docstatus = 1", "so.transaction_date between %(from_date)s and %(to_date)s"], \
		{"from_date": f.from_date, "to_date": f.to_date}
	if f.company:
		cond.append("so.company = %(company)s")
		values["company"] = f.company
	if f.customer:
		cond.append("so.customer = %(customer)s")
		values["customer"] = f.customer
	if f.only_enquiry_orders:
		cond.append("ifnull(so.busduct_enquiry, '') != ''")
	orders = frappe.db.sql(f"""select so.name, so.customer, so.customer_name, so.po_no, so.po_date, so.transaction_date,
			so.base_net_total, so.net_total, so.currency, so.conversion_rate, so.delivery_date, so.busduct_enquiry, so.busduct_project, so.job_no, so.contact_display,
			so.contact_mobile, so.contact_phone, so.order_acknowledgement
		from `tabSales Order` so where {" and ".join(cond)} order by so.transaction_date, so.name""", values, as_dict=True)
	if not orders:
		return columns(f), []
	names = [o.name for o in orders]
	items = {}
	for it in frappe.get_all("Sales Order Item", filters={"parent": ("in", names)},
			fields=["parent", "item_name", "busduct_rating", "qty", "uom"] if frappe.get_meta("Sales Order Item").has_field("busduct_rating")
			else ["parent", "item_name", "qty", "uom"], order_by="idx"):
		items.setdefault(it.parent, []).append(it)
	enq = {e.name: e for e in frappe.get_all("Busduct Enquiry", filters={"name": ("in", [o.busduct_enquiry for o in orders if o.busduct_enquiry])},
		fields=["name", "project_name", "contact_person", "mobile_no"])} if any(o.busduct_enquiry for o in orders) else {}
	data = []
	for i, o in enumerate(orders, 1):
		lines = items.get(o.name, [])
		e = enq.get(o.busduct_enquiry) or frappe._dict()
		data.append({
			"sr": i, "customer_name": o.customer_name, "project": e.project_name or o.busduct_project or "",
			"description": "; ".join(l.item_name for l in lines)[:300],
			"quantity": ", ".join(f"{flt(l.qty):g} {l.uom}" for l in lines)[:200],
			"contact_person": e.contact_person or o.contact_display, "contact_no": e.mobile_no or o.contact_mobile or o.contact_phone,
			"po_no": o.po_no, "po_date": o.po_date, "order_value": o.net_total if in_quoted(f) else o.base_net_total,
			"currency": o.currency if in_quoted(f) else "INR", "order_currency": o.currency, "exchange_rate": o.conversion_rate,
			"order_value_inr": o.base_net_total, "delivery_date": o.delivery_date,
			"sales_order": o.name, "job_no": o.job_no, "busduct_enquiry": o.busduct_enquiry,
		})
	return columns(f), data + total_rows(data, ("order_value", "order_value_inr"), "customer_name", f)


def columns(f=None):
	return [
		{"label": _("Sr. No."), "fieldname": "sr", "fieldtype": "Int", "width": 60},
		{"label": _("Name of Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 180},
		{"label": _("Project"), "fieldname": "project", "fieldtype": "Data", "width": 170},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 220},
		{"label": _("Quantity"), "fieldname": "quantity", "fieldtype": "Data", "width": 120},
		{"label": _("Contact Person"), "fieldname": "contact_person", "fieldtype": "Data", "width": 130},
		{"label": _("Contact No."), "fieldname": "contact_no", "fieldtype": "Data", "width": 110},
		{"label": _("PO Number"), "fieldname": "po_no", "fieldtype": "Data", "width": 120},
		{"label": _("PO Date"), "fieldname": "po_date", "fieldtype": "Date", "width": 100},
		{"label": _("Currency"), "fieldname": "order_currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Order Value"), "fieldname": "order_value", "fieldtype": "Currency", "options": money_options(f), "width": 130},
		{"label": _("Exchange Rate"), "fieldname": "exchange_rate", "fieldtype": "Float", "precision": 4, "width": 90},
		{"label": _("Order Value (INR)"), "fieldname": "order_value_inr", "fieldtype": "Currency", "options": "INR", "width": 130},
		{"label": _("Delivery Schedule as per PO"), "fieldname": "delivery_date", "fieldtype": "Date", "width": 120},
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": _("Job No."), "fieldname": "job_no", "fieldtype": "Data", "width": 100},
		{"label": _("Enquiry"), "fieldname": "busduct_enquiry", "fieldtype": "Link", "options": "Busduct Enquiry", "width": 125},
	]
