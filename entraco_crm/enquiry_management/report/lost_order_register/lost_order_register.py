"""F-MKT-02 Lost Order Register."""

import frappe
from frappe import _

from entraco_crm.utils.currency import inr_to_quoted, money_options, offer_amount, row_currency, total_rows


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, values = ["e.is_lost = 1", "e.lost_date between %(from_date)s and %(to_date)s"], {"from_date": f.from_date, "to_date": f.to_date}
	for key in ("company", "sales_office", "lost_reason"):
		if f.get(key):
			cond.append(f"e.{key} = %({key})s")
			values[key] = f.get(key)
	if f.competitor:
		cond.append("e.lost_to_competitor = %(competitor)s")
		values["competitor"] = f.competitor
	rows = frappe.db.sql(f"""select e.name, e.project_name, e.customer_name, e.consultant, e.mep_contractor, e.offer_value_inr, e.offer_value, e.currency, e.conversion_rate,
			e.quotation, e.rating_summary, e.total_qty_mtr, e.lost_reason, e.lost_to_competitor, e.competitor_price,
			e.lost_remarks, e.project_location, e.lost_date
		from `tabBusduct Enquiry` e where {" and ".join(cond)} order by e.lost_date, e.name""", values, as_dict=True)
	data = []
	for i, r in enumerate(rows, 1):
		offer = offer_amount(f, r)
		competitor = inr_to_quoted(f, r, r.competitor_price) if r.competitor_price else None
		gap = (offer - competitor) if competitor else None
		data.append({
			"sr": i, "name": r.name, "project_name": r.project_name, "customer_name": r.customer_name,
			"consultant": r.consultant, "mep_contractor": r.mep_contractor, "offer_value_inr": offer, "currency": row_currency(f, r),
			"quotation": r.quotation, "rating": r.rating_summary, "qty_mtr": r.total_qty_mtr,
			"reason": " - ".join(x for x in (r.lost_reason, r.lost_remarks) if x), "competitor": r.lost_to_competitor,
			"competitor_price": competitor, "price_gap": gap, "location": r.project_location, "lost_date": r.lost_date,
		})
	return columns(f), data + total_rows(data, ("offer_value_inr", "qty_mtr"), "project_name", f)


def columns(f=None):
	return [
		{"label": _("Sr. No."), "fieldname": "sr", "fieldtype": "Int", "width": 60},
		{"label": _("Entraco Ref No."), "fieldname": "name", "fieldtype": "Link", "options": "Busduct Enquiry", "width": 125},
		{"label": _("Project"), "fieldname": "project_name", "fieldtype": "Data", "width": 170},
		{"label": _("Client"), "fieldname": "customer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Consultant"), "fieldname": "consultant", "fieldtype": "Link", "options": "Consultant", "width": 120},
		{"label": _("MEP Contractor"), "fieldname": "mep_contractor", "fieldtype": "Data", "width": 130},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Offer Value"), "fieldname": "offer_value_inr", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Entraco Ref. (Quotation)"), "fieldname": "quotation", "fieldtype": "Link", "options": "Quotation", "width": 130},
		{"label": _("Rating"), "fieldname": "rating", "fieldtype": "Data", "width": 100},
		{"label": _("Qty Meters"), "fieldname": "qty_mtr", "fieldtype": "Float", "width": 90},
		{"label": _("Reason"), "fieldname": "reason", "fieldtype": "Data", "width": 200},
		{"label": _("Lost to"), "fieldname": "competitor", "fieldtype": "Link", "options": "Competitor", "width": 120},
		{"label": _("Competitor Price"), "fieldname": "competitor_price", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Price Gap"), "fieldname": "price_gap", "fieldtype": "Currency", "options": money_options(f), "width": 110},
		{"label": _("Location"), "fieldname": "location", "fieldtype": "Data", "width": 100},
		{"label": _("Lost On"), "fieldname": "lost_date", "fieldtype": "Date", "width": 100},
	]
