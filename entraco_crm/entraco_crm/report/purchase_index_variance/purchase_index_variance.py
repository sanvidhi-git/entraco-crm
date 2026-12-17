# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Purchase Index Variance (BRD PUR-03): purchase rates of index-mapped raw materials against the index on the
document date, by line, material or supplier. Positive variance = bought above the index."""

import frappe
from frappe import _
from frappe.utils import flt

DOCS = {"Purchase Invoice": "posting_date", "Purchase Receipt": "posting_date", "Purchase Order": "transaction_date"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	doctype = f.document_type or "Purchase Invoice"
	if doctype not in DOCS:
		frappe.throw(_("Choose Purchase Order, Purchase Receipt or Purchase Invoice"))
	date_field = DOCS[doctype]
	conditions = {"docstatus": 1, date_field: ("between", (f.from_date, f.to_date))}
	if f.company:
		conditions["company"] = f.company
	if f.supplier:
		conditions["supplier"] = f.supplier
	parents = {p.name: p for p in frappe.get_all(doctype, filters=conditions, fields=["name", date_field + " as date", "supplier",
		"supplier_name"])}
	if not parents:
		return columns(f.group_by), []
	child_filters = {"parent": ("in", list(parents)), "parenttype": doctype, "price_index": ("is", "set")}
	if f.price_index:
		child_filters["price_index"] = f.price_index
	lines = frappe.get_all(doctype + " Item", filters=child_filters, fields=["parent", "item_code", "item_name", "price_index",
		"stock_qty", "stock_uom", "base_net_amount", "purchase_rate_stock_uom", "index_rate", "index_rate_date",
		"index_variance_pct", "index_variance_amount"], order_by="parent, idx")
	rows = []
	for li in lines:
		p = parents[li.parent]
		rows.append(frappe._dict(date=p.date, document=li.parent, supplier=p.supplier, supplier_name=p.supplier_name,
			item_code=li.item_code, price_index=li.price_index, qty=flt(li.stock_qty), uom=li.stock_uom,
			purchase_rate=flt(li.purchase_rate_stock_uom), index_rate=flt(li.index_rate), index_rate_date=li.index_rate_date,
			amount=flt(li.base_net_amount), index_value=flt(li.index_rate) * flt(li.stock_qty),
			variance_pct=flt(li.index_variance_pct), variance=flt(li.index_variance_amount)))
	if f.group_by in ("Material", "Supplier"):
		rows = group(rows, "price_index" if f.group_by == "Material" else "supplier")
	if rows:
		rows.append(total_row(rows, f.group_by))
	return columns(f.group_by, doctype), rows


def group(rows, key):
	out = {}
	for r in rows:
		g = out.setdefault(r[key], frappe._dict({key: r[key], "supplier_name": r.supplier_name if key == "supplier" else None,
			"qty": 0, "amount": 0, "index_value": 0, "variance": 0, "lines": 0, "uom": r.uom}))
		for k in ("qty", "amount", "index_value", "variance"):
			g[k] += r[k]
		g.lines += 1
		if g.uom != r.uom:
			g.uom = ""
	for g in out.values():
		g.purchase_rate = g.amount / g.qty if g.qty else 0
		g.index_rate = g.index_value / g.qty if g.qty else 0
		g.variance_pct = (g.amount - g.index_value) / g.index_value * 100 if g.index_value else 0
	return sorted(out.values(), key=lambda g: -abs(g.variance))


def columns(group_by, doctype="Purchase Invoice"):
	money = {"fieldtype": "Currency", "width": 130}
	if group_by == "Material":
		head = [{"label": _("Price Index"), "fieldname": "price_index", "fieldtype": "Link", "options": "Price Index", "width": 190}]
	elif group_by == "Supplier":
		head = [{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 150},
			{"label": _("Supplier Name"), "fieldname": "supplier_name", "fieldtype": "Data", "width": 170}]
	else:
		head = [
			{"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 95},
			{"label": _(doctype), "fieldname": "document", "fieldtype": "Link", "options": doctype, "width": 160},
			{"label": _("Supplier"), "fieldname": "supplier_name", "fieldtype": "Data", "width": 150},
			{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 130},
			{"label": _("Price Index"), "fieldname": "price_index", "fieldtype": "Link", "options": "Price Index", "width": 150},
		]
	tail = [
		{"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 90},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": _("Purchase Rate"), "fieldname": "purchase_rate", **money},
		{"label": _("Index Rate"), "fieldname": "index_rate", **money},
	]
	if not group_by or group_by == "Document Line":
		tail.append({"label": _("Index Date"), "fieldname": "index_rate_date", "fieldtype": "Date", "width": 95})
	tail += [
		{"label": _("Purchase Value"), "fieldname": "amount", **money},
		{"label": _("Value at Index"), "fieldname": "index_value", **money},
		{"label": _("Variance %"), "fieldname": "variance_pct", "fieldtype": "Percent", "width": 95},
		{"label": _("Variance"), "fieldname": "variance", **money},
	]
	return head + tail


def total_row(rows, group_by):
	"""Sums of value and variance; the quantity only where all rows share one unit (rates of different materials are not added)."""
	label = {"Material": "price_index", "Supplier": "supplier"}.get(group_by, "document")
	t = frappe._dict({label: _("Total"), "bold": 1, "amount": sum(r.amount for r in rows),
		"index_value": sum(r.index_value for r in rows), "variance": sum(r.variance for r in rows)})
	if len({r.uom for r in rows}) == 1 and rows[0].uom:
		t.qty, t.uom = sum(r.qty for r in rows), rows[0].uom
	t.variance_pct = (t.amount - t.index_value) / t.index_value * 100 if t.index_value else 0
	return t
