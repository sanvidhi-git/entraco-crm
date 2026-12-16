"""Price variation on dispatch (BRD SAL-12): for orders on a metal price-variation clause, each delivery's metal
kg is valued at (metal rate on the reference date - basis rate on the order). Positive = recoverable from the
customer (PV invoice); negative = due to the customer (credit note)."""

import frappe
from frappe import _
from frappe.utils import flt

from entraco_crm.entraco_crm.metal_pricing import get_metal_rate

BASIS = {"Copper": "copper_rate", "Aluminium": "aluminium_rate"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = ["dn.docstatus = 1", "dn.posting_date between %(from_date)s and %(to_date)s", "soi.metal_linked = 1"]
	values = {"from_date": f.from_date, "to_date": f.to_date}
	if not f.include_firm_orders:
		cond.append("so.price_basis = 'Price Variation (metal) Clause'")
	for key, col in (("company", "so.company"), ("customer", "so.customer"), ("sales_order", "so.name")):
		if f.get(key):
			cond.append(f"{col} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select so.name as sales_order, so.customer_name, so.price_basis, so.copper_rate, so.aluminium_rate,
			so.metal_rate_date, dn.name as delivery_note, dn.posting_date, dni.item_code, dni.qty, soi.metal, soi.metal_kg_per_unit
		from `tabDelivery Note Item` dni
		join `tabDelivery Note` dn on dn.name = dni.parent
		join `tabSales Order Item` soi on soi.name = dni.so_detail
		join `tabSales Order` so on so.name = soi.parent
		where {" and ".join(cond)} order by dn.posting_date, dn.name, dni.idx""", values, as_dict=True)
	data = []
	for r in rows:
		ref_date = f.reference_date or r.posting_date
		current = get_metal_rate(r.metal, ref_date)
		rate = flt(current.rate) if current else 0
		basis = flt(r.get(BASIS.get(r.metal, "copper_rate")))
		kg = flt(r.qty) * flt(r.metal_kg_per_unit)
		data.append({
			"sales_order": r.sales_order, "customer_name": r.customer_name, "price_basis": r.price_basis,
			"delivery_note": r.delivery_note, "posting_date": r.posting_date, "item_code": r.item_code, "metal": r.metal,
			"qty": r.qty, "metal_kg": kg, "basis_date": r.metal_rate_date, "basis_rate": basis, "reference_date": ref_date,
			"current_rate": rate, "pv_per_kg": (rate - basis) if rate else 0, "pv_amount": (rate - basis) * kg if rate else 0,
			"note": "" if rate else _("no metal rate on reference date"),
		})
	return columns(), data


def columns():
	return [
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Price Basis"), "fieldname": "price_basis", "fieldtype": "Data", "width": 110},
		{"label": _("Delivery Note"), "fieldname": "delivery_note", "fieldtype": "Link", "options": "Delivery Note", "width": 140},
		{"label": _("Dispatch Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 120},
		{"label": _("Metal"), "fieldname": "metal", "fieldtype": "Data", "width": 80},
		{"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 70},
		{"label": _("Metal kg"), "fieldname": "metal_kg", "fieldtype": "Float", "width": 90},
		{"label": _("Basis Date"), "fieldname": "basis_date", "fieldtype": "Date", "width": 100},
		{"label": _("Basis Rate / kg"), "fieldname": "basis_rate", "fieldtype": "Currency", "options": "INR", "width": 110},
		{"label": _("Reference Date"), "fieldname": "reference_date", "fieldtype": "Date", "width": 100},
		{"label": _("Rate on Reference Date / kg"), "fieldname": "current_rate", "fieldtype": "Currency", "options": "INR", "width": 130},
		{"label": _("PV / kg"), "fieldname": "pv_per_kg", "fieldtype": "Currency", "options": "INR", "width": 90},
		{"label": _("PV Amount"), "fieldname": "pv_amount", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Note"), "fieldname": "note", "fieldtype": "Data", "width": 160},
	]
