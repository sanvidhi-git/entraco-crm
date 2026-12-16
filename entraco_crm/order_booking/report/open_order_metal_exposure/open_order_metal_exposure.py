"""Open orders at today's metal rate (BRD 5.6 'margin at current metal rate for open orders'): undelivered metal
kg on each open order valued at its basis rate and at the current rate. On a firm-price order the difference is
margin lost or gained; on a price-variation order it is recoverable through PV billing."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from entraco_crm.entraco_crm.metal_pricing import get_metal_rate

BASIS = {"Copper": "copper_rate", "Aluminium": "aluminium_rate"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = ["so.docstatus = 1", "so.status not in ('Completed', 'Closed', 'Stopped')", "soi.metal_linked = 1",
		"soi.qty > soi.delivered_qty"]
	values = {}
	for key, col in (("company", "so.company"), ("customer", "so.customer"), ("price_basis", "so.price_basis")):
		if f.get(key):
			cond.append(f"{col} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select so.name as sales_order, so.customer_name, so.price_basis, so.copper_rate, so.aluminium_rate,
			so.metal_rate_date, so.delivery_date, soi.item_code, soi.metal, soi.metal_kg_per_unit, soi.qty, soi.delivered_qty
		from `tabSales Order Item` soi join `tabSales Order` so on so.name = soi.parent
		where {" and ".join(cond)} order by so.delivery_date, so.name, soi.idx""", values, as_dict=True)
	on_date = f.as_on_date or nowdate()
	current = {m: get_metal_rate(m, on_date) for m in BASIS}
	data = []
	for r in rows:
		pending_kg = (flt(r.qty) - flt(r.delivered_qty)) * flt(r.metal_kg_per_unit)
		basis = flt(r.get(BASIS.get(r.metal, "copper_rate")))
		rate = flt(current[r.metal].rate) if current.get(r.metal) else 0
		impact = (rate - basis) * pending_kg if rate else 0
		data.append({
			"sales_order": r.sales_order, "customer_name": r.customer_name, "price_basis": r.price_basis,
			"delivery_date": r.delivery_date, "item_code": r.item_code, "metal": r.metal, "pending_qty": flt(r.qty) - flt(r.delivered_qty),
			"pending_kg": pending_kg, "basis_date": r.metal_rate_date, "basis_rate": basis, "current_rate": rate,
			"value_at_basis": basis * pending_kg, "value_at_current": rate * pending_kg,
			"margin_impact": -impact if r.price_basis != "Price Variation (metal) Clause" else 0,
			"pv_recoverable": impact if r.price_basis == "Price Variation (metal) Clause" else 0,
		})
	return columns(), data


def columns():
	return [
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Price Basis"), "fieldname": "price_basis", "fieldtype": "Data", "width": 110},
		{"label": _("Delivery Date"), "fieldname": "delivery_date", "fieldtype": "Date", "width": 100},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 120},
		{"label": _("Metal"), "fieldname": "metal", "fieldtype": "Data", "width": 80},
		{"label": _("Pending Qty"), "fieldname": "pending_qty", "fieldtype": "Float", "width": 90},
		{"label": _("Pending Metal kg"), "fieldname": "pending_kg", "fieldtype": "Float", "width": 110},
		{"label": _("Basis Date"), "fieldname": "basis_date", "fieldtype": "Date", "width": 100},
		{"label": _("Basis Rate / kg"), "fieldname": "basis_rate", "fieldtype": "Currency", "options": "INR", "width": 110},
		{"label": _("Current Rate / kg"), "fieldname": "current_rate", "fieldtype": "Currency", "options": "INR", "width": 110},
		{"label": _("Metal Value at Basis"), "fieldname": "value_at_basis", "fieldtype": "Currency", "options": "INR", "width": 130},
		{"label": _("Metal Value at Current"), "fieldname": "value_at_current", "fieldtype": "Currency", "options": "INR", "width": 130},
		{"label": _("Margin Impact (firm price)"), "fieldname": "margin_impact", "fieldtype": "Currency", "options": "INR", "width": 140},
		{"label": _("PV Recoverable"), "fieldname": "pv_recoverable", "fieldtype": "Currency", "options": "INR", "width": 120},
	]
