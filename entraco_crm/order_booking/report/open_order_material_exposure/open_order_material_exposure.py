"""Open orders at today's index rates (BRD 5.6 'margin at current metal rate for open orders'): the undelivered
content of every indexed material on each open order, valued at its basis rate and at the current rate. On a
firm-price order the difference is margin lost or gained; on a price-variation order it is recoverable through
PV billing (for materials the clause covers)."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from entraco_crm.entraco_crm.index_pricing import PV_CLAUSE, get_index_rate, order_basis


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = ["so.docstatus = 1", "so.status not in ('Completed', 'Closed', 'Stopped')", "soi.metal_linked = 1",
		"soi.qty > soi.delivered_qty"]
	values = {}
	for key, col in (("company", "so.company"), ("customer", "so.customer"), ("price_basis", "so.price_basis")):
		if f.get(key):
			cond.append(f"{col} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select so.name as sales_order, so.customer_name, so.price_basis, so.metal_rate_date,
			so.delivery_date, soi.name as so_detail, soi.item_code, soi.qty, soi.delivered_qty
		from `tabSales Order Item` soi join `tabSales Order` so on so.name = soi.parent
		where {" and ".join(cond)} order by so.delivery_date, so.name, soi.idx""", values, as_dict=True)
	on_date = f.as_on_date or nowdate()
	orders, current, uoms = {}, {}, {}
	data = []
	for r in rows:
		if r.sales_order not in orders:
			orders[r.sales_order] = order_basis(r.sales_order)
		basis, lines = orders[r.sales_order]
		pending = flt(r.qty) - flt(r.delivered_qty)
		for c in lines.get(r.so_detail, []):
			if f.material and c.material != f.material:
				continue
			if c.material not in current:
				current[c.material] = get_index_rate(c.material, on_date)
				uoms[c.material] = frappe.db.get_value("Price Index Material", c.material, "uom")
			rate = flt(current[c.material].rate) if current[c.material] else 0
			base = flt(basis.get(c.material))
			mqty = pending * flt(c.qty_per_unit)
			impact = (rate - base) * mqty if rate else 0
			recoverable = r.price_basis == PV_CLAUSE and c.pv_applicable
			data.append({
				"sales_order": r.sales_order, "customer_name": r.customer_name, "price_basis": r.price_basis,
				"delivery_date": r.delivery_date, "item_code": r.item_code, "material": c.material, "pending_qty": pending,
				"pending_material_qty": mqty, "uom": uoms[c.material], "basis_date": r.metal_rate_date, "basis_rate": base,
				"current_rate": rate, "value_at_basis": base * mqty, "value_at_current": rate * mqty,
				"margin_impact": 0 if recoverable else -impact, "pv_recoverable": impact if recoverable else 0,
			})
	return columns(), data


def columns():
	return [
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Price Basis"), "fieldname": "price_basis", "fieldtype": "Data", "width": 110},
		{"label": _("Delivery Date"), "fieldname": "delivery_date", "fieldtype": "Date", "width": 100},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 120},
		{"label": _("Material"), "fieldname": "material", "fieldtype": "Link", "options": "Price Index Material", "width": 140},
		{"label": _("Pending Qty"), "fieldname": "pending_qty", "fieldtype": "Float", "width": 90},
		{"label": _("Pending Material Qty"), "fieldname": "pending_material_qty", "fieldtype": "Float", "width": 120},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": _("Basis Date"), "fieldname": "basis_date", "fieldtype": "Date", "width": 100},
		{"label": _("Basis Rate"), "fieldname": "basis_rate", "fieldtype": "Currency", "options": "INR", "width": 100},
		{"label": _("Current Rate"), "fieldname": "current_rate", "fieldtype": "Currency", "options": "INR", "width": 100},
		{"label": _("Value at Basis"), "fieldname": "value_at_basis", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Value at Current"), "fieldname": "value_at_current", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Margin Impact (firm price)"), "fieldname": "margin_impact", "fieldtype": "Currency", "options": "INR", "width": 140},
		{"label": _("PV Recoverable"), "fieldname": "pv_recoverable", "fieldtype": "Currency", "options": "INR", "width": 120},
	]
