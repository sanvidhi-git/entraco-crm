"""Price variation on dispatch (BRD SAL-12), by the PV formula frozen on each order (from the customer's mapping):

* Straight Index: each covered material's content in the dispatched qty x (index rate on the reference date - basis);
* IEEMA: dispatched value x weight % x (index value on the reference date / base value - 1), for each index of the
  formula; the fixed portion does not vary.

The reference date is the dispatch date less the formula's lag (or the date given in the filter). Threshold and
ceiling apply per dispatch line. Positive = recoverable from the customer (PV invoice); negative = due to the customer."""

import frappe
from frappe import _
from frappe.utils import flt

from entraco_crm.entraco_crm.index_pricing import PV_CLAUSE, compute_pv, order_pv_context
from entraco_crm.utils.currency import in_quoted, money_options, total_rows


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = ["dn.docstatus = 1", "dn.posting_date between %(from_date)s and %(to_date)s", "so.price_basis = %(pv)s"]
	values = {"from_date": f.from_date, "to_date": f.to_date, "pv": PV_CLAUSE}
	for key, col in (("company", "so.company"), ("customer", "so.customer"), ("sales_order", "so.name"),
			("pv_formula", "so.pv_formula")):
		if f.get(key):
			cond.append(f"{col} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select so.name as sales_order, so.customer_name, so.pv_formula, so.pv_method,
			dn.name as delivery_note, dn.posting_date, dni.item_code, dni.qty, dni.base_net_amount, dni.net_amount, dni.so_detail, dn.currency,
			dn.conversion_rate
		from `tabDelivery Note Item` dni
		join `tabDelivery Note` dn on dn.name = dni.parent
		join `tabSales Order Item` soi on soi.name = dni.so_detail
		join `tabSales Order` so on so.name = soi.parent
		where {" and ".join(cond)} order by dn.posting_date, dn.name, dni.idx""", values, as_dict=True)
	orders = {}
	data = []
	for r in rows:
		ctx = orders.get(r.sales_order) or orders.setdefault(r.sales_order, order_pv_context(r.sales_order))
		if f.reference_date:
			ctx.pv_reference_lag_days = 0
		for p in compute_pv(ctx, r.so_detail, r.qty, r.base_net_amount, f.reference_date or r.posting_date):
			if f.price_index and p.index != f.price_index:
				continue
			data.append({
				"sales_order": r.sales_order, "customer_name": r.customer_name, "pv_formula": r.pv_formula, "method": p.method,
				"delivery_note": r.delivery_note, "posting_date": r.posting_date, "item_code": r.item_code, "qty": r.qty,
				"currency": r.currency if in_quoted(f) else "INR",
				"dispatched_value": r.net_amount if in_quoted(f) else r.base_net_amount, "index": p.index, "index_qty": p.index_qty or None, "uom": p.get("uom"),
				"weight_pct": p.weight_pct or None, "basis": p.basis, "reference_date": p.reference_date, "current": p.current,
				"pv_amount": p.pv / (flt(r.conversion_rate) or 1) if in_quoted(f) else p.pv, "pv_amount_inr": p.pv, "note": p.get("note") or ("" if p.current else _("no index value on reference date")),
			})
	return columns(f), data + total_rows(data, ("pv_amount", "pv_amount_inr"), "customer_name", f), None, chart(data)


def chart(data):
	by_index = {}
	for d in data:
		by_index[d["index"]] = by_index.get(d["index"], 0) + flt(d["pv_amount_inr"])
	if not by_index:
		return None
	return {"data": {"labels": list(by_index), "datasets": [{"name": _("PV Amount"), "values": list(by_index.values())}]},
		"type": "bar", "fieldtype": "Currency"}


def columns(f=None):
	return [
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 150},
		{"label": _("PV Formula"), "fieldname": "pv_formula", "fieldtype": "Link", "options": "PV Formula", "width": 150},
		{"label": _("Method"), "fieldname": "method", "fieldtype": "Data", "width": 100},
		{"label": _("Delivery Note"), "fieldname": "delivery_note", "fieldtype": "Link", "options": "Delivery Note", "width": 140},
		{"label": _("Dispatch Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 120},
		{"label": _("Qty Dispatched"), "fieldname": "qty", "fieldtype": "Float", "width": 90},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Dispatched Value"), "fieldname": "dispatched_value", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Index"), "fieldname": "index", "fieldtype": "Link", "options": "Price Index", "width": 150},
		{"label": _("Index Qty"), "fieldname": "index_qty", "fieldtype": "Float", "width": 90},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": _("Weight %"), "fieldname": "weight_pct", "fieldtype": "Percent", "width": 80},
		{"label": _("Basis / Base Value"), "fieldname": "basis", "fieldtype": "Float", "width": 110},
		{"label": _("Reference Date"), "fieldname": "reference_date", "fieldtype": "Date", "width": 100},
		{"label": _("Value on Reference Date"), "fieldname": "current", "fieldtype": "Float", "width": 120},
		{"label": _("PV Amount"), "fieldname": "pv_amount", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("PV Amount (INR)"), "fieldname": "pv_amount_inr", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Note"), "fieldname": "note", "fieldtype": "Data", "width": 140},
	]
