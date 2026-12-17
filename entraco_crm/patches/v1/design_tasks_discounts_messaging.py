import frappe


def execute():
	"""Discount limits and message templates for existing sites; open clearance to-dos become design input tasks."""
	from entraco_crm.setup.install import seed_once, setup

	setup()
	seed_once()
	for e in frappe.get_all("Busduct Enquiry", filters={"forwarded_on": ("is", "set"), "cleared_on": ("is", "not set")},
			fields=["name", "forward_to", "forwarded_on", "submission_due_date"]):
		if not e.forward_to or frappe.db.exists("Design Input Task", {"busduct_enquiry": e.name, "task_type": "Technical Clearance"}):
			continue
		task = frappe.get_doc({"doctype": "Design Input Task", "busduct_enquiry": e.name, "task_type": "Technical Clearance",
			"assigned_to": e.forward_to, "required_by": e.submission_due_date or e.forwarded_on, "requested_on": e.forwarded_on})
		task.insert(ignore_permissions=True)
		for todo in frappe.get_all("ToDo", filters={"reference_type": "Busduct Enquiry", "reference_name": e.name,
				"allocated_to": e.forward_to, "status": "Open"}, pluck="name"):
			frappe.db.set_value("ToDo", todo, "status", "Closed")
