"""Price variation on dispatch (BRD SAL-12): for orders on a price-variation clause, each delivery's content of
every indexed material (copper, aluminium, plating metals, steel, insulation, ...) is valued at
(index rate on the reference date - basis rate on the order). Positive = recoverable from the customer
(PV invoice); negative = due to the customer (credit note)."""

import frappe
from frappe import _
from frappe.utils import flt

from entraco_crm.entraco_crm.index_pricing import PV_CLAUSE, get_index_rate, order_basis


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond = ["dn.docstatus = 1", "dn.posting_date between %(from_date)s and %(to_date)s", "soi.metal_linked = 1"]
	values = {"from_date": f.from_date, "to_date": f.to_date}
	if not f.include_firm_orders:
		cond.append("so.price_basis = %(pv)s")
		values["pv"] = PV_CLAUSE
	for key, col in (("company", "so.company"), ("customer", "so.customer"), ("sales_order", "so.name")):
		if f.get(key):
			cond.append(f"{col} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select so.name as sales_order, so.customer_name, so.price_basis, so.metal_rate_date,
			dn.name as delivery_note, dn.posting_date, dni.item_code, dni.qty, dni.so_detail
		from `tabDelivery Note Item` dni
		join `tabDelivery Note` dn on dn.name = dni.parent
		join `tabSales Order Item` soi on soi.name = dni.so_detail
		join `tabSales Order` so on so.name = soi.parent
		where {" and ".join(cond)} order by dn.posting_date, dn.name, dni.idx""", values, as_dict=True)
	orders, rates, uoms = {}, {}, {}
	data = []
	for r in rows:
		if r.sales_order not in orders:
			orders[r.sales_order] = order_basis(r.sales_order)
		basis, lines = orders[r.sales_order]
		ref_date = f.reference_date or r.posting_date
		for c in lines.get(r.so_detail, []):
			if f.material and c.material != f.material:
				continue
			if not c.pv_applicable and not f.include_firm_orders:
				continue
			key = (c.material, str(ref_date))
			if key not in rates:
				rates[key] = get_index_rate(c.material, ref_date)
			if c.material not in uoms:
				uoms[c.material] = frappe.db.get_value("Price Index Material", c.material, "uom")
			current = flt(rates[key].rate) if rates[key] else 0
			base = flt(basis.get(c.material))
			mqty = flt(r.qty) * flt(c.qty_per_unit)
			data.append({
				"sales_order": r.sales_order, "customer_name": r.customer_name, "price_basis": r.price_basis,
				"delivery_note": r.delivery_note, "posting_date": r.posting_date, "item_code": r.item_code, "material": c.material,
				"qty": r.qty, "material_qty": mqty, "uom": uoms[c.material], "basis_date": r.metal_rate_date, "basis_rate": base,
				"reference_date": ref_date, "current_rate": current, "pv_per_unit": (current - base) if current else 0,
				"pv_amount": (current - base) * mqty if current else 0,
				"note": "" if current else _("no index rate on reference date"),
			})
	return columns(), data, None, chart(data)


def chart(data):
	by_material = {}
	for d in data:
		by_material[d["material"]] = by_material.get(d["material"], 0) + flt(d["pv_amount"])
	if not by_material:
		return None
	return {"data": {"labels": list(by_material), "datasets": [{"name": _("PV Amount"), "values": list(by_material.values())}]},
		"type": "bar", "fieldtype": "Currency"}


def columns():
	return [
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 140},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Price Basis"), "fieldname": "price_basis", "fieldtype": "Data", "width": 110},
		{"label": _("Delivery Note"), "fieldname": "delivery_note", "fieldtype": "Link", "options": "Delivery Note", "width": 140},
		{"label": _("Dispatch Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 120},
		{"label": _("Material"), "fieldname": "material", "fieldtype": "Link", "options": "Price Index Material", "width": 140},
		{"label": _("Qty Dispatched"), "fieldname": "qty", "fieldtype": "Float", "width": 90},
		{"label": _("Material Qty"), "fieldname": "material_qty", "fieldtype": "Float", "width": 100},
		{"label": _("UOM"), "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": _("Basis Date"), "fieldname": "basis_date", "fieldtype": "Date", "width": 100},
		{"label": _("Basis Rate"), "fieldname": "basis_rate", "fieldtype": "Currency", "options": "INR", "width": 100},
		{"label": _("Reference Date"), "fieldname": "reference_date", "fieldtype": "Date", "width": 100},
		{"label": _("Rate on Reference Date"), "fieldname": "current_rate", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("PV / UOM"), "fieldname": "pv_per_unit", "fieldtype": "Currency", "options": "INR", "width": 90},
		{"label": _("PV Amount"), "fieldname": "pv_amount", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Note"), "fieldname": "note", "fieldtype": "Data", "width": 160},
	]
