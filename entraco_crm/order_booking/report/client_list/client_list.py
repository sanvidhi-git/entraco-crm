"""F-SALES-05 Client List: list of prestigious projects - customer, project and what was supplied."""

import frappe
from frappe import _


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, values = ["so.docstatus = 1", "so.transaction_date between %(from_date)s and %(to_date)s"], \
		{"from_date": f.from_date, "to_date": f.to_date}
	if f.company:
		cond.append("so.company = %(company)s")
		values["company"] = f.company
	if f.customer:
		cond.append("so.customer = %(customer)s")
		values["customer"] = f.customer
	if f.only_enquiry_orders:
		cond.append("ifnull(so.busduct_enquiry, '') != ''")
	rows = frappe.db.sql(f"""select so.customer_name, coalesce(bp.project_name, '') as project,
			group_concat(distinct soi.item_name order by soi.idx separator '; ') as description,
			bp.end_client, bp.location
		from `tabSales Order` so
		join `tabSales Order Item` soi on soi.parent = so.name
		left join `tabBusduct Project` bp on bp.name = so.busduct_project
		where {" and ".join(cond)}
		group by so.customer_name, bp.project_name, bp.end_client, bp.location
		order by so.customer_name, bp.project_name""", values, as_dict=True)
	for r in rows:
		r.project = " - ".join(x for x in (r.project, r.end_client, r.location) if x)
	return columns(), rows


def columns():
	return [
		{"label": _("Name of Customer"), "fieldname": "customer_name", "fieldtype": "Data", "width": 220},
		{"label": _("Project"), "fieldname": "project", "fieldtype": "Data", "width": 300},
		{"label": _("Description"), "fieldname": "description", "fieldtype": "Data", "width": 380},
	]
