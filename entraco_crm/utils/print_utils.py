import frappe


def company_letterhead_details(company):
	"""Name, address and GSTIN of the company for the print formats."""
	if not company:
		return {}
	out = frappe._dict(name=frappe.db.get_value("Company", company, "company_name") or company)
	meta = frappe.get_meta("Company")
	if meta.has_field("gstin"):
		out.gstin = frappe.db.get_value("Company", company, "gstin")
	address = frappe.db.sql(
		"""select a.name from `tabAddress` a join `tabDynamic Link` dl on dl.parent = a.name and dl.parenttype = 'Address'
		where dl.link_doctype = 'Company' and dl.link_name = %s order by a.is_your_company_address desc limit 1""",
		company,
	)
	if address:
		from frappe.contacts.doctype.address.address import get_address_display

		out.address = get_address_display(address[0][0])
	return out
