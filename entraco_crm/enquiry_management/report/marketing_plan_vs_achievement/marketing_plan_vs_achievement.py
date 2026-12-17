"""F-MKT-01 Marketing Plan vs Achievement: enquiries with their expected finalisation (plan) against the
order status, final order value and actual finalisation date (achievement), with a monthly chart."""

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate

from entraco_crm.utils.currency import money_options, offer_amount, order_amount, row_currency, total_rows


def execute(filters=None):
	f = frappe._dict(filters or {})
	date_field = "expected_finalisation_date" if f.date_based_on == "Expected Finalisation" else "enquiry_date"
	cond, values = [f"e.{date_field} between %(from_date)s and %(to_date)s"], {"from_date": f.from_date, "to_date": f.to_date}
	for key in ("company", "sales_office", "status", "enquiry_owner"):
		if f.get(key):
			cond.append(f"e.{key} = %({key})s")
			values[key] = f.get(key)
	rows = frappe.db.sql(f"""select e.name, e.enquiry_date, e.project_name, e.customer_name, e.consultant, e.mep_contractor,
			e.offer_value_inr, e.rating_summary, e.total_qty_mtr, e.project_location, e.expected_finalisation_date, e.status,
			e.order_value, e.order_value_fc, e.order_exchange_rate, e.offer_value, e.currency, e.conversion_rate,
			e.actual_finalisation_date, e.remarks, e.lost_remarks, e.sales_office
		from `tabBusduct Enquiry` e where {" and ".join(cond)} order by e.{date_field}, e.name""", values, as_dict=True)
	data = []
	for r in rows:
		data.append({
			"enquiry_date": r.enquiry_date, "project_name": r.project_name, "customer_name": r.customer_name,
			"consultant": r.consultant, "mep_contractor": r.mep_contractor, "offer_value_inr": offer_amount(f, r), "currency": row_currency(f, r),
			"name": r.name, "rating": r.rating_summary, "qty_mtr": r.total_qty_mtr, "location": r.project_location,
			"expected_finalisation_date": r.expected_finalisation_date, "status": r.status,
			"order_value": order_amount(f, r), "actual_finalisation_date": r.actual_finalisation_date,
			"remarks": r.remarks or r.lost_remarks,
		})
	return columns(f), data + total_rows(data, ("offer_value_inr", "order_value", "qty_mtr"), "project_name", f), None, chart(rows)


def chart(rows):
	plan, actual = {}, {}
	for r in rows:
		if r.expected_finalisation_date:
			k = getdate(r.expected_finalisation_date).strftime("%Y-%m")
			plan[k] = plan.get(k, 0) + flt(r.offer_value_inr)
		if r.status == "Order Received" and r.actual_finalisation_date:
			k = getdate(r.actual_finalisation_date).strftime("%Y-%m")
			actual[k] = actual.get(k, 0) + flt(r.order_value)
	months = sorted(set(plan) | set(actual))
	if not months:
		return None
	return {
		"data": {
			"labels": [formatdate(m + "-01", "MMM yy") for m in months],
			"datasets": [
				{"name": _("Plan (offers expected to finalise, INR)"), "values": [plan.get(m, 0) for m in months]},
				{"name": _("Achievement (orders received, INR)"), "values": [actual.get(m, 0) for m in months]},
			],
		},
		"type": "bar",
		"fieldtype": "Currency",
		"options": "INR",
	}


def columns(f=None):
	return [
		{"label": _("Enq. Recd On"), "fieldname": "enquiry_date", "fieldtype": "Date", "width": 100},
		{"label": _("Project"), "fieldname": "project_name", "fieldtype": "Data", "width": 170},
		{"label": _("Client"), "fieldname": "customer_name", "fieldtype": "Data", "width": 160},
		{"label": _("Consultant"), "fieldname": "consultant", "fieldtype": "Link", "options": "Consultant", "width": 120},
		{"label": _("MEP Contractor"), "fieldname": "mep_contractor", "fieldtype": "Data", "width": 130},
		{"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 70},
		{"label": _("Offer Value"), "fieldname": "offer_value_inr", "fieldtype": "Currency", "options": money_options(f), "width": 120},
		{"label": _("Entraco Ref."), "fieldname": "name", "fieldtype": "Link", "options": "Busduct Enquiry", "width": 125},
		{"label": _("Rating"), "fieldname": "rating", "fieldtype": "Data", "width": 100},
		{"label": _("Qty Meters"), "fieldname": "qty_mtr", "fieldtype": "Float", "width": 90},
		{"label": _("Location"), "fieldname": "location", "fieldtype": "Data", "width": 100},
		{"label": _("Expected Finalisation"), "fieldname": "expected_finalisation_date", "fieldtype": "Date", "width": 110},
		{"label": _("Order Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{"label": _("Final Order Value"), "fieldname": "order_value", "fieldtype": "Currency", "options": money_options(f), "width": 130},
		{"label": _("Actual Finalisation Date"), "fieldname": "actual_finalisation_date", "fieldtype": "Date", "width": 110},
		{"label": _("Remarks"), "fieldname": "remarks", "fieldtype": "Data", "width": 160},
	]
