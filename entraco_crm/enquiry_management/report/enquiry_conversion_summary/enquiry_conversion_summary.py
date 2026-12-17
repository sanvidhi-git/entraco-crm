"""Pipeline and conversion: enquiries received, quoted, won and lost with values and conversion ratios,
grouped by sales office, marketing executive, sector, enquirer type or month."""

import frappe
from frappe import _
from frappe.utils import flt, getdate

from entraco_crm.utils.currency import (
	in_quoted,
	money_options,
	offer_amount,
	order_amount,
	row_currency,
	total_rows,
)

GROUPS = {
	"Sales Office": "sales_office",
	"Marketing Executive": "enquiry_owner",
	"Sector": "sector",
	"Enquirer Type": "party_type",
	"Month": None,
}
OPEN = ("Open", "Under Technical Clearance", "Technically Cleared", "Quoted", "PO Received", "On Hold")


def execute(filters=None):
	f = frappe._dict(filters or {})
	field = GROUPS.get(f.group_by or "Sales Office")
	cond, values = ["enquiry_date between %(from_date)s and %(to_date)s"], {"from_date": f.from_date, "to_date": f.to_date}
	for key in ("company", "sales_office"):
		if f.get(key):
			cond.append(f"{key} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select * from `tabBusduct Enquiry` where {" and ".join(cond)}""", values, as_dict=True)
	groups = {}
	for r in rows:
		label = getdate(r.enquiry_date).strftime("%Y-%m") if field is None else (r.get(field) or _("Not Set"))
		# in the quoted currency, values of different currencies are never added: one line per currency
		key = (label, row_currency(f, r))
		g = groups.setdefault(key, frappe._dict(group=label, currency=key[1], received=0, quoted=0, won=0, lost=0, open=0,
			quoted_value=0.0, won_value=0.0, lost_value=0.0, open_value=0.0))
		g.received += 1
		if r.quotation or r.status in ("Quoted", "PO Received", "Order Received"):
			g.quoted += 1
			g.quoted_value += offer_amount(f, r)
		if r.status == "Order Received":
			g.won += 1
			g.won_value += order_amount(f, r)
		elif r.status == "Lost":
			g.lost += 1
			g.lost_value += offer_amount(f, r)
		elif r.status in OPEN:
			g.open += 1
			g.open_value += offer_amount(f, r) * flt(r.probability or 0) / 100
	data = []
	for key in sorted(groups):
		g = groups[key]
		g.hit_rate = (g.won / g.quoted * 100) if g.quoted else 0
		g.value_conversion = (g.won_value / g.quoted_value * 100) if g.quoted_value else 0
		data.append(g)
	totals = total_rows(data, ("received", "quoted", "won", "lost", "open", "quoted_value", "won_value", "lost_value", "open_value"),
		"group", f)
	for t in totals:
		t["hit_rate"] = (t["won"] / t["quoted"] * 100) if t["quoted"] else 0
		t["value_conversion"] = (t["won_value"] / t["quoted_value"] * 100) if t["quoted_value"] else 0
	chart = {
		"data": {"labels": [f"{d.group} {d.currency}" if in_quoted(f) else d.group for d in data], "datasets": [
			{"name": _("Received"), "values": [d.received for d in data]},
			{"name": _("Quoted"), "values": [d.quoted for d in data]},
			{"name": _("Won"), "values": [d.won for d in data]},
			{"name": _("Lost"), "values": [d.lost for d in data]},
		]},
		"type": "bar",
	} if data else None
	return columns(f.group_by or "Sales Office", f), data + totals, None, chart


def columns(group_label, f=None):
	return [
		{"label": _(group_label), "fieldname": "group", "fieldtype": "Data", "width": 160},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Enquiries"), "fieldname": "received", "fieldtype": "Int", "width": 90},
		{"label": _("Quoted"), "fieldname": "quoted", "fieldtype": "Int", "width": 80},
		{"label": _("Quoted Value"), "fieldname": "quoted_value", "fieldtype": "Currency", "options": money_options(f), "width": 130},
		{"label": _("Won"), "fieldname": "won", "fieldtype": "Int", "width": 70},
		{"label": _("Order Value"), "fieldname": "won_value", "fieldtype": "Currency", "options": money_options(f), "width": 130},
		{"label": _("Lost"), "fieldname": "lost", "fieldtype": "Int", "width": 70},
		{"label": _("Lost Value"), "fieldname": "lost_value", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Open"), "fieldname": "open", "fieldtype": "Int", "width": 70},
		{"label": _("Weighted Open Value"), "fieldname": "open_value", "fieldtype": "Currency", "options": money_options(f), "width": 140},
		{"label": _("Hit Rate % (won / quoted)"), "fieldname": "hit_rate", "fieldtype": "Percent", "width": 120},
		{"label": _("Value Conversion %"), "fieldname": "value_conversion", "fieldtype": "Percent", "width": 120},
	]
