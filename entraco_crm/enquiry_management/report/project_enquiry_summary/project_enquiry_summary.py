"""One original client project, many enquirers: each project with every contractor / OEM enquiry under it,
who was quoted at what value, and who placed the order."""

import frappe
from frappe import _
from frappe.utils import flt

from entraco_crm.utils.currency import money_options, offer_amount, order_amount, row_currency


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, values = ["1=1"], {}
	if f.busduct_project:
		cond.append("e.busduct_project = %(busduct_project)s")
		values["busduct_project"] = f.busduct_project
	if f.from_date and f.to_date:
		cond.append("e.enquiry_date between %(from_date)s and %(to_date)s")
		values.update(from_date=f.from_date, to_date=f.to_date)
	for key in ("sector", "consultant"):
		if f.get(key):
			cond.append(f"e.{key} = %({key})s")
			values[key] = f.get(key)
	enquiries = frappe.db.sql(f"""select e.name, e.busduct_project, e.enquiry_date, e.customer_name, e.party_type, e.sales_office,
			e.status, e.quotation, e.quotation_revision, e.offer_value_inr, e.order_value, e.offer_value, e.currency, e.conversion_rate, e.order_value_fc,
			e.order_exchange_rate, e.sales_order, e.total_qty_mtr,
			e.rating_summary, e.enquiry_owner,
			e.boq_coverage, e.boq_lines_covered, e.design_revision, e.revision_status
		from `tabBusduct Enquiry` e where {" and ".join(cond)} order by e.busduct_project, e.enquiry_date""", values, as_dict=True)
	by_project = {}
	for e in enquiries:
		by_project.setdefault(e.busduct_project, []).append(e)
	if not by_project:
		return columns(f), []
	projects = {p.name: p for p in frappe.get_all("Busduct Project", filters={"name": ("in", list(by_project))},
		fields=["name", "project_name", "end_client", "location", "consultant", "sector", "project_status", "design_revision"])}
	data = []
	for pname, rows in by_project.items():
		parties = {r.customer_name for r in rows}
		if f.only_multiple and len(parties) < 2:
			continue
		p = projects.get(pname) or frappe._dict(name=pname)
		won = [r for r in rows if r.status == "Order Received"]
		# the project line compares offers, so it is always in INR; enquiry lines follow the currency switch
		offers = [flt(r.offer_value_inr) for r in rows if flt(r.offer_value_inr)]
		data.append({
			"name": pname, "parent_project": None, "indent": 0,
			"title": p.project_name, "detail": " / ".join(x for x in (p.end_client, p.location) if x),
			"party_type": _("{0} enquirers").format(len(parties)), "status": _("Won by {0}").format(won[0].customer_name) if won
			else (p.project_status or ""),
			"offer_value_inr": min(offers) if offers else 0, "order_value": sum(flt(r.order_value) for r in won), "currency": "INR",
			"total_qty_mtr": max((flt(r.total_qty_mtr) for r in rows), default=0),
			"remark": _("lowest offer") if offers else "", "design_revision": p.get("design_revision"),
		})
		for r in rows:
			data.append({
				"name": r.name, "parent_project": pname, "indent": 1, "title": r.customer_name,
				"detail": " / ".join(x for x in (r.sales_office, r.enquiry_owner) if x), "party_type": r.party_type,
				"enquiry_date": r.enquiry_date, "status": r.status,
				"quotation": r.quotation, "revision": r.quotation_revision if r.quotation else None,
				"offer_value_inr": offer_amount(f, r), "order_value": order_amount(f, r), "currency": row_currency(f, r), "sales_order": r.sales_order,
				"total_qty_mtr": r.total_qty_mtr, "rating": r.rating_summary,
				"boq_coverage": " ".join(x for x in (r.boq_coverage, f"({r.boq_lines_covered})" if r.boq_lines_covered else "") if x),
				"design_revision": r.design_revision, "revision_status": r.revision_status,
			})
	return columns(f), data


def columns(f=None):
	return [
		{"label": _("Project / Enquiry"), "fieldname": "name", "fieldtype": "Data", "width": 170},
		{"label": _("Project / Enquirer"), "fieldname": "title", "fieldtype": "Data", "width": 220},
		{"label": _("Client, Location / Office, Executive"), "fieldname": "detail", "fieldtype": "Data", "width": 200},
		{"label": _("Enquirer Type"), "fieldname": "party_type", "fieldtype": "Data", "width": 130},
		{"label": _("Enquiry Date"), "fieldname": "enquiry_date", "fieldtype": "Date", "width": 100},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 150},
		{"label": _("Quotation"), "fieldname": "quotation", "fieldtype": "Link", "options": "Quotation", "width": 130},
		{"label": _("Rev."), "fieldname": "revision", "fieldtype": "Int", "width": 50},
		{"label": _("BOQ Coverage"), "fieldname": "boq_coverage", "fieldtype": "Data", "width": 140},
		{"label": _("Design Rev."), "fieldname": "design_revision", "fieldtype": "Int", "width": 80},
		{"label": _("Design Revision Status"), "fieldname": "revision_status", "fieldtype": "Data", "width": 220},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Offer"), "fieldname": "offer_value_inr", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Order Value"), "fieldname": "order_value", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": _("Qty (Mtr)"), "fieldname": "total_qty_mtr", "fieldtype": "Float", "width": 80},
		{"label": _("Rating"), "fieldname": "rating", "fieldtype": "Data", "width": 100},
		{"label": _("Note"), "fieldname": "remark", "fieldtype": "Data", "width": 100},
	]
