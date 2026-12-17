"""F-SALES-01 Enquiry Register: one line per enquiry, laid out like the ISO register."""

import frappe
from frappe import _
from frappe.utils import flt

PRODUCT_COLUMNS = [
	("Sandwich Busduct", "sandwich"),
	("Resin Cast Busduct", "resin_cast"),
	("Combined Busduct", "combined"),
	("Lighting Bus Trunking", "lighting"),
	("Others", "others"),
	("Busbars", "busbars"),
]


def execute(filters=None):
	f = frappe._dict(filters or {})
	return get_columns(), get_data(f)


def conditions(f):
	cond, values = ["e.enquiry_date between %(from_date)s and %(to_date)s"], {"from_date": f.from_date, "to_date": f.to_date}
	for key in ("company", "sales_office", "status", "sector", "busduct_project", "customer", "enquiry_owner", "party_type", "consultant"):
		if f.get(key):
			cond.append(f"e.{key} = %({key})s")
			values[key] = f.get(key)
	return " and ".join(cond), values


def get_data(f):
	cond, values = conditions(f)
	rows = frappe.db.sql(f"""select e.* from `tabBusduct Enquiry` e where {cond} order by e.enquiry_date, e.name""", values, as_dict=True)
	if not rows:
		return []
	items = frappe.get_all("Busduct Enquiry Item", filters={"parent": ("in", [r.name for r in rows]), "parenttype": "Busduct Enquiry"},
		fields=["parent", "product_type", "rating_amp", "quantity", "uom"], order_by="idx")
	register_column = dict(frappe.get_all("Busduct Type", fields=["name", "register_column"], as_list=True))
	scope = {}
	for it in items:
		column = register_column.get(it.product_type) or "Others"
		key = next((k for label, k in PRODUCT_COLUMNS if label == column), "others")
		if column == "Others" and it.product_type and it.product_type != "Others":
			key_text = f"{it.product_type} "
		else:
			key_text = ""
		text = f"{it.rating_amp or ''}{'A' if it.rating_amp else ''}{' x ' if it.rating_amp and it.quantity else ''}{flt(it.quantity):g}{' ' + (it.uom or '') if it.quantity else ''}"
		scope.setdefault(it.parent, {}).setdefault(key, []).append((key_text + text).strip())
	data = []
	for r in rows:
		line = {
			"name": r.name, "status": r.status, "sector": r.sector, "customer_name": r.customer_name, "party_type": r.party_type,
			"address": ", ".join(x for x in ((r.address or "").replace("\n", ", "), r.city) if x), "contact_person": r.contact_person,
			"mobile_no": r.mobile_no, "project_name": r.project_name, "project_location": r.project_location,
			"consultant": r.consultant, "make_approval_status": r.make_approval_status, "enquiry_date": r.enquiry_date,
			"submission_due_date": r.submission_due_date, "cleared_on": r.cleared_on, "days_for_clearance": r.days_for_clearance,
			"days_for_submission": r.days_for_submission, "forward_to": r.forward_to,
			"value_inr": r.offer_value if r.currency == "INR" else 0,
			"value_usd": r.offer_value if r.currency == "USD" else 0,
			"value_eur": r.offer_value if r.currency == "EUR" else 0,
			"other_currency": r.currency if r.currency not in ("INR", "USD", "EUR") else None,
			"value_other": r.offer_value if r.currency not in ("INR", "USD", "EUR") else 0,
			"exchange_rate": r.conversion_rate if r.currency and r.currency != "INR" else None,
			"value_base": r.offer_value_inr, "fx_gain_loss": flt(r.fx_gain_loss_order) + flt(r.fx_gain_loss_today) or None,
			"offer_submission_date": r.offer_submission_date, "follow_up_by": r.follow_up_by, "po_received": "Yes" if r.po_received else "",
			"po_no": r.po_no, "po_date": r.po_date, "sales_office": r.sales_office, "quotation": r.quotation,
		}
		for _label, key in PRODUCT_COLUMNS:
			line[key] = ", ".join(scope.get(r.name, {}).get(key, []))
		data.append(line)
	return data


