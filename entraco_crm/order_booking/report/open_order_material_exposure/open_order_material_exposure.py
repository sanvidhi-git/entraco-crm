"""Open orders at today's index rates (BRD 5.6 'margin at current metal rate for open orders').

For the undelivered part of each open order line: the cost change of each material in it (content x (current rate
- basis rate)), and the PV recoverable from the customer under the order's frozen PV formula (straight index or
IEEMA, as if dispatched today). Net margin impact = PV recoverable - cost change. On a firm-price order nothing is
recoverable, so the whole cost change hits the margin."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from entraco_crm.entraco_crm.index_pricing import _rate, compute_pv, order_pv_context


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = ["so.docstatus = 1", "so.status not in ('Completed', 'Closed', 'Stopped')", "soi.qty > soi.delivered_qty",
		"(soi.metal_linked = 1 or so.price_basis = 'Price Variation Clause')"]
	values = {}
	for key, col in (("company", "so.company"), ("customer", "so.customer"), ("price_basis", "so.price_basis")):
		if f.get(key):
			cond.append(f"{col} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select so.name as sales_order, so.customer_name, so.price_basis, so.pv_formula, so.delivery_date,
			soi.name as so_detail, soi.item_code, soi.qty, soi.delivered_qty, soi.base_net_rate
		from `tabSales Order Item` soi join `tabSales Order` so on so.name = soi.parent
		where {" and ".join(cond)} order by so.delivery_date, so.name, soi.idx""", values, as_dict=True)
	on_date = f.as_on_date or nowdate()
	orders = {}
	data = []
	for r in rows:
		ctx = orders.get(r.sales_order) or orders.setdefault(r.sales_order, order_pv_context(r.sales_order))
		ctx.pv_reference_lag_days = 0  # exposure is at the as-on date
		pending = flt(r.qty) - flt(r.delivered_qty)
		by_index = {}
		for c in ctx.lines.get(r.so_detail, []):
			current = _rate(ctx, c.material, on_date)
			basis = flt(ctx.basis.get(c.material))
			mqty = pending * flt(c.qty_per_unit)
			by_index[c.material] = frappe._dict(index=c.material, uom=c.uom, qty=mqty, basis=basis, current=current,
				cost_change=(current - basis) * mqty if current else 0, pv=0)
		for p in compute_pv(ctx, r.so_detail, pending, pending * flt(r.base_net_rate), on_date):
			row = by_index.setdefault(p.index, frappe._dict(index=p.index, uom=None, qty=0, basis=p.basis, current=p.current,
				cost_change=0, pv=0))
			row.pv += p.pv
		for x in by_index.values():
			if f.price_index and x.index != f.price_index:
				continue
			data.append({
				"sales_order": r.sales_order, "customer_name": r.customer_name, "price_basis": r.price_basis,
				"pv_formula": r.pv_formula, "delivery_date": r.delivery_date, "item_code": r.item_code, "pending_qty": pending,
				"index": x.index, "pending_index_qty": x.qty or None, "uom": x.uom, "basis": x.basis, "current": x.current,
				"cost_change": x.cost_change, "pv_recoverable": x.pv, "net_margin_impact": x.pv - x.cost_change,
			})
	return columns(), data


def columns():
	return [
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 150},
		{"label": _("Price Basis"), "fieldname": "price_basis", "fieldtype": "Data", "width": 110},
		{"label": _("PV Formula"), "fieldname": "pv_formula", "fieldtype": "Link", "options": "PV Formula", "width": 140},
		{"label": _("Delivery Date"), "fieldname": "delivery_date", "fieldtype": "Date", "width": 100},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 120},
		{"label": _("Pending Qty"), "fieldname": "pending_qty", "fieldtype": "Float", "width": 90},
		{"label": _("Index"), "fieldname": "index", "fieldtype": "Link", "options": "Price Index", "width": 150},
		{"label": _("Pending Index Qty"), "fieldname": "pending_index_qty", "fieldtype": "Float", "width": 110},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": _("Basis / Base Value"), "fieldname": "basis", "fieldtype": "Float", "width": 110},
		{"label": _("Current Value"), "fieldname": "current", "fieldtype": "Float", "width": 100},
		{"label": _("Cost Change"), "fieldname": "cost_change", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("PV Recoverable"), "fieldname": "pv_recoverable", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Net Margin Impact"), "fieldname": "net_margin_impact", "fieldtype": "Currency", "options": "INR", "width": 130},
	]