def get_columns():
	c = [
		{"label": _("Ref. No. (EBB)"), "fieldname": "name", "fieldtype": "Link", "options": "Busduct Enquiry", "width": 130},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 120},
		{"label": _("Sector"), "fieldname": "sector", "fieldtype": "Link", "options": "Market Sector", "width": 110},
		{"label": _("Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 170},
		{"label": _("Enquirer Type"), "fieldname": "party_type", "fieldtype": "Data", "width": 120},
		{"label": _("Address"), "fieldname": "address", "fieldtype": "Data", "width": 160},
		{"label": _("Contact Person"), "fieldname": "contact_person", "fieldtype": "Data", "width": 120},
		{"label": _("Tel. / Mobile"), "fieldname": "mobile_no", "fieldtype": "Data", "width": 110},
		{"label": _("Project"), "fieldname": "project_name", "fieldtype": "Data", "width": 170},
		{"label": _("Project Location"), "fieldname": "project_location", "fieldtype": "Data", "width": 110},
		{"label": _("Consultant"), "fieldname": "consultant", "fieldtype": "Link", "options": "Consultant", "width": 130},
		{"label": _("Make Approved / Not"), "fieldname": "make_approval_status", "fieldtype": "Data", "width": 120},
		{"label": _("Date Received"), "fieldname": "enquiry_date", "fieldtype": "Date", "width": 100},
		{"label": _("Date Submission (due)"), "fieldname": "submission_due_date", "fieldtype": "Date", "width": 100},
		{"label": _("Date Cleared On"), "fieldname": "cleared_on", "fieldtype": "Date", "width": 100},
		{"label": _("Days for Clearance"), "fieldname": "days_for_clearance", "fieldtype": "Int", "width": 90},
		{"label": _("Days for Submission after Clearance"), "fieldname": "days_for_submission", "fieldtype": "Int", "width": 110},
		{"label": _("Forwarded To / Cleared By"), "fieldname": "forward_to", "fieldtype": "Link", "options": "User", "width": 140},
	]
	c += [{"label": _(label), "fieldname": key, "fieldtype": "Data", "width": 120} for label, key in PRODUCT_COLUMNS]
	c += [
		{"label": _("Total Value INR"), "fieldname": "value_inr", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Total Value USD"), "fieldname": "value_usd", "fieldtype": "Float", "width": 100},
		{"label": _("Total Value EURO"), "fieldname": "value_eur", "fieldtype": "Float", "width": 100},
		{"label": _("Other Currency"), "fieldname": "other_currency", "fieldtype": "Link", "options": "Currency", "width": 80},
		{"label": _("Value in Other Currency"), "fieldname": "value_other", "fieldtype": "Float", "width": 110},
		{"label": _("Exchange Rate at Quote"), "fieldname": "exchange_rate", "fieldtype": "Float", "precision": 4, "width": 100},
		{"label": _("Value in Base Currency (INR)"), "fieldname": "value_base", "fieldtype": "Currency", "options": "INR", "width": 130},
		{"label": _("Exchange Gain / (Loss) INR"), "fieldname": "fx_gain_loss", "fieldtype": "Currency", "options": "INR", "width": 120},
		{"label": _("Date Submission"), "fieldname": "offer_submission_date", "fieldtype": "Date", "width": 100},
		{"label": _("Quotation"), "fieldname": "quotation", "fieldtype": "Link", "options": "Quotation", "width": 130},
		{"label": _("Follow Up By"), "fieldname": "follow_up_by", "fieldtype": "Link", "options": "User", "width": 130},
		{"label": _("PO Received"), "fieldname": "po_received", "fieldtype": "Data", "width": 80},
		{"label": _("PO No."), "fieldname": "po_no", "fieldtype": "Data", "width": 110},
		{"label": _("PO Date"), "fieldname": "po_date", "fieldtype": "Date", "width": 100},
		{"label": _("Sales Office"), "fieldname": "sales_office", "fieldtype": "Link", "options": "Sales Office", "width": 100},
	]
	return c
